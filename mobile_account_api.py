"""Account access for native clients using verified API sessions."""

from datetime import timezone
import json
import os
from pathlib import Path
import time
from uuid import UUID

from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from access_control import account_key, role_from_claims
from account_deletion_requests import DeletionRequestsUnavailable, configured_deletion_requests
from mobile_oidc_session import (
    ExchangeUnavailable,
    IdentityRejected,
    InvalidExchange,
    MobileSessionExchange,
    SESSION_SECONDS,
    exchange_payload,
)
from mobile_push_devices import (
    DeviceConflict,
    InvalidDevice,
    PushAccountDisabled,
    PushDevicesUnavailable,
    configured_push_devices,
    device_payload,
)
from mobile_session_revocations import SessionRevocationsUnavailable, configured_session_revocations
from props_daily_quota import DailyPropsUnavailable, configured_daily_quota


RECENT_SIGN_IN_SECONDS = 300


class MobileAccountDisabled(RuntimeError):
    pass


def session_identity(header, keys, claims_registry):
    scheme, _, bearer = header.partition(" ")
    if scheme.lower() != "bearer" or not bearer or len(bearer) > 8192:
        return None
    try:
        token = jwt.decode(bearer, keys, algorithms=["RS256"])
        if (token.header.get("typ") not in ("at+jwt", "application/at+jwt")
                or not isinstance(token.claims, dict)):
            return None
        claims_registry.validate(token.claims)
    except (JoseError, ValueError, TypeError, UnicodeError):
        return None

    oidc = token.claims.get("oidc")
    if not isinstance(oidc, dict) or any(not isinstance(oidc.get(key), str) for key in ("iss", "sub")):
        return None
    principal = account_key(oidc)
    if not principal or token.claims.get("sub") != principal:
        return None
    return principal, oidc, token.claims


def revocable_token(claims):
    issued, expires = claims["iat"], claims["exp"]
    if type(issued) is not int or type(expires) is not int or not 0 < expires - issued <= SESSION_SECONDS:
        return None
    token_id = claims.get("jti")
    if not isinstance(token_id, str) or len(token_id) != 36:
        return None
    try:
        return UUID(token_id), expires
    except ValueError:
        return None


def account_api(config, quota, deletion_requests=None, *, exchange_transport=None, revocations=None, push_devices=None):
    enforce_closure = config.get("mobile_deletion_closure") is True
    if enforce_closure and deletion_requests is None:
        raise ValueError("Mobile deletion closure requires the account deletion database")
    keys = KeySet.import_key_set(config["jwks"])
    exchange = (MobileSessionExchange(config, transport=exchange_transport)
                if "oidc_exchange" in config else None)
    registry = jwt.JWTClaimsRegistry(
        iss={"essential": True, "value": config["issuer"]},
        aud={"essential": True, "value": config["audience"]},
        iat={"essential": True},
        exp={"essential": True},
    )

    def require_mobile_account(principal):
        if enforce_closure and deletion_requests.mobile_disabled(principal):
            raise MobileAccountDisabled

    def verified_account(request):
        session = session_identity(request.headers.get("Authorization", ""), keys, registry)
        if session:
            principal, identity, claims = session
            if revocations is not None:
                credential = revocable_token(claims)
                if credential is None or revocations.contains(credential[0]):
                    return None
            role = role_from_claims(identity, config.get("access"))
            if role != "guest":
                require_mobile_account(principal)
                return principal, identity, role
        return None

    def error_response(error, status):
        headers = {"Cache-Control": "no-store"}
        if status == 401:
            headers["WWW-Authenticate"] = "Bearer"
        return JSONResponse({"error": error}, status_code=status, headers=headers)

    def revocation_unavailable(request, exc):
        return error_response("session_revocation_unavailable", 503)

    def deletion_unavailable(request, exc):
        return error_response("deletion_requests_unavailable", 503)

    def account_disabled(request, exc):
        return error_response("mobile_access_disabled", 403)

    def end_session(request):
        if revocations is None:
            return error_response("session_revocation_unavailable", 503)
        session = session_identity(request.headers.get("Authorization", ""), keys, registry)
        credential = revocable_token(session[2]) if session else None
        if credential is None:
            return error_response("authentication_required", 401)
        revocations.revoke(*credential)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    def get_access(request):
        session = verified_account(request)
        if session is None:
            return error_response("authentication_required", 401)
        principal, _, role = session

        access = {"role": role, "premium": role in ("admin", "premium"), "free_props_remaining": 0}
        if role == "free" and quota is not None:
            try:
                remaining, resets_at = quota.status(principal)
            except DailyPropsUnavailable:
                return error_response("quota_unavailable", 503)
            access.update(free_props_remaining=remaining, free_props_resets_at=resets_at.isoformat())
        return JSONResponse(access, headers={"Cache-Control": "no-store"})

    def get_deletion_receipt(request):
        session = verified_account(request)
        if session is None:
            return error_response("authentication_required", 401)
        if deletion_requests is None:
            return error_response("deletion_requests_unavailable", 503)
        receipt = deletion_requests.receipt(session[0])
        if receipt is None:
            return error_response("deletion_request_not_found", 404)
        request_id, requested_at = receipt
        return JSONResponse({
            "request_id": str(request_id),
            "requested_at": requested_at.astimezone(timezone.utc).isoformat(),
            "status": "submitted",
        }, headers={"Cache-Control": "no-store"})

    def request_deletion(request):
        session = verified_account(request)
        if session is None:
            return error_response("authentication_required", 401)
        principal, identity, _ = session
        auth_time = identity.get("auth_time")
        now = int(time.time())
        if type(auth_time) is not int or not now - RECENT_SIGN_IN_SECONDS <= auth_time <= now:
            return error_response("recent_authentication_required", 401)
        try:
            idempotency_key = UUID(request.headers.get("Idempotency-Key", ""))
        except ValueError:
            return error_response("invalid_idempotency_key", 422)
        if deletion_requests is None:
            return error_response("deletion_requests_unavailable", 503)
        request_id = deletion_requests.register(principal, idempotency_key)
        return JSONResponse({"request_id": str(request_id)}, status_code=202,
                            headers={"Cache-Control": "no-store"})

    async def update_push_device(request):
        session = await run_in_threadpool(verified_account, request)
        if session is None:
            return error_response("authentication_required", 401)
        try:
            installation_id = UUID(request.path_params["installation_id"])
        except ValueError:
            return error_response("invalid_installation_id", 422)
        if push_devices is None:
            return error_response("push_devices_unavailable", 503)

        try:
            if request.method == "PUT":
                platform, token, topics = await device_payload(request)
                await run_in_threadpool(push_devices.put, installation_id, session[0], platform, token, topics)
            else:
                await run_in_threadpool(push_devices.remove, installation_id, session[0])
        except InvalidDevice:
            return error_response("invalid_device", 422)
        except DeviceConflict:
            return error_response("push_device_conflict", 409)
        except PushDevicesUnavailable:
            return error_response("push_devices_unavailable", 503)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    async def start_session(request):
        if exchange is None:
            return error_response("oidc_exchange_unavailable", 503)
        try:
            values = await exchange_payload(request)
            identity, provider_expires = await exchange.redeem(values)
            if enforce_closure:
                await run_in_threadpool(require_mobile_account, account_key(identity))
            credentials = exchange.issue(identity, provider_expires)
        except InvalidExchange:
            return error_response("invalid_exchange", 422)
        except IdentityRejected:
            return error_response("authentication_required", 401)
        except ExchangeUnavailable:
            return error_response("oidc_exchange_unavailable", 503)
        return JSONResponse(credentials, headers={"Cache-Control": "no-store"})

    return Starlette(
        routes=[
            Route("/v1/session/oidc-code", start_session, methods=["POST"]),
            Route("/v1/session", end_session, methods=["DELETE"]),
            Route("/v1/me", get_access, methods=["GET"]),
            Route("/v1/devices/{installation_id}", update_push_device, methods=["PUT", "DELETE"]),
            Route("/v1/account/deletion-requests", get_deletion_receipt, methods=["GET"]),
            Route("/v1/account/deletion-requests", request_deletion, methods=["POST"]),
        ],
        exception_handlers={
            SessionRevocationsUnavailable: revocation_unavailable,
            DeletionRequestsUnavailable: deletion_unavailable,
            MobileAccountDisabled: account_disabled,
            PushAccountDisabled: account_disabled,
        },
    )


def create_app():
    """Uvicorn factory for a separately configured test service."""
    config_path = Path(os.environ["HOOPZARO_MOBILE_API_CONFIG"])
    return account_api(json.loads(config_path.read_text(encoding="utf-8")),
                       configured_daily_quota(), configured_deletion_requests(),
                       revocations=configured_session_revocations(), push_devices=configured_push_devices())
