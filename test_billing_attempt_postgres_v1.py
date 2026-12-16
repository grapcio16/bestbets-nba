"""Opt-in integration tests. Only a disposable, pre-migrated TEST database.
Never point at the current sandbox or production. Leaves synthetic rows intact.
"""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from hashlib import sha256
from billing_attempt_store_v1 import postgres_store, StoreUnavailable
from billing_plan_catalog_v1 import PlanError, load_catalog
from test_billing_plan_catalog_v1 import ENV, session, items

@unittest.skipUnless(os.environ.get('HOOPZARO_BILLING_V2_DISPOSABLE_QA') == 'true'
    and os.environ.get('HOOPZARO_BILLING_V2_QA_DATABASE_URL'), 'disposable PostgreSQL QA not configured')
class PostgresAcceptance(unittest.TestCase):
    def setUp(self):
        self.store=postgres_store(os.environ['HOOPZARO_BILLING_V2_QA_DATABASE_URL'])
        self.catalog=load_catalog(ENV)
        self.account=sha256(uuid4().bytes).hexdigest()

    def test_concurrent_weekly_monthly(self):
        barrier=Barrier(2)
        def reserve(code):
            barrier.wait(timeout=5)
            try: return self.store.reserve(self.catalog,code,self.account)
            except PlanError as e: return str(e)
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(reserve,['weekly','monthly']))
        self.assertEqual(rows.count('reserved_plan_conflict'),1)
        chosen=next(r for r in rows if not isinstance(r,str))
        self.assertEqual(self.store.reserve(self.catalog,chosen.attempt.configured.plan.code,self.account),chosen)

    def test_binding_persists_and_cannot_change(self):
        a=self.store.reserve(self.catalog,'monthly',self.account).attempt
        s={**session(a),'id':'cs_test_'+uuid4().hex}
        bound=self.store.bind_open(a,s,items(a))
        self.assertEqual(bound,self.store.bind_open(a,s,items(a)))
        completed={**s,'status':'complete','payment_status':'paid','customer':'cus_'+uuid4().hex,'subscription':'sub_'+uuid4().hex}
        owned=self.store.bind_completed(a,completed,items(a))
        self.assertEqual(owned,self.store.reserve(self.catalog,'monthly',self.account))
        with self.assertRaises(PlanError):
            self.store.bind_completed(a,{**completed,'subscription':'sub_'+uuid4().hex},items(a))

    def test_role_privileges_and_trigger(self):
        a=self.store.reserve(self.catalog,'weekly',self.account).attempt
        self.store.bind_open(a,{**session(a),'id':'cs_test_'+uuid4().hex},items(a))
        with self.store.transaction() as (cur,p,_):
            cur.execute("""SELECT has_table_privilege(current_user,'public.hz_billing_v2_test_attempt','DELETE'),
                has_table_privilege(current_user,'public.hz_billing_v2_test_attempt','TRUNCATE'),
                has_column_privilege(current_user,'public.hz_billing_v2_test_attempt','price_id','UPDATE'),
                has_column_privilege(current_user,'public.hz_billing_v2_test_attempt','checkout_id','UPDATE'),
                has_schema_privilege(current_user,'public','CREATE')""")
            self.assertEqual(cur.fetchone(),(False,False,False,True,False))
        # Attempt an invalid replacement in its own transaction; trigger must reject it.
        with self.assertRaises(StoreUnavailable):
            with self.store.transaction() as (cur,p,_):
                cur.execute(f'UPDATE public.hz_billing_v2_test_attempt SET checkout_id={p} WHERE account_id={p}',
                            ('cs_test_'+uuid4().hex,self.account))
        self.assertEqual(self.store.reserve(self.catalog,'weekly',self.account).attempt,a)

if __name__=='__main__': unittest.main()
