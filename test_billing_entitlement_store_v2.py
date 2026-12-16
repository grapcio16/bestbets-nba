"""Offline SQLite transaction fixture. PostgreSQL acceptance is separate."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier
import sqlite3
import tempfile
import unittest
from billing_attempt_store_v1 import AttemptStore
from billing_entitlement_store_v2 import EntitlementStore, Snapshot, TABLE
from billing_plan_catalog_v1 import load_catalog, PlanError
from test_billing_attempt_store_v1 import SCHEMA
from test_billing_plan_catalog_v1 import ENV, A, B, session, items
from test_billing_entitlement_v2 import fixture, START

ENT_SCHEMA = f'''CREATE TABLE {TABLE} (
 account_id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL,
 generation INTEGER NOT NULL, started_epoch INTEGER NOT NULL,
 state TEXT NOT NULL, reason TEXT NOT NULL, finished_epoch INTEGER,
 invoice_id TEXT, paid_through INTEGER, expires_at INTEGER)'''


def evidence(f):
    return {k:v for k,v in f.items() if k not in ('reservation','principal_hmac','read_started','now')}


class EntitlementStoreTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'fixture.sqlite'
        self.now=START-60
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute(SCHEMA); conn.execute(ENT_SCHEMA); conn.commit()
        self.attempts=AttemptStore(self.tx); self.store=EntitlementStore(self.attempts)

    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as conn, conn:
            conn.create_function('fixture_clock',0,lambda:self.now)
            with closing(conn.cursor()) as cur: yield cur,'?','fixture_clock()'

    def prepare(self,code='weekly',account=A):
        r=self.attempts.reserve(load_catalog(ENV),code,account); a=r.attempt
        self.attempts.bind_open(a,session(a),items(a))
        f=fixture(code)
        f['session']['client_reference_id']=a.attempt_id
        self.attempts.bind_completed(a,f['session'],f['checkout_items'])
        self.now=START+100
        return f

    def snap(self,account=A):
        return self.store.snapshot(account,test_enabled=True,tester_allowed=True)

    def grant(self,f):
        t=self.store.begin(A)
        self.assertTrue(self.store.finish(t,**evidence(f)))
        self.assertTrue(self.snap().allowed)
        return t

    def test_weekly_persist_restart_and_expiry(self):
        f=self.prepare(); self.grant(f)
        self.store=EntitlementStore(AttemptStore(self.tx))
        s=self.snap(); self.assertEqual(s.expires_at,self.now+300)
        self.now=s.expires_at-1; self.assertTrue(self.snap().allowed)
        self.now+=1; self.assertFalse(self.snap().allowed)

    def test_monthly_paid_through_caps_expiry(self):
        f=self.prepare('monthly'); end=f['subscription']['current_period_end']; self.now=end-1
        self.grant(f); self.assertEqual(self.snap().expires_at,end)
        self.now=end; self.assertFalse(self.snap().allowed)

    def test_pending_invalidates_previous_grant(self):
        f=self.prepare(); self.grant(f)
        self.store.begin(A); self.assertEqual(self.snap(),Snapshot(False,'verification_pending'))

    def test_new_denial_cannot_be_overwritten_by_old_success(self):
        f=self.prepare(); old=self.store.begin(A); new=self.store.begin(A)
        self.assertGreater(new.generation,old.generation)
        bad={**f,'subscription':{**f['subscription'],'status':'canceled'}}
        self.assertTrue(self.store.finish(new,**evidence(bad)))
        self.assertFalse(self.store.finish(old,**evidence(f))); self.assertFalse(self.snap().allowed)

    def test_old_denial_cannot_overwrite_new_success(self):
        f=self.prepare(); old=self.store.begin(A); self.grant(f)
        self.assertFalse(self.store.fail(old)); self.assertTrue(self.snap().allowed)

    def test_ticket_single_use(self):
        f=self.prepare(); t=self.grant(f)
        self.assertFalse(self.store.finish(t,**evidence(f)))
        self.assertFalse(self.store.fail(t)); self.assertTrue(self.snap().allowed)

    def test_network_failure_does_not_restore_grant(self):
        f=self.prepare(); self.grant(f); t=self.store.begin(A)
        self.assertTrue(self.store.fail(t)); self.assertFalse(self.snap().allowed)
        self.assertFalse(self.store.finish(t,**evidence(f)))

    def test_slow_evidence_denied(self):
        f=self.prepare(); t=self.store.begin(A); self.now+=46
        self.assertTrue(self.store.finish(t,**evidence(f))); self.assertFalse(self.snap().allowed)

    def test_renewal_refreshes_paid_period(self):
        f=self.prepare(); self.grant(f); first=self.snap().paid_through
        renewed=fixture(renewal=True); renewed['session']['client_reference_id']=f['session']['client_reference_id']
        self.now=first+100; self.assertFalse(self.snap().allowed)
        self.grant(renewed); self.assertGreater(self.snap().paid_through,first)

    def test_refund_revokes(self):
        f=self.prepare(); self.grant(f); f['charge']['amount_refunded']=1
        self.assertTrue(self.store.finish(self.store.begin(A),**evidence(f)))
        self.assertFalse(self.snap().allowed)

    def test_missing_and_unbound_account(self):
        self.assertFalse(self.snap().allowed)
        with self.assertRaises(PlanError): self.store.begin(A)
        self.attempts.reserve(load_catalog(ENV),'weekly',A)
        with self.assertRaises(PlanError): self.store.begin(A)
        self.assertFalse(self.snap().allowed)

    def test_account_and_feature_isolation(self):
        f=self.prepare(); self.grant(f)
        self.assertFalse(self.snap(B).allowed)
        self.assertFalse(self.store.snapshot(A,test_enabled=True,tester_allowed=False).allowed)
        self.assertFalse(self.store.snapshot(A,test_enabled=False,tester_allowed=True).allowed)
        self.assertFalse(self.snap('guest').allowed)

    def test_forged_attempt_rejected(self):
        f=self.prepare(); t=self.store.begin(A)
        with self.assertRaises(PlanError): self.store.finish(replace(t,attempt_id='wrong'),**evidence(f))
        self.assertFalse(self.snap().allowed)

    def test_db_failure_no_cached_fallback(self):
        f=self.prepare(); self.grant(f)
        @contextmanager
        def broken():
            raise RuntimeError('private database details'); yield
        self.store=EntitlementStore(AttemptStore(broken))
        self.assertEqual(self.snap(),Snapshot(False,'verification_unavailable'))

    def test_clock_backwards_denied(self):
        f=self.prepare(); self.grant(f); self.now-=1
        self.assertFalse(self.snap().allowed)
        with self.assertRaises(PlanError): self.store.begin(A)

    def test_concurrent_generations_are_unique(self):
        f=self.prepare(); barrier=Barrier(8)
        def start(_):
            barrier.wait(timeout=3); return self.store.begin(A)
        with ThreadPoolExecutor(max_workers=8) as pool: tickets=list(pool.map(start,range(8)))
        self.assertEqual(sorted(t.generation for t in tickets),list(range(1,9)))
        latest=max(tickets,key=lambda t:t.generation)
        for t in tickets:
            if t!=latest: self.assertFalse(self.store.finish(t,**evidence(f)))
        self.assertTrue(self.store.finish(latest,**evidence(f))); self.assertTrue(self.snap().allowed)

    def test_concurrent_finish_only_once(self):
        f=self.prepare(); ticket=self.store.begin(A); barrier=Barrier(2)
        def finish(_):
            barrier.wait(timeout=3); return self.store.finish(ticket,**evidence(f))
        with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(finish,range(2)))
        self.assertEqual(sorted(results),[False,True]); self.assertTrue(self.snap().allowed)

    def test_failed_flags_never_grant(self):
        f=self.prepare(); t=self.store.begin(A); f['test_enabled']=False
        self.assertTrue(self.store.finish(t,**evidence(f))); self.assertFalse(self.snap().allowed)

if __name__=='__main__': unittest.main()
