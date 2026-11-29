"""Read-only account access for native clients using verified API sessions."""

import json
import os
from pathlib import Path

from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from access_control import account_key, role_from_claims
from props_daily_quota import DailyPropsUnavailable, configured_daily_quota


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
    return principal, oidc


def account_api(config, quota):
    keys = KeySet.import_key_set(config["jwks"])
    registry = jwt.JWTClaimsRegistry(
        iss={"essential": True, "value": config["issuer"]},
        aud={"essential": True, "value": config["audience"]},
        iat={"essential": True},
        exp={"essential": True},
    )

    def get_access(request):
        headers = {"Cache-Control": "no-store"}
        session = session_identity(request.headers.get("Authorization", ""), keys, registry)
        role = role_from_claims(session[1], config.get("access")) if session else "guest"
        if role == "guest":
            headers["WWW-Authenticate"] = "Bearer"
            return JSONResponse({"error": "authentication_required"}, status_code=401, headers=headers)

        access = {"role": role, "premium": role in ("admin", "premium"), "free_props_remaining": 0}
        if role == "free" and quota is not None:
            try:
                remaining, resets_at = quota.status(session[0])
            except DailyPropsUnavailable:
                return JSONResponse({"error": "quota_unavailable"}, status_code=503, headers=headers)
            access.update(free_props_remaining=remaining, free_props_resets_at=resets_at.isoformat())
        return JSONResponse(access, headers=headers)

    return Starlette(routes=[Route("/v1/me", get_access, methods=["GET"])])


def create_app():
    """Uvicorn factory for a separately configured test service."""
    config_path = Path(os.environ["HOOPZARO_MOBILE_API_CONFIG"])
    return account_api(json.loads(config_path.read_text(encoding="utf-8")), configured_daily_quota())
