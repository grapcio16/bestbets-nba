"""Check the signed mobile session and actual shared quota database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta, timezone
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import create_autospec
from uuid import UUID, uuid4

from joserfc import jwt
from joserfc.jwk import RSAKey
import psycopg
from starlette.testclient import TestClient

from account_deletion_requests import AccountDeletionRequests, DeletionRequestsUnavailable
from mobile_account_api import account_api
from mobile_session_revocations import MobileSessionRevocations, SessionRevocationsUnavailable
from props_daily_quota import DailyPropsQuota, DailyPropsUnavailable, WARSAW
from test_props_daily_quota import APP, OWNER, SECRET, init_quota_fixture


REVOCATION_DSN = "postgresql://hz_mobile_session_api:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
DELETION_DSN = "postgresql://hz_account_deletion_api:fixture@127.0.0.1:5432/hoopzaro_props_fixture"


class MobileAccessTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = RSAKey.generate_key(2048, parameters={"kid": "fixture"}, private=True)
        cls.unknown_key = RSAKey.generate_key(2048, parameters={"kid": "fixture"}, private=True)
        cls.config = {
            "issuer": "https://api-fixture.example.invalid",
            "audience": "hoopzaro-mobile",
            "jwks": {"keys": [cls.key.as_dict(private=False)]},
            "access": {
                "admin_subjects": ["https://oidc-fixture.example.invalid|admin"],
                "premium_emails": ["subscriber@example.invalid"],
            },
        }

    def token(self, subject="free", *, key=None, token_type="at+jwt", oidc=None, **claims):
        now = int(datetime.now(timezone.utc).timestamp())
        identity = {"iss": "https://oidc-fixture.example.invalid", "sub": subject, **(oidc or {})}
        payload = {
            "iss": self.config["issuer"], "aud": self.config["audience"],
            "sub": f"{identity['iss']}|{identity['sub']}", "oidc": identity,
            "iat": now - 5, "exp": now + 60, **claims,
        }
        return jwt.encode({"typ": token_type, "alg": "RS256", "kid": "fixture"}, payload, key or self.key)

    def get(self, client, token):
        return client.get("/v1/me", headers={"Authorization": f"Bearer {token}"})

    def delete_request(self, client, token, key, **fields):
        return client.post("/v1/account/deletion-requests", json=fields, headers={
            "Authorization": f"Bearer {token}", "Idempotency-Key": str(key),
        })

    def test_roles_reuse_verified_account_rules(self):
        with TestClient(account_api(self.config, None)) as client:
            for identity, expected in [
                (self.token(), "free"),
                (self.token(role="admin"), "free"),
                (self.token("admin"), "admin"),
                (self.token(oidc={"email": "subscriber@example.invalid", "email_verified": True}), "premium"),
                (self.token(oidc={"email": "subscriber@example.invalid", "email_verified": False}), "free"),
            ]:
                with self.subTest(role=expected):
                    res = self.get(client, identity)
                    self.assertEqual(res.status_code, 200)
                    self.assertEqual(res.json(), {"role": expected, "premium": expected != "free", "free_props_remaining": 0})
                    self.assertEqual(res.headers["Cache-Control"], "no-store")

    def test_rejects_non_access_tokens_and_invalid_identity(self):
        with TestClient(account_api(self.config, None)) as client:
            self.assertEqual(client.get("/v1/me").status_code, 401)
            for token in [
                "invalid",
                self.token(key=self.unknown_key),
                self.token(token_type="JWT"),
                self.token(aud="ambiguous-client"),
                self.token(iss="https://incorrect-issuer.example.invalid"),
                self.token(exp=5),
                self.token(nbf=int(datetime.now(timezone.utc).timestamp()) + 600),
                self.token(sub="mismatched-subject"),
            ]:
                res = self.get(client, token)
                self.assertEqual(res.status_code, 401)
                self.assertEqual(res.headers["WWW-Authenticate"], "Bearer")

    def test_quota_unavailability_does_not_affect_premium_access(self):
        quota = create_autospec(DailyPropsQuota, instance=True)
        quota.status.side_effect = DailyPropsUnavailable
        with TestClient(account_api(self.config, quota)) as client:
            self.assertEqual(self.get(client, self.token()).status_code, 503)
            self.assertEqual(self.get(client, self.token("admin")).status_code, 200)
        quota.status.assert_called_once_with("https://oidc-fixture.example.invalid|free")

    def test_deletion_receipt_requires_recent_oidc_auth_time(self):
        deletion = create_autospec(AccountDeletionRequests, instance=True)
        key, recorded_id = uuid4(), uuid4()
        deletion.register.return_value = recorded_id
        now = int(datetime.now(timezone.utc).timestamp())
        with TestClient(account_api(self.config, None, deletion)) as client:
            for token in (self.token(), self.token(oidc={"auth_time": now - 600}),
                          self.token(oidc={"auth_time": now + 60})):
                response = self.delete_request(client, token, key)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json()["error"], "recent_authentication_required")
            fresh = self.token(oidc={"auth_time": now})
            self.assertEqual(self.delete_request(client, fresh, "invalid").status_code, 422)
            response = self.delete_request(client, fresh, key, account_id="unrelated-account")
            self.assertEqual(response.status_code, 202)
            self.assertEqual(response.json(), {"request_id": str(recorded_id)})
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        deletion.register.assert_called_once_with("https://oidc-fixture.example.invalid|free", key)

    def test_deletion_store_unavailability_reports_retryable_error(self):
        store = create_autospec(AccountDeletionRequests, instance=True)
        store.register.side_effect = DeletionRequestsUnavailable
        fresh = self.token(oidc={"auth_time": int(datetime.now(timezone.utc).timestamp())})
        for configured in (store, None):
            with TestClient(account_api(self.config, None, configured)) as client:
                response = self.delete_request(client, fresh, uuid4())
                self.assertEqual(response.status_code, 503)

    def test_receipt_status_requires_a_valid_session_and_fails_closed(self):
        store = create_autospec(AccountDeletionRequests, instance=True)
        store.receipt.side_effect = DeletionRequestsUnavailable
        with TestClient(account_api(self.config, None, store)) as client:
            path = "/v1/account/deletion-requests"
            self.assertEqual(client.get(path).status_code, 401)
            store.receipt.assert_not_called()
            response = client.get(path, headers={"Authorization": f"Bearer {self.token()}"})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        store.receipt.assert_called_once_with("https://oidc-fixture.example.invalid|free")

    def test_revocation_store_unavailability_fails_closed(self):
        store = create_autospec(MobileSessionRevocations, instance=True)
        store.contains.side_effect = SessionRevocationsUnavailable
        store.revoke.side_effect = SessionRevocationsUnavailable
        bearer = self.token("admin", jti=str(uuid4()))
        headers = {"Authorization": f"Bearer {bearer}"}
        with TestClient(account_api(self.config, None, revocations=store)) as client:
            self.assertEqual(self.get(client, bearer).status_code, 503)
            self.assertEqual(self.delete_request(client, bearer, uuid4()).status_code, 503)
            self.assertEqual(client.delete("/v1/session", headers=headers).status_code, 503)
            self.assertEqual(client.delete("/v1/session").status_code, 401)
            self.assertEqual(self.get(client, self.token()).status_code, 401)
            self.assertEqual(self.get(client, self.token(jti="not-a-session")).status_code, 401)
        with TestClient(account_api(self.config, None)) as client:
            self.assertEqual(self.get(client, self.token()).status_code, 200)
            self.assertEqual(client.delete("/v1/session", headers=headers).status_code, 503)

    def test_mobile_closure_requires_storage_and_fails_closed(self):
        config = {**self.config, "mobile_deletion_closure": True}
        with self.assertRaises(ValueError):
            account_api(config, None)
        store = create_autospec(AccountDeletionRequests, instance=True)
        store.mobile_disabled.side_effect = DeletionRequestsUnavailable
        with TestClient(account_api(config, None, store)) as client:
            self.assertEqual(self.get(client, self.token("admin")).status_code, 503)
        store.mobile_disabled.assert_called_once_with("https://oidc-fixture.example.invalid|admin")

    @skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture database required")
    def test_operator_closes_mobile_access_for_all_sessions_of_only_the_requested_account(self):
        migrations = Path(__file__).with_name("migrations")
        with psycopg.connect(OWNER) as conn:
            conn.execute("""
                DO $$ BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hz_account_deletion_api') THEN
                        CREATE ROLE hz_account_deletion_api LOGIN PASSWORD 'fixture';
                    END IF;
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hz_account_deletion_operator') THEN
                        CREATE ROLE hz_account_deletion_operator LOGIN PASSWORD 'fixture';
                    END IF;
                END $$;
            """)
            conn.execute((migrations / "20261130_account_deletion_requests.sql").read_text())
            conn.execute((migrations / "20261130_account_mobile_closure.sql").read_text())

        store = AccountDeletionRequests(DELETION_DSN)
        config = {**self.config, "mobile_deletion_closure": True}
        now = int(datetime.now(timezone.utc).timestamp())
        subject = str(uuid4())
        sessions = [self.token(subject, oidc={"auth_time": now}, jti=str(uuid4())) for _ in range(2)]
        other = self.token(str(uuid4()), oidc={"auth_time": now})
        with TestClient(account_api(config, None, store)) as client:
            receipt = self.delete_request(client, sessions[0], uuid4())
            self.assertEqual(receipt.status_code, 202)
            request_id = UUID(receipt.json()["request_id"])
            for session in sessions:
                self.assertEqual(self.get(client, session).status_code, 200)

        disable = "SELECT public.hz_disable_mobile_account_for_deletion(%s)"
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(DELETION_DSN) as conn:
            conn.execute(disable, (request_id,))
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(DELETION_DSN) as conn:
            conn.execute("""
                INSERT INTO public.hz_account_deletion_requests
                    (request_id, account_id, idempotency_key, mobile_disabled_at)
                VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
            """, (uuid4(), "fixture|probe-" + str(uuid4()), uuid4()))
        operator = "postgresql://hz_account_deletion_operator:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
        with psycopg.connect(operator) as conn:
            self.assertIsNone(conn.execute(disable, (uuid4(),)).fetchone()[0])
            timestamp = conn.execute(disable, (request_id,)).fetchone()[0]
            self.assertIsNotNone(timestamp)
            self.assertEqual(conn.execute(disable, (request_id,)).fetchone()[0], timestamp)
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(operator) as conn:
            conn.execute("SELECT account_id FROM public.hz_account_deletion_requests")

        with TestClient(account_api(config, None, AccountDeletionRequests(DELETION_DSN))) as worker:
            for session in sessions:
                rejected = self.get(worker, session)
                self.assertEqual(rejected.status_code, 403)
                self.assertEqual(rejected.json(), {"error": "mobile_access_disabled"})
            self.assertEqual(self.delete_request(worker, sessions[0], uuid4()).status_code, 403)
            self.assertEqual(self.get(worker, other).status_code, 200)

    @skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture database required")
    def test_logout_is_idempotent_and_revoked_across_api_workers(self):
        migration = Path(__file__).with_name("migrations") / "20261130_mobile_session_revocations.sql"
        with psycopg.connect(OWNER) as conn:
            conn.execute("""
                DO $$ BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hz_mobile_session_api') THEN
                        CREATE ROLE hz_mobile_session_api LOGIN PASSWORD 'fixture';
                    END IF;
                END $$;
            """)
            conn.execute(migration.read_text())
        signed_id, other_id = uuid4(), uuid4()
        now = int(datetime.now(timezone.utc).timestamp())
        bearer = self.token("admin", jti=str(signed_id), oidc={"auth_time": now})
        other = self.token("admin", jti=str(other_id))
        deletion = create_autospec(AccountDeletionRequests, instance=True)
        deletion.register.return_value = uuid4()
        with TestClient(account_api(self.config, None, deletion, revocations=MobileSessionRevocations(REVOCATION_DSN))) as client:
            self.assertEqual(self.get(client, bearer).status_code, 200)
            for _ in range(2):
                result = client.delete("/v1/session", headers={"Authorization": f"Bearer {bearer}"})
                self.assertEqual(result.status_code, 204)
                self.assertEqual(result.content, b"")
                self.assertEqual(result.headers["Cache-Control"], "no-store")
        with TestClient(account_api(self.config, None, deletion, revocations=MobileSessionRevocations(REVOCATION_DSN))) as worker:
            self.assertEqual(self.get(worker, bearer).status_code, 401)
            self.assertEqual(self.delete_request(worker, bearer, uuid4()).status_code, 401)
            self.assertEqual(worker.get("/v1/account/deletion-requests", headers={
                "Authorization": f"Bearer {bearer}",
            }).status_code, 401)
            self.assertEqual(self.get(worker, other).status_code, 200)
        deletion.register.assert_not_called()
        deletion.receipt.assert_not_called()
        with psycopg.connect(OWNER) as conn:
            recorded = conn.execute(
                "SELECT token_id FROM public.hz_mobile_session_revocations WHERE token_id IN (%s, %s)",
                (signed_id, other_id),
            ).fetchall()
            self.assertEqual(recorded, [(signed_id,)])
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(REVOCATION_DSN) as conn:
            conn.execute("DELETE FROM public.hz_mobile_session_revocations WHERE token_id = %s", (signed_id,))

    @skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture database required")
    def test_actual_web_quota_is_shared_without_reserving_on_read(self):
        init_quota_fixture()
        quota = DailyPropsQuota(APP, SECRET)
        subject = str(uuid4())
        principal = f"https://oidc-fixture.example.invalid|{subject}"
        with TestClient(account_api(self.config, quota)) as client:
            token = self.token(subject)
            before = self.get(client, token).json()
            self.assertEqual(before["free_props_remaining"], 1)
            reset = datetime.fromisoformat(before["free_props_resets_at"]).astimezone(WARSAW)
            self.assertEqual((reset.date(), reset.time()), (datetime.now(WARSAW).date() + timedelta(days=1), time()))
            self.assertEqual(self.get(client, token).json(), before)
            quota.run(principal, str.upper, "fixture")
            self.assertEqual(self.get(client, token).json()["free_props_remaining"], 0)
            self.assertEqual(self.get(client, self.token(str(uuid4()))).json()["free_props_remaining"], 1)

    @skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture database required")
    def test_deletion_intake_is_idempotent_and_isolated_in_postgres(self):
        migration = Path(__file__).with_name("migrations") / "20261130_account_deletion_requests.sql"
        with psycopg.connect(OWNER) as conn:
            conn.execute("""
                DO $$ BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hz_account_deletion_api') THEN
                        CREATE ROLE hz_account_deletion_api LOGIN PASSWORD 'fixture';
                    END IF;
                END $$;
            """)
            conn.execute(migration.read_text())
        store = AccountDeletionRequests(DELETION_DSN)
        now = int(datetime.now(timezone.utc).timestamp())
        subject, other_subject = str(uuid4()), str(uuid4())
        principal = f"https://oidc-fixture.example.invalid|{subject}"
        key = uuid4()
        with TestClient(account_api(self.config, None, store)) as client:
            token = self.token(subject, oidc={"auth_time": now})
            receipt_path = "/v1/account/deletion-requests"
            self.assertEqual(client.get(receipt_path, headers={"Authorization": f"Bearer {token}"}).status_code, 404)
            with ThreadPoolExecutor(max_workers=4) as pool:
                requests = list(pool.map(lambda _: self.delete_request(client, token, key), range(8)))
            self.assertTrue(all(response.status_code == 202 for response in requests))
            receipt_ids = {response.json()["request_id"] for response in requests}
            self.assertEqual(len(receipt_ids), 1)
            receipt = UUID(receipt_ids.pop())
            self.assertEqual(self.delete_request(client, token, uuid4()).json()["request_id"], str(receipt))
            # A renewed session can read its own request without reauthenticating
            # for a new deletion or knowing the previous idempotency key.
            fresh_session = self.token(subject)
            lookup = client.get(receipt_path, headers={"Authorization": f"Bearer {fresh_session}"})
            self.assertEqual(lookup.status_code, 200)
            self.assertEqual(lookup.headers["Cache-Control"], "no-store")
            self.assertEqual(set(lookup.json()), {"request_id", "requested_at", "status"})
            self.assertEqual(lookup.json()["request_id"], str(receipt))
            self.assertEqual(lookup.json()["status"], "submitted")
            self.assertEqual(datetime.fromisoformat(lookup.json()["requested_at"]).tzinfo, timezone.utc)
            other = self.token(other_subject, oidc={"auth_time": now})
            self.assertEqual(client.get(receipt_path, params={"request_id": str(receipt)}, headers={
                "Authorization": f"Bearer {other}",
            }).status_code, 404)
            self.assertNotEqual(self.delete_request(client, other, key).json()["request_id"], str(receipt))
        with psycopg.connect(OWNER) as conn:
            rows = conn.execute("""
                SELECT request_id, idempotency_key FROM public.hz_account_deletion_requests
                WHERE account_id = %s
            """, (principal,)).fetchall()
        self.assertEqual(rows, [(receipt, key)])
