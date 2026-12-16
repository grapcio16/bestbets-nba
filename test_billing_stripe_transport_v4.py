"""Offline integration of V1–V4 with fake Stripe, no network or credentials."""
from contextlib import contextmanager, closing
from pathlib import Path
import tempfile, sqlite3, unittest, json, io
from unittest.mock import patch, MagicMock
from billing_stripe_transport_v4 import (StripeTestTransport, BillingService, hosted_url,
    TransportError, CREATE_VERSION, RETURN_URL, MAX_RESPONSE)
from billing_plan_catalog_v1 import load_catalog, PlanError, idempotency_key
from billing_attempt_store_v1 import AttemptStore, TABLE
from billing_entitlement_store_v2 import EntitlementStore
from billing_webhook_v3 import Inbox, Signal
from test_billing_attempt_store_v1 import SCHEMA
from test_billing_entitlement_store_v2 import ENT_SCHEMA
from test_billing_webhook_v3 import EVENT_SCHEMA
from test_billing_plan_catalog_v1 import A,B,ENV,price,session,items
from test_billing_entitlement_v2 import fixture, START

ACCOUNT='acct_fixture'; KEY='rk_test_abcdefghijklm'
class FakeStripe:
    def __init__(self):
        self.account=ACCOUNT; self.objects={}; self.keys=[]; self.posts=0; self.lost=False; self.wrong=False
    def verify_account(self):
        if self.wrong: raise PlanError('stripe_account_mismatch')
        return self.account
    def create(self,a):
        self.keys.append(idempotency_key(a))
        if ('checkout/sessions','cs_test_fixture') not in self.objects:
            self.posts+=1
            self.objects['checkout/sessions','cs_test_fixture']={**session(a),'object':'checkout.session','url':'https://checkout.stripe.com/c/pay/cs_test_fixture#opaque'}
            self.line=items(a)
        if self.lost: self.lost=False; raise TransportError('lost_response')
        return self.objects['checkout/sessions','cs_test_fixture']
    def get(self,kind,oid): return self.objects[kind,oid]
    def items(self,sid): return self.line
    def complete(self,a):
        f=fixture(a.configured.plan.code); f['session']['client_reference_id']=a.attempt_id
        for key,kind in [('session','checkout/sessions'),('subscription','subscriptions'),('invoice','invoices'),('payment_intent','payment_intents'),('charge','charges')]:
            self.objects[kind,f[key]['id']]=f[key]
        self.line=f['checkout_items']; return f
    def signal(self,kind,obj):
        sig=Signal('evt_fixture',kind,obj['id']); self.objects['events',sig.event_id]=dict(type=kind,api_version='2024-06-20',data={'object':obj}); return sig

class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.path=Path(tmp.name)/'test.sqlite'; self.now=START-60
        with closing(sqlite3.connect(self.path)) as conn:
            for schema in (SCHEMA,ENT_SCHEMA,EVENT_SCHEMA): conn.execute(schema)
            conn.execute(f'ALTER TABLE {TABLE} ADD COLUMN stripe_account_id TEXT'); conn.commit()
        self.attempts=AttemptStore(self.tx); self.ent=EntitlementStore(self.attempts); self.inbox=Inbox(self.tx)
        self.api=FakeStripe(); self.catalog=load_catalog(ENV); self.allowed={A}; self.service=BillingService(self.attempts,self.api,self.catalog,lambda a:a in self.allowed,enabled=True)
    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as conn,conn:
            conn.create_function('fixture_clock',0,lambda:self.now)
            with closing(conn.cursor()) as cur: yield cur,'?','fixture_clock()'
    def complete(self,code='weekly'):
        self.service.start(A,code); a=self.attempts.reserve(self.catalog,code,A).attempt; f=self.api.complete(a); self.now=START+100
        sig=self.api.signal('checkout.session.completed',f['session']); self.inbox.accept(sig)
        self.assertEqual(self.service.process(self.inbox,self.ent),'processed'); self.assertTrue(self.snap().allowed); return f
    def snap(self): return self.ent.snapshot(A,test_enabled=True,tester_allowed=True)
    def test_weekly_full_flow(self): self.complete()
    def test_monthly_full_flow(self): self.complete('monthly')
    def test_lost_post_same_key(self):
        self.api.lost=True
        with self.assertRaises(TransportError): self.service.start(A,'weekly')
        self.assertIn('checkout.stripe.com',self.service.start(A,'weekly')); self.assertEqual(self.api.posts,1); self.assertEqual(len(set(self.api.keys)),1)
    def test_reuse_bound_no_post(self):
        first=self.service.start(A,'weekly'); self.assertEqual(first,self.service.start(A,'weekly')); self.assertEqual(len(self.api.keys),1)
    def test_other_plan_refused(self):
        self.service.start(A,'weekly')
        with self.assertRaises(PlanError): self.service.start(A,'monthly')
        self.assertEqual(self.api.posts,1)
    def test_changed_stripe_account_refused(self):
        self.api.lost=True
        with self.assertRaises(TransportError): self.service.start(A,'weekly')
        self.api.account='acct_other'
        with self.assertRaisesRegex(PlanError,'stripe_account_binding_mismatch'): self.service.start(A,'weekly')
        self.assertEqual(len(self.api.keys),1)
    def test_denied_tester_no_post(self):
        with self.assertRaises(PlanError): self.service.start(B,'weekly')
        self.assertEqual(self.api.posts,0)
    def test_wrong_account_no_post(self):
        self.api.wrong=True
        with self.assertRaises(PlanError): self.service.start(A,'weekly')
        self.assertEqual(self.api.posts,0)
    def test_mismatched_event_retry(self):
        f=self.complete(); sig=Signal('evt_other','invoice.paid',f['invoice']['id']); self.api.objects['events','evt_other']={'type':'invoice.payment_failed'}; self.inbox.accept(sig)
        self.assertEqual(self.service.process(self.inbox,self.ent),'retry')
    def test_cancellation_recheck(self):
        f=self.complete(); f['subscription']['status']='canceled'; sig=Signal('evt_cancel','customer.subscription.deleted',f['subscription']['id']); self.api.objects['events','evt_cancel']=dict(type=sig.event_type,api_version='2024-06-20',data={'object':f['subscription']}); self.inbox.accept(sig)
        self.assertEqual(self.service.process(self.inbox,self.ent),'processed'); self.assertFalse(self.snap().allowed)
    def test_refund_recheck(self):
        f=self.complete(); f['charge']['refunded']=True; sig=Signal('evt_refund','charge.refunded',f['charge']['id']); self.api.objects['events','evt_refund']=dict(type=sig.event_type,api_version='2024-06-20',data={'object':f['charge']}); self.inbox.accept(sig)
        self.assertEqual(self.service.process(self.inbox,self.ent),'processed'); self.assertFalse(self.snap().allowed)
    def test_refresh_renewal(self):
        f=self.complete(); a=self.attempts.reserve(self.catalog,'weekly',A).attempt
        fresh=fixture('weekly',renewal=True); fresh['session']['client_reference_id']=a.attempt_id
        for key,kind in [('session','checkout/sessions'),('subscription','subscriptions'),('invoice','invoices'),('payment_intent','payment_intents'),('charge','charges')]:
            self.api.objects[kind,fresh[key]['id']]=fresh[key]
        self.now=fresh['now']; self.assertTrue(self.service.refresh(A,self.ent)); self.assertTrue(self.snap().allowed)
        self.assertEqual(self.snap().paid_through,fresh['subscription']['current_period_end'])
    def test_refresh_unpaid(self):
        f=self.complete(); f['invoice']['paid']=False
        self.assertTrue(self.service.refresh(A,self.ent)); self.assertFalse(self.snap().allowed)
    def test_refresh_transport_failure_revokes_snapshot(self):
        self.complete(); self.api.wrong=True
        self.assertFalse(self.service.refresh(A,self.ent)); self.assertFalse(self.snap().allowed)
    def test_revoked_tester_no_refresh(self):
        self.complete(); self.allowed.clear()
        with self.assertRaises(PlanError): self.service.refresh(A,self.ent)
        self.assertFalse(self.ent.snapshot(A,test_enabled=True,tester_allowed=False).allowed)
    def test_dispute_recheck(self):
        f=self.complete(); f['charge']['disputed']=True
        dp=dict(object='dispute',id='dp_fixture',livemode=False,charge=f['charge']['id'])
        self.api.objects['disputes','dp_fixture']=dp
        sig=Signal('evt_dispute','charge.dispute.created','dp_fixture'); self.api.objects['events',sig.event_id]=dict(type=sig.event_type,api_version='2024-06-20',data={'object':dp}); self.inbox.accept(sig)
        self.assertEqual(self.service.process(self.inbox,self.ent),'processed'); self.assertFalse(self.snap().allowed)
    def test_missing_binding_no_auto_adoption(self):
        a=self.attempts.reserve(self.catalog,'weekly',A).attempt; self.attempts.bind_open(a,session(a),items(a))
        with self.assertRaises(PlanError): self.service.start(A,'weekly')
    def test_expired_retry_no_post(self):
        self.api.lost=True
        with self.assertRaises(TransportError): self.service.start(A,'weekly')
        self.now+=3600
        with self.assertRaisesRegex(PlanError,'retry_window_closed'): self.service.start(A,'weekly')
        self.assertEqual(len(self.api.keys),1)

class TransportTests(unittest.TestCase):
    def test_reject_live_and_disabled(self):
        for key,enabled in [('rk_live_abcdefghijklm',True),(KEY,False),('sk_test_abcdefghijklm',True)]:
            with self.assertRaises(PlanError): StripeTestTransport(key,ACCOUNT,enabled=enabled)
    def test_read_only_no_post(self):
        api=StripeTestTransport(KEY,ACCOUNT,enabled=True)
        with self.assertRaises(PlanError): api._request('/v1/checkout/sessions',{},'hz-billing-v2-test-'+'a'*36)
    def test_hosted_url(self):
        s={'id':'cs_test_fixture','url':'https://checkout.stripe.com/c/pay/cs_test_fixture#opaque'}; self.assertEqual(hosted_url(s),s['url'])
        for url in ('https://evil.example/c/pay/cs_test_fixture','https://checkout.stripe.com@evil.example/c/pay/cs_test_fixture','https://checkout.stripe.com/c/pay/cs_test_other','http://checkout.stripe.com/c/pay/cs_test_fixture'):
            with self.assertRaises(PlanError): hosted_url({**s,'url':url})
    def test_http_request_headers_and_origin(self):
        api=StripeTestTransport(KEY,ACCOUNT,enabled=True,allow_create=True)
        with patch.object(api._opener,'open') as op:
            op.return_value.__enter__.return_value.read.return_value=b'{"object":"account","id":"acct_fixture"}'
            self.assertEqual(api.verify_account(),ACCOUNT); req=op.call_args.args[0]; self.assertEqual(req.full_url,'https://api.stripe.com/v1/account'); self.assertEqual(req.get_header('Stripe-version'),'2024-06-20'); self.assertEqual(op.call_args.kwargs['timeout'],4)
    def test_wrong_object_live_response(self):
        api=StripeTestTransport(KEY,ACCOUNT,enabled=True)
        with patch.object(api,'_request',return_value={'object':'price','id':'price_fixture','livemode':True}):
            with self.assertRaises(PlanError): api.get('prices','price_fixture')
    def test_sanitized_network_error(self):
        api=StripeTestTransport(KEY,ACCOUNT,enabled=True)
        with patch.object(api._opener,'open',side_effect=RuntimeError('sensitive fixture')):
            with self.assertRaisesRegex(TransportError,'^stripe_test_request_failed$'): api.verify_account()
    def test_create_params_and_idempotency(self):
        from billing_plan_catalog_v1 import select_attempt
        from test_billing_plan_catalog_v1 import U
        api=StripeTestTransport(KEY,ACCOUNT,enabled=True,allow_create=True); a=select_attempt(load_catalog(ENV),'monthly',A,U)
        with patch.object(api,'verify_account'),patch.object(api,'get',return_value=price(a.configured)),patch.object(api,'_request',return_value={**session(a),'object':'checkout.session'}) as req:
            api.create(a); path,params,key=req.call_args.args; self.assertEqual(path,'/v1/checkout/sessions'); self.assertEqual(params['line_items[0][price]'],'price_monthly'); self.assertEqual(params['success_url'],RETURN_URL); self.assertEqual(key,idempotency_key(a)); self.assertEqual(params['adaptive_pricing[enabled]'],'false')
