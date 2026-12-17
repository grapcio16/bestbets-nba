"""Atomic daily admission for Player Props. The authenticated server supplies the principal."""
from contextlib import closing, contextmanager
from datetime import datetime
import hashlib
import hmac
import os
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo


class QuotaUsed(Exception):
    """This account has already completed its free analysis for the day."""


class QuotaUnavailable(Exception):
    """The quota store could not confirm or reserve admission."""


def warsaw_day(now=None):
    zone = ZoneInfo("Europe/Warsaw")
    return (now.astimezone(zone) if now is not None else datetime.now(zone)).date()


class PropsQuota:
    def __init__(self, secret, *, url="", local_path=""):
        self.secret = secret
        self.url = url
        self.local_path = local_path

    def _key(self, principal):
        if not principal or principal == "guest":
            raise QuotaUnavailable
        return hmac.new(self.secret, ("hoopzaro/player-props/" + principal).encode(),
                        hashlib.sha256).hexdigest()

    @contextmanager
    def _cursor(self):
        if self.url:
            import psycopg

            try:
                with psycopg.connect(self.url, connect_timeout=3) as connection, connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout = '4s'")
                    yield cursor, "%s"
            except psycopg.Error as error:
                raise QuotaUnavailable from error
            return
        try:
            path = Path(self.local_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path, timeout=4)) as connection, connection:
                connection.execute("""CREATE TABLE IF NOT EXISTS hoopzaro_free_props_quota (
                    account_key TEXT PRIMARY KEY, quota_day TEXT NOT NULL
                )""")
                yield connection, "?"
        except (OSError, sqlite3.Error) as error:
            raise QuotaUnavailable from error

    def remaining(self, principal, day):
        key = self._key(principal)
        with self._cursor() as (cursor, arg):
            used = cursor.execute(
                f"SELECT quota_day FROM hoopzaro_free_props_quota WHERE account_key = {arg}",
                (key,),
            ).fetchone()
        return int(not used or str(used[0]) < day.isoformat())

    def run(self, principal, day, analyze):
        """Reserve inside a transaction and commit only after successful research."""
        key = self._key(principal)
        with self._cursor() as (cursor, arg):
            row = cursor.execute(f"""
                INSERT INTO hoopzaro_free_props_quota (account_key, quota_day)
                VALUES ({arg}, {arg})
                ON CONFLICT (account_key) DO UPDATE SET quota_day = excluded.quota_day
                WHERE hoopzaro_free_props_quota.quota_day < excluded.quota_day
                RETURNING account_key
            """, (key, day.isoformat())).fetchone()
            if row is None:
                raise QuotaUsed
            return analyze()


def configured_quota():
    """Preview uses durable PostgreSQL. SQLite is an explicit local QA option."""
    secret = os.environ.get("HOOPZARO_ACCOUNT_HMAC_KEY", "").encode()
    url = os.environ.get("HOOPZARO_PROPS_QUOTA_DATABASE_URL", "").strip()
    local_path = os.environ.get("HOOPZARO_PROPS_QUOTA_SQLITE_PATH", "").strip()
    if len(secret) < 32 or not (url or local_path):
        return None
    return PropsQuota(secret, url=url, local_path=local_path)
