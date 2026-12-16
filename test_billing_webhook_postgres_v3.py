"""Opt-in PostgreSQL acceptance: disposable, pre-migrated TEST database only.
Use fresh isolated DB with no other queued events/workers. No delete or remote calls.
"""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from billing_attempt_store_v1 import postgres_store
from billing_webhook_v3 import Inbox, Signal, TABLE

@unittest.skipUnless(os.environ.get('HOOPZARO_BILLING_V2_DISPOSABLE_QA')=='true'
    and os.environ.get('HOOPZARO_BILLING_V2_QA_DATABASE_URL'), 'disposable PostgreSQL QA not configured')
class WebhookPostgresAcceptance(unittest.TestCase):
    def setUp(self):
        self.attempts=postgres_store(os.environ['HOOPZARO_BILLING_V2_QA_DATABASE_URL'])
        self.inbox=Inbox(self.attempts.transaction)
        self.signal=Signal('evt_'+uuid4().hex,'invoice.paid','in_'+uuid4().hex)
        with self.attempts.transaction() as (cur,p,_):
            cur.execute(f"SELECT count(*) FROM {TABLE} WHERE state IN ('queued','leased')")
            self.assertEqual(cur.fetchone()[0],0,'use isolated DB without unfinished events')
    def test_concurrent_dedup_and_claim(self):
        barrier=Barrier(4)
        def accept(_):
            barrier.wait(timeout=5); self.inbox.accept(self.signal); return self.inbox.claim()
        with ThreadPoolExecutor(max_workers=4) as pool:
            claims=[c for c in pool.map(accept,range(4)) if c]
        self.assertEqual(len(claims),1); self.assertEqual(claims[0].signal,self.signal)
        self.assertTrue(self.inbox.settle(claims[0],success=True))
        self.inbox.accept(self.signal); self.assertIsNone(self.inbox.claim())
    def test_privileges_and_persistence(self):
        self.inbox.accept(self.signal)
        c=Inbox(self.attempts.transaction).claim(); self.assertEqual(c.signal,self.signal)
        self.assertTrue(self.inbox.settle(c,success=True)); self.assertFalse(self.inbox.settle(c,success=True))
        with self.attempts.transaction() as (cur,p,_):
            cur.execute(f'''SELECT has_table_privilege(current_user,'public.{TABLE}','DELETE'),
                has_table_privilege(current_user,'public.{TABLE}','TRUNCATE'),
                has_column_privilege(current_user,'public.{TABLE}','event_id','UPDATE'),
                has_column_privilege(current_user,'public.{TABLE}','object_id','UPDATE')''')
            self.assertEqual(cur.fetchone(),(False,False,False,False))

if __name__=='__main__': unittest.main()
