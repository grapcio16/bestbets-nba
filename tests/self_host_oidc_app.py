"""Test data setup and a real Streamlit entrypoint with an offline scoreboard."""

import argparse
import json
import os
from pathlib import Path
import runpy
from secrets import token_urlsafe
import sys
from unittest.mock import patch
from urllib.parse import urlsplit


def write_secrets(path, app_url, issuer):
    def string(value):
        return json.dumps(value)

    path.write_text(f"""[auth]
redirect_uri = {string(app_url.rstrip('/') + '/oauth2callback')}
cookie_secret = {string(token_urlsafe(48))}
client_id = "hoopzaro-staging-fixture"
client_secret = {string(token_urlsafe(32))}
server_metadata_url = {string(issuer.rstrip('/') + '/.well-known/openid-configuration')}

[access]
admin_subjects = [{string(issuer.rstrip('/') + '|fixture-admin')}]
""", encoding="utf-8")
    # The runner directory is private. Both non-root containers need the
    # individually bind-mounted file, mounted read-only and kept outside evidence.
    path.chmod(0o444)


def seed_tracker():
    from tracker_postgres import connect, init_remote

    owner_url = os.environ["HOOPZARO_TEST_TRACKER_OWNER_URL"]
    target = urlsplit(owner_url)
    if (target.hostname not in {"localhost", "127.0.0.1", "tracker-fixture"}
            or target.path != "/hoopzaro_host_fixture"):
        raise RuntimeError("Use the isolated self-host Tracker fixture database")
    with connect(owner_url) as conn:
        init_remote(conn)
        conn.execute("""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hz_host_fixture_reader') THEN
                    CREATE ROLE hz_host_fixture_reader LOGIN PASSWORD 'fixture';
                END IF;
            END $$;
            GRANT SELECT ON bestbets_forecasts_by_model TO hz_host_fixture_reader;
            INSERT INTO bestbets_forecasts_by_model
                (game_id, model_id, season, forecast_time_utc, start_utc, away, home,
                 away_points, home_points, away_win_pct, home_win_pct, total_points,
                 source, away_score, home_score, settled_at_utc)
            VALUES
                ('9100000001', 'auto_legacy_v72', '2026-27',
                 '2026-11-20T12:00:00Z', '2026-11-20T19:00:00Z', 'ATL', 'BOS',
                 103, 112, 38, 62, 215, 'hosting-ci-fixture', 101, 111, '2026-11-20T22:00:00Z')
            ON CONFLICT (game_id, model_id) DO NOTHING
        """)


def run_app():
    if os.environ.get("HOOPZARO_SELF_HOST_AUTH_FIXTURE") != "1":
        raise RuntimeError("This entrypoint is only for self-host testing")
    import bestbets_custom_screen as app

    scoreboard = {"free_schema": app.SCHEMA, "games": [], "ticker": [], "finals": [],
                  "players": [], "form": [], "source": "hosting-ci-fixture"}
    with patch.object(app, "_cached_centre_live", return_value=scoreboard):
        runpy.run_path(str(Path(__file__).resolve().parents[1] / "app.py"), run_name="__main__")


if __name__ == "__main__":
    if sys.argv[1:] == ["--seed-tracker"]:
        seed_tracker()
    elif "--write-secrets" in sys.argv[1:]:
        parser = argparse.ArgumentParser()
        parser.add_argument("--write-secrets", required=True, type=Path)
        parser.add_argument("--app-url", required=True)
        parser.add_argument("--issuer", required=True)
        args = parser.parse_args()
        write_secrets(args.write_secrets, args.app_url, args.issuer)
    else:
        run_app()
