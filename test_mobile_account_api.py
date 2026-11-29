"""Check the signed mobile session and actual shared quota database."""

from datetime import datetime, time, timedelta, timezone
import os
from unittest import TestCase, skipUnless
from unittest.mock import create_autospec
from uuid import uuid4

from joserfc import jwt
from joserfc.jwk import RSAKey
from starlette.testclient import TestClient

from mobile_account_api import account_api
from props_daily_quota import DailyPropsQuota, DailyPropsUnavailable, WARSAW
from test_props_daily_quota import APP, SECRET, init_quota_fixture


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
