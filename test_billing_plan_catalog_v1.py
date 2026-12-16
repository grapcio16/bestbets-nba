import unittest
from dataclasses import replace, FrozenInstanceError
from billing_plan_catalog_v1 import (PLANS, Plan, PlanError, ConfiguredPlan, CheckoutAttempt,
    load_catalog, select_attempt, validate_price, ensure_retry_matches, idempotency_key,
    checkout_line_items, validate_open_session)

A = 'a' * 64
B = 'b' * 64
U = '12345678-1234-4234-8234-123456789abc'
V = '12345678-1234-4234-8234-123456789abd'
ENV = {f'HOOPZARO_BILLING_V2_TEST_{code.upper()}_{kind}_ID': f'{prefix}_{code}'
       for code in PLANS for kind, prefix in [('PRICE', 'price'), ('PRODUCT', 'prod')]}


def price(c):
    return dict(object='price', id=c.price_id, product=c.product_id, livemode=False,
                active=True, type='recurring', unit_amount=c.plan.amount_minor,
                currency='usd', billing_scheme='per_unit', transform_quantity=None,
                recurring=dict(interval=c.plan.interval, interval_count=1, usage_type='licensed'))


def session(a):
    return dict(id='cs_test_fixture', livemode=False, mode='subscription', status='open',
                payment_status='unpaid', client_reference_id=a.attempt_id, currency='usd',
                amount_total=a.configured.plan.amount_minor)


def items(a):
    return dict(has_more=False, data=[dict(quantity=1, currency='usd',
                amount_total=a.configured.plan.amount_minor, price=price(a.configured))])


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog(ENV)
        self.w = select_attempt(self.catalog, 'weekly', A, U)
        self.m = select_attempt(self.catalog, 'monthly', A, U)

    def test_exact_owner_prices(self):
        self.assertEqual((self.w.configured.plan.amount_minor, self.w.configured.plan.interval), (599, 'week'))
        self.assertEqual((self.m.configured.plan.amount_minor, self.m.configured.plan.interval), (1499, 'month'))

    def test_free_legacy_and_unknown_not_for_sale(self):
        for code in ('free', 'legacy', '999', 'Weekly', '', None, []):
            with self.subTest(code=code), self.assertRaises(PlanError):
                select_attempt(self.catalog, code, A, U)

    def test_missing_and_invalid_configuration(self):
        for key in ENV:
            with self.subTest(key=key), self.assertRaises(PlanError):
                load_catalog({k:v for k,v in ENV.items() if k != key})
            with self.subTest(key=key), self.assertRaises(PlanError):
                load_catalog({**ENV, key:'sk_test_fake'})

    def test_duplicate_price_id(self):
        with self.assertRaises(PlanError):
            load_catalog({**ENV, 'HOOPZARO_BILLING_V2_TEST_MONTHLY_PRICE_ID':'price_weekly'})

    def test_catalog_immutable(self):
        with self.assertRaises(TypeError):
            self.catalog['weekly'] = self.m.configured
        with self.assertRaises(FrozenInstanceError):
            self.w.configured.plan.amount_minor = 1
        with self.assertRaises(PlanError):
            ConfiguredPlan(Plan('weekly', 1, 'week'), 'price_x', 'prod_x')

    def test_valid_prices(self):
        for c in self.catalog.values():
            validate_price(c, price(c))

    def test_reject_swapped_and_legacy_prices(self):
        for c in self.catalog.values():
            for change in ({'unit_amount':999}, {'unit_amount':1}, {'unit_amount':599.0},
                           {'id':'price_other'}, {'product':'prod_other'}, {'currency':'eur'},
                           {'livemode':True}, {'livemode':0}, {'active':False},
                           {'type':'one_time'}, {'billing_scheme':'tiered'},
                           {'transform_quantity':{'divide_by':2}}, {'custom_unit_amount':{}}):
                with self.subTest(code=c.plan.code, change=change), self.assertRaises(PlanError):
                    validate_price(c, {**price(c), **change})
        with self.assertRaises(PlanError):
            validate_price(self.w.configured, price(self.m.configured))

    def test_wrong_recurring_contract(self):
        for change in ({'interval':'month'}, {'interval_count':2}, {'interval_count':True},
                       {'usage_type':'metered'}, {'trial_period_days':7}):
            p = price(self.w.configured)
            p['recurring'].update(change)
            with self.subTest(change=change), self.assertRaises(PlanError):
                validate_price(self.w.configured, p)

    def test_bad_attempt(self):
        for account, uid in [('guest', U), ('not-hmac', U), (A, 'abc'), (A, U.upper()), (A, None)]:
            with self.subTest(account=account, uid=uid), self.assertRaises(PlanError):
                CheckoutAttempt(account, uid, self.w.configured)

    def test_retry_immutable(self):
        self.assertEqual(ensure_retry_matches(self.w, replace(self.w)), self.w)
        for other in (self.m, replace(self.w, account_id=B), replace(self.w, attempt_id=V),
                      replace(self.w, configured=replace(self.w.configured, price_id='price_other'))):
            with self.assertRaises(PlanError):
                ensure_retry_matches(self.w, other)

    def test_idempotency_same_attempt_not_new_plan(self):
        self.assertEqual(idempotency_key(self.w), idempotency_key(self.m))
        self.assertNotEqual(idempotency_key(self.w), idempotency_key(replace(self.w, attempt_id=V)))

    def test_checkout_parameters_server_price_only(self):
        for a in (self.w, self.m):
            params = checkout_line_items(a, price(a.configured))
            self.assertEqual(params, {'mode':'subscription','line_items[0][price]':a.configured.price_id,
                                     'line_items[0][quantity]':'1','client_reference_id':U})
            self.assertNotIn(A, str(params))

    def test_valid_open_checkout_both_plans(self):
        for a in (self.w, self.m):
            self.assertEqual(validate_open_session(a, session(a), items(a)), 'cs_test_fixture')

    def test_invalid_checkout_state_and_identity(self):
        for change in ({'livemode':True}, {'id':'cs_live_x'}, {'mode':'payment'}, {'status':'complete'},
                       {'payment_status':'paid'}, {'client_reference_id':V}, {'currency':'eur'},
                       {'amount_total':1499}, {'amount_total':599.0}, {'payment_link':'plink_x'}):
            with self.subTest(change=change), self.assertRaises(PlanError):
                validate_open_session(self.w, {**session(self.w), **change}, items(self.w))
        with self.assertRaises(PlanError):
            validate_open_session(self.w, session(self.w), items(self.w), expected_session_id='cs_test_other')

    def test_invalid_line_items(self):
        for change in ({'quantity':2}, {'quantity':True}, {'currency':'eur'}, {'amount_total':999},
                       {'price':price(self.m.configured)}):
            i = items(self.w); i['data'][0].update(change)
            with self.subTest(change=change), self.assertRaises(PlanError):
                validate_open_session(self.w, session(self.w), i)
        for i in ({'has_more':True,'data':items(self.w)['data']}, {'has_more':False,'data':[]},
                  {'has_more':False,'data':items(self.w)['data']*2}, {}):
            with self.assertRaises(PlanError):
                validate_open_session(self.w, session(self.w), i)

    def test_config_change_does_not_rewrite_attempt(self):
        newer = load_catalog({**ENV, 'HOOPZARO_BILLING_V2_TEST_WEEKLY_PRICE_ID':'price_weekly_new'})
        self.assertEqual(self.w.configured.price_id, 'price_weekly')
        with self.assertRaises(PlanError):
            ensure_retry_matches(self.w, select_attempt(newer,'weekly',A,U))

if __name__ == '__main__':
    unittest.main()
