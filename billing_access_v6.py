"""Isolated TEST-only Premium gate. Never import into the public app.

The caller is a server-side pilot, not a component/URL/webhook. A test payment
cannot grant production access. No cached entitlement, Stripe request or write.
"""
from dataclasses import dataclass, field
from contextlib import contextmanager
import hashlib
import hmac
import json
import re
from urllib.parse import urlsplit, parse_qs, unquote
from access_control import role_from_claims, current_claims, _secret_section
from billing_plan_catalog_v1 import require, identifier
from billing_entitlement_v2 import MAX_READ_SECONDS, MAX_EVIDENCE_SECONDS
from billing_runtime_v5 import DATABASE, PREFIX, COLUMNS
from billing_attempt_store_v1 import TABLE as ATTEMPTS
from billing_entitlement_store_v2 import TABLE as ENTITLEMENTS

ROLE = 'hz_billing_v2_test_reader'
READER_COLS = {
    ATTEMPTS: 'account_id attempt_id subscription_id stripe_account_id'.split(),
    ENTITLEMENTS: 'account_id attempt_id state reason started_epoch finished_epoch paid_through expires_at'.split(),
}

@dataclass(frozen=True, repr=False)
class Config:
    database_url: str
    stripe_account: str
    secret: bytes
    testers: frozenset

@dataclass(frozen=True)
class Access:
    role: str
    source: str
    principal: tuple | None = field(default=None, repr=False)

    @property
    def premium(self):
        return self.role in ('admin', 'premium')


def principal_of(claims):
    issuer, subject = claims.get('iss'), claims.get('sub')
    require(isinstance(issuer,str) and isinstance(subject,str) and
            0 < len(issuer) <= 2048 and 0 < len(subject) <= 255 and
            issuer == issuer.strip() and subject == subject.strip() and
            not any(ord(c)<32 or ord(c)==127 for c in issuer+subject), 'invalid_oidc_identity')
    return issuer, subject


def identity(claims, secret):
    """Domain-separated HMAC of exact OIDC issuer and subject, no email.

    This is the account ID to provision in V5's TESTERS list; do not reuse
    legacy sandbox or analytics pseudonyms. Never pass an ID from the browser.
    """
    require(isinstance(secret,bytes) and len(secret)>=32,'invalid_billing_secret')
    payload=json.dumps(principal_of(claims),ensure_ascii=True,separators=(',',':')).encode('ascii')
    return hmac.new(secret,b'hoopzaro/billing-v2-test/oidc/v1\0'+payload,hashlib.sha256).hexdigest()


def load_config(env):
    require(env.get(PREFIX+'RUNTIME_ENABLED')=='true' and
            env.get(PREFIX+'RUNTIME_ROLE')=='reader' and
            env.get(PREFIX+'PILOT_ACCESS_ENABLED')=='true','pilot_access_disabled')
    require(not any(env.get(PREFIX+x) for x in (
        'CHECKOUT_DATABASE_URL','WORKER_DATABASE_URL','INTAKE_DATABASE_URL',
        'CHECKOUT_STRIPE_KEY','WORKER_STRIPE_KEY','INTAKE_WEBHOOK_SECRET')),'mixed_runtime_credentials')
    url=env.get(PREFIX+'READER_DATABASE_URL','')
    try:
        u=urlsplit(url); port=u.port
        ok=(u.scheme in ('postgres','postgresql') and bool(u.hostname) and bool(u.password)
            and unquote(u.username or '')==ROLE and u.path=='/'+DATABASE and not u.fragment
            and parse_qs(u.query,strict_parsing=True)=={'sslmode':['verify-full']}
            and (port is None or 1<=port<=65535) and not re.search(r'[\x00-\x20\x7f]',url))
    except (ValueError,TypeError,AttributeError): ok=False
    require(ok,'invalid_reader_database')
    account=env.get(PREFIX+'STRIPE_ACCOUNT'); require(identifier(account,'acct_'),'invalid_runtime_account')
    secret=env.get(PREFIX+'READER_HMAC_KEY',''); require(isinstance(secret,str) and len(secret.encode())>=32,'invalid_billing_secret')
    raw=env.get(PREFIX+'TESTERS',''); require(isinstance(raw,str),'invalid_runtime_testers')
    ids=raw.split(','); require(0<len(ids)<=10 and len(set(ids))==len(ids) and all(re.fullmatch('[0-9a-f]{64}',a) for a in ids),'invalid_runtime_testers')
    return Config(url,account,secret.encode(),frozenset(ids))


def check_reader(cur):
    cur.execute('SELECT current_database(),current_user,session_user')
    require(cur.fetchone()==(DATABASE,ROLE,ROLE),'wrong_reader_database')
    cur.execute('''SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,
        EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members WHERE member=r.oid),
        has_database_privilege(current_user,current_database(),'CREATE'),
        has_schema_privilege(current_user,'public','CREATE')
        FROM pg_catalog.pg_roles r WHERE rolname=current_user''')
    require(cur.fetchone()==(False,)*8,'excess_reader_role')
    for table,cols in COLUMNS.items():
        qualified='public.'+table
        cur.execute('''SELECT has_table_privilege(current_user,%s,'DELETE'),
            has_table_privilege(current_user,%s,'TRUNCATE'),has_table_privilege(current_user,%s,'TRIGGER')''',(qualified,)*3)
        require(cur.fetchone()==(False,)*3,'excess_reader_table_grant')
        cur.execute('''SELECT a.attname,p.priv,has_column_privilege(current_user,%s,a.attname,p.priv)
            FROM pg_catalog.pg_attribute a CROSS JOIN (VALUES ('SELECT'),('INSERT'),('UPDATE'),('REFERENCES')) p(priv)
            WHERE a.attrelid=%s::regclass AND a.attnum>0 AND NOT a.attisdropped''',(qualified,qualified))
        actual={(col,priv):allowed for col,priv,allowed in cur.fetchall()}
        expected={(col,priv):priv=='SELECT' and col in READER_COLS.get(table,())
                  for col in cols for priv in ('SELECT','INSERT','UPDATE','REFERENCES')}
        require(actual==expected,'unexpected_reader_column_grant')


def reader_transaction(config):
    @contextmanager
    def tx():
        import psycopg
        with psycopg.connect(config.database_url,connect_timeout=3) as conn, conn.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            cur.execute('SET LOCAL search_path = pg_catalog, public')
            cur.execute("SET LOCAL statement_timeout = '4s'")
            cur.execute("SET LOCAL lock_timeout = '2s'")
            check_reader(cur)
            yield cur,'%s','floor(extract(epoch from clock_timestamp()))::bigint'
    return tx


def read_grant(tx, account, stripe_account):
    """Check a fresh DB-clock snapshot, tied to the current Stripe account."""
    with tx() as (cur,p,clock):
        row=cur.execute(f'''SELECT e.state,e.reason,e.started_epoch,e.finished_epoch,
          e.paid_through,e.expires_at,{clock} FROM {ENTITLEMENTS} e JOIN {ATTEMPTS} a
          ON a.account_id=e.account_id AND a.attempt_id=e.attempt_id
          WHERE e.account_id={p} AND a.stripe_account_id={p} AND a.subscription_id IS NOT NULL''',
          (account,stripe_account)).fetchone()
        if row is None: return False
        state,reason,start,finish,paid,expiry,now=row
        return (state=='allowed' and reason=='verified_test_payment' and
                all(type(v) is int for v in (start,finish,paid,expiry,now)) and
                0<start<=finish<=now<expiry<=paid and finish-start<=MAX_READ_SECONDS and
                expiry<=start+MAX_EVIDENCE_SECONDS)


def pilot_access(claims, access, config=None, tx=None, *, now=None):
    """Existing staff/manual roles unchanged; only FREE may gain pilot Premium.

    Caller must supply verified OIDC claims. A DB fault never grants access.
    Public access_control.current_role() intentionally remains untouched.
    """
    try:
        base=role_from_claims(claims,access,now=now)
        if base=='guest': return Access('guest','existing_role')
        principal=principal_of(claims)
    except Exception:
        return Access('guest','invalid_identity')
    if base!='free': return Access(base,'existing_role',principal)
    if config is None: return Access('free','pilot_disabled',principal)
    try:
        aid=identity(claims,config.secret)
        if aid not in config.testers: return Access('free','not_pilot_tester',principal)
        if read_grant(tx or reader_transaction(config),aid,config.stripe_account) is True:
            return Access('premium','verified_test_payment',principal)
    except Exception:
        return Access('free','verification_unavailable',principal)
    return Access('free','no_valid_test_payment',principal)


def current_pilot_access(env):
    try: config=load_config(env)
    except Exception: config=None
    return pilot_access(current_claims(),_secret_section('access'),config)


def guarded_pilot_call(authorize, operation):
    """Pilot protected action: check before and after read-only computation.

    No session caching. Not for mutating operations. The second check cannot
    retract results previously delivered to a browser. No use in public app.
    """
    before=authorize()
    if not before.premium: return None
    result=operation()
    after=authorize()
    return result if after==before and after.premium else None
