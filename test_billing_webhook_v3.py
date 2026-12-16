"""Offline queue and worker tests. SDK check is separately opt-in via installation."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch
from uuid import uuid4
import hashlib
import hmac
import importlib.util
import io
import json
import sqlite3
import tempfile
import time
import unittest
from billing_webhook_v3 import (Inbox, Signal, receive, make_wsgi, process_one, TABLE,
    LEASE_SECONDS, MAX_ATTEMPTS, MAX_BODY, sdk_verify)
from billing_entitlement_store_v2 import EntitlementStore
from billing_attempt_store_v1 import AttemptStore
from billing_plan_catalog_v1 import PlanError, load_catalog
from test_billing_attempt_store_v1 import SCHEMA
from test_billing_entitlement_store_v2 import ENT_SCHEMA, evidence
from test_billing_plan_catalog_v1 import ENV, A, B, session, items
from test_billing_entitlement_v2 import fixture, START

EVENT_SCHEMA=f'''CREATE TABLE {TABLE} (event_id TEXT PRIMARY KEY,event_type TEXT NOT NULL,object_id TEXT NOT NULL,
 received_epoch INTEGER NOT NULL,next_epoch INTEGER NOT NULL,state TEXT NOT NULL,attempts INTEGER NOT NULL,
 lease_token TEXT,lease_until INTEGER,last_error TEXT)'''
SECRET='whsec_fixture'; ACCOUNT='acct_fixture'
SIG=Signal('evt_fixture','invoice.paid','in_fixture')

def event():
    return dict(id=SIG.event_id,object='event',type=SIG.event_type,livemode=False,api_version='2024-06-20',
        data={'object':{'id':SIG.object_id,'object':'invoice','livemode':False,'email':'private@example.invalid'}})

class WebhookTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'fixture.sqlite'; self.now=START-60
        with closing(sqlite3.connect(self.path)) as conn:
            for schema in (SCHEMA,ENT_SCHEMA,EVENT_SCHEMA): conn.execute(schema)
            conn.commit()
        self.inbox=Inbox(self.tx); self.attempts=AttemptStore(self.tx); self.store=EntitlementStore(self.attempts)
    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as conn,conn:
            conn.create_function('fixture_clock',0,lambda:self.now)
            with closing(conn.cursor()) as cur: yield cur,'?','fixture_clock()'
    def row(self):
        with self.tx() as (cur,p,_): return cur.execute(f'SELECT * FROM {TABLE} WHERE event_id={p}',(SIG.event_id,)).fetchone()
    def receive(self, e=None, **kw):
        args=dict(secret=SECRET,account=ACCOUNT,inbox=self.inbox,enabled=True,verify=Mock(return_value=event() if e is None else e))
        args.update(kw); return receive(b'raw body','signature',**args)
    def prepare(self):
        r=self.attempts.reserve(load_catalog(ENV),'weekly',A); a=r.attempt
        self.attempts.bind_open(a,session(a),items(a)); f=fixture()
        f['session']['client_reference_id']=a.attempt_id
        self.attempts.bind_completed(a,f['session'],f['checkout_items']); self.now=START+100
        self.inbox.accept(SIG)
        return f
    def work(self,f,**kw):
        ev=evidence(f); ev.pop('test_enabled'); ev.pop('tester_allowed')
        args=dict(resolve=lambda _:A,read=lambda _:ev,allowed=lambda a:a==A,enabled=True)
        args.update(kw); return process_one(self.inbox,self.store,**args)
    def snap(self): return self.store.snapshot(A,test_enabled=True,tester_allowed=True)
    def test_accept_after_commit_and_no_raw_payload(self):
        verify=Mock(return_value=event()); self.assertEqual(self.receive(verify=verify),204)
        verify.assert_called_once_with(b'raw body','signature',SECRET)
        self.assertNotIn('private@example.invalid',repr(self.row()))
        self.assertEqual(self.row()[5],'queued')
    def test_disabled_and_invalid_config(self):
        v=Mock(); self.assertEqual(self.receive(enabled=False,verify=v),503)
        self.assertEqual(self.receive(secret='bad',verify=v),503); v.assert_not_called(); self.assertIsNone(self.row())
    def test_signature_failure(self):
        self.assertEqual(self.receive(verify=Mock(side_effect=ValueError('private'))),400); self.assertIsNone(self.row())
    def test_bad_envelope(self):
        for fields in ({'livemode':True},{'livemode':None},{'account':'acct_other'},{'api_version':'wrong'},{'id':'bad'},{'object':'invoice'}):
            with self.subTest(fields=fields): self.assertEqual(self.receive({**event(),**fields}),400)
        self.assertIsNone(self.row())
    def test_bad_object_and_live_checkout(self):
        for e in ({**event(),'data':{'object':{'id':'in_x','object':'invoice','livemode':True}}},
                  {**event(),'type':'checkout.session.completed','data':{'object':{'id':'cs_live_x','object':'checkout.session','livemode':False}}}):
            self.assertEqual(self.receive(e),400)
        self.assertIsNone(self.row())
    def test_ignored_event(self):
        self.assertEqual(self.receive({**event(),'type':'unrelated.created'}),204); self.assertIsNone(self.row())
    def test_db_failure_503(self):
        self.assertEqual(self.receive(inbox=Mock(accept=Mock(side_effect=RuntimeError('secret')))),503)
    def test_duplicate_after_done_does_not_reopen(self):
        self.assertEqual(self.receive(),204); c=self.inbox.claim(); self.assertTrue(self.inbox.settle(c,success=True))
        self.assertEqual(self.receive(),204); self.assertIsNone(self.inbox.claim()); self.assertEqual(self.row()[5],'done')
    def test_conflicting_duplicate_rejected(self):
        self.inbox.accept(SIG)
        with self.assertRaises(PlanError): self.inbox.accept(Signal(SIG.event_id,'invoice.paid','in_other'))
    def test_concurrent_duplicate_and_claim(self):
        barrier=Barrier(8)
        def fn(_): barrier.wait(timeout=4); self.inbox.accept(SIG); return self.inbox.claim()
        with ThreadPoolExecutor(max_workers=8) as pool: claims=list(pool.map(fn,range(8)))
        self.assertEqual(sum(c is not None for c in claims),1); self.assertEqual(self.row()[6],1)
    def test_retry_delay_and_limit(self):
        self.inbox.accept(SIG)
        for i in range(1,MAX_ATTEMPTS+1):
            c=self.inbox.claim(); self.assertEqual(c.attempts,i); self.assertTrue(self.inbox.settle(c,success=False))
            self.assertIsNone(self.inbox.claim()); self.now+=min(1800,15*2**(i-1))
        self.assertEqual(self.row()[5],'dead'); self.assertIsNone(self.inbox.claim())
    def test_crash_recovery_and_stale_ack(self):
        self.inbox.accept(SIG); old=self.inbox.claim(); self.now+=LEASE_SECONDS
        new=self.inbox.claim(); self.assertNotEqual(old.token,new.token)
        self.assertFalse(self.inbox.settle(old,success=True)); self.assertFalse(self.inbox.current(old))
        self.assertTrue(self.inbox.settle(new,success=True)); self.assertEqual(self.row()[5],'done')
    def test_expired_last_lease_dead(self):
        self.inbox.accept(SIG)
        for _ in range(MAX_ATTEMPTS): self.assertIsNotNone(self.inbox.claim()); self.now+=LEASE_SECONDS
        self.assertIsNone(self.inbox.claim()); self.assertEqual(self.row()[5],'dead')
    def test_wsgi_rejects_bad_request(self):
        app=make_wsgi(secret=SECRET,account=ACCOUNT,inbox=self.inbox,enabled=True)
        for method,path,length,body,expected in [('GET','/stripe/v2-test','1',b'x','404'),('POST','/x','1',b'x','404'),
                ('POST','/stripe/v2-test',str(MAX_BODY+1),b'x','400'),('POST','/stripe/v2-test','2',b'x','400'),
                ('POST','/stripe/v2-test','bad',b'x','400')]:
            respond=Mock(); self.assertEqual(app(dict(REQUEST_METHOD=method,PATH_INFO=path,CONTENT_LENGTH=length,**{'wsgi.input':io.BytesIO(body)}),respond),[b''])
            self.assertTrue(respond.call_args.args[0].startswith(expected))
    def test_wsgi_sdk_adapter_receives_exact_body(self):
        import sys
        sdk=Mock(); sdk.Webhook.construct_event.return_value=event()
        app=make_wsgi(secret=SECRET,account=ACCOUNT,inbox=self.inbox,enabled=True)
        respond=Mock(); raw=b'{  "example": true }'
        with patch.dict(sys.modules,{'stripe':sdk}):
            app(dict(REQUEST_METHOD='POST',PATH_INFO='/stripe/v2-test',CONTENT_LENGTH=str(len(raw)),
                HTTP_STRIPE_SIGNATURE='header',**{'wsgi.input':io.BytesIO(raw)}),respond)
        sdk.Webhook.construct_event.assert_called_once_with(raw,'header',SECRET,tolerance=300)
        self.assertTrue(respond.call_args.args[0].startswith('204')); self.assertEqual(self.row()[5],'queued')
    def test_worker_unavailable_and_dead(self):
        f=self.prepare()
        with patch.object(self.inbox,'claim',side_effect=OSError('private')):
            self.assertEqual(self.work(f),'unavailable')
        for i in range(1,MAX_ATTEMPTS+1):
            self.assertEqual(self.work(f,resolve=lambda _:None),'dead' if i==MAX_ATTEMPTS else 'retry')
            self.now+=min(1800,15*2**(i-1))
        self.assertEqual(self.row()[5],'dead')
    def test_worker_grant_only_after_canonical_read(self):
        f=self.prepare(); self.assertFalse(self.snap().allowed)
        ev=evidence(f); ev.pop('test_enabled'); ev.pop('tester_allowed')
        def read(a): self.assertEqual(a,A); self.assertFalse(self.snap().allowed); return ev
        self.assertEqual(self.work(f,read=read),'processed'); self.assertTrue(self.snap().allowed)
        self.assertEqual(self.work(f),'idle')
    def test_old_event_requires_fresh_read_and_denies_canceled(self):
        f=self.prepare(); self.assertEqual(self.work(f),'processed'); self.assertTrue(self.snap().allowed)
        self.inbox.accept(Signal('evt_old','invoice.paid','in_old'))
        f['subscription']['status']='canceled'
        self.assertEqual(self.work(f),'processed'); self.assertFalse(self.snap().allowed)
    def test_transport_failure_denies_and_retries(self):
        f=self.prepare(); self.assertEqual(self.work(f),'processed'); self.assertTrue(self.snap().allowed)
        self.inbox.accept(Signal('evt_next','invoice.payment_failed','in_fixture'))
        self.assertEqual(self.work(f,read=Mock(side_effect=OSError('secret'))),'retry'); self.assertFalse(self.snap().allowed)
        self.now+=15; self.assertEqual(self.work(f),'processed'); self.assertTrue(self.snap().allowed)
    def test_unknown_account_and_disabled_do_not_grant(self):
        f=self.prepare(); self.assertEqual(self.work(f,enabled=False),'disabled')
        self.assertEqual(self.work(f,resolve=lambda _:B),'retry'); self.assertFalse(self.snap().allowed)
    def test_lease_lost_during_read_no_grant(self):
        f=self.prepare(); ev=evidence(f); ev.pop('test_enabled'); ev.pop('tester_allowed')
        def read(_): self.now+=LEASE_SECONDS; return ev
        self.assertEqual(self.work(f,read=read),'lease_lost'); self.assertFalse(self.snap().allowed)
    def test_untrusted_fields_in_reader_rejected(self):
        f=self.prepare(); self.assertEqual(self.work(f,read=lambda _:evidence(f)),'retry'); self.assertFalse(self.snap().allowed)
    @unittest.skipUnless(importlib.util.find_spec('stripe'), 'Stripe SDK not installed')
    def test_real_sdk_signature_offline(self):
        raw=json.dumps(event()).encode(); ts=int(time.time())
        signature=hmac.new(SECRET.encode(),str(ts).encode()+b'.'+raw,hashlib.sha256).hexdigest()
        kw=dict(secret=SECRET,account=ACCOUNT,inbox=self.inbox,enabled=True)
        self.assertEqual(receive(raw,f't={ts},v1={signature}',**kw),204)
        self.assertEqual(receive(raw+b' ',f't={ts},v1={signature}',**kw),400)
        ts-=301; signature=hmac.new(SECRET.encode(),str(ts).encode()+b'.'+raw,hashlib.sha256).hexdigest()
        self.assertEqual(receive(raw,f't={ts},v1={signature}',**kw),400)

if __name__=='__main__': unittest.main()
