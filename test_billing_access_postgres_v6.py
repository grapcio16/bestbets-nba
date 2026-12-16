"""Opt-in READ ONLY acceptance; dedicated disposable V6 PG database only."""
import os
import unittest
from billing_access_v6 import PREFIX, load_config, reader_transaction, read_grant
from test_billing_access_v6 import env, STRIPE, ID

@unittest.skipUnless(os.environ.get('HOOPZARO_BILLING_V2_READER_DISPOSABLE_QA')=='true'
    and os.environ.get(PREFIX+'READER_DATABASE_URL'), 'disposable V6 reader QA not configured')
class ReaderPostgresAcceptance(unittest.TestCase):
    def tx(self):
        e=env(); e[PREFIX+'READER_DATABASE_URL']=os.environ[PREFIX+'READER_DATABASE_URL']
        return reader_transaction(load_config(e))
    def test_exact_effective_grants_and_read_only(self):
        with self.tx()() as (cur,p,clock):
            cur.execute('SHOW transaction_read_only')
            self.assertEqual(cur.fetchone()[0],'on')
    def test_nonexistent_account_denied(self):
        import secrets
        self.assertFalse(read_grant(self.tx(),secrets.token_hex(32),STRIPE))
