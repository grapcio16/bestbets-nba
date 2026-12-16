"""TEST-only signed Stripe snapshot inbox and leased worker.

No network/deployment configuration or public entitlement grants. A webhook is
only a signal. Trusted transport must resolve the event on the configured test
account, and freshly retrieve canonical payment objects AFTER begin().
"""
from dataclasses import dataclass
from types import MappingProxyType
from uuid import uuid4
import re
from billing_plan_catalog_v1 import identifier, require
from billing_entitlement_v2 import READ_VERSION
from billing_entitlement_store_v2 import EntitlementStore

TABLE = 'hz_billing_v2_test_event'
MAX_BODY = 262144
LEASE_SECONDS = 90
MAX_ATTEMPTS = 8
EVENTS = MappingProxyType({
    'checkout.session.completed': ('checkout.session','cs_test_'),
    'checkout.session.async_payment_succeeded': ('checkout.session','cs_test_'),
    'checkout.session.async_payment_failed': ('checkout.session','cs_test_'),
    'checkout.session.expired': ('checkout.session','cs_test_'),
    'invoice.paid': ('invoice','in_'),
    'invoice.payment_failed': ('invoice','in_'),
    'invoice.marked_uncollectible': ('invoice','in_'),
    'customer.subscription.created': ('subscription','sub_'),
    'customer.subscription.updated': ('subscription','sub_'),
    'customer.subscription.deleted': ('subscription','sub_'),
    'customer.subscription.paused': ('subscription','sub_'),
    'customer.subscription.resumed': ('subscription','sub_'),
    'charge.refunded': ('charge','ch_'),
    'charge.dispute.created': ('dispute','dp_'),
    'charge.dispute.closed': ('dispute','dp_'),
})

@dataclass(frozen=True)
class Signal:
    event_id: str
    event_type: str
    object_id: str

    def __post_init__(self):
        require(identifier(self.event_id,'evt_') and self.event_type in EVENTS
                and identifier(self.object_id, EVENTS[self.event_type][1]), 'invalid_signal')

@dataclass(frozen=True)
class Claim:
    signal: Signal
    token: str
    attempts: int

class Inbox:
    """Transaction factory yields cursor, parameter placeholder and DB clock SQL.
    App role is trusted in this offline candidate; split intake/worker before deployment.
    """
    def __init__(self, transaction):
        self.transaction = transaction

    def accept(self, signal):
        require(isinstance(signal, Signal), 'invalid_signal')
        with self.transaction() as (cur,p,clock):
            cur.execute(f'''INSERT INTO {TABLE}(event_id,event_type,object_id,received_epoch,next_epoch,state,attempts)
                VALUES ({p},{p},{p},{clock},{clock},'queued',0) ON CONFLICT(event_id) DO NOTHING''',
                (signal.event_id,signal.event_type,signal.object_id))
            row=cur.execute(f'SELECT event_type,object_id FROM {TABLE} WHERE event_id={p}',(signal.event_id,)).fetchone()
            require(row is not None and tuple(row)==(signal.event_type,signal.object_id),'event_conflict')

    def claim(self):
        """Atomic lease, CAS at completion; no network inside DB transaction."""
        with self.transaction() as (cur,p,clock):
            cur.execute(f'''UPDATE {TABLE} SET state='dead',lease_token=NULL,lease_until=NULL,
                last_error='attempt_limit' WHERE state='leased' AND lease_until<={clock} AND attempts>={MAX_ATTEMPTS}''')
            token=str(uuid4())
            ready=f"attempts<{MAX_ATTEMPTS} AND ((state='queued' AND next_epoch<={clock}) OR (state='leased' AND lease_until<={clock}))"
            row=cur.execute(f'''UPDATE {TABLE} SET state='leased',attempts=attempts+1,
                lease_token={p},lease_until={clock}+{LEASE_SECONDS}
                WHERE event_id=(SELECT event_id FROM {TABLE} WHERE {ready} ORDER BY next_epoch,event_id LIMIT 1)
                AND {ready} RETURNING event_id,event_type,object_id,attempts''',(token,)).fetchone()
            return Claim(Signal(*row[:3]),token,row[3]) if row else None

    def current(self, claim):
        with self.transaction() as (cur,p,clock):
            return cur.execute(f'''SELECT 1 FROM {TABLE} WHERE event_id={p} AND state='leased'
                AND lease_token={p} AND attempts={p} AND lease_until>{clock}''',
                (claim.signal.event_id,claim.token,claim.attempts)).fetchone() is not None

    def settle(self, claim, *, success):
        require(isinstance(claim,Claim) and type(success) is bool,'invalid_claim')
        state='done' if success else ('dead' if claim.attempts>=MAX_ATTEMPTS else 'queued')
        delay=0 if success else min(1800,15*2**(claim.attempts-1))
        with self.transaction() as (cur,p,clock):
            return cur.execute(f'''UPDATE {TABLE} SET state={p},next_epoch={clock}+{p},
                lease_token=NULL,lease_until=NULL,last_error={p}
                WHERE event_id={p} AND state='leased' AND lease_token={p}
                AND attempts={p} AND lease_until>{clock}''',
                (state,delay,None if success else 'verification_retry',claim.signal.event_id,
                 claim.token,claim.attempts)).rowcount==1


def sdk_verify(raw, signature, secret):
    import stripe
    return stripe.Webhook.construct_event(raw,signature,secret,tolerance=300)


def receive(raw, signature, *, secret, account, inbox, enabled=False, verify=sdk_verify):
    """Return HTTP status only; never log raw event, headers, secret or error.
    Own-account endpoint secret authenticates delivery; absent event.account is
    normal for own-account events. Transport must independently verify account.
    """
    if enabled is not True or not identifier(account,'acct_') or not identifier(secret,'whsec_'):
        return 503
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BODY or not isinstance(signature,str) or not 0<len(signature)<=4096:
        return 400
    try:
        event=verify(raw,signature,secret)
        if (event.get('object')!='event' or event.get('livemode') is not False
            or event.get('api_version')!=READ_VERSION or event.get('account') not in (None,account)
            or not identifier(event.get('id'),'evt_') or not isinstance(event.get('type'),str)):
            return 400
        kind=event['type']
        if kind not in EVENTS:
            return 204
        obj=event['data']['object']
        if obj.get('object')!=EVENTS[kind][0] or obj.get('livemode') is not False:
            return 400
        signal=Signal(event['id'],kind,obj.get('id'))
    except ImportError:
        return 503
    except Exception:
        return 400
    try:
        inbox.accept(signal)
    except Exception:
        return 503
    return 204


def make_wsgi(*, secret, account, inbox, enabled=False):
    """Factory only; no server is launched. Separate HTTPS runtime required."""
    def application(environ,start_response):
        status=503
        if environ.get('REQUEST_METHOD')!='POST' or environ.get('PATH_INFO')!='/stripe/v2-test':
            status=404
        elif enabled is True:
            try:
                try:
                    length=int(environ.get('CONTENT_LENGTH') or '0')
                except (TypeError,ValueError):
                    length=0
                if not 0<length<=MAX_BODY:
                    status=400
                else:
                    raw=environ['wsgi.input'].read(length)
                    status=receive(raw,environ.get('HTTP_STRIPE_SIGNATURE',''),secret=secret,
                                   account=account,inbox=inbox,enabled=True) if len(raw)==length else 400
            except Exception:
                status=503
        start_response({204:'204 No Content',400:'400 Bad Request',404:'404 Not Found',503:'503 Service Unavailable'}[status],
                       [('Content-Length','0'),('Cache-Control','no-store')])
        return [b'']
    return application


def process_one(inbox, store, *, resolve, read, allowed, enabled=False):
    """One offline-testable worker iteration, not a scheduled service.

    resolve(signal): retrieve canonical event from verified test account and
    match it to persisted checkout/subscription (bind completion if needed).
    Return account HMAC; unresolved raises/returns None, never assume unrelated.
    read(account): fresh canonical evidence AFTER ticket is issued. No payload
    reuse. allowed(account): trusted server tester allowlist. These callbacks
    are NOT implemented network transport; only trusted server wiring is safe.
    A successful job means a decision was persisted, not a Premium grant.
    """
    if enabled is not True:
        return 'disabled'
    require(isinstance(store,EntitlementStore),'invalid_store')
    try:
        claim=inbox.claim()
    except Exception:
        return 'unavailable'
    if claim is None:
        return 'idle'
    ticket=None
    try:
        account=resolve(claim.signal)
        require(isinstance(account,str) and re.fullmatch('[0-9a-f]{64}',account)
                and allowed(account) is True,'unresolved_account')
        require(inbox.current(claim),'lease_lost')
        ticket=store.begin(account)
        evidence=read(account)
        require(inbox.current(claim),'lease_lost')
        # Never allow callback to control pilot flags or account identity.
        fields=('configured_account','verified_account','api_version','session','checkout_items',
                'subscription','invoice','payment_intent','charge')
        require(isinstance(evidence,dict) and set(evidence)==set(fields),'invalid_evidence')
        require(allowed(account) is True,'tester_revoked')
        require(store.finish(ticket,**evidence,test_enabled=True,tester_allowed=True),'decision_not_persisted')
        # If acknowledgement fails, lease recovery repeats fresh canonical reads.
        return 'processed' if inbox.settle(claim,success=True) else 'lease_lost'
    except Exception:
        if ticket is not None:
            try: store.fail(ticket)
            except Exception: pass
        try:
            if not inbox.settle(claim,success=False):
                return 'lease_lost'
            return 'dead' if claim.attempts>=MAX_ATTEMPTS else 'retry'
        except Exception:
            return 'unavailable'
