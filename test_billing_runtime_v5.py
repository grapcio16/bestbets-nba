import contextlib
import io
import json
import unittest
from unittest.mock import patch, Mock
from billing_runtime_v5 import (PREFIX, ROLES, DATABASE, GRANTS, COLUMNS, COUNT_KEYS, HEALTH_KEYS,
    load_config, check_privileges, transaction_factory, build_service, preflight, create_intake_app,
    run_worker, worker_report, main)
from billing_plan_catalog_v1 import PlanError
from billing_attempt_store_v1 import TABLE as ATTEMPTS
from billing_webhook_v3 import TABLE as EVENTS
from test_billing_plan_catalog_v1 import ENV, price
import test_billing_refresh_v41 as refresh_fixture
from types import SimpleNamespace


def env(role):
    fields={PREFIX+'RUNTIME_ENABLED':'true',PREFIX+'RUNTIME_ROLE':role,
            PREFIX+'STRIPE_ACCOUNT':'acct_fixture',PREFIX+role.upper()+'_DATABASE_URL':
            f'postgresql://{ROLES[role]}:fixture@localhost/{DATABASE}?sslmode=verify-full'}
    fields[PREFIX+role.upper()+('_WEBHOOK_SECRET' if role=='intake' else '_STRIPE_KEY')]=(
        'whsec_fixture' if role=='intake' else 'rk_test_fixture123456')
    if role!='intake': fields.update(ENV); fields[PREFIX+'TESTERS']='a'*64
    return fields


def report():
    return {'counts':dict.fromkeys(COUNT_KEYS,0),'health':{**dict.fromkeys(HEALTH_KEYS,0),'attention_required':False},'budget_reached':False}


class FakeCursor:
    def __init__(self,role):
        self.role=role; self.identity=(DATABASE,ROLES[role],ROLES[role]); self.flags=(False,)*8
        self.table_flags=(False,)*3; self.extra=None
    def execute(self,sql,params=()):
        if 'current_database(),current_user,session_user' in sql: self.row=self.identity
        elif 'pg_auth_members' in sql: self.row=self.flags
        elif 'has_table_privilege' in sql: self.row=self.table_flags
        elif 'has_column_privilege' in sql:
            table=params[0].removeprefix('public.')
            grant=GRANTS[self.role].get(table,{})
            self.rows=[(c,p, c in grant.get(p,[]) or self.extra==(table,c,p)) for c in COLUMNS[table]
                       for p in ('SELECT','INSERT','UPDATE','REFERENCES')]
        else: raise AssertionError('unexpected SQL')
    def fetchone(self): return self.row
    def fetchall(self): return self.rows


class RuntimeTests(unittest.TestCase):
    def test_role_config_and_redacted_repr(self):
        for role in ROLES:
            c=load_config(env(role),role); self.assertEqual(c.role,role)
            self.assertNotIn('fixture',repr(c)); self.assertNotIn('postgresql',repr(c))
    def test_explicit_enable_and_role(self):
        for key,value in [('RUNTIME_ENABLED','yes'),('RUNTIME_ROLE','checkout')]:
            e=env('worker'); e[PREFIX+key]=value
            with self.assertRaises(PlanError): load_config(e,'worker')
    def test_refuse_live_or_unrestricted_keys(self):
        for key in ('rk_live_fixture123456','sk_test_fixture123456','pk_test_fixture123456'):
            e=env('worker'); e[PREFIX+'WORKER_STRIPE_KEY']=key
            with self.assertRaises(PlanError): load_config(e,'worker')
    def test_mixed_credentials(self):
        e=env('intake'); e[PREFIX+'CHECKOUT_STRIPE_KEY']='rk_test_fixture123456'
        with self.assertRaises(PlanError): load_config(e,'intake')
    def test_wrong_db_role_and_ssl(self):
        for old,new in ((ROLES['worker'],ROLES['checkout']),(DATABASE,'neondb'),('verify-full','require'),('verify-full','verify-full&options=x')):
            e=env('worker'); k=PREFIX+'WORKER_DATABASE_URL'; e[k]=e[k].replace(old,new)
            with self.assertRaises(PlanError): load_config(e,'worker')
    def test_bad_tester_scope(self):
        for value in ('','a'*64+','+'a'*64,','.join(f'{i:064x}' for i in range(11)),'bad'):
            e=env('worker'); e[PREFIX+'TESTERS']=value
            with self.assertRaises(PlanError): load_config(e,'worker')
    def test_privilege_contract_all_roles(self):
        for role in ROLES: check_privileges(FakeCursor(role),role)
    def test_reject_wrong_identity(self):
        c=FakeCursor('worker'); c.identity=(DATABASE,ROLES['checkout'],ROLES['checkout'])
        with self.assertRaises(PlanError): check_privileges(c,'worker')
    def test_reject_elevated_role(self):
        for i in range(8):
            c=FakeCursor('worker'); c.flags=tuple(j==i for j in range(8))
            with self.assertRaises(PlanError): check_privileges(c,'worker')
    def test_reject_destructive_grant(self):
        c=FakeCursor('intake'); c.table_flags=(True,False,False)
        with self.assertRaises(PlanError): check_privileges(c,'intake')
    def test_reject_intake_write_attempts(self):
        c=FakeCursor('intake'); c.extra=(ATTEMPTS,'checkout_id','UPDATE')
        with self.assertRaises(PlanError): check_privileges(c,'intake')
    def test_reject_worker_event_insert(self):
        c=FakeCursor('worker'); c.extra=(EVENTS,'event_id','INSERT')
        with self.assertRaises(PlanError): check_privileges(c,'worker')
    def test_worker_read_only_checkout_write(self):
        for role in ('worker','checkout'):
            service=build_service(load_config(env(role),role),Mock())
            self.assertEqual(service.api.allow_create,role=='checkout')
            self.assertTrue(service.allowed('a'*64)); self.assertFalse(service.allowed('b'*64))
    def test_preflight_validates_both_prices(self):
        c=load_config(env('worker'),'worker'); service=Mock()
        with patch('billing_runtime_v5.validate_price') as check:
            preflight(c,contextlib.nullcontext,service)
        self.assertEqual(check.call_count,2); service.api.verify_account.assert_called_once()
    def test_worker_wiring_shared_transaction(self):
        tx=contextlib.nullcontext
        with patch('billing_runtime_v5.transaction_factory',return_value=tx),patch('billing_runtime_v5.preflight'),patch('billing_runtime_v5.tick',return_value=report()) as tick:
            self.assertEqual(run_worker(env('worker')),report())
            service,ent,inbox,queue,testers=tick.call_args.args
            self.assertIs(service.attempts,ent.attempts); self.assertIs(service.attempts,queue.attempts)
            self.assertIs(inbox.transaction,service.attempts.transaction); self.assertFalse(service.api.allow_create)
            self.assertEqual(testers,('a'*64,))
    def test_intake_factory_needs_no_transport(self):
        with patch('billing_runtime_v5.transaction_factory',return_value=contextlib.nullcontext),patch('billing_runtime_v5.StripeTestTransport') as transport:
            app=create_intake_app(env('intake')); self.assertTrue(callable(app)); transport.assert_not_called()
    def test_worker_actual_tick_recovers_paid_checkout(self):
        fixture=refresh_fixture.RefreshTests('test_recover_weekly_missing_webhook'); fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.paid_without_event('monthly')
        for plan in fixture.catalog.values(): fixture.api.objects['prices',plan.price_id]=price(plan)
        fixture.api.allow_create=False
        with patch('billing_runtime_v5.transaction_factory',return_value=fixture.attempts.transaction),patch('billing_runtime_v5.StripeTestTransport',return_value=fixture.api):
            result=run_worker(env('worker'))
        self.assertEqual(result['counts']['checked'],1); self.assertTrue(fixture.snap().allowed)
        self.assertEqual(fixture.api.posts,1)
    def test_intake_zero_arg_factory_sdk_guard(self):
        from billing_runtime_v5 import intake_app
        with patch.dict('sys.modules',{'stripe':SimpleNamespace(Webhook=SimpleNamespace(construct_event=lambda *a:None))}),patch('billing_runtime_v5.create_intake_app') as build:
            self.assertIs(intake_app(),build.return_value)
        with patch.dict('sys.modules',{'stripe':SimpleNamespace()}):
            with self.assertRaises(PlanError): intake_app()
    def test_report_sanitizes_and_alerts(self):
        r=report(); r['counts']['error']=1; r['health']['secret']='not_for_logs'
        data,code=worker_report(r); self.assertEqual(code,2); self.assertEqual(data['status'],'attention')
        self.assertNotIn('not_for_logs',json.dumps(data)); self.assertEqual(worker_report(report())[1],0)
    def test_report_rejects_non_numeric(self):
        r=report(); r['counts']['error']='private'
        with self.assertRaises(PlanError): worker_report(r)
    def test_cli_failure_has_no_secret_or_default_action(self):
        with patch('billing_runtime_v5.run_worker',side_effect=RuntimeError('sensitive')) as worker:
            for args in ([],['checkout'],['worker-once']):
                out=io.StringIO()
                with contextlib.redirect_stdout(out): self.assertEqual(main(args,{}),1)
                self.assertEqual(json.loads(out.getvalue()),{'test_only':True,'status':'runtime_failed'})
            worker.assert_called_once()
    def test_cli_exit_attention(self):
        r=report(); r['budget_reached']=True
        with patch('billing_runtime_v5.run_worker',return_value=r),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['worker-once'],{}),2)
