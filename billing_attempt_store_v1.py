"""Isolated TEST-only checkout ledger. No Stripe requests or entitlement grants.

Only trusted server callers may provide account HMACs and canonical Stripe objects.
One reservation per account, deliberately no release/replacement operation in V1.1.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from collections.abc import Mapping
from uuid import uuid4
from billing_plan_catalog_v1 import (PLANS, ConfiguredPlan, CheckoutAttempt,
    PlanError, require, identifier, select_attempt, validate_price, validate_open_session)

TABLE = 'hz_billing_v2_test_attempt'
COLS = 'account_id, attempt_id, plan_code, price_id, product_id, created_epoch, checkout_id, customer_id, subscription_id'
RETRY_SECONDS = 3600


class StoreUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Reservation:
    attempt: CheckoutAttempt
    created_epoch: int
    checkout_id: str | None
    customer_id: str | None
    subscription_id: str | None


class AttemptStore:
    """Transaction factory is internal infrastructure, not a browser input.

    Factory yields (cursor, placeholder, DB-clock SQL expression). PostgreSQL
    implementation below uses separate database and role; SQLite is tests only.
    """
    def __init__(self, transaction):
        self.transaction = transaction

    @staticmethod
    def _row(row):
        require(row is not None, 'missing_reservation')
        account, uid, code, price, product, created, session, customer, sub = row
        require(code in PLANS and type(created) is int and created > 0, 'invalid_reservation')
        require(session is None or identifier(session, 'cs_test_'), 'invalid_reservation')
        require((customer is None and sub is None) or (session is not None and
                identifier(customer, 'cus_') and identifier(sub, 'sub_')), 'invalid_reservation')
        return Reservation(CheckoutAttempt(account, str(uid), ConfiguredPlan(PLANS[code], price, product)),
                           created, session, customer, sub)

    def _get(self, cur, p, account):
        return self._row(cur.execute(f'SELECT {COLS} FROM {TABLE} WHERE account_id={p}', (account,)).fetchone())

    def reserve(self, catalog, plan_code, account):
        requested = select_attempt(catalog, plan_code, account, str(uuid4()))
        c = requested.configured
        with self.transaction() as (cur, p, clock):
            cur.execute(f'''INSERT INTO {TABLE}(account_id,attempt_id,plan_code,price_id,product_id,created_epoch)
                VALUES ({','.join([p]*5)},{clock}) ON CONFLICT(account_id) DO NOTHING''',
                (account, requested.attempt_id, c.plan.code, c.price_id, c.product_id))
            row = self._get(cur, p, account)
            require(row.attempt.configured == c, 'reserved_plan_conflict')
            return row

    def _match(self, cur, p, attempt):
        require(isinstance(attempt, CheckoutAttempt), 'invalid_attempt')
        row = self._get(cur, p, attempt.account_id)
        require(row.attempt == attempt, 'attempt_conflict')
        return row

    def creation_candidate(self, attempt):
        """Re-read immediately before POST; never rotate the attempt/key.

        Caller must use stable idempotency key and identical request parameters,
        enforce bounded network time and verify the Stripe account. No POST here.
        """
        with self.transaction() as (cur, p, clock):
            row = self._match(cur, p, attempt)
            require(row.checkout_id is None, 'checkout_already_bound')
            now = cur.execute('SELECT '+clock).fetchone()[0]
            require(0 <= now-row.created_epoch < RETRY_SECONDS, 'retry_window_closed')
            return row

    def bind_open(self, attempt, session, line_items):
        sid = validate_open_session(attempt, session, line_items)
        with self.transaction() as (cur, p, _):
            self._match(cur, p, attempt)
            cur.execute(f'''UPDATE {TABLE} SET checkout_id={p}
                WHERE account_id={p} AND attempt_id={p} AND (checkout_id IS NULL OR checkout_id={p})''',
                (sid, attempt.account_id, attempt.attempt_id, sid))
            require(cur.rowcount == 1, 'checkout_conflict')
            return self._match(cur, p, attempt)

    def bind_completed(self, attempt, session, line_items):
        """Record ownership only; paid status here is NOT entitlement evidence.

        Require previously persisted checkout ID; missing binding needs manual
        reconciliation, never create a new attempt to recover it.
        """
        require(isinstance(session, Mapping) and isinstance(line_items, Mapping), 'invalid_session')
        require(isinstance(attempt, CheckoutAttempt), 'invalid_attempt')
        plan = attempt.configured.plan
        sid, customer, sub = (session.get(k) for k in ('id','customer','subscription'))
        require(identifier(sid,'cs_test_') and identifier(customer,'cus_') and identifier(sub,'sub_')
            and session.get('livemode') is False and session.get('mode') == 'subscription'
            and session.get('status') == 'complete' and session.get('payment_status') == 'paid'
            and session.get('client_reference_id') == attempt.attempt_id and not session.get('payment_link')
            and session.get('currency') == plan.currency and type(session.get('amount_total')) is int
            and session['amount_total'] == plan.amount_minor, 'completed_session_mismatch')
        data = line_items.get('data')
        require(line_items.get('has_more') is False and isinstance(data,list) and len(data)==1
                and isinstance(data[0],Mapping), 'invalid_line_items')
        item = data[0]
        require(type(item.get('quantity')) is int and item['quantity']==1 and item.get('currency')==plan.currency
                and type(item.get('amount_total')) is int and item['amount_total']==plan.amount_minor, 'line_item_mismatch')
        validate_price(attempt.configured, item.get('price'))
        with self.transaction() as (cur,p,_):
            row = self._match(cur,p,attempt)
            require(row.checkout_id == sid, 'checkout_conflict')
            cur.execute(f'''UPDATE {TABLE} SET customer_id={p}, subscription_id={p}
                WHERE account_id={p} AND attempt_id={p} AND checkout_id={p}
                AND ((customer_id IS NULL AND subscription_id IS NULL) OR (customer_id={p} AND subscription_id={p}))''',
                (customer,sub,attempt.account_id,attempt.attempt_id,sid,customer,sub))
            require(cur.rowcount==1,'subscription_conflict')
            return self._match(cur,p,attempt)


def postgres_store(url):
    """Explicit candidate database; never use legacy or production connection.

    No migration or connection is executed by constructing the store.
    """
    from urllib.parse import urlsplit, unquote, parse_qs
    try:
        u = urlsplit(url)
        query = parse_qs(u.query, strict_parsing=True)
        valid = (u.scheme in ('postgresql','postgres') and bool(u.hostname) and bool(u.password)
                 and unquote(u.username or '')=='hz_billing_v2_test_app'
                 and u.path=='/hoopzaro_billing_v2_test' and not u.fragment
                 and set(query)=={'sslmode'} and query['sslmode'] == ['verify-full'])
    except (ValueError,TypeError,AttributeError):
        valid = False
    require(valid, 'invalid_test_database_config')

    @contextmanager
    def tx():
        import psycopg
        try:
            with psycopg.connect(url,connect_timeout=4) as conn, conn.cursor() as cur:
                cur.execute('SELECT current_database(), current_user, session_user')
                require(cur.fetchone()==('hoopzaro_billing_v2_test','hz_billing_v2_test_app','hz_billing_v2_test_app'), 'wrong_test_database')
                cur.execute("SET LOCAL search_path = pg_catalog, public")
                cur.execute("SET LOCAL statement_timeout = '6s'")
                cur.execute("SET LOCAL lock_timeout = '3s'")
                yield cur, '%s', 'floor(extract(epoch from clock_timestamp()))::bigint'
        except psycopg.Error:
            raise StoreUnavailable('test_store_unavailable') from None
    return AttemptStore(tx)
