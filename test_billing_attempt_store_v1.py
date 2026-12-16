"""Offline transaction tests. SQLite is an explicit test fixture, NOT PG QA."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier
import sqlite3
import tempfile
import unittest
from billing_attempt_store_v1 import AttemptStore, postgres_store, RETRY_SECONDS, TABLE
from billing_plan_catalog_v1 import PlanError, load_catalog, idempotency_key
from test_billing_plan_catalog_v1 import A, B, ENV, session, items

SCHEMA = f'''CREATE TABLE {TABLE} (
 account_id TEXT PRIMARY KEY, attempt_id TEXT UNIQUE NOT NULL,
 plan_code TEXT NOT NULL CHECK(plan_code IN ('weekly','monthly')),
 price_id TEXT NOT NULL, product_id TEXT NOT NULL, created_epoch INTEGER NOT NULL,
 checkout_id TEXT UNIQUE, customer_id TEXT UNIQUE, subscription_id TEXT UNIQUE,
 CHECK ((customer_id IS NULL) = (subscription_id IS NULL)),
 CHECK (customer_id IS NULL OR checkout_id IS NOT NULL))'''

class AttemptStoreTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'fixture.sqlite'
        self.now=2000000000
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute(SCHEMA); conn.commit()
        self.catalog=load_catalog(ENV)
        self.store=AttemptStore(self.tx)

    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as conn, conn:
            conn.create_function('fixture_clock',0,lambda:self.now)
            with closing(conn.cursor()) as cur:
                yield cur, '?', 'fixture_clock()'

    def reserve(self, code='weekly', account=A):
        return self.store.reserve(self.catalog,code,account).attempt

    def bind(self,a,sid='cs_test_fixture'):
        return self.store.bind_open(a,{**session(a),'id':sid},items(a))

    def completed(self,a,sid='cs_test_fixture',customer='cus_fixture',sub='sub_fixture'):
        return {**session(a),'id':sid,'status':'complete','payment_status':'paid','customer':customer,'subscription':sub}

    def test_persistence_restart_and_same_plan(self):
        a=self.reserve(); key=idempotency_key(a)
        self.store=AttemptStore(self.tx)
        self.assertEqual(self.reserve(),a)
        self.assertEqual(idempotency_key(self.reserve()),key)

    def test_other_plan_rejected_without_overwriting(self):
        a=self.reserve()
        with self.assertRaisesRegex(PlanError,'reserved_plan_conflict'): self.reserve('monthly')
        self.assertEqual(self.reserve(),a)

    def test_catalog_rotation_does_not_change_reservation(self):
        a=self.reserve(); new=load_catalog({**ENV,'HOOPZARO_BILLING_V2_TEST_WEEKLY_PRICE_ID':'price_new'})
        with self.assertRaises(PlanError): self.store.reserve(new,'weekly',A)
        self.assertEqual(self.reserve(),a)

    def test_same_plan_concurrent_reservations(self):
        barrier=Barrier(8)
        def task(_):
            barrier.wait(timeout=3); return self.reserve()
        with ThreadPoolExecutor(max_workers=8) as pool: rows=list(pool.map(task,range(8)))
        self.assertEqual(len(set(rows)),1)

    def test_different_plans_concurrent_one_wins(self):
        barrier=Barrier(2)
        def task(code):
            barrier.wait(timeout=3)
            try: return self.reserve(code)
            except PlanError as e: return str(e)
        with ThreadPoolExecutor(max_workers=2) as pool: rows=list(pool.map(task,['weekly','monthly']))
        self.assertEqual(rows.count('reserved_plan_conflict'),1)
        win=next(r for r in rows if not isinstance(r,str))
        self.assertEqual(self.reserve(win.configured.plan.code),win)

    def test_window_expiry_and_backward_clock(self):
        a=self.reserve(); created=self.now
        self.now=created+RETRY_SECONDS-1; self.assertEqual(self.store.creation_candidate(a).attempt,a)
        for now in (created+RETRY_SECONDS,created-1):
            self.now=now
            with self.assertRaisesRegex(PlanError,'retry_window_closed'): self.store.creation_candidate(a)
        self.assertEqual(self.reserve(),a)

    def test_bound_attempt_cannot_create_again(self):
        a=self.reserve(); self.bind(a)
        with self.assertRaisesRegex(PlanError,'checkout_already_bound'): self.store.creation_candidate(a)
        self.assertEqual(self.reserve(),a)

    def test_open_binding_idempotent_and_immutable(self):
        a=self.reserve(); self.assertEqual(self.bind(a),self.bind(a))
        with self.assertRaisesRegex(PlanError,'checkout_conflict'): self.bind(a,'cs_test_other')
        self.assertEqual(self.bind(a).checkout_id,'cs_test_fixture')

    def test_unique_checkout_across_accounts(self):
        a=self.reserve(); b=self.reserve('monthly',B); self.bind(a)
        with self.assertRaises(sqlite3.IntegrityError): self.bind(b)
        self.assertIsNone(self.store.creation_candidate(b).checkout_id)

    def test_untrusted_or_wrong_attempt_rejected(self):
        a=self.reserve(); b=self.reserve('weekly',B)
        for bad in (replace(a,account_id=B),replace(a,attempt_id=b.attempt_id)):
            with self.assertRaises(PlanError): self.bind(bad)
        with self.assertRaises(PlanError): self.store.bind_open(a,{**session(a),'livemode':True},items(a))
        self.assertIsNone(self.store.creation_candidate(a).checkout_id)

    def test_completed_requires_existing_checkout(self):
        a=self.reserve()
        with self.assertRaises(PlanError): self.store.bind_completed(a,self.completed(a),items(a))
        self.bind(a)
        r=self.store.bind_completed(a,self.completed(a),items(a))
        self.assertEqual((r.customer_id,r.subscription_id),('cus_fixture','sub_fixture'))
        self.assertEqual(r,self.store.bind_completed(a,self.completed(a),items(a)))
        self.assertFalse(hasattr(r,'allowed'))

    def test_completed_rejects_wrong_price_state_or_binding(self):
        a=self.reserve(); self.bind(a)
        for change in ({'livemode':True},{'id':'cs_test_other'},{'payment_status':'unpaid'},
                       {'status':'open'},{'amount_total':1499},{'customer':'invalid'},
                       {'subscription':None},{'client_reference_id':'wrong'}):
            with self.subTest(change=change), self.assertRaises(PlanError):
                self.store.bind_completed(a,{**self.completed(a),**change},items(a))
        wrong=items(a); wrong['data'][0]['price']['unit_amount']=999
        with self.assertRaises(PlanError): self.store.bind_completed(a,self.completed(a),wrong)
        self.assertIsNone(self.bind(a).subscription_id)

    def test_completed_binding_cannot_be_replaced(self):
        a=self.reserve(); self.bind(a); self.store.bind_completed(a,self.completed(a),items(a))
        with self.assertRaisesRegex(PlanError,'subscription_conflict'):
            self.store.bind_completed(a,self.completed(a,sub='sub_other'),items(a))

    def test_unique_subscription_and_customer_cross_account(self):
        a=self.reserve(); b=self.reserve('monthly',B); self.bind(a); self.bind(b,'cs_test_other')
        self.store.bind_completed(a,self.completed(a),items(a))
        for customer,sub in [('cus_other','sub_fixture'),('cus_fixture','sub_other')]:
            with self.subTest(customer=customer), self.assertRaises(sqlite3.IntegrityError):
                self.store.bind_completed(b,self.completed(b,'cs_test_other',customer,sub),items(b))
        self.assertIsNone(self.bind(b,'cs_test_other').subscription_id)

    def test_database_config_guard_no_connection(self):
        base='postgresql://hz_billing_v2_test_app:fixture@localhost/hoopzaro_billing_v2_test?sslmode=verify-full'
        self.assertIsInstance(postgres_store(base),AttemptStore)
        for bad in (base.replace('verify-full','disable'),base.replace('hoopzaro_billing_v2_test','neondb'),
                    base.replace('hz_billing_v2_test_app','owner'),base+'&options=-cfoo',None):
            with self.subTest(bad=bad), self.assertRaises(PlanError): postgres_store(bad)

if __name__=='__main__': unittest.main()
