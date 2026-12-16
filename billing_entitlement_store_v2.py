"""TEST-only durable entitlement snapshots; no public access or Stripe calls.

Trusted worker obtains a ticket BEFORE fresh canonical reads. Beginning a newer
read invalidates the previous grant immediately. A ticket is single-use; only
the newest generation may finish, independent of Stripe event arrival order.
Never pass browser or webhook payloads to finish(). The database clock is used
for start, decision and expiry. A positive result is a sandbox diagnostic only.
"""
from dataclasses import dataclass
import re
from billing_attempt_store_v1 import AttemptStore, TABLE as ATTEMPTS
from billing_plan_catalog_v1 import require, PlanError
from billing_entitlement_v2 import decide, MAX_READ_SECONDS

TABLE = 'hz_billing_v2_test_entitlement'


@dataclass(frozen=True)
class Ticket:
    account_id: str
    attempt_id: str
    generation: int
    started: int


@dataclass(frozen=True)
class Snapshot:
    allowed: bool
    reason: str
    paid_through: int | None = None
    expires_at: int | None = None


def _account(account):
    require(isinstance(account, str) and re.fullmatch('[0-9a-f]{64}', account), 'invalid_account')


class EntitlementStore:
    def __init__(self, attempts):
        require(isinstance(attempts, AttemptStore), 'invalid_store')
        self.attempts = attempts

    def begin(self, account):
        _account(account)
        with self.attempts.transaction() as (cur, p, clock):
            # SELECT only a completed, immutably bound reservation. UPDATE is
            # serialized by the primary key. No network inside the transaction.
            row = cur.execute(f'''INSERT INTO {TABLE}(account_id, attempt_id, generation, started_epoch, state, reason)
                SELECT account_id, attempt_id, 1, {clock}, 'pending', 'verification_pending'
                FROM {ATTEMPTS} WHERE account_id={p} AND subscription_id IS NOT NULL
                ON CONFLICT(account_id) DO UPDATE SET generation={TABLE}.generation+1,
                started_epoch=excluded.started_epoch, state='pending', reason='verification_pending',
                finished_epoch=NULL, invoice_id=NULL, paid_through=NULL, expires_at=NULL
                WHERE {TABLE}.attempt_id=excluded.attempt_id
                AND excluded.started_epoch >= {TABLE}.started_epoch
                RETURNING attempt_id, generation, started_epoch''', (account,)).fetchone()
            require(row is not None, 'verification_not_started')
            return Ticket(account, str(row[0]), row[1], row[2])

    def finish(self, ticket, *, configured_account, verified_account, api_version,
               session, checkout_items, subscription, invoice, payment_intent, charge,
               test_enabled=False, tester_allowed=False):
        """Consume a pending ticket with canonical evidence. Replays are ignored.

        Return whether the decision was persisted, NOT whether access is allowed.
        Read a fresh snapshot separately. Failed reads should call fail(ticket).
        """
        require(isinstance(ticket, Ticket), 'invalid_ticket')
        _account(ticket.account_id)
        with self.attempts.transaction() as (cur,p,clock):
            reservation = self.attempts._get(cur,p,ticket.account_id)
            require(reservation.attempt.attempt_id == ticket.attempt_id, 'attempt_conflict')
            now = cur.execute('SELECT '+clock).fetchone()[0]
            d = decide(reservation, principal_hmac=ticket.account_id,
                       configured_account=configured_account, verified_account=verified_account,
                       api_version=api_version, session=session, checkout_items=checkout_items,
                       subscription=subscription, invoice=invoice, payment_intent=payment_intent,
                       charge=charge, read_started=ticket.started, now=now,
                       test_enabled=test_enabled, tester_allowed=tester_allowed)
            return self._write(cur,p,clock,ticket,now,d)

    def _write(self,cur,p,clock,ticket,now,d=None):
        allowed = d is not None and d.allowed is True
        reason = d.reason if d is not None else 'verification_failed'
        # If the write itself waits beyond the evidence window, leave the
        # snapshot pending (denied). No positive result based on a stale read.
        return cur.execute(f'''UPDATE {TABLE} SET state={p}, reason={p}, finished_epoch={p},
            invoice_id={p}, paid_through={p}, expires_at={p}
            WHERE account_id={p} AND attempt_id={p} AND generation={p} AND started_epoch={p}
            AND state='pending' AND started_epoch <= {p} AND {clock} >= {p}
            AND ({p}=0 OR ({clock} <= started_epoch+{MAX_READ_SECONDS} AND {clock} < {p}))''',
            ('allowed' if allowed else 'denied', reason, now,
             d.invoice_id if allowed else None, d.paid_through if allowed else None,
             d.expires_at if allowed else None, ticket.account_id,ticket.attempt_id,
             ticket.generation,ticket.started,now,now,int(allowed),d.expires_at if allowed else 0)).rowcount == 1

    def fail(self, ticket):
        """Consume a pending ticket after transport failure; never revive a grant."""
        require(isinstance(ticket, Ticket), 'invalid_ticket')
        _account(ticket.account_id)
        with self.attempts.transaction() as (cur,p,clock):
            now = cur.execute('SELECT '+clock).fetchone()[0]
            return self._write(cur,p,clock,ticket,now)

    def snapshot(self, account, *, test_enabled=False, tester_allowed=False):
        """Test-only read. Fail closed on any missing/stale/invalid state or DB error."""
        if test_enabled is not True or tester_allowed is not True:
            return Snapshot(False,'test_disabled')
        try:
            _account(account)
            with self.attempts.transaction() as (cur,p,clock):
                row = cur.execute(f'''SELECT e.state,e.reason,e.started_epoch,e.finished_epoch,
                    e.paid_through,e.expires_at,{clock}
                    FROM {TABLE} e JOIN {ATTEMPTS} a ON a.account_id=e.account_id
                    AND a.attempt_id=e.attempt_id WHERE e.account_id={p} AND a.subscription_id IS NOT NULL''',
                    (account,)).fetchone()
                if row is None:
                    return Snapshot(False,'missing_verification')
                state,reason,start,finish,paid,expiry,now = row
                if state != 'allowed':
                    return Snapshot(False,'verification_pending' if state=='pending' else 'verification_denied')
                if not (all(type(v) is int for v in (start,finish,paid,expiry,now))
                        and 0 < start <= finish <= now < expiry <= paid
                        and finish-start <= MAX_READ_SECONDS and expiry <= start+300
                        and reason=='verified_test_payment'):
                    return Snapshot(False,'expired_or_invalid_verification')
                return Snapshot(True,reason,paid,expiry)
        except Exception:
            # No cached or session fallback; never expose raw DB errors.
            return Snapshot(False,'verification_unavailable')
