"""One completed Player Props request per verified Free account and Warsaw day."""

from dataclasses import dataclass, field
from datetime import date, datetime
from hashlib import sha256
import hmac
import logging
import os
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg

LOGGER = logging.getLogger(__name__)
WARSAW = ZoneInfo("Europe/Warsaw")


class DailyPropsUsed(Exception):
    pass


class DailyPropsUnavailable(Exception):
    pass


@dataclass(frozen=True)
class DailyPropsReceipt:
    analysis: object
    day: date


def warsaw_quota_day():
    return datetime.now(WARSAW).date()


def scope_daily_props_result(result):
    market = result["market"]
    keys = ("date", "matchup", "venue", market)
    games = [{key: game.get(key) for key in keys} for game in result["games"]]
    if not any(game[market] is not None for game in games):
        raise ValueError("Brak potwierdzonych występów dla wybranego rynku.")
    return {**result, "games": games, "analysis_scope": "single"}


@dataclass(frozen=True)
class DailyPropsQuota:
    url: str = field(repr=False)
    secret: bytes = field(repr=False)

    def _query(self, statement, parameters):
        try:
            with psycopg.connect(self.url, connect_timeout=4) as conn:
                conn.execute("SET LOCAL statement_timeout = '4s'")
                return conn.execute(statement, parameters).fetchone()
        except psycopg.Error as error:
            LOGGER.warning("Daily Props storage unavailable: %s", type(error).__name__)
            raise DailyPropsUnavailable from None

    def _account_id(self, principal):
        if not principal or principal == "guest":
            raise DailyPropsUnavailable
        return hmac.new(self.secret, principal.encode(), sha256).hexdigest()

    def status(self, principal):
        """Read availability and next Warsaw midnight without claiming a slot."""
        available, resets_at = self._query(
            """
            WITH clock AS (
                SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Warsaw')::date AS today
            )
            SELECT COALESCE((
                SELECT q.quota_day < clock.today OR
                    (q.quota_day = clock.today AND NOT q.completed AND q.expires_at <= CURRENT_TIMESTAMP)
                FROM public.hz_props_free_daily AS q
                WHERE q.account_id = %s
            ), true),
            (clock.today + 1)::timestamp AT TIME ZONE 'Europe/Warsaw'
            FROM clock
            """,
            (self._account_id(principal),),
        )
        return int(available), resets_at

    def run(self, principal, analyse, query):
        return self.run_with_receipt(principal, analyse, query).analysis

    def run_with_receipt(self, principal, analyse, query):
        account_id = self._account_id(principal)
        token = uuid4()
        claimed = self._query(
            """
            INSERT INTO public.hz_props_free_daily (account_id, quota_day, token, expires_at)
            VALUES (%s, (CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Warsaw')::date,
                    %s, CURRENT_TIMESTAMP + interval '3 minutes')
            ON CONFLICT (account_id) DO UPDATE SET
                quota_day = EXCLUDED.quota_day, token = EXCLUDED.token,
                expires_at = EXCLUDED.expires_at, completed = false
            WHERE hz_props_free_daily.quota_day < EXCLUDED.quota_day
               OR (hz_props_free_daily.quota_day = EXCLUDED.quota_day
                   AND NOT hz_props_free_daily.completed
                   AND hz_props_free_daily.expires_at <= CURRENT_TIMESTAMP)
            RETURNING token
            """,
            (account_id, token),
        )
        if claimed is None:
            raise DailyPropsUsed
        try:
            result = analyse(query)
            if result is None:
                raise ValueError("Brak danych do analizy.")
        except Exception:
            try:
                self._query(
                    """
                    DELETE FROM public.hz_props_free_daily
                    WHERE account_id = %s AND token = %s AND NOT completed
                    RETURNING token
                    """,
                    (account_id, token),
                )
            except DailyPropsUnavailable:
                # A transient write failure leaves only the timed reservation.
                pass
            raise
        confirmed = self._query(
            """
            UPDATE public.hz_props_free_daily SET completed = true
            WHERE account_id = %s AND token = %s AND NOT completed
              AND expires_at > CURRENT_TIMESTAMP
              AND quota_day = (CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Warsaw')::date
            RETURNING quota_day
            """,
            (account_id, token),
        )
        if confirmed is None:
            raise DailyPropsUnavailable
        return DailyPropsReceipt(result, confirmed[0])


def configured_daily_quota():
    if os.environ.get("HOOPZARO_PROPS_QUOTA_ENABLED") != "true":
        return None
    url = os.environ.get("HOOPZARO_PROPS_QUOTA_DATABASE_URL", "").strip()
    secret = os.environ.get("HOOPZARO_PROPS_QUOTA_HMAC_KEY", "").encode()
    if not url or len(secret) < 32:
        return None
    return DailyPropsQuota(url, secret)
