"""Opt-in role checks on fresh disposable test PG only. No Stripe requests."""
import os
import unittest
from uuid import uuid4
from billing_runtime_v5 import PREFIX, ROLES, load_config, transaction_factory
from billing_webhook_v3 import Inbox, Signal, TABLE
from test_billing_runtime_v5 import env

@unittest.skipUnless(os.environ.get('HOOPZARO_BILLING_V2_RUNTIME_DISPOSABLE_QA')=='true'
    and all(os.environ.get(PREFIX+r.upper()+'_DATABASE_URL') for r in ROLES),
    'disposable V5 role QA not configured')
class RuntimePostgresAcceptance(unittest.TestCase):
    def tx(self,role):
        e=env(role); k=PREFIX+role.upper()+'_DATABASE_URL'; e[k]=os.environ[k]
        return transaction_factory(load_config(e,role))
    def test_exact_effective_grants_and_identity(self):
        for role in ROLES:
            with self.tx(role)(): pass
    def test_intake_persists_signal_and_worker_reads(self):
        s=Signal('evt_'+uuid4().hex,'invoice.paid','in_'+uuid4().hex)
        inbox=Inbox(self.tx('intake')); inbox.accept(s); inbox.accept(s)
        with self.tx('worker')() as (cur,p,_):
            cur.execute(f'SELECT event_type,object_id,state,attempts FROM {TABLE} WHERE event_id={p}',(s.event_id,))
            self.assertEqual(cur.fetchone(),(s.event_type,s.object_id,'queued',0))
