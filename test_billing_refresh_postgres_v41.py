"""Opt-in disposable, pre-migrated PostgreSQL QA, no Stripe calls or deletion."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Barrier
from uuid import uuid4
from billing_attempt_store_v1 import postgres_store, TABLE as ATTEMPTS, StoreUnavailable
from billing_plan_catalog_v1 import load_catalog
from billing_refresh_v41 import RefreshQueue, TABLE
from test_billing_plan_catalog_v1 import ENV, session, items

@unittest.skipUnless(os.environ.get('HOOPZARO_BILLING_V2_DISPOSABLE_QA')=='true'
    and os.environ.get('HOOPZARO_BILLING_V2_QA_DATABASE_URL'), 'disposable PostgreSQL QA not configured')
class RefreshPostgresAcceptance(unittest.TestCase):
    def setUp(self):
        self.store=postgres_store(os.environ['HOOPZARO_BILLING_V2_QA_DATABASE_URL'])
        self.account=sha256(uuid4().bytes).hexdigest(); self.stripe='acct_'+uuid4().hex
        a=self.store.reserve(load_catalog(ENV),'weekly',self.account).attempt
        with self.store.transaction() as (cur,p,_):
            cur.execute(f'UPDATE {ATTEMPTS} SET stripe_account_id={p} WHERE account_id={p}',(self.stripe,self.account))
        self.store.bind_open(a,{**session(a),'id':'cs_test_'+uuid4().hex},items(a))
        self.queue=RefreshQueue(self.store)
    def test_concurrent_claim_and_persisted_schedule(self):
        barrier=Barrier(4)
        def claim(_):
            barrier.wait(timeout=5); return self.queue.claim(self.stripe,(self.account,))
        with ThreadPoolExecutor(max_workers=4) as pool:
            claims=[c for c in pool.map(claim,range(4)) if c]
        self.assertEqual(len(claims),1); self.assertTrue(self.queue.finish(claims[0],'checked'))
        self.assertFalse(self.queue.finish(claims[0],'error'))
        self.assertIsNone(RefreshQueue(self.store).claim(self.stripe,(self.account,)))
    def test_role_and_account_pin(self):
        self.assertIsNone(self.queue.claim('acct_other',(self.account,)))
        with self.store.transaction() as (cur,p,_):
            cur.execute(f'''SELECT has_table_privilege(current_user,'public.{TABLE}','DELETE'),
                has_table_privilege(current_user,'public.{TABLE}','TRUNCATE'),
                has_column_privilege(current_user,'public.{TABLE}','account_id','UPDATE')''')
            self.assertEqual(cur.fetchone(),(False,False,False))
        with self.assertRaises(StoreUnavailable):
            with self.store.transaction() as (cur,p,_):
                cur.execute(f'UPDATE {ATTEMPTS} SET stripe_account_id={p} WHERE account_id={p}',('acct_other',self.account))
        self.assertIsNotNone(self.queue.claim(self.stripe,(self.account,)))
