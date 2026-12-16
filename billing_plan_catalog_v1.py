"""Offline, test-only catalog and checkout contract for HOOPZARO.

No network, database access, or entitlement grants. Callers must authenticate the
principal, verify Stripe account/environment via trusted API and atomically persist
an immutable attempt BEFORE sending any checkout request. Not wired to the pilot.
"""
from dataclasses import dataclass
from types import MappingProxyType
from collections.abc import Mapping
from uuid import UUID
import re


class PlanError(ValueError):
    """Fixed safe diagnostic; never includes input or credentials."""


def require(condition, reason):
    if not condition:
        raise PlanError(reason)


def identifier(value, prefix):
    return isinstance(value, str) and re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_]{1,200}", value) is not None


@dataclass(frozen=True)
class Plan:
    code: str
    amount_minor: int
    interval: str
    currency: str = "usd"


PLANS = MappingProxyType({
    "weekly": Plan("weekly", 599, "week"),
    "monthly": Plan("monthly", 1499, "month"),
})


@dataclass(frozen=True)
class ConfiguredPlan:
    plan: Plan
    price_id: str
    product_id: str

    def __post_init__(self):
        require(isinstance(self.plan, Plan) and PLANS.get(self.plan.code) == self.plan, "unknown_plan")
        require(identifier(self.price_id, "price_") and identifier(self.product_id, "prod_"), "invalid_catalog_id")


def load_catalog(env):
    """Separate candidate configuration; NEVER fall back to legacy pilot IDs."""
    result = {}
    for code, plan in PLANS.items():
        prefix = "HOOPZARO_BILLING_V2_TEST_" + code.upper() + "_"
        result[code] = ConfiguredPlan(plan, env.get(prefix + "PRICE_ID"), env.get(prefix + "PRODUCT_ID"))
    require(result["weekly"].price_id != result["monthly"].price_id, "duplicate_price_id")
    return MappingProxyType(result)


def validate_price(configured, price):
    """Check canonical Stripe Price read using trusted test API, not browser data."""
    require(isinstance(configured, ConfiguredPlan) and isinstance(price, Mapping), "invalid_price")
    p = configured.plan
    r = price.get("recurring")
    require(price.get("object") == "price" and price.get("id") == configured.price_id
            and price.get("product") == configured.product_id and price.get("livemode") is False
            and price.get("active") is True and price.get("type") == "recurring"
            and type(price.get("unit_amount")) is int and price["unit_amount"] == p.amount_minor
            and price.get("currency") == p.currency and price.get("billing_scheme") == "per_unit"
            and price.get("transform_quantity") is None and price.get("custom_unit_amount") is None
            and isinstance(r, Mapping) and r.get("interval") == p.interval
            and type(r.get("interval_count")) is int and r["interval_count"] == 1
            and r.get("usage_type") == "licensed" and r.get("trial_period_days") is None,
            "price_contract_mismatch")


@dataclass(frozen=True)
class CheckoutAttempt:
    account_id: str  # dedicated server-side billing HMAC; no OIDC/email sent to Stripe
    attempt_id: str  # opaque UUIDv4; allocated and persisted on server
    configured: ConfiguredPlan

    def __post_init__(self):
        require(isinstance(self.account_id, str) and re.fullmatch(r"[0-9a-f]{64}", self.account_id) is not None, "invalid_account")
        try:
            u = UUID(self.attempt_id)
            valid = u.version == 4 and str(u) == self.attempt_id
        except (ValueError, TypeError, AttributeError):
            valid = False
        require(valid and isinstance(self.configured, ConfiguredPlan), "invalid_attempt")


def select_attempt(catalog, plan_code, account_id, attempt_id):
    """Only a plan code is user-selectable; all other inputs must be server-owned."""
    require(isinstance(plan_code, str) and plan_code in PLANS and plan_code in catalog, "unknown_plan")
    chosen = catalog[plan_code]
    require(isinstance(chosen, ConfiguredPlan) and chosen.plan == PLANS[plan_code], "invalid_catalog")
    return CheckoutAttempt(account_id, attempt_id, chosen)


def ensure_retry_matches(stored, requested):
    """A different plan/price/account cannot reuse an already reserved attempt."""
    require(isinstance(stored, CheckoutAttempt) and isinstance(requested, CheckoutAttempt)
            and stored == requested, "attempt_conflict")
    return stored


def idempotency_key(attempt):
    require(isinstance(attempt, CheckoutAttempt), "invalid_attempt")
    # Same key for same attempt, even if a buggy caller tries a different plan.
    # Durable reservation still required; key expiry does not permit retries.
    return "hz-billing-v2-test-" + attempt.attempt_id


def checkout_line_items(attempt, canonical_price):
    require(isinstance(attempt, CheckoutAttempt), "invalid_attempt")
    validate_price(attempt.configured, canonical_price)
    return {"mode": "subscription", "line_items[0][price]": attempt.configured.price_id,
            "line_items[0][quantity]": "1", "client_reference_id": attempt.attempt_id}


def validate_open_session(attempt, session, line_items, *, expected_session_id=None):
    """Validate an open checkout against persisted plan and canonical line items.

    This is not a payment verification, does not validate redirect URLs, and
    must not be used to grant Premium. The legacy pilot excludes discounts,
    taxes, trials and prorations; this candidate retains the same narrow scope.
    """
    require(isinstance(attempt, CheckoutAttempt) and isinstance(session, Mapping)
            and isinstance(line_items, Mapping), "invalid_session")
    p = attempt.configured.plan
    sid = session.get("id")
    require(identifier(sid, "cs_test_") and (expected_session_id is None or sid == expected_session_id)
            and session.get("livemode") is False and session.get("mode") == "subscription"
            and session.get("status") == "open" and session.get("payment_status") == "unpaid"
            and session.get("client_reference_id") == attempt.attempt_id and not session.get("payment_link")
            and session.get("currency") == p.currency
            and type(session.get("amount_total")) is int and session["amount_total"] == p.amount_minor,
            "session_contract_mismatch")
    data = line_items.get("data")
    require(line_items.get("has_more") is False and isinstance(data, list) and len(data) == 1
            and isinstance(data[0], Mapping), "invalid_line_items")
    item = data[0]
    require(type(item.get("quantity")) is int and item["quantity"] == 1
            and item.get("currency") == p.currency and type(item.get("amount_total")) is int
            and item["amount_total"] == p.amount_minor, "line_item_mismatch")
    validate_price(attempt.configured, item.get("price"))
    return sid
