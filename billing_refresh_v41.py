"""Bounded TEST-only polling tick and aggregate health, not a deployed scheduler.

One configured Stripe test account and a small explicit tester allowlist. No
checkout creation, network inside transactions, production grants or auto-redrive.
Run from an external isolated worker; do not invoke from a Streamlit session.
"""
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4
import re
from billing_attempt_store_v1 import TABLE as ATTEMPTS
from billing_entitlement_store_v2 import TABLE as ENTITLEMENTS
from billing_webhook_v3 import TABLE as EVENTS
from billing_plan_catalog_v1 import require, identifier

TABLE = 'hz_billing_v2_test_refresh'
INTERVAL = 120
LEASE = 120
MAX_TESTERS = 10

@dataclass(frozen=True)
class Claim:
    account: str
    token: str
    failures: int

class RefreshQueue:
    def __init__(self, attempts):
        self.attempts = attempts

    def claim(self, stripe_account, testers):
        require(identifier(stripe_account,'acct_') and isinstance(testers, tuple)
                and 0 < len(testers) <= MAX_TESTERS and len(set(testers)) == len(testers)
                and all(isinstance(a,str) and re.fullmatch('[0-9a-f]{64}',a) for a in testers), 'invalid_refresh_scope')
        with self.attempts.transaction() as (cur,p,clock):
            args=(stripe_account,*testers)
            scope=f'a.stripe_account_id={p} AND a.checkout_id IS NOT NULL AND a.account_id IN ({",".join([p]*len(testers))})'
            cur.execute(f'''INSERT INTO {TABLE}(account_id,next_epoch,failures)
                SELECT a.account_id,{clock},0 FROM {ATTEMPTS} a WHERE {scope}
                ON CONFLICT(account_id) DO NOTHING''',args)
            token=str(uuid4())
            # Same account cannot be claimed by two live polling leases. No lock
            # is held while calling Stripe. V2.1 fences concurrent webhook reads.
            ready=f'next_epoch<={clock} AND (lease_until IS NULL OR lease_until<={clock})'
            row=cur.execute(f'''UPDATE {TABLE} SET lease_token={p},lease_until={clock}+{LEASE}
                WHERE account_id=(SELECT q.account_id FROM {TABLE} q JOIN {ATTEMPTS} a
                ON a.account_id=q.account_id WHERE {scope} AND {ready}
                ORDER BY next_epoch,q.account_id LIMIT 1) AND {ready}
                RETURNING account_id,failures''',(token,*args)).fetchone()
            return Claim(row[0],token,row[1]) if row else None

    def finish(self, claim, outcome):
        require(isinstance(claim,Claim) and outcome in ('checked','waiting','error'),'invalid_refresh_result')
        failures=min(claim.failures+1,8) if outcome=='error' else 0
        delay=min(30*2**(failures-1),240) if failures else INTERVAL
        with self.attempts.transaction() as (cur,p,clock):
            return cur.execute(f'''UPDATE {TABLE} SET next_epoch={clock}+{p},failures={p},
                last_outcome={p},last_epoch={clock},lease_token=NULL,lease_until=NULL
                WHERE account_id={p} AND lease_token={p} AND lease_until>{clock}''',
                (delay,failures,outcome,claim.account,claim.token)).rowcount==1

    def health(self, stripe_account):
        """Aggregate only; one dedicated test Stripe account per inbox/database."""
        require(identifier(stripe_account,'acct_'),'invalid_refresh_scope')
        with self.attempts.transaction() as (cur,p,clock):
            events=cur.execute(f'''SELECT COUNT(*),
                COALESCE(SUM(CASE WHEN state='dead' THEN 1 ELSE 0 END),0),
                COALESCE(SUM(CASE WHEN state='leased' AND lease_until<={clock} THEN 1 ELSE 0 END),0),
                COALESCE(MAX(CASE WHEN state IN ('queued','leased') THEN {clock}-received_epoch ELSE 0 END),0)
                FROM {EVENTS} WHERE state<>'done' ''').fetchone()
            accounts=cur.execute(f'''SELECT COUNT(*),
                COALESCE(SUM(CASE WHEN a.subscription_id IS NULL THEN 1 ELSE 0 END),0),
                COALESCE(SUM(CASE WHEN a.subscription_id IS NOT NULL AND
                (e.account_id IS NULL OR e.state='pending' OR (e.state='allowed' AND e.expires_at<={clock})
                 OR (e.state='denied' AND e.reason='verification_failed')) THEN 1 ELSE 0 END),0),
                COALESCE(SUM(CASE WHEN q.failures>0 THEN 1 ELSE 0 END),0),
                COALESCE(SUM(CASE WHEN q.lease_until<={clock} THEN 1 ELSE 0 END),0),
                COALESCE(SUM(CASE WHEN q.next_epoch<{clock}-120 AND
                (q.lease_until IS NULL OR q.lease_until<={clock}) THEN 1 ELSE 0 END),0),
                COALESCE(SUM(CASE WHEN a.subscription_id IS NULL AND a.created_epoch<{clock}-3600 THEN 1 ELSE 0 END),0)
                FROM {ATTEMPTS} a LEFT JOIN {ENTITLEMENTS} e ON e.account_id=a.account_id AND e.attempt_id=a.attempt_id
                LEFT JOIN {TABLE} q ON q.account_id=a.account_id
                WHERE a.stripe_account_id={p} AND a.checkout_id IS NOT NULL''',(stripe_account,)).fetchone()
        keys=('unfinished_events','dead_events','expired_event_leases','oldest_unfinished_seconds',
              'bound_checkouts','awaiting_subscription','stale_or_failed_verifications','poll_failures',
              'expired_poll_leases','overdue_polls','long_unbound_checkouts')
        result=dict(zip(keys, map(int,(*events,*accounts))))
        result['attention_required']=bool(result['dead_events'] or result['expired_event_leases'] or
            result['oldest_unfinished_seconds']>=300 or result['stale_or_failed_verifications'] or result['poll_failures']
            or result['expired_poll_leases'] or result['overdue_polls'] or result['long_unbound_checkouts'])
        return result


def refresh_bound(service, entitlements, account):
    """Recover a known checkout even if the webhook was missed; never POST."""
    service._authorize(account)
    r=service._find('account_id',account)
    if r.subscription_id is None:
        service.api.verify_account()
        s=service.api.get('checkout/sessions',r.checkout_id)
        if s.get('status')!='complete' or s.get('payment_status')!='paid':
            return 'waiting'
        service._authorize(account)
        service.attempts.bind_completed(r.attempt,s,service.api.items(r.checkout_id))
    # refresh rechecks canonical evidence after beginning a fresh generation.
    return 'checked' if service.refresh(account,entitlements) else 'error'


def tick(service, entitlements, inbox, queue, testers, *, enabled=False,
         max_polls=5, max_events=5, budget_seconds=40, clock=monotonic):
    """One bounded tick. Budget is soft between operations, not a hard HTTP deadline.

    Poll first to avoid starvation by the event queue. Scheduler failures do not
    mint or extend access. External process supervision and alert routing needed.
    """
    require(enabled is True and queue.attempts is service.attempts and entitlements.attempts is service.attempts
            and inbox.transaction is service.attempts.transaction
            and getattr(service.api,'allow_create',False) is False
            and type(max_polls) is int and 1<=max_polls<=10 and type(max_events) is int and 0<=max_events<=10
            and type(budget_seconds) is int and 1<=budget_seconds<=60,'invalid_tick_config')
    require(isinstance(testers,tuple) and 0<len(testers)<=MAX_TESTERS and
            len(set(testers))==len(testers) and all(isinstance(a,str) and re.fullmatch('[0-9a-f]{64}',a) for a in testers), 'invalid_refresh_scope')
    start=clock(); counts=dict(checked=0,waiting=0,error=0,lease_lost=0,event_processed=0,event_retry=0,event_other=0)
    for _ in range(max_polls):
        if clock()-start>=budget_seconds: break
        claim=queue.claim(service.api.account,testers)
        if claim is None: break
        try: outcome=refresh_bound(service,entitlements,claim.account)
        except Exception: outcome='error'
        if queue.finish(claim,outcome): counts[outcome]+=1
        else: counts['lease_lost']+=1
    for _ in range(max_events):
        if clock()-start>=budget_seconds: break
        result=service.process(inbox,entitlements)
        if result=='idle': break
        key={'processed':'event_processed','retry':'event_retry'}.get(result,'event_other')
        counts[key]+=1
    return {'counts':counts,'health':queue.health(service.api.account),'budget_reached':clock()-start>=budget_seconds}
