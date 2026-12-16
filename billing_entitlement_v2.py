"""Offline TEST-only decision on trusted Stripe reads (API 2024-06-20).

Not a webhook, transport, cache, or public access gate. Never accept evidence
from a browser. Caller must fetch current objects with a restricted test key,
verify the Stripe account, and load the reservation from the server ledger.
No database writes or network calls. No public Premium grant.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from billing_attempt_store_v1 import Reservation
from billing_plan_catalog_v1 import CheckoutAttempt, PlanError, require, identifier, validate_price

READ_VERSION = '2024-06-20'
MAX_READ_SECONDS = 45
MAX_EVIDENCE_SECONDS = 300
DAY = 86400


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    account_id: str | None = None
    attempt_id: str | None = None
    subscription_id: str | None = None
    plan_code: str | None = None
    invoice_id: str | None = None
    paid_through: int | None = None
    expires_at: int | None = None


def _timestamp(value):
    require(type(value) is int and 0 < value < 4102444800, 'invalid_timestamp')
    return value


def _object(obj, kind, expected, prefix):
    require(isinstance(obj, Mapping) and identifier(expected, prefix)
            and obj.get('object') == kind and obj.get('id') == expected
            and obj.get('livemode') is False, 'object_mismatch')
    return obj


def _one(items):
    require(isinstance(items, Mapping) and items.get('has_more') is False
            and isinstance(items.get('data'), list) and len(items['data']) == 1
            and isinstance(items['data'][0], Mapping), 'unsupported_items')
    return items['data'][0]


def _amounts(obj, fields, amount):
    require(all(type(obj.get(f)) is int and obj[f] == amount for f in fields), 'amount_mismatch')


def _period(start, end, plan):
    duration = end - start
    require((duration == 7 * DAY if plan.interval == 'week' else
             28 * DAY <= duration <= 31 * DAY), 'unsupported_period')


def decide(reservation, *, principal_hmac, configured_account, verified_account,
           session, checkout_items, subscription, invoice, payment_intent, charge,
           read_started, now, api_version, test_enabled=False, tester_allowed=False):
    """Return a short-lived diagnostic decision, not a persisted authorization.

    Policy proposal for isolated testing: active + fully paid current cycle,
    cancellation at end of cycle allowed until paid-through, no grace, trials,
    tax, proration, discounts, partial refund or dispute. Every new decision
    needs fresh canonical reads; never reuse an old allowed decision after deny.
    read_started and now are trusted UTC Unix seconds, not Stripe event times.
    """
    try:
        require(test_enabled is True and tester_allowed is True, 'test_disabled')
        require(api_version == READ_VERSION and identifier(configured_account, 'acct_')
                and configured_account == verified_account, 'environment_mismatch')
        require(isinstance(reservation, Reservation) and isinstance(reservation.attempt, CheckoutAttempt), 'missing_binding')
        a = reservation.attempt
        require(a.account_id == principal_hmac, 'account_mismatch')
        start_read, clock = _timestamp(read_started), _timestamp(now)
        created = _timestamp(reservation.created_epoch)
        require(created <= start_read <= clock and clock-start_read <= MAX_READ_SECONDS, 'stale_evidence')
        p = a.configured.plan
        amount, currency = p.amount_minor, p.currency
        sid, cus, subid = reservation.checkout_id, reservation.customer_id, reservation.subscription_id
        require(identifier(cus, 'cus_') and identifier(subid, 'sub_'), 'missing_binding')
        s = _object(session, 'checkout.session', sid, 'cs_test_')
        require(s.get('status') == 'complete' and s.get('payment_status') == 'paid'
                and s.get('mode') == 'subscription' and s.get('client_reference_id') == a.attempt_id
                and s.get('customer') == cus and s.get('subscription') == subid
                and not s.get('payment_link') and s.get('currency') == currency, 'checkout_mismatch')
        _amounts(s, ('amount_total',), amount)
        item = _one(checkout_items)
        _amounts(item, ('quantity',), 1)
        _amounts(item, ('amount_total',), amount)
        require(item.get('currency') == currency, 'currency_mismatch')
        validate_price(a.configured, item.get('price'))
        sub = _object(subscription, 'subscription', subid, 'sub_')
        require(sub.get('customer') == cus and sub.get('currency') == currency, 'subscription_mismatch')
        require(sub.get('status') == 'active', 'subscription_not_active')
        require(sub.get('collection_method') == 'charge_automatically' and not sub.get('pause_collection')
                and not sub.get('pending_update') and sub.get('ended_at') is None, 'unsupported_subscription')
        si = _one(sub.get('items'))
        require(identifier(si.get('id'), 'si_') and si.get('subscription') == subid, 'subscription_item_mismatch')
        _amounts(si, ('quantity',), 1)
        validate_price(a.configured, si.get('price'))
        inv = _object(invoice, 'invoice', sub.get('latest_invoice'), 'in_')
        require(inv.get('customer') == cus and inv.get('subscription') == subid, 'invoice_mismatch')
        require(inv.get('paid') is True and inv.get('status') == 'paid'
                and inv.get('paid_out_of_band') is False, 'payment_not_confirmed')
        require(inv.get('collection_method') == 'charge_automatically'
                and inv.get('billing_reason') in ('subscription_create', 'subscription_cycle')
                and inv.get('currency') == currency and inv.get('total_discount_amounts') == []
                and inv.get('total_tax_amounts') == [], 'unsupported_invoice')
        _amounts(inv, ('amount_paid','amount_due','total','subtotal'), amount)
        _amounts(inv, ('amount_remaining','post_payment_credit_notes_amount','pre_payment_credit_notes_amount'), 0)
        line = _one(inv.get('lines'))
        require(line.get('type') == 'subscription' and line.get('subscription_item') == si['id']
                and line.get('proration') is False and line.get('currency') == currency
                and isinstance(line.get('price'), Mapping) and line['price'].get('id') == a.configured.price_id,
                'invoice_line_mismatch')
        _amounts(line, ('quantity',), 1)
        _amounts(line, ('amount',), amount)
        period = line.get('period')
        require(isinstance(period, Mapping), 'invalid_period')
        start, end = _timestamp(period.get('start')), _timestamp(period.get('end'))
        require(start == _timestamp(sub.get('current_period_start')) and end == _timestamp(sub.get('current_period_end')), 'period_mismatch')
        _period(start, end, p)
        require(created <= start <= clock < end, 'outside_paid_period')
        cancel = sub.get('cancel_at')
        if cancel is not None:
            require(_timestamp(cancel) == end, 'unsupported_cancel_date')
        pi = _object(payment_intent, 'payment_intent', inv.get('payment_intent'), 'pi_')
        ch = _object(charge, 'charge', inv.get('charge'), 'ch_')
        require(pi.get('customer') == cus and pi.get('latest_charge') == ch['id']
                and pi.get('status') == 'succeeded' and pi.get('currency') == currency, 'payment_not_confirmed')
        _amounts(pi, ('amount_received',), amount)
        require(ch.get('customer') == cus and ch.get('payment_intent') == pi['id']
                and ch.get('invoice') == inv['id'] and ch.get('currency') == currency, 'charge_mismatch')
        require(ch.get('status') == 'succeeded' and ch.get('paid') is True and ch.get('captured') is True,
                'payment_not_confirmed')
        require(ch.get('refunded') is False and ch.get('disputed') is False
                and type(ch.get('amount_refunded')) is int and ch['amount_refunded'] == 0, 'refund_or_dispute')
        _amounts(ch, ('amount','amount_captured'), amount)
        details = ch.get('payment_method_details')
        require(isinstance(details, Mapping) and details.get('type') == 'card', 'unsupported_payment_method')
        return Decision(True, 'verified_test_payment', a.account_id, a.attempt_id, subid, p.code,
                        inv['id'], end, min(end, start_read+MAX_EVIDENCE_SECONDS))
    except PlanError as exc:
        return Decision(False, str(exc))
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError):
        return Decision(False, 'invalid_evidence')
