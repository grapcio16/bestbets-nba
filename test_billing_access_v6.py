import unittest
from contextlib import contextmanager, closing
from dataclasses import replace
from datetime import datetime, timezone
import sqlite3
from unittest.mock import patch, Mock
from billing_access_v6 import (Access, Config, identity, pilot_access, load_config,
    guarded_pilot_call, current_pilot_access, PREFIX, ROLE, DATABASE, check_reader, READER_COLS)
from billing_runtime_v5 import COLUMNS
from billing_plan_catalog_v1 import PlanError
from billing_attempt_store_v1 import TABLE as A
from billing_entitlement_store_v2 import TABLE as E

NOW=datetime(2026,12,16,tzinfo=timezone.utc)
CLAIMS={'iss':'https://accounts.google.com','sub':'Abc123','email':'p@example.com',
        'email_verified':True,'exp':2000000000}
SECRET=b'fixture-key-not-for-real-use-123456'
ID=identity(CLAIMS,SECRET)
STRIPE='acct_fixture'
CFG=Config('fixture',STRIPE,SECRET,frozenset([ID]))


def env():
    return {PREFIX+k:v for k,v in dict(RUNTIME_ENABLED='true', RUNTIME_ROLE='reader',
        PILOT_ACCESS_ENABLED='true',READER_DATABASE_URL=f'postgresql://{ROLE}:fixture@example.invalid/{DATABASE}?sslmode=verify-full',
        STRIPE_ACCOUNT=STRIPE,READER_HMAC_KEY=SECRET.decode(),TESTERS=ID).items()}


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(':memory:'); self.addCleanup(self.conn.close)
        self.now=1000
        self.conn.create_function('dbclock',0,lambda:self.now)
        self.conn.execute(f'CREATE TABLE {A}(account_id text,attempt_id text,subscription_id text,stripe_account_id text)')
        self.conn.execute(f'CREATE TABLE {E}(account_id text,attempt_id text,state text,reason text,started_epoch integer,finished_epoch integer,paid_through integer,expires_at integer)')
        self.conn.execute(f'INSERT INTO {A} VALUES (?,?,?,?)',(ID,'attempt','sub_fixture',STRIPE))
        self.conn.execute(f'INSERT INTO {E} VALUES (?,?,?,?,?,?,?,?)',(ID,'attempt','allowed','verified_test_payment',990,995,2000,1290))
    @contextmanager
    def tx(self):
        with closing(self.conn.cursor()) as cur: yield cur,'?','dbclock()'
    def access(self,claims=CLAIMS,config=CFG,access=None):
        return pilot_access(claims,access or {},config,self.tx,now=NOW)
    def test_paid_pilot(self): self.assertEqual(self.access().source,'verified_test_payment'); self.assertTrue(self.access().premium)
    def test_guest_no_read(self):
        with patch('billing_access_v6.read_grant') as read:
            self.assertEqual(self.access({}).role,'guest'); read.assert_not_called()
    def test_expired_oidc_no_read(self):
        with patch('billing_access_v6.read_grant') as read:
            self.assertEqual(self.access({**CLAIMS,'exp':1}).role,'guest'); read.assert_not_called()
    def test_existing_admin_manual_premium(self):
        for name,role in [('admin_subjects','admin'),('premium_subjects','premium')]:
            self.assertEqual(self.access(config=None,access={name:[CLAIMS['iss']+'|'+CLAIMS['sub']]}).role,role)
    def test_exact_identity(self):
        for claims in [{**CLAIMS,'sub':'abc123'},{**CLAIMS,'iss':'https://other.invalid'}]:
            self.assertNotEqual(identity(claims,SECRET),ID); self.assertFalse(self.access(claims).premium)
        self.assertEqual(identity({**CLAIMS,'email':'new@example.com'},SECRET),ID)
    def test_malformed_identity(self):
        for claims in [{**CLAIMS,'sub':123},{**CLAIMS,'sub':' Abc123'},{**CLAIMS,'sub':'abc\n123'}]:
            self.assertFalse(self.access(claims).premium)
    def test_off_and_not_allowlisted(self):
        self.assertFalse(self.access(config=None).premium)
        self.assertFalse(self.access(config=replace(CFG,testers=frozenset())).premium)
    def test_other_stripe_account(self): self.assertFalse(self.access(config=replace(CFG,stripe_account='acct_other')).premium)
    def test_expiry_exact_boundary(self):
        self.now=1289; self.assertTrue(self.access().premium)
        self.now=1290; self.assertFalse(self.access().premium)
    def test_revoke_same_session(self):
        self.assertTrue(self.access().premium)
        self.conn.execute(f"UPDATE {E} SET state='denied'")
        self.assertFalse(self.access().premium)
    def test_pending(self):
        self.conn.execute(f"UPDATE {E} SET state='pending'"); self.assertFalse(self.access().premium)
    def test_invalid_freshness(self):
        for field,value in [('started_epoch',800),('finished_epoch',1001),('expires_at',1291),('paid_through',1289)]:
            with self.subTest(field=field):
                original=self.conn.execute(f'SELECT {field} FROM {E}').fetchone()[0]
                self.conn.execute(f'UPDATE {E} SET {field}=?',(value,)); self.assertFalse(self.access().premium)
                self.conn.execute(f'UPDATE {E} SET {field}=?',(original,))
    def test_wrong_attempt(self):
        self.conn.execute(f"UPDATE {A} SET attempt_id='other'"); self.assertFalse(self.access().premium)
    def test_unbound_subscription(self):
        self.conn.execute(f'UPDATE {A} SET subscription_id=NULL'); self.assertFalse(self.access().premium)
    def test_db_failure_no_fallback(self):
        self.assertTrue(self.access().premium)
        @contextmanager
        def broken():
            raise RuntimeError('private detail'); yield
        self.assertEqual(pilot_access(CLAIMS,{},CFG,broken,now=NOW).source,'verification_unavailable')
    def test_guard_does_not_run_free(self):
        op=Mock(); self.assertIsNone(guarded_pilot_call(lambda:Access('free','none'),op)); op.assert_not_called()
    def test_guard_discards_after_revocation(self):
        def operation():
            self.conn.execute(f"UPDATE {E} SET state='denied'"); return 'private'
        self.assertIsNone(guarded_pilot_call(self.access,operation))
    def test_guard_discards_after_account_switch(self):
        auth=Mock(side_effect=[Access('premium','existing_role',('a','1')),Access('premium','existing_role',('a','2'))])
        self.assertIsNone(guarded_pilot_call(auth,lambda:'private'))
    def test_guard_allows_unchanged(self): self.assertEqual(guarded_pilot_call(self.access,lambda:'result'),'result')

class ConfigTests(unittest.TestCase):
    def test_valid(self): self.assertEqual(load_config(env()).testers,frozenset([ID]))
    def test_fail_closed_config(self):
        for field,value in [('RUNTIME_ENABLED','false'),('RUNTIME_ROLE','worker'),('PILOT_ACCESS_ENABLED','false'),
             ('READER_DATABASE_URL','postgresql://wrong:x@host/neondb?sslmode=require'),
             ('READER_HMAC_KEY','short'),('TESTERS',ID+','+ID),('WORKER_STRIPE_KEY','rk_test_fixture'),('STRIPE_ACCOUNT','bad')]:
            with self.subTest(field=field), self.assertRaises(PlanError): load_config({**env(),PREFIX+field:value})
    def test_server_claims_only(self):
        with patch('billing_access_v6.current_claims',return_value={}),patch('billing_access_v6._secret_section',return_value={}):
            self.assertEqual(current_pilot_access(env()).role,'guest')

class PrivilegesTests(unittest.TestCase):
    def cursor(self,extra=False):
        cur=Mock(); cur.fetchone.side_effect=[(DATABASE,ROLE,ROLE),(False,)*8]+[(False,)*3]*len(COLUMNS)
        rows=[]
        for table,cols in COLUMNS.items():
            rows.append([(c,p,(p=='SELECT' and c in READER_COLS.get(table,())) or (extra and p=='UPDATE' and c=='account_id'))
                         for c in cols for p in ('SELECT','INSERT','UPDATE','REFERENCES')])
        cur.fetchall.side_effect=rows; return cur
    def test_expected_grants(self): check_reader(self.cursor())
    def test_excess_grants(self):
        with self.assertRaises(PlanError): check_reader(self.cursor(extra=True))

class IntegratedAccessTests(unittest.TestCase):
    def setUp(self):
        from test_billing_stripe_transport_v4 import FakeStripe
        from test_billing_attempt_store_v1 import SCHEMA
        from test_billing_entitlement_store_v2 import ENT_SCHEMA
        from test_billing_webhook_v3 import EVENT_SCHEMA
        from test_billing_plan_catalog_v1 import ENV
        from test_billing_entitlement_v2 import START
        from billing_attempt_store_v1 import AttemptStore
        from billing_entitlement_store_v2 import EntitlementStore
        from billing_webhook_v3 import Inbox
        from billing_stripe_transport_v4 import BillingService
        from billing_plan_catalog_v1 import load_catalog
        self.start=START; self.now=START-60
        self.conn=sqlite3.connect(':memory:'); self.addCleanup(self.conn.close)
        self.conn.create_function('dbclock',0,lambda:self.now)
        for schema in (SCHEMA,ENT_SCHEMA,EVENT_SCHEMA): self.conn.execute(schema)
        self.conn.execute(f'ALTER TABLE {A} ADD COLUMN stripe_account_id TEXT')
        self.attempts=AttemptStore(self.tx); self.ent=EntitlementStore(self.attempts)
        self.inbox=Inbox(self.tx); self.api=FakeStripe(); self.catalog=load_catalog(ENV)
        self.service=BillingService(self.attempts,self.api,self.catalog,lambda a:a==ID,enabled=True)
    @contextmanager
    def tx(self):
        with self.conn, closing(self.conn.cursor()) as cur: yield cur,'?','dbclock()'
    def access(self): return pilot_access(CLAIMS,{},CFG,self.tx,now=NOW)
    def purchase(self,code):
        self.assertFalse(self.access().premium)
        self.service.start(ID,code)
        self.assertFalse(self.access().premium)
        a=self.attempts.reserve(self.catalog,code,ID).attempt
        f=self.api.complete(a); self.now=self.start+100
        self.inbox.accept(self.api.signal('checkout.session.completed',f['session']))
        self.assertEqual(self.service.process(self.inbox,self.ent),'processed')
        self.assertTrue(self.access().premium)
        return f
    def test_weekly_checkout_webhook_to_reader_then_refund(self):
        f=self.purchase('weekly'); f['charge']['refunded']=True
        self.assertTrue(self.service.refresh(ID,self.ent)); self.assertFalse(self.access().premium)
    def test_monthly_checkout_to_reader_renewal_and_expiry(self):
        from test_billing_entitlement_v2 import fixture
        f=self.purchase('monthly'); a=self.attempts.reserve(self.catalog,'monthly',ID).attempt
        fresh=fixture('monthly',renewal=True); fresh['session']['client_reference_id']=a.attempt_id
        for key,kind in [('session','checkout/sessions'),('subscription','subscriptions'),('invoice','invoices'),('payment_intent','payment_intents'),('charge','charges')]:
            self.api.objects[kind,fresh[key]['id']]=fresh[key]
        self.now=fresh['now']; self.assertFalse(self.access().premium)
        self.assertTrue(self.service.refresh(ID,self.ent)); self.assertTrue(self.access().premium)
        self.now+=300; self.assertFalse(self.access().premium)
    def test_public_role_unchanged_after_purchase(self):
        import access_control
        self.purchase('weekly')
        with patch.object(access_control,'current_claims',return_value=CLAIMS),patch.object(access_control,'_secret_section',return_value={}):
            self.assertEqual(access_control.current_role(),'free')
            self.assertFalse(access_control.premium_entitled())

if __name__=='__main__': unittest.main()
