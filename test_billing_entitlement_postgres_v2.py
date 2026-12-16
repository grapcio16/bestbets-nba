"""Opt-in PostgreSQL acceptance: pre-migrated disposable test DB only."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Barrier
from uuid import uuid4
from billing_attempt_store_v1 import postgres_store, StoreUnavailable
from billing_entitlement_store_v2 import EntitlementStore, TABLE
from billing_plan_catalog_v1 import load_catalog
from test_billing_plan_catalog_v1 import ENV, session, items
from test_billing_entitlement_v2 import fixture, DAY
from test_billing_entitlement_store_v2 import evidence


@unittest.skipUnless(os.environ.get('HOOPZARO_BILLING_V2_DISPOSABLE_QA') == 'true'
    and os.environ.get('HOOPZARO_BILLING_V2_QA_DATABASE_URL'), 'disposable PostgreSQL QA not configured')
class EntitlementPostgresAcceptance(unittest.TestCase):
    def setUp(self):
        self.attempts=postgres_store(os.environ['HOOPZARO_BILLING_V2_QA_DATABASE_URL'])
        self.account=sha256(uuid4().bytes).hexdigest()
        r=self.attempts.reserve(load_catalog(ENV),'weekly',self.account); a=r.attempt
        suffix=uuid4().hex
        sid,cus,sub='cs_test_'+suffix,'cus_'+suffix,'sub_'+suffix
        self.attempts.bind_open(a,{**session(a),'id':sid},items(a))
        f=fixture(); f['session'].update(id=sid,customer=cus,subscription=sub,client_reference_id=a.attempt_id)
        f['subscription'].update(id=sub,customer=cus,current_period_start=r.created_epoch,current_period_end=r.created_epoch+7*DAY)
        f['subscription']['items']['data'][0]['subscription']=sub
        f['invoice'].update(customer=cus,subscription=sub)
        f['invoice']['lines']['data'][0]['period']=dict(start=r.created_epoch,end=r.created_epoch+7*DAY)
        f['payment_intent']['customer']=cus; f['charge']['customer']=cus
        self.attempts.bind_completed(a,f['session'],f['checkout_items'])
        self.f=f; self.store=EntitlementStore(self.attempts)

    def snap(self):
        return self.store.snapshot(self.account,test_enabled=True,tester_allowed=True)

    def test_generations_and_single_use(self):
        barrier=Barrier(4)
        def begin(_):
            barrier.wait(timeout=5); return self.store.begin(self.account)
        with ThreadPoolExecutor(max_workers=4) as pool: tickets=list(pool.map(begin,range(4)))
        self.assertEqual(sorted(t.generation for t in tickets),[1,2,3,4])
        newest=max(tickets,key=lambda t:t.generation)
        self.assertTrue(self.store.finish(newest,**evidence(self.f)))
        self.assertTrue(self.snap().allowed)
        for t in tickets: self.assertFalse(self.store.fail(t))
        self.assertTrue(self.snap().allowed)

    def test_durable_denial_supersedes_success(self):
        self.assertTrue(self.store.finish(self.store.begin(self.account),**evidence(self.f)))
        self.assertTrue(self.snap().allowed)
        old=self.store.begin(self.account); new=self.store.begin(self.account)
        self.assertTrue(self.store.fail(new)); self.assertFalse(self.store.finish(old,**evidence(self.f)))
        self.store=EntitlementStore(self.attempts); self.assertFalse(self.snap().allowed)

    def test_privileges_and_constraints(self):
        self.store.begin(self.account)
        with self.attempts.transaction() as (cur,p,_):
            cur.execute(f'''SELECT has_table_privilege(current_user,'public.{TABLE}','DELETE'),
                has_table_privilege(current_user,'public.{TABLE}','TRUNCATE'),
                has_column_privilege(current_user,'public.{TABLE}','account_id','UPDATE'),
                has_column_privilege(current_user,'public.{TABLE}','attempt_id','UPDATE')''')
            self.assertEqual(cur.fetchone(),(False,False,False,False))
        with self.assertRaises(StoreUnavailable):
            with self.attempts.transaction() as (cur,p,_):
                cur.execute(f"UPDATE {TABLE} SET state='allowed' WHERE account_id={p}",(self.account,))
        self.assertFalse(self.snap().allowed)

if __name__=='__main__': unittest.main()
