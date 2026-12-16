"""Explicitly enabled TEST-only process composition. No scheduler or public routes.

Each process gets one dedicated DB role. Only Checkout receives a write-capable
restricted Stripe test key. Worker stdout/exit status is an aggregate alert
contract for an external supervisor, not delivery to any external service.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
import re
import sys
from urllib.parse import urlsplit, parse_qs, unquote
from billing_attempt_store_v1 import AttemptStore, TABLE as ATTEMPTS, StoreUnavailable
from billing_entitlement_store_v2 import EntitlementStore, TABLE as ENTITLEMENTS
from billing_webhook_v3 import Inbox, make_wsgi, TABLE as EVENTS
from billing_refresh_v41 import RefreshQueue, tick, TABLE as REFRESH
from billing_plan_catalog_v1 import identifier, require, load_catalog, validate_price
from billing_stripe_transport_v4 import StripeTestTransport, BillingService

PREFIX = 'HOOPZARO_BILLING_V2_TEST_'
DATABASE = 'hoopzaro_billing_v2_test'
ROLES = {name: 'hz_billing_v2_test_'+name for name in ('checkout','worker','intake')}
# Explicit expected effective privileges, including column-level restrictions.
COLUMNS = {
    ATTEMPTS: 'account_id attempt_id plan_code price_id product_id created_epoch checkout_id customer_id subscription_id stripe_account_id'.split(),
    ENTITLEMENTS: 'account_id attempt_id generation started_epoch state reason finished_epoch invoice_id paid_through expires_at'.split(),
    EVENTS: 'event_id event_type object_id received_epoch next_epoch state attempts lease_token lease_until last_error'.split(),
    REFRESH: 'account_id next_epoch failures lease_token lease_until last_epoch last_outcome'.split(),
}
GRANTS = {
    'checkout': {ATTEMPTS: {'SELECT': COLUMNS[ATTEMPTS], 'INSERT': COLUMNS[ATTEMPTS][:6], 'UPDATE': ['checkout_id','stripe_account_id']}},
    'worker': {ATTEMPTS: {'SELECT': COLUMNS[ATTEMPTS], 'UPDATE': ['customer_id','subscription_id']},
        ENTITLEMENTS: {'SELECT': COLUMNS[ENTITLEMENTS], 'INSERT': COLUMNS[ENTITLEMENTS][:6], 'UPDATE': COLUMNS[ENTITLEMENTS][2:]},
        EVENTS: {'SELECT': COLUMNS[EVENTS], 'UPDATE': ['state','attempts','next_epoch','lease_token','lease_until','last_error']},
        REFRESH: {'SELECT': COLUMNS[REFRESH], 'INSERT': COLUMNS[REFRESH][:3], 'UPDATE': COLUMNS[REFRESH][1:]}},
    'intake': {EVENTS: {'SELECT': COLUMNS[EVENTS][:3], 'INSERT': COLUMNS[EVENTS][:7]}},
}

@dataclass(frozen=True, repr=False)
class Config:
    role: str
    account: str
    database_url: str
    credential: str
    testers: tuple
    catalog: object


def validate_database_url(url, role):
    try:
        u=urlsplit(url); port=u.port
        valid=(role in ROLES and u.scheme in ('postgres','postgresql') and bool(u.hostname)
            and bool(u.password) and unquote(u.username or '')==ROLES[role]
            and u.path=='/'+DATABASE and not u.fragment
            and parse_qs(u.query,strict_parsing=True)=={'sslmode':['verify-full']}
            and (port is None or 1<=port<=65535) and not re.search(r'[\x00-\x20\x7f]',url))
    except (ValueError,TypeError,AttributeError): valid=False
    require(valid,'invalid_runtime_database')


def load_config(env, role):
    require(role in ROLES and env.get(PREFIX+'RUNTIME_ENABLED')=='true'
            and env.get(PREFIX+'RUNTIME_ROLE')==role,'runtime_disabled_or_wrong_role')
    account=env.get(PREFIX+'STRIPE_ACCOUNT'); require(identifier(account,'acct_'),'invalid_runtime_account')
    # Reject other roles' credentials even if this role would not consume them.
    fields={r: (r.upper()+'_DATABASE_URL',r.upper()+('_WEBHOOK_SECRET' if r=='intake' else '_STRIPE_KEY')) for r in ROLES}
    require(not any(env.get(PREFIX+f) for r,fs in fields.items() if r!=role for f in fs),'mixed_runtime_credentials')
    db,key=(env.get(PREFIX+f) for f in fields[role]); validate_database_url(db,role)
    require(identifier(key,'whsec_') if role=='intake' else
        isinstance(key,str) and re.fullmatch(r'rk_test_[A-Za-z0-9_]{10,}',key) is not None,'invalid_runtime_credential')
    testers=(); catalog=None
    if role!='intake':
        raw=env.get(PREFIX+'TESTERS',''); require(isinstance(raw,str),'invalid_runtime_testers')
        testers=tuple(raw.split(','))
        require(0<len(testers)<=10 and len(set(testers))==len(testers) and
            all(re.fullmatch('[0-9a-f]{64}',a) for a in testers),'invalid_runtime_testers')
        catalog=load_catalog(env)
    return Config(role,account,db,key,testers,catalog)


def check_privileges(cur, role):
    """Reject wrong DB, owner-like roles, memberships and excess effective grants.
    Includes PUBLIC grants via has_*_privilege. The dedicated DB must contain
    only test data; this is not a general audit of every DB object/function.
    """
    expected=ROLES[role]
    cur.execute('SELECT current_database(),current_user,session_user')
    require(cur.fetchone()==(DATABASE,expected,expected),'wrong_runtime_database')
    cur.execute('''SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,
        EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members WHERE member=r.oid),
        has_database_privilege(current_user,current_database(),'CREATE'),
        has_schema_privilege(current_user,'public','CREATE')
        FROM pg_catalog.pg_roles r WHERE rolname=current_user''')
    require(cur.fetchone()==(False,)*8,'excess_runtime_role')
    for table,cols in COLUMNS.items():
        qualified='public.'+table
        cur.execute('''SELECT has_table_privilege(current_user,%s,'DELETE'),
            has_table_privilege(current_user,%s,'TRUNCATE'),has_table_privilege(current_user,%s,'TRIGGER')''',(qualified,)*3)
        require(cur.fetchone()==(False,)*3,'excess_runtime_table_grant')
        cur.execute('''SELECT a.attname,p.priv,has_column_privilege(current_user,%s,a.attname,p.priv)
            FROM pg_catalog.pg_attribute a CROSS JOIN (VALUES ('SELECT'),('INSERT'),('UPDATE'),('REFERENCES')) p(priv)
            WHERE a.attrelid=%s::regclass AND a.attnum>0 AND NOT a.attisdropped''',(qualified,qualified))
        actual={(col,priv):allowed for col,priv,allowed in cur.fetchall()}
        allowed=GRANTS[role].get(table,{})
        target={(col,priv):col in allowed.get(priv,[]) for col in cols for priv in ('SELECT','INSERT','UPDATE','REFERENCES')}
        require(actual==target,'unexpected_runtime_column_grant')


def transaction_factory(config):
    validate_database_url(config.database_url,config.role)
    @contextmanager
    def tx():
        import psycopg
        try:
            with psycopg.connect(config.database_url,connect_timeout=4) as conn, conn.cursor() as cur:
                cur.execute("SET LOCAL search_path = pg_catalog, public")
                cur.execute("SET LOCAL statement_timeout = '6s'")
                cur.execute("SET LOCAL lock_timeout = '3s'")
                check_privileges(cur,config.role)
                yield cur,'%s','floor(extract(epoch from clock_timestamp()))::bigint'
        except psycopg.Error:
            raise StoreUnavailable('runtime_database_unavailable') from None
    return tx


def build_service(config, tx):
    require(config.role in ('checkout','worker'),'invalid_service_role')
    attempts=AttemptStore(tx)
    api=StripeTestTransport(config.credential,config.account,enabled=True,allow_create=config.role=='checkout')
    return BillingService(attempts,api,config.catalog,lambda a:a in config.testers,enabled=True)


def preflight(config, tx, service=None):
    with tx(): pass  # DB identity and effective permissions verified by factory
    if config.role!='intake':
        require(service is not None,'missing_service')
        service.api.verify_account()
        for plan in config.catalog.values(): validate_price(plan,service.api.get('prices',plan.price_id))


def create_intake_app(env):
    """WSGI factory. No Stripe API key, no checkout or entitlement permissions."""
    config=load_config(env,'intake'); tx=transaction_factory(config)
    preflight(config,tx)
    return make_wsgi(secret=config.credential,account=config.account,inbox=Inbox(tx),enabled=True)


def intake_app():
    """Zero-argument WSGI server factory; fail startup without the real SDK."""
    import stripe
    require(callable(getattr(getattr(stripe,"Webhook",None),"construct_event",None)),
            "missing_webhook_sdk")
    return create_intake_app(os.environ)


def run_worker(env):
    config=load_config(env,'worker'); tx=transaction_factory(config)
    service=build_service(config,tx)
    preflight(config,tx,service)
    attempts=service.attempts
    return tick(service,EntitlementStore(attempts),Inbox(tx),RefreshQueue(attempts),config.testers,enabled=True)


COUNT_KEYS=('checked','waiting','error','lease_lost','event_processed','event_retry','event_other')
HEALTH_KEYS=('unfinished_events','dead_events','expired_event_leases','oldest_unfinished_seconds',
    'bound_checkouts','awaiting_subscription','stale_or_failed_verifications','poll_failures',
    'expired_poll_leases','overdue_polls','long_unbound_checkouts')


def worker_report(result):
    """Only fixed integer/boolean fields may reach supervisor logs."""
    counts=result['counts']; health=result['health']; budget=result['budget_reached']
    require(type(budget) is bool and type(health['attention_required']) is bool,'invalid_worker_report')
    for values,keys in ((counts,COUNT_KEYS),(health,HEALTH_KEYS)):
        require(all(type(values[k]) is int and values[k]>=0 for k in keys),'invalid_worker_report')
    attention=bool(health['attention_required'] or counts['error'] or counts['lease_lost']
        or counts['event_retry'] or counts['event_other'] or budget)
    return {'test_only':True,'status':'attention' if attention else 'ok',
        'counts':{k:counts[k] for k in COUNT_KEYS},'health':{k:health[k] for k in HEALTH_KEYS},
        'budget_reached':budget}, (2 if attention else 0)


def main(argv=None, env=None):
    argv=sys.argv[1:] if argv is None else argv; env=os.environ if env is None else env
    try:
        # No default process, no long-running loop, no checkout command.
        require(argv==['worker-once'],'invalid_runtime_command')
        report,code=worker_report(run_worker(env))
    except Exception:
        report,code={'test_only':True,'status':'runtime_failed'},1
    print(json.dumps(report,sort_keys=True)); return code


if __name__=='__main__':
    raise SystemExit(main())
