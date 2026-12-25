"""Server-side HOOPZARO access roles, backed by Streamlit's verified OIDC login.

Roles are NEVER inferred from IP addresses, browser storage, URL parameters,
Streamlit session flags or values sent by the embedded JavaScript frontend.
Administrators have Premium access without a Stripe subscription.

Configure an OIDC identity provider under [auth] and allowed accounts under
[access] in the *deployment secrets*, never commit secrets to GitHub.
"""
from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
from math import isfinite
from typing import Any, Mapping


def _items(value: Any, *, email: bool = False) -> set[str]:
    if not isinstance(value, (list, tuple, set)):
        return set()
    items = {item.strip() for item in value if isinstance(item, str) and item.strip()}
    return {item.casefold() for item in items} if email else items


def account_key(claims: Mapping[str, Any]) -> str:
    """Issuer + immutable subject avoids collisions across OIDC providers."""
    issuer, subject = claims.get("iss"), claims.get("sub")
    if not all(isinstance(s, str) and s and s == s.strip() for s in (issuer, subject)):
        return ""
    return f"{issuer}|{subject}" if "|" not in issuer else ""


def role_from_claims(
    claims: Mapping[str, Any] | None,
    access: Mapping[str, Any] | None,
    *,
    now: datetime | None = None,
) -> str:
    """Return guest/free/premium/admin. Only signed-in OIDC claims qualify."""
    claims = claims or {}
    access = access or {}
    key = account_key(claims)
    if not key:
        return "guest"

    clock = now or datetime.now(timezone.utc)
    try:
        expires = claims.get("exp")
        not_before = claims.get("nbf")
        if expires is not None and (not isfinite(float(expires)) or float(expires) <= clock.timestamp()):
            return "guest"
        if not_before is not None and (not isfinite(float(not_before)) or float(not_before) > clock.timestamp()):
            return "guest"
    except (TypeError, ValueError, OverflowError):
        return "guest"

    # OIDC subject identifiers are case-sensitive, even for the same issuer.
    if key in _items(access.get("admin_subjects")):
        return "admin"
    # Email can serve as a convenient fallback only when the OIDC provider
    # explicitly verified it. Unknown/missing email_verified is NOT enough.
    email = str(claims.get("email") or "").strip().casefold()
    verified = claims.get("email_verified") is True
    if verified and email and email in _items(access.get("admin_emails"), email=True):
        return "admin"
    if key in _items(access.get("premium_subjects")):
        return "premium"
    if verified and email and email in _items(access.get("premium_emails"), email=True):
        return "premium"
    return "free"


def _secret_section(name: str) -> dict:
    import streamlit as st

    try:
        section = st.secrets.get(name, {})
        return dict(section) if isinstance(section, Mapping) else {}
    except (FileNotFoundError, OSError, KeyError):
        return {}
    except Exception as exc:
        # StreamlitSecretNotFoundError also appears when no secrets file exists;
        # this should never make the entire public application unavailable.
        if type(exc).__name__ == "StreamlitSecretNotFoundError":
            return {}
        raise


def auth_configured() -> bool:
    settings = _secret_section("auth")
    return bool(settings.get("client_id") or any(
        isinstance(value, Mapping) and value.get("client_id")
        for value in settings.values()
    ))


def login_provider() -> str | None:
    """Support both a default [auth] provider and a named [auth.google]."""
    settings = _secret_section("auth")
    if settings.get("client_id"):
        return None
    providers = [key for key, value in settings.items()
                 if isinstance(value, Mapping) and value.get("client_id")]
    return str(providers[0]) if len(providers) == 1 else None


def current_claims() -> dict:
    import streamlit as st

    if not auth_configured():
        return {}
    try:
        if not st.user.is_logged_in:
            return {}
        claims = st.user.to_dict()
        return claims if isinstance(claims, dict) and account_key(claims) else {}
    except (AttributeError, KeyError):
        return {}


# Set only by the isolated Preview entrypoint during one authenticated render.
# No browser state, URL, environment flag or database snapshot can set this.
_preview_grant = ContextVar("preview_grant", default=None)


def _request_role(claims):
    role = role_from_claims(claims, _secret_section("access"))
    grant = _preview_grant.get()
    if (role == "free" and grant and grant[0] == account_key(claims)
            and grant[1] > datetime.now(timezone.utc)):
        return "premium"
    return role


def current_role() -> str:
    return _request_role(current_claims())


def premium_entitled() -> bool:
    return current_role() in ("admin", "premium")


def auth_context() -> dict:
    """Non-sensitive presentation fields; never used by the server as proof."""
    claims = current_claims()
    role = _request_role(claims)
    display = str(claims.get("name") or "").strip()[:80] if role != "guest" else ""
    email = str(claims.get("email") or "").strip()[:254] if role != "guest" and claims.get("email_verified") is True else ""
    return {
        "configured": auth_configured(),
        "logged_in": role != "guest",
        "role": role,
        "name": display,
        "email": email,
        "provider": "google" if role != "guest" and claims.get("iss") in ("https://accounts.google.com", "accounts.google.com") else "",
    }


def current_principal() -> str:
    """Bind per-session Premium result caches to a single OIDC identity."""
    claims = current_claims()
    return account_key(claims) if role_from_claims(claims, _secret_section("access")) != "guest" else "guest"
