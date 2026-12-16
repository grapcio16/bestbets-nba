"""Offline regression tests using synthetic claims only."""
import unittest
from datetime import datetime, timezone
from access_control import account_key, role_from_claims

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
CLAIMS = {"iss": "https://example.invalid/Issuer", "sub": "AccountA",
          "email": "Test@Example.invalid", "email_verified": True,
          "exp": NOW.timestamp() + 600}

class OIDCHardeningTests(unittest.TestCase):
    def test_admin_subject_case_sensitive(self):
        access = {"admin_subjects": [account_key(CLAIMS)]}
        self.assertEqual(role_from_claims(CLAIMS, access, now=NOW), "admin")
        self.assertEqual(role_from_claims({**CLAIMS, "sub": "accounta"}, access, now=NOW), "free")

    def test_premium_issuer_case_sensitive(self):
        access = {"premium_subjects": [account_key(CLAIMS)]}
        self.assertEqual(role_from_claims(CLAIMS, access, now=NOW), "premium")
        self.assertEqual(role_from_claims({**CLAIMS, "iss": "https://example.invalid/issuer"}, access, now=NOW), "free")

    def test_nonfinite_expiry_rejected(self):
        access = {"admin_subjects": [account_key(CLAIMS)]}
        for value in (float("nan"), float("inf"), "NaN", "Infinity", True):
            with self.subTest(value=value):
                self.assertEqual(role_from_claims({**CLAIMS, "exp": value}, access, now=NOW), "guest")

    def test_nonfinite_not_before_rejected(self):
        access = {"premium_subjects": [account_key(CLAIMS)]}
        for value in (float("nan"), float("-inf"), "NaN", "-Infinity", False):
            with self.subTest(value=value):
                self.assertEqual(role_from_claims({**CLAIMS, "nbf": value}, access, now=NOW), "guest")

    def test_verified_email_fallback_unchanged(self):
        access = {"admin_emails": ["test@example.invalid"]}
        self.assertEqual(role_from_claims(CLAIMS, access, now=NOW), "admin")
        self.assertEqual(role_from_claims({**CLAIMS, "email_verified": False}, access, now=NOW), "free")
