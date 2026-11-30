"""Exercise OAuth code redemption and the signed API session using synthetic identities."""

from copy import deepcopy
import time
from unittest import TestCase
from unittest.mock import create_autospec
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
from joserfc import jwt
from joserfc.jwk import RSAKey
from starlette.testclient import TestClient

from account_deletion_requests import AccountDeletionRequests, DeletionRequestsUnavailable
from mobile_account_api import account_api
from mobile_session_revocations import MobileSessionRevocations


ISSUER = "https://mobile-fixture.example.invalid"
TOKEN_ENDPOINT = ISSUER + "/token"
REDIRECT = "https://app-fixture.example.invalid/android/callback"
CODE = "single-use-code"
VERIFIER = "a" * 43
NONCE = "N" * 43
CLIENT_ID = "android-native"
EXCHANGE = {"client": "android", "code": CODE, "code_verifier": VERIFIER, "nonce": NONCE}


class MobileOidcSessionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.provider = RSAKey.generate_key(2048, parameters={"kid": "issuer"}, private=True)
        cls.signer = RSAKey.generate_key(2048, parameters={"kid": "api"}, private=True)
        cls.config = {
            "issuer": "https://api-fixture.example.invalid",
            "audience": "hoopzaro-mobile",
            "jwks": {"keys": [cls.signer.as_dict(private=False)]},
            "access": {"admin_subjects": [ISSUER + "|fixture-admin"]},
            "oidc_exchange": {
                "issuer": ISSUER, "token_endpoint": TOKEN_ENDPOINT,
                "jwks": {"keys": [cls.provider.as_dict(private=False)]},
                "signing_jwk": cls.signer.as_dict(private=True),
                "clients": {"android": {"client_id": CLIENT_ID, "redirect_uri": REDIRECT}},
            },
        }

    def identity(self, *, key=None, **overrides):
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": CLIENT_ID, "sub": "fixture-admin",
                  "iat": now, "exp": now + 600, "auth_time": now, "nonce": NONCE, **overrides}
        return jwt.encode({"alg": "RS256", "kid": "issuer"}, claims, key or self.provider)

    def test_redeems_single_use_code_and_issues_api_bearer_for_same_account(self):
        attempts = []
        credential = self.identity()

        def token_endpoint(request):
            self.assertEqual(str(request.url), TOKEN_ENDPOINT)
            self.assertEqual(request.method, "POST")
            self.assertEqual(parse_qs(request.content.decode()), {
                "grant_type": ["authorization_code"], "code": [CODE], "code_verifier": [VERIFIER],
                "client_id": [CLIENT_ID], "redirect_uri": [REDIRECT],
            })
            attempts.append(request)
            if len(attempts) > 1:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"id_token": credential, "access_token": "provider-access"})

        class Intake:
            def register(self, principal, _):
                if principal != ISSUER + "|fixture-admin":
                    raise AssertionError("incorrect canonical identity")
                return uuid4()

        revocations = create_autospec(MobileSessionRevocations, instance=True)
        revocations.contains.return_value = False
        with TestClient(account_api(self.config, None, Intake(), revocations=revocations,
                                    exchange_transport=httpx.MockTransport(token_endpoint))) as client:
            response = client.post("/v1/session/oidc-code", json=EXCHANGE)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            credentials = response.json()
            self.assertEqual(credentials["token_type"], "Bearer")
            self.assertGreater(credentials["expires_in"], 0)
            self.assertLessEqual(credentials["expires_in"], 300)
            self.assertNotEqual(credentials["access_token"], "provider-access")
            headers = {"Authorization": "Bearer " + credentials["access_token"]}
            access = client.get("/v1/me", headers=headers)
            self.assertEqual(access.status_code, 200)
            self.assertEqual(access.json()["role"], "admin")
            receipt = client.post("/v1/account/deletion-requests", headers={
                **headers, "Idempotency-Key": str(uuid4()),
            })
            self.assertEqual(receipt.status_code, 202)
            response = client.delete("/v1/session", headers=headers)
            self.assertEqual(response.status_code, 204)
            self.assertEqual(revocations.contains.call_count, 2)
            revocations.revoke.assert_called_once()
            self.assertEqual(revocations.revoke.call_args.args[0], revocations.contains.call_args.args[0])
            self.assertEqual(client.post("/v1/session/oidc-code", json=EXCHANGE).status_code, 401)

    def test_session_exchange_obeys_mobile_closure_before_signing(self):
        config = {**self.config, "mobile_deletion_closure": True}
        credential = self.identity()
        transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"id_token": credential}))
        store = create_autospec(AccountDeletionRequests, instance=True)
        store.mobile_disabled.side_effect = (True, DeletionRequestsUnavailable, False)
        with TestClient(account_api(config, None, store, exchange_transport=transport)) as client:
            for index, status in enumerate((403, 503, 200)):
                response = client.post("/v1/session/oidc-code", json={**EXCHANGE, "code": f"fixture-{index}"})
                self.assertEqual(response.status_code, status)
                self.assertEqual("access_token" in response.json(), status == 200)
        self.assertTrue(all(call.args == (ISSUER + "|fixture-admin",)
                            for call in store.mobile_disabled.call_args_list))

    def test_rejects_bad_identity_tokens(self):
        variants = {
            "nonce": self.identity(nonce="mismatch"),
            "issuer": self.identity(iss="https://other.example.invalid"),
            "audience": self.identity(aud="wrong-client"),
            "authorized party": self.identity(aud=[CLIENT_ID, "other-client"], azp="other-client"),
            "missing authorized party": self.identity(aud=[CLIENT_ID, "other-client"]),
            "expired": self.identity(exp=100),
            "malformed": "not-a-jwt",
            "signature": self.identity(key=self.signer),
        }
        for pattern, credential in variants.items():
            with self.subTest(case=pattern):
                transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"id_token": credential}))
                with TestClient(account_api(self.config, None, exchange_transport=transport)) as client:
                    self.assertEqual(client.post("/v1/session/oidc-code", json=EXCHANGE).status_code, 401)

    def test_only_configured_clients_and_fields_are_sent_upstream(self):
        def unused(_):
            self.fail("malformed exchange must not contact the identity provider")

        with TestClient(account_api(self.config, None, exchange_transport=httpx.MockTransport(unused))) as client:
            for body in (
                {**EXCHANGE, "client": "other"}, {**EXCHANGE, "code_verifier": "short"},
                {**EXCHANGE, "code": "x" * 8500}, {**EXCHANGE, "nonce": 123},
                {**EXCHANGE, "redirect_uri": "https://other.example.invalid"},
            ):
                self.assertEqual(client.post("/v1/session/oidc-code", json=body).status_code, 422)
            malformed = client.post("/v1/session/oidc-code", content=b"!", headers={"Content-Type": "application/json"})
            self.assertEqual(malformed.status_code, 422)

    def test_unavailable_provider_never_redirects_the_code(self):
        requests = []
        def redirect(request):
            requests.append(request)
            return httpx.Response(302, headers={"Location": "https://other.example.invalid/"})

        with TestClient(account_api(self.config, None, exchange_transport=httpx.MockTransport(redirect))) as client:
            self.assertEqual(client.post("/v1/session/oidc-code", json=EXCHANGE).status_code, 503)
        self.assertEqual(len(requests), 1)
        disabled = {key: value for key, value in self.config.items() if key != "oidc_exchange"}
        with TestClient(account_api(disabled, None)) as client:
            self.assertEqual(client.post("/v1/session/oidc-code", json=EXCHANGE).status_code, 503)

    def test_signing_key_must_be_pinned_and_private(self):
        for signer in (self.provider.as_dict(private=True), self.signer.as_dict(private=False)):
            config = deepcopy(self.config)
            config["oidc_exchange"]["signing_jwk"] = signer
            with self.assertRaises(ValueError):
                account_api(config, None)
