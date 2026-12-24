"""Private PR preview. Never imported by app.py or the public deployment."""
from contextlib import contextmanager
from datetime import datetime, timezone
import os
import runpy
from pathlib import Path

from access_control import _preview_grant, current_principal, current_claims, login_provider, auth_configured
from billing_sandbox_adapter import StripeTestAPI
from billing_sandbox_config import load_config
from billing_sandbox_policy import SANDBOX_PRODUCT
from billing_sandbox_store import SandboxService, Store, tester_identity


def verify(principal):
    if not tester_identity(principal):
        return None
    config, problems = load_config(os.environ)
    if problems or config["PRODUCT_ID"] != SANDBOX_PRODUCT:
        return None
    try:
        api = StripeTestAPI(config["STRIPE_KEY"], config["STRIPE_ACCOUNT"])
        service = SandboxService(Store(config["DATABASE_URL"]), api, config["PRICE_ID"],
                                 config["PRODUCT_ID"], config["RETURN_URL"])
        decision = service.decision(principal)
        if decision.allowed and decision.expires_at > datetime.now(timezone.utc):
            return decision.expires_at
    except Exception:
        # Do not expose connection details or carry forward a previous grant.
        return None
    return None


@contextmanager
def verified_render(principal):
    expiry = verify(principal)
    token = _preview_grant.set((principal, expiry) if expiry else None)
    try:
        yield expiry is not None
    finally:
        _preview_grant.reset(token)


def main():
    import streamlit as st
    if not auth_configured():
        st.button("Google", disabled=True)
        st.stop()
    principal = current_principal()
    if principal == "guest":
        if st.button("Google"):
            provider = login_provider()
            st.login(provider) if provider else st.login()
        st.stop()
    claims = current_claims()
    if (claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com")
            or claims.get("email_verified") is not True or not tester_identity(principal)):
        st.stop()
    if st.query_params.get("billing") == "test":
        runpy.run_path(str(Path(__file__).with_name("billing_sandbox_app.py")))
        return
    st.set_page_config(page_title="HOOPZARO | NBA Analytics", page_icon="🏀",
                       layout="wide", initial_sidebar_state="collapsed")
    from bestbets_custom_screen import main as render

    @st.fragment(run_every="60s")
    def refresh(previous, first):
        if first.pop("initial", False):
            return
        if (current_principal() != principal or not tester_identity(principal)
                or (verify(principal) is not None) != previous):
            st.rerun()

    with verified_render(principal) as allowed:
        refresh(allowed, {"initial": True})
        render()


if __name__ == "__main__":
    main()
