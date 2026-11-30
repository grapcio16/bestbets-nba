"""Exchange a native OIDC authorization code for a short-lived Hoopzaro API session."""

import json
import re
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet, RSAKey

from access_control import account_key


SESSION_SECONDS = 300
MAX_EXCHANGE_BYTES = 8192
PKCE_VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")
NONCE = re.compile(r"[A-Za-z0-9._~-]{32,128}")


class InvalidExchange(ValueError):
    """The request is malformed or the identity provider rejected it."""


class ExchangeUnavailable(RuntimeError):
    """The identity provider did not provide a usable response."""


class IdentityRejected(ValueError):
    """The upstream credential did not identify the configured client and account."""


async def exchange_payload(request):
    if request.headers.get("Content-Type", "").partition(";")[0].strip().lower() != "application/json":
        raise InvalidExchange
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_EXCHANGE_BYTES:
            raise InvalidExchange
        body.extend(chunk)
    try:
        values = json.loads(body)
    except (ValueError, UnicodeError) as exc:
        raise InvalidExchange from exc
    if (not isinstance(values, dict)
            or set(values) != {"client", "code", "code_verifier", "nonce"}
            or not all(isinstance(value, str) for value in values.values())
            or not re.fullmatch(r"[!-~]{1,2048}", values["code"])
            or not PKCE_VERIFIER.fullmatch(values["code_verifier"])
            or not NONCE.fullmatch(values["nonce"])):
        raise InvalidExchange
    return values


def https_endpoint(value):
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.fragment:
        raise ValueError("OIDC issuer and token endpoint must be configured HTTPS URLs")
    return value


class MobileSessionExchange:
    def __init__(self, api, *, transport=None):
        config = api["oidc_exchange"]
        self.issuer = https_endpoint(config["issuer"])
        self.token_endpoint = https_endpoint(config["token_endpoint"])
        self.clients = config["clients"]
        self.provider_keys = KeySet.import_key_set(config["jwks"])
        self.signer = RSAKey.import_key(config["signing_jwk"])
        public = self.signer.as_dict(private=False)
        self.kid = public.get("kid")
        if (not self.signer.is_private or not self.kid
                or not any(all(key.get(name) == public[name] for name in ("kid", "n", "e"))
                           for key in api["jwks"]["keys"])):
            raise ValueError("Mobile session signing key must match a configured public API key")
        self.api_issuer, self.api_audience = api["issuer"], api["audience"]
        self.transport = transport
        self.claims = jwt.JWTClaimsRegistry(
            iss={"essential": True, "value": self.issuer},
            aud={"essential": True}, iat={"essential": True},
            exp={"essential": True}, sub={"essential": True},
        )

    async def redeem(self, values):
        registration = self.clients.get(values["client"])
        if registration is None:
            raise InvalidExchange
        client_id = registration["client_id"]
        form = {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "redirect_uri": registration["redirect_uri"],
            "code": values["code"],
            "code_verifier": values["code_verifier"],
        }
        if registration.get("client_secret"):
            form["client_secret"] = registration["client_secret"]
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=8, follow_redirects=False) as client:
                response = await client.post(self.token_endpoint, data=form)
            result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExchangeUnavailable from exc
        if not isinstance(result, dict):
            raise ExchangeUnavailable
        if response.status_code == 400 and result.get("error") == "invalid_grant":
            raise IdentityRejected
        credential = result.get("id_token")
        if response.status_code != 200 or not isinstance(credential, str) or len(credential) > 16384:
            raise ExchangeUnavailable

        claims = self.verified_claims(credential, client_id, values["nonce"])
        identity = {name: claims[name] for name in ("iss", "sub", "email", "email_verified", "auth_time")
                    if name in claims}
        return identity, claims["exp"]

    def issue(self, identity, provider_expires):
        now = int(time.time())
        expires = min(now + SESSION_SECONDS, provider_expires)
        if expires <= now:
            raise IdentityRejected
        bearer = jwt.encode({"alg": "RS256", "typ": "at+jwt", "kid": self.kid}, {
            "iss": self.api_issuer, "aud": self.api_audience, "sub": account_key(identity),
            "oidc": identity, "iat": now, "exp": expires, "jti": str(uuid4()),
        }, self.signer)
        return {"access_token": bearer, "token_type": "Bearer", "expires_in": expires - now}

    def verified_claims(self, credential, client_id, nonce):
        try:
            token = jwt.decode(credential, self.provider_keys, algorithms=["RS256"])
            claims = token.claims
            if not isinstance(claims, dict):
                raise IdentityRejected
            self.claims.validate(claims)
        except (JoseError, ValueError, TypeError, UnicodeError) as exc:
            raise IdentityRejected from exc
        audience = claims["aud"]
        if isinstance(audience, str):
            audience = [audience]
        if (not isinstance(audience, list) or not all(isinstance(item, str) for item in audience)
                or client_id not in audience or claims.get("azp", client_id) != client_id
                or (len(audience) > 1 and claims.get("azp") != client_id)
                or not isinstance(claims["sub"], str) or not claims["sub"].strip()
                or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                or claims.get("nonce") != nonce):
            raise IdentityRejected
        return claims
