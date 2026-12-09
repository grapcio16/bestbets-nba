"""V12.1 #240: proposed plans and strict offline Stripe test-price contract.

No API calls, Checkout creation, secrets, database access or entitlements.
The existing 9.99 sandbox policy remains separate until lifecycle integration.
Neither client input nor this validator can activate Premium.
"""
from dataclasses import dataclass
from types import MappingProxyType
import re


@dataclass(frozen=True)
class Plan:
    key: str
    amount_minor: int
    mode: str
    recurring: bool
    duration_hours: int | None


PLANS = MappingProxyType({
    "weekly": Plan("weekly", 599, "payment", False, 168),
    "monthly": Plan("monthly", 1499, "subscription", True, None),
})


def offer_preview() -> dict:
    """Safe public display contract, independent of Stripe configuration."""
    return {
        "status": "preview",
        "checkout_enabled": False,
        "currency": "usd",
        "plans": [
            {"key": plan.key, "amount_minor": plan.amount_minor,
             "recurring": plan.recurring, "duration_hours": plan.duration_hours}
            for plan in PLANS.values()
        ],
    }


def _id(value, prefix):
    return isinstance(value, str) and re.fullmatch(
        re.escape(prefix) + r"[A-Za-z0-9_]{1,200}", value
    ) is not None


def verified_sandbox_plan(key, prices, *, product_id, evidence):
    """Match canonical server-fetched Stripe Price to the server's allowlist.

    Raises ValueError for any ambiguity. The caller must independently verify
    the Stripe account, user, environment, session and lifecycle evidence.
    This returns a plan specification, never permission to purchase.
    """
    if type(key) is not str or key not in PLANS:
        raise ValueError("unknown plan")
    if (not isinstance(prices, dict) or set(prices) != set(PLANS)
            or not all(_id(value, "price_") for value in prices.values())
            or len(set(prices.values())) != len(PLANS)
            or not _id(product_id, "prod_")):
        raise ValueError("invalid server price allowlist")
    plan = PLANS[key]
    if (not isinstance(evidence, dict)
            or evidence.get("id") != prices[key]
            or evidence.get("livemode") is not False
            or evidence.get("active") is not True
            or evidence.get("product") != product_id
            or evidence.get("currency") != "usd"
            or type(evidence.get("unit_amount")) is not int
            or evidence["unit_amount"] != plan.amount_minor
            or evidence.get("billing_scheme") != "per_unit"
            or evidence.get("transform_quantity") is not None
            or evidence.get("custom_unit_amount") is not None):
        raise ValueError("price evidence mismatch")
    recurring = evidence.get("recurring")
    if plan.recurring:
        if (evidence.get("type") != "recurring"
                or not isinstance(recurring, dict)
                or recurring.get("interval") != "month"
                or type(recurring.get("interval_count")) is not int
                or recurring["interval_count"] != 1
                or recurring.get("usage_type") != "licensed"
                or recurring.get("trial_period_days") is not None):
            raise ValueError("unsupported subscription terms")
    elif evidence.get("type") != "one_time" or recurring is not None:
        raise ValueError("weekly must be one-time")
    return plan
