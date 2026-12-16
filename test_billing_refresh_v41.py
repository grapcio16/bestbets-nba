"""Offline polling regression, using V4 fake Stripe and local SQLite only."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from billing_refresh_v41 import RefreshQueue, tick, TABLE as REFRESH, LEASE
from billing_plan_catalog_v1 import PlanError
from billing_webhook_v3 import TABLE as EVENTS, Signal
from test_billing_stripe_transport_v4 import ServiceTests, ACCOUNT, A, B, START

SCHEMA=f'''CREATE TABLE {REFRESH}(account_id TEXT PRIMARY KEY, next_epoch INTEGER NOT NULL,
 failures INTEGER NOT NULL, lease_token TEXT, lease_until INTEGER, last_epoch INTEGER,last_outcome TEXT)'''

class RefreshTests(unittest.TestCase):
    # Reuse fixture setup/helpers without inheriting its test methods.
    fixture_setup=ServiceTests.setUp
    tx=ServiceTests.tx
    complete=ServiceTests.complete
    snap=ServiceTests.snap
    def setUp(self):
        self.fixture_setup()
        self.inbox.transaction=self.attempts.transaction
        with self.tx() as (cur,p,clock): cur.execute(SCHEMA)
        self.queue=RefreshQueue(self.attempts)
    def run_tick(self,**kwargs):
        return tick(self.service,self.ent,self.inbox,self.queue,(A,),enabled=True,**kwargs)
    def paid_without_event(self,plan='weekly'):
        self.service.start(A,plan)
        a=self.attempts.reserve(self.catalog,plan,A).attempt
        f=self.api.complete(a); self.now=START+100
        return f
    def test_recover_weekly_missing_webhook(self):
        self.paid_without_event(); self.assertFalse(self.snap().allowed)
        r=self.run_tick(); self.assertEqual(r['counts']['checked'],1); self.assertTrue(self.snap().allowed)
        self.assertEqual(self.api.posts,1)
    def test_recover_monthly_missing_webhook(self):
        self.paid_without_event('monthly'); self.run_tick(); self.assertTrue(self.snap().allowed)
    def test_open_checkout_waits_no_new_post(self):
        self.service.start(A,'weekly'); r=self.run_tick()
        self.assertEqual(r['counts']['waiting'],1); self.assertEqual(self.api.posts,1); self.assertFalse(self.snap().allowed)
        self.assertEqual(self.run_tick()['counts']['waiting'],0)
    def test_expired_checkout_no_auto_retry(self):
        self.service.start(A,'weekly'); self.api.objects['checkout/sessions','cs_test_fixture']['status']='expired'
        self.assertEqual(self.run_tick()['counts']['waiting'],1); self.assertEqual(self.api.posts,1)
    def test_refresh_before_expiry_without_webhook(self):
        self.paid_without_event(); self.run_tick(); before=self.snap().expires_at
        self.now+=120; self.assertEqual(self.run_tick()['counts']['checked'],1)
        self.assertGreater(self.snap().expires_at,before)
    def test_cancellation_without_webhook(self):
        f=self.paid_without_event(); self.run_tick(); f['subscription']['status']='canceled'; self.now+=120
        self.assertEqual(self.run_tick()['counts']['checked'],1); self.assertFalse(self.snap().allowed)
    def test_failed_transport_denies_and_retries(self):
        self.paid_without_event(); self.run_tick(); self.now+=120; self.api.wrong=True
        r=self.run_tick(); self.assertEqual(r['counts']['error'],1); self.assertFalse(self.snap().allowed)
        self.assertTrue(r['health']['attention_required']); self.assertEqual(r['health']['poll_failures'],1)
        self.api.wrong=False; self.now+=29; self.assertEqual(self.run_tick()['counts']['checked'],0)
        self.now+=1; self.assertEqual(self.run_tick()['counts']['checked'],1); self.assertTrue(self.snap().allowed)
    def test_backoff_cap(self):
        self.paid_without_event(); self.api.wrong=True
        for delay in [30,60,120,240,240,240,240,240,240]:
            self.assertEqual(self.run_tick()['counts']['error'],1)
            with self.tx() as (cur,p,clock):
                self.assertEqual(cur.execute(f'SELECT next_epoch FROM {REFRESH}').fetchone()[0],self.now+delay)
            self.now+=delay
    def test_claim_concurrent(self):
        self.paid_without_event()
        with ThreadPoolExecutor(max_workers=8) as pool:
            claims=[c for c in pool.map(lambda _: self.queue.claim(ACCOUNT,(A,)),range(8)) if c]
        self.assertEqual(len(claims),1); self.assertTrue(self.queue.finish(claims[0],'checked'))
    def test_expired_lease_recovery_and_fence(self):
        self.paid_without_event(); c=self.queue.claim(ACCOUNT,(A,)); self.now+=LEASE
        d=self.queue.claim(ACCOUNT,(A,)); self.assertNotEqual(c.token,d.token)
        self.assertFalse(self.queue.finish(c,'checked')); self.assertTrue(self.queue.finish(d,'error'))
    def test_scope_and_disabled(self):
        self.paid_without_event(); self.assertIsNone(self.queue.claim('acct_other',(A,)))
        self.assertIsNone(self.queue.claim(ACCOUNT,(B,)))
        with self.assertRaises(PlanError): tick(self.service,self.ent,self.inbox,self.queue,(A,))
        with self.assertRaises(PlanError): self.queue.claim(ACCOUNT,(A,A))
    def test_revoked_tester_no_read(self):
        self.paid_without_event(); self.allowed.clear()
        with patch.object(self.api,'get',side_effect=AssertionError('unexpected read')) as get:
            self.assertEqual(self.run_tick()['counts']['error'],1); get.assert_not_called()
    def test_health_stale_and_dead(self):
        self.paid_without_event(); self.run_tick(); self.now+=301
        s=Signal('evt_dead','invoice.paid','in_fixture'); self.inbox.accept(s)
        with self.tx() as (cur,p,clock): cur.execute(f"UPDATE {EVENTS} SET state='dead',attempts=8")
        health=self.queue.health(ACCOUNT); self.assertEqual(health['dead_events'],1)
        self.assertEqual(health['stale_or_failed_verifications'],1); self.assertTrue(health['attention_required'])
        self.assertNotIn(A,str(health)); self.assertNotIn('evt_dead',str(health))
    def test_event_and_poll_same_tick(self):
        f=self.paid_without_event(); self.inbox.accept(self.api.signal('checkout.session.completed',f['session']))
        r=self.run_tick(); self.assertEqual(r['counts']['checked'],1); self.assertEqual(r['counts']['event_processed'],1)
        self.assertTrue(self.snap().allowed)
    def test_budget_and_event_bound(self):
        self.paid_without_event(); vals=iter([0,41,41,41]); r=self.run_tick(clock=lambda:next(vals))
        self.assertTrue(r['budget_reached']); self.assertEqual(r['counts']['checked'],0)
        with self.assertRaises(PlanError): self.run_tick(max_events=11)
    def test_no_checkout_no_work(self):
        self.attempts.reserve(self.catalog,'weekly',A); self.assertEqual(self.run_tick()['counts']['checked'],0)
        self.assertEqual(self.api.posts,0)
    def test_health_overdue_and_long_unbound(self):
        self.service.start(A,'weekly'); self.run_tick(); self.now+=3601
        health=self.queue.health(ACCOUNT); self.assertEqual(health['overdue_polls'],1)
        self.assertEqual(health['long_unbound_checkouts'],1); self.assertTrue(health['attention_required'])
        self.queue.claim(ACCOUNT,(A,)); self.now+=LEASE
        self.assertEqual(self.queue.health(ACCOUNT)['expired_poll_leases'],1)
    def test_write_enabled_transport_rejected(self):
        self.api.allow_create=True
        with self.assertRaises(PlanError): self.run_tick()
    def test_snapshot_denies_when_scheduler_stops(self):
        self.paid_without_event(); self.run_tick(); self.now+=300; self.assertFalse(self.snap().allowed)

# Do not expose imported TestCase for discovery.
del ServiceTests
