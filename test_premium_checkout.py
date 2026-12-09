"""Public checkout URL can never leak arbitrary destinations or secret keys."""
import unittest

from checkout_links import validated_checkout_url, is_test_checkout_url


class CheckoutURLTests(unittest.TestCase):
    def test_verified_stripe_payment_link(self):
        self.assertEqual(validated_checkout_url("https://buy.stripe.com/test_abc123"),
                         "https://buy.stripe.com/test_abc123")

    def test_rejects_external_or_insecure_links(self):
        for url in (
            "http://buy.stripe.com/test_abc123",
            "https://buy.stripe.com.attacker.example/abc123",
            "https://attacker.example/premium",
            "https://buy.stripe.com/",
        ):
            with self.subTest(url=url):
                self.assertEqual(validated_checkout_url(url), "")

    def test_query_string_cannot_fake_test_checkout(self):
        self.assertTrue(is_test_checkout_url("https://buy.stripe.com/test_abc123"))
        self.assertTrue(is_test_checkout_url("https://checkout.stripe.com/c/pay/cs_test_abc"))
        self.assertFalse(is_test_checkout_url(
            "https://buy.stripe.com/live123?reference=test_abc123"))


class OfferPreviewTests(unittest.TestCase):
    def setUp(self):
        from premium_offer_contract import PLANS
        self.plans = PLANS
        self.prices = {"weekly": "price_weekly", "monthly": "price_monthly"}
        self.product = "prod_hoopzaro"

    def evidence(self, key):
        plan = self.plans[key]
        return {
            "id": self.prices[key], "livemode": False, "active": True,
            "product": self.product, "currency": "usd",
            "unit_amount": plan.amount_minor, "billing_scheme": "per_unit",
            "type": "recurring" if plan.recurring else "one_time",
            "recurring": {"interval": "month", "interval_count": 1,
                          "usage_type": "licensed"} if plan.recurring else None,
        }

    def validate(self, key, evidence, prices=None):
        from premium_offer_contract import verified_sandbox_plan
        return verified_sandbox_plan(
            key, self.prices if prices is None else prices,
            product_id=self.product, evidence=evidence)

    def test_preview_has_no_payment_link_or_permission(self):
        from premium_offer_contract import offer_preview
        offer = offer_preview()
        self.assertIs(offer["checkout_enabled"], False)
        self.assertEqual(offer["status"], "preview")
        self.assertEqual(offer["currency"], "usd")
        self.assertEqual(offer["plans"], [
            {"key": "weekly", "amount_minor": 599, "recurring": False,
             "duration_hours": 168},
            {"key": "monthly", "amount_minor": 1499, "recurring": True,
             "duration_hours": None},
        ])

    def test_exact_weekly_and_monthly_price_contract(self):
        weekly = self.validate("weekly", self.evidence("weekly"))
        monthly = self.validate("monthly", self.evidence("monthly"))
        self.assertEqual((weekly.mode, weekly.duration_hours), ("payment", 168))
        self.assertEqual((monthly.mode, monthly.duration_hours), ("subscription", None))

    def test_reject_live_wrong_price_product_currency_amount_and_inactive(self):
        for key in self.plans:
            for override in (
                {"livemode": True}, {"livemode": None}, {"active": False},
                {"id": "price_other"}, {"product": "prod_other"},
                {"currency": "eur"}, {"unit_amount": 999}, {"unit_amount": True},
                {"billing_scheme": "tiered"}, {"transform_quantity": {}},
                {"custom_unit_amount": {"enabled": True}},
            ):
                with self.subTest(key=key, override=override):
                    with self.assertRaises(ValueError):
                        self.validate(key, {**self.evidence(key), **override})

    def test_reject_unknown_swapped_and_duplicate_plan_ids(self):
        for key in (None, {}, "WEEKLY", "legacy", "admin"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(key, self.evidence("weekly"))
        for prices in (
            {"weekly": "price_weekly"},
            {"weekly": "price_weekly", "monthly": "price_weekly"},
            {"weekly": "price_monthly", "monthly": "price_weekly"},
            {"weekly": "cs_test_weekly", "monthly": "price_monthly"},
        ):
            with self.subTest(prices=prices), self.assertRaises(ValueError):
                self.validate("weekly", self.evidence("weekly"), prices)

    def test_reject_wrong_billing_period_or_recurring_weekly(self):
        with self.assertRaises(ValueError):
            self.validate("weekly", {**self.evidence("weekly"),
                           "recurring": {"interval": "week"}})
        for override in (
            {"interval": "week"}, {"interval_count": 2},
            {"interval_count": True}, {"usage_type": "metered"},
            {"trial_period_days": 7},
        ):
            evidence = self.evidence("monthly")
            evidence["recurring"].update(override)
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.validate("monthly", evidence)
        for key in self.plans:
            evidence = self.evidence(key)
            evidence["type"] = "one_time" if key == "monthly" else "recurring"
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(key, evidence)

    def test_legacy_public_checkout_is_closed_even_when_configured(self):
        from unittest.mock import patch
        from bestbets_custom_screen import premium_checkout_url
        for url in ("https://buy.stripe.com/test_abc123",
                    "https://buy.stripe.com/live123"):
            with patch.dict("os.environ", {
                "HOOPZARO_PREMIUM_CHECKOUT_URL": url,
                "HOOPZARO_PREMIUM_FULFILLMENT_READY": "true",
            }):
                self.assertEqual(premium_checkout_url(), "")


if __name__ == "__main__":
    unittest.main()
