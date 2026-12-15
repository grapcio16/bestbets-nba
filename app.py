"""Private Streamlit Community Cloud entry point for Hoopzaro Master Update."""
from contextlib import closing
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

import certifi
import psycopg
from psycopg.conninfo import make_conninfo
import streamlit as st


@st.cache_data(ttl=45, show_spinner=False)
def quota_database_ready(url):
    try:
        with closing(psycopg.connect(url, connect_timeout=4)) as connection, connection.cursor() as cursor:
            cursor.execute("""
                SELECT current_user = 'hoopzaro_preview_props'
                    AND has_table_privilege('public.hoopzaro_free_props_quota', 'SELECT')
                    AND has_table_privilege('public.hoopzaro_free_props_quota', 'INSERT')
                    AND has_table_privilege('public.hoopzaro_free_props_quota', 'UPDATE')
                    AND NOT has_table_privilege('public.hoopzaro_free_props_quota', 'DELETE')
            """)
            return bool(cursor.fetchone()[0])
    except psycopg.Error:
        return False


def deployment_revision():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parent,
            text=True, timeout=2, stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "niedostępny w środowisku Streamlit"


st.set_page_config(
    page_title="HOOPZARO Preview | NBA Analytics",
    page_icon="🏀", layout="wide", initial_sidebar_state="collapsed",
)

try:
    settings = st.secrets.get("hoopzaro_master_preview", {})
except (FileNotFoundError, RuntimeError):
    settings = {}

url = str(settings.get("quota_url", "")).strip()
secret = str(settings.get("quota_hmac", ""))
parsed = urlsplit(url)
isolated = (
    parsed.scheme == "postgresql"
    and parsed.hostname == "ep-spring-tree-bf7p5xw3.c-5.us-west-2.aws.neon.tech"
    and parsed.username == "hoopzaro_preview_props"
    and parsed.path == "/neondb"
    and parsed.query == "sslmode=verify-full&channel_binding=require"
    and len(secret) >= 32
)
# The isolated quota URL is the only external database available to this host.
# A previous deployment may have configured unrelated durable stores.
database_keys = (
    "TRACKER_DATABASE_URL", "HOOPZARO_USAGE_DATABASE_URL", "HOOPZARO_ACCOUNT_DATABASE_URL",
    "HOOPZARO_PROPS_QUOTA_SQLITE_PATH",
    "HOOPZARO_BILLING_SANDBOX_WEBHOOK_DATABASE_URL",
)
conflicts = [key for key in database_keys if isolated and (os.environ.get(key) or st.secrets.get(key))]
quota_connection = make_conninfo(url, sslrootcert=certifi.where()) if isolated else ""
regular_quota = os.environ.get("HOOPZARO_PROPS_QUOTA_DATABASE_URL", "")
if isolated and regular_quota and regular_quota != quota_connection:
    conflicts.append("HOOPZARO_PROPS_QUOTA_DATABASE_URL")
for key in ("STRIPE_SECRET_KEY", "STRIPE_API_KEY", "HOOPZARO_STRIPE_SECRET_KEY"):
    if isolated and str(os.environ.get(key) or st.secrets.get(key) or "").startswith("sk_live_"):
        conflicts.append(key)
ready = isolated and not conflicts and quota_database_ready(quota_connection)
if not ready or st.query_params.get("preview_status") == "1":
    st.title("Hoopzaro Preview")
    st.text("Wdrożenie " + deployment_revision())
    st.text("Kandydat " + "fb0b2ba870bf0a494e244d2644b20b5aacf76162")
    if ready:
        st.success("Wydzielona baza Player Props działa. Sprawdzono minimalne uprawnienia roli.")
    elif conflicts:
        st.error("Start wstrzymany przez dodatkowe ustawienia magazynów danych.")
        st.text(", ".join(conflicts))
    elif not isolated:
        st.error("Brakuje izolowanej konfiguracji Preview.")
    else:
        st.error("Wydzielona baza Player Props nie przeszła kontroli połączenia i uprawnień.")
    from access_control import auth_configured, current_role
    st.text("OIDC " + ("skonfigurowane" if auth_configured() else "brak konfiguracji"))
    st.text("Rola aplikacji " + current_role())
    st.stop()

os.environ["HOOPZARO_ACCOUNT_HMAC_KEY"] = secret
os.environ["HOOPZARO_PROPS_QUOTA_DATABASE_URL"] = quota_connection

from bestbets_custom_screen import main

main()
