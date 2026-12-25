"""Disposable CI PostgreSQL only. No Stripe or Neon calls."""
import os
import unittest
from pathlib import Path
if os.environ.get("HOOPZARO_CI_DISPOSABLE_PG")=="true":
    import psycopg
from billing_sandbox_store import Store,db
from billing_sandbox_policy import CheckoutBinding,Decision
from datetime import datetime,timezone,timedelta
OWNER="postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_billing_sandbox"
APP="postgresql://hz_billing_sandbox_app:fixture@127.0.0.1:5432/hoopzaro_billing_sandbox"
HOOK="postgresql://hz_billing_sandbox_webhook:fixture@127.0.0.1:5432/hoopzaro_billing_sandbox"
WORKER="postgresql://hz_billing_sandbox_reconcile:fixture@127.0.0.1:5432/hoopzaro_billing_sandbox"
@unittest.skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG")=="true","CI only")
class BillingStoreTests(unittest.TestCase):
    def test_persist_and_isolate(self):
        with psycopg.connect(OWNER,autocommit=True) as c:
            c.execute("CREATE ROLE hz_billing_sandbox_app LOGIN PASSWORD 'fixture'")
            c.execute("CREATE ROLE hz_billing_sandbox_webhook LOGIN PASSWORD 'fixture'")
            c.execute(Path("migrations/billing_sandbox_v1.sql").read_text())
            c.execute(Path("migrations/billing_sandbox_lifecycle_v1.sql").read_text())
            c.execute("CREATE ROLE hz_billing_sandbox_reconcile LOGIN PASSWORD 'fixture'")
            c.execute(Path("migrations/billing_sandbox_reconcile_v1.sql").read_text())
            c.execute(Path("migrations/billing_sandbox_retry_v1.sql").read_text())
        store=Store(APP)
        a=store.reserve("a"*64)
        self.assertEqual(a.attempt_id,store.reserve("a"*64).attempt_id)
        store.save_checkout(a,"cs_test_fixture")
        a=store.get("a"*64)
        b=CheckoutBinding(a.account_id,a.checkout_id,"cus_fixture","sub_fixture","price_fixture")
        store.bind_subscription(a,b)
        self.assertEqual(store.get("a"*64).subscription_id,"sub_fixture")
        now=datetime.now(timezone.utc)
        good=Decision(True,"verified_sandbox_payment",now+timedelta(minutes=5))
        denied=Decision(False,"refund_or_dispute")
        self.assertTrue(store.record_verification(a.account_id,now,good))
        self.assertTrue(store.record_verification(a.account_id,now+timedelta(seconds=1),denied))
        self.assertFalse(store.record_verification(a.account_id,now,good))
        with db(APP) as cur:
            cur.execute("SELECT allowed,reason,expires_at FROM hz_sandbox_verification WHERE account_id=%s",(a.account_id,))
            self.assertEqual(cur.fetchone(),(False,"refund_or_dispute",None))
        with self.assertRaises(psycopg.errors.CheckViolation):
            store.record_verification(a.account_id,now+timedelta(seconds=2),Decision(True,"verified_sandbox_payment",now+timedelta(days=30)))
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with db(HOOK) as cur:
                cur.execute("SELECT * FROM hz_sandbox_verification")
        self.assertIsNone(store.get("b"*64))
        other=store.reserve("b"*64)
        with self.assertRaises(psycopg.errors.UniqueViolation):
            store.save_checkout(other,"cs_test_fixture")
        from billing_sandbox_webhook import record_event
        from unittest.mock import patch
        from concurrent.futures import ThreadPoolExecutor
        with patch.dict(os.environ,HOOPZARO_BILLING_SANDBOX_WEBHOOK_DATABASE_URL=HOOK):
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda _:record_event("evt_fixture","invoice.paid"),range(8)))
        with psycopg.connect(OWNER) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM hz_sandbox_webhook_events").fetchone()[0],1)
        from billing_sandbox_reconcile import verify_role
        verify_role(WORKER)
        worker=Store(WORKER)
        self.assertEqual(worker.get(a.account_id).subscription_id,"sub_fixture")
        self.assertTrue(worker.record_verification(a.account_id,now+timedelta(seconds=3),denied))
        for sql in ("DELETE FROM hz_sandbox_verification","INSERT INTO hz_sandbox_checkout(account_id,attempt_id) VALUES ('x',gen_random_uuid())","UPDATE hz_sandbox_checkout SET checkout_id=NULL","SELECT * FROM hz_sandbox_webhook_events"):
            with self.subTest(sql=sql),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with db(WORKER) as cur:
                    cur.execute(sql)
        for url,sql in ((APP,"DELETE FROM hz_sandbox_verification"),(APP,"DELETE FROM hz_sandbox_checkout"),(APP,"UPDATE hz_sandbox_checkout SET account_id='x'"),(APP,"SELECT * FROM hz_sandbox_webhook_events"),(HOOK,"SELECT * FROM hz_sandbox_checkout")):
            with self.subTest(sql=sql),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with psycopg.connect(url) as c:
                    c.execute(sql)
        self.assertFalse(store.prepare_retry(a))  # refund is not terminal
        terminal=Decision(False,"subscription_not_active")
        self.assertTrue(worker.record_verification(a.account_id,now+timedelta(seconds=4),terminal,a.attempt_id))
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            worker.prepare_retry(a)
        self.assertTrue(store.prepare_retry(a))
        self.assertFalse(store.prepare_retry(a))
        new=store.get(a.account_id)
        self.assertNotEqual(new.attempt_id,a.attempt_id)
        self.assertIsNone(new.checkout_id)
        self.assertIsNone(new.customer_id)
        self.assertFalse(worker.record_verification(a.account_id,now+timedelta(seconds=10),good,a.attempt_id))
        with psycopg.connect(OWNER) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM hz_sandbox_checkout_history WHERE attempt_id=%s AND subscription_id='sub_fixture'",(a.attempt_id,)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT allowed,reason,expires_at FROM hz_sandbox_verification WHERE account_id=%s",(a.account_id,)).fetchone(),(False,"checkout_incomplete",None))
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with db(APP) as cur: cur.execute("DELETE FROM hz_sandbox_checkout_history")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with db(APP) as cur: cur.execute("UPDATE hz_sandbox_checkout SET attempt_id=gen_random_uuid()")
        self.check_preview_plans()

    def check_preview_plans(self):
        """Real disposable PostgreSQL, fake Stripe transport, no production login."""
        import hashlib, hmac
        from unittest.mock import patch
        import access_control as auth
        from billing_sandbox_preview import verified_render
        from billing_sandbox_config import PREFIX
        from billing_sandbox_policy import MONTHLY, WEEKLY, SANDBOX_PRODUCT
        from test_billing_sandbox_config import fixture
        from test_billing_sandbox_adapter import API, plan_fixture
        for price,amount,period,days in ((WEEKLY,599,"week",7),(MONTHLY,1499,"month",31)):
            claims={"iss":"https://accounts.google.com","sub":"qa-"+period}
            principal=auth.account_key(claims)
            key="q"*32
            aid=hmac.new(key.encode(),principal.encode(),hashlib.sha256).hexdigest()
            env=fixture()
            env.update({PREFIX+"ENABLED":"true",PREFIX+"HMAC_KEY":key,PREFIX+"TESTERS":aid,
                        PREFIX+"DATABASE_URL":APP,PREFIX+"PRODUCT_ID":SANDBOX_PRODUCT,
                        PREFIX+"PRICE_ID":MONTHLY})
            store=Store(APP)
            a=store.reserve(aid)
            sid="cs_test_"+period
            store.save_checkout(a,sid)
            api=API()
            plan_fixture(api,price,amount,period,days)
            # Use distinct identifiers for the two subscriptions and their charges.
            import json
            def unique(obj):
                return json.loads(json.dumps(obj).replace("sub_fixture","sub_"+period)
                                  .replace("cus_fixture","cus_"+period))
            api.objects=unique(api.objects)
            api.objects[sid]=dict(unique(api.session),id=sid,client_reference_id=a.attempt_id)
            with patch.dict(os.environ,env,clear=True), patch.object(auth,"current_claims",return_value=claims), \
                    patch.object(auth,"_secret_section",return_value={}), \
                    patch("billing_sandbox_preview.StripeTestAPI",return_value=api):
                for status,expected in (("active",True),("canceled",False)):
                    api.objects["sub_"+period]["status"]=status
                    with verified_render(principal):
                        self.assertEqual(auth.premium_entitled(),expected)
                        self.assertEqual(auth.auth_context()["role"],"premium" if expected else "free")
                        self.assertEqual(auth._request_role(dict(claims,sub="another")),"free")
                    self.assertFalse(auth.premium_entitled())
                    with db(APP) as cur:
                        cur.execute("SELECT allowed,reason FROM hz_sandbox_verification WHERE account_id=%s",(aid,))
                        self.assertEqual(cur.fetchone(),(expected,"verified_sandbox_payment" if expected else "subscription_not_active"))
if __name__=="__main__": unittest.main()

