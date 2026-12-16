"""Isolated Stripe TEST transport and V1–V3 orchestration. No public grants.
Only trusted server callers may supply the tester HMAC. No entrypoint or live key.
"""
import base64
import json
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from billing_plan_catalog_v1 import (require, identifier, checkout_line_items,
    idempotency_key, validate_open_session)
from billing_attempt_store_v1 import AttemptStore, TABLE, COLS
from billing_entitlement_v2 import READ_VERSION
from billing_webhook_v3 import Signal, EVENTS, process_one

CREATE_VERSION = '2026-07-29.dahlia'  # same as existing legacy sandbox creation
RETURN_URL = 'https://hoopzaro-billing-v2-test.streamlit.app/'  # proposed, not deployed
MAX_RESPONSE = 1048576
KINDS = {'prices':('price','price_'), 'checkout/sessions':('checkout.session','cs_test_'),
         'subscriptions':('subscription','sub_'), 'invoices':('invoice','in_'),
         'payment_intents':('payment_intent','pi_'), 'charges':('charge','ch_'),
         'disputes':('dispute','dp_'), 'events':('event','evt_')}

class TransportError(RuntimeError): pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class StripeTestTransport:
    def __init__(self,key,account,*,enabled=False,allow_create=False):
        require(enabled is True and isinstance(key,str) and re.fullmatch(r'rk_test_[A-Za-z0-9_]{10,}',key)
                and identifier(account,'acct_'),'invalid_test_transport')
        self._key=key; self.account=account; self.allow_create=allow_create is True
        self._opener=build_opener(ProxyHandler({}),NoRedirect())

    def _request(self,path,params=None,key=None):
        require(re.fullmatch(r'/v1/[A-Za-z0-9_/]+',path) is not None,'invalid_route')
        if params is not None:
            require(self.allow_create and path=='/v1/checkout/sessions'
                    and isinstance(key,str) and re.fullmatch(r'hz-billing-v2-test-[0-9a-f-]{36}',key),'write_forbidden')
        else: require(key is None,'invalid_idempotency')
        headers={'Authorization':'Basic '+base64.b64encode((self._key+':').encode()).decode(),
                 'Stripe-Version':CREATE_VERSION if params is not None else READ_VERSION,
                 'Content-Type':'application/x-www-form-urlencoded'}
        if key: headers['Idempotency-Key']=key
        try:
            req=Request('https://api.stripe.com'+path,data=urlencode(params).encode() if params is not None else None,headers=headers)
            with self._opener.open(req,timeout=4) as resp: raw=resp.read(MAX_RESPONSE+1)
            require(len(raw)<=MAX_RESPONSE,'oversized_response')
            value=json.loads(raw); require(isinstance(value,dict),'invalid_response')
            return value
        except Exception:
            raise TransportError('stripe_test_request_failed') from None

    def verify_account(self):
        value=self._request('/v1/account')
        require(value.get('object')=='account' and value.get('id')==self.account,'stripe_account_mismatch')
        return self.account

    def get(self,kind,oid):
        require(kind in KINDS,'invalid_route')
        obj,prefix=KINDS[kind]; require(identifier(oid,prefix),'invalid_object_id')
        value=self._request('/v1/'+kind+'/'+oid)
        require(value.get('id')==oid and value.get('object')==obj and value.get('livemode') is False,'stripe_object_mismatch')
        return value

    def items(self,sid):
        require(identifier(sid,'cs_test_'),'invalid_session')
        value=self._request('/v1/checkout/sessions/'+sid+'/line_items')
        require(value.get('object')=='list','invalid_items')
        return value

    def create(self,attempt):
        self.verify_account()
        params=checkout_line_items(attempt,self.get('prices',attempt.configured.price_id))
        params.update({'payment_method_types[0]':'card','success_url':RETURN_URL,'cancel_url':RETURN_URL,
            'allow_promotion_codes':'false','automatic_tax[enabled]':'false','managed_payments[enabled]':'false',
            'adaptive_pricing[enabled]':'false','subscription_data[billing_mode][type]':'classic'})
        value=self._request('/v1/checkout/sessions',params,idempotency_key(attempt))
        require(value.get('object')=='checkout.session' and identifier(value.get('id'),'cs_test_')
                and value.get('livemode') is False,'stripe_object_mismatch')
        return value


def hosted_url(session):
    url=session.get('url'); sid=session.get('id')
    require(isinstance(url,str) and 0<len(url)<=16384 and not re.search(r'[\\\x00-\x20\x7f]',url),'invalid_checkout_url')
    try: u=urlsplit(url)
    except ValueError: raise TransportError('invalid_checkout_url') from None
    require(identifier(sid,'cs_test_') and u.scheme=='https' and u.netloc=='checkout.stripe.com'
            and re.fullmatch(r'/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+){0,2}/'+re.escape(sid),u.path),'invalid_checkout_url')
    return url

class BillingService:
    def __init__(self,attempts,transport,catalog,allowed,*,enabled=False):
        require(isinstance(attempts,AttemptStore) and enabled is True,'test_disabled')
        self.attempts=attempts; self.api=transport; self.catalog=catalog; self.allowed=allowed

    def _authorize(self,account):
        require(isinstance(account,str) and re.fullmatch('[0-9a-f]{64}',account)
                and self.allowed(account) is True,'tester_not_allowed')

    def _pin(self,reservation):
        a=reservation.attempt
        with self.attempts.transaction() as (cur,p,_):
            # Never adopt an existing unpinned Checkout (legacy/unknown origin).
            row=cur.execute(f'''UPDATE {TABLE} SET stripe_account_id={p}
                WHERE account_id={p} AND attempt_id={p} AND
                (stripe_account_id={p} OR (stripe_account_id IS NULL AND checkout_id IS NULL))
                RETURNING stripe_account_id''',(self.api.account,a.account_id,a.attempt_id,self.api.account)).fetchone()
            require(row is not None and row[0]==self.api.account,'stripe_account_binding_mismatch')

    def _find(self,field,value):
        require(field in ('account_id','checkout_id','subscription_id'),'invalid_lookup')
        with self.attempts.transaction() as (cur,p,_):
            row=cur.execute(f'SELECT {COLS} FROM {TABLE} WHERE {field}={p} AND stripe_account_id={p}',(value,self.api.account)).fetchone()
            r=self.attempts._row(row)
        self._authorize(r.attempt.account_id)
        return r

    def start(self,account,plan):
        self._authorize(account); self.api.verify_account()
        r=self.attempts.reserve(self.catalog,plan,account); self._pin(r)
        if r.checkout_id:
            s=self.api.get('checkout/sessions',r.checkout_id)
        else:
            self.attempts.creation_candidate(r.attempt)
            s=self.api.create(r.attempt)  # fixed parameters, same key, bounded retry window
        items=self.api.items(s['id'])
        validate_open_session(r.attempt,s,items,expected_session_id=r.checkout_id)
        self.attempts.bind_open(r.attempt,s,items)  # commit before exposing hosted URL
        self._authorize(account)
        return hosted_url(s)

    def resolve(self,signal):
        require(isinstance(signal,Signal),'invalid_signal'); self.api.verify_account()
        event=self.api.get('events',signal.event_id)
        obj=event.get('data',{}).get('object',{})
        require(event.get('type')==signal.event_type and event.get('api_version')==READ_VERSION
                and event.get('account') in (None,self.api.account) and obj.get('object')==EVENTS[signal.event_type][0]
                and obj.get('id')==signal.object_id and obj.get('livemode') is False,'event_mismatch')
        kind=EVENTS[signal.event_type][0]; oid=signal.object_id
        if kind=='checkout.session':
            r=self._find('checkout_id',oid)
            s=self.api.get('checkout/sessions',oid)
            r=self.attempts.bind_completed(r.attempt,s,self.api.items(oid))
        else:
            if kind=='dispute':
                oid=self.api.get('disputes',oid).get('charge'); kind='charge'
            if kind=='charge':
                oid=self.api.get('charges',oid).get('invoice'); kind='invoice'
            if kind=='invoice':
                oid=self.api.get('invoices',oid).get('subscription'); kind='subscription'
            require(kind=='subscription' and identifier(oid,'sub_'),'unresolved_event')
            r=self._find('subscription_id',oid)
        return r.attempt.account_id

    def read(self,account):
        self._authorize(account); verified=self.api.verify_account(); r=self._find('account_id',account)
        s=self.api.get('checkout/sessions',r.checkout_id); items=self.api.items(r.checkout_id)
        sub=self.api.get('subscriptions',r.subscription_id)
        inv=pi=charge=None
        # Terminal / unpaid status can be denied by policy without optional payment objects.
        if sub.get('status')=='active':
            inv=self.api.get('invoices',sub.get('latest_invoice'))
            if inv.get('paid') is True:
                pi=self.api.get('payment_intents',inv.get('payment_intent'))
                charge=self.api.get('charges',inv.get('charge'))
        self._authorize(account)
        return dict(configured_account=self.api.account,verified_account=verified,api_version=READ_VERSION,
                    session=s,checkout_items=items,subscription=sub,invoice=inv,payment_intent=pi,charge=charge)

    def refresh(self,account,entitlements):
        """One trusted, synchronous refresh; scheduling and rate limits are separate."""
        require(entitlements.attempts is self.attempts,'store_mismatch')
        self._authorize(account)
        ticket=entitlements.begin(account)
        try:
            evidence=self.read(account)
            self._authorize(account)
            require(entitlements.finish(ticket,**evidence,test_enabled=True,tester_allowed=True), 'decision_not_persisted')
        except Exception:
            try: entitlements.fail(ticket)
            except Exception: pass
            return False
        return True  # persisted decision, not a grant

    def process(self,inbox,entitlements):
        require(entitlements.attempts is self.attempts,'store_mismatch')
        return process_one(inbox,entitlements,resolve=self.resolve,read=self.read,allowed=self.allowed,enabled=True)
