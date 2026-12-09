"""Persist display settings for the verified account, independently of quota."""

import logging
import os

import account_registry

_logger = logging.getLogger(__name__)


def enabled():
    return (
        os.environ.get("HOOPZARO_ACCOUNT_DISPLAY_PREFERENCES_ENABLED", "").strip().lower() == "true"
        and account_registry.registry_enabled()
    )


def load():
    """Return (storage_available, preferences) without creating an account row."""
    try:
        account, _ = account_registry._identity()
        if not account:
            return False, None
        with account_registry._connect(account_registry.account_database_url()) as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT language, time_zone, hour_cycle FROM hoopzaro_account_display_preferences
                   WHERE account_id = %s""",
                (account,),
            )
            row = cur.fetchone()
        return True, dict(zip(("language", "timeZone", "hourCycle"), row)) if row else None
    except Exception as exc:
        _logger.warning("Display preferences read unavailable: %s", type(exc).__name__)
        return False, None


def save(settings):
    """Store one validated snapshot, keyed only by the server's verified identity."""
    try:
        account, role = account_registry._identity()
        if not account:
            return False
        with account_registry._connect(account_registry.account_database_url()) as conn, conn.cursor() as cur:
            account_registry._observe(cur, account, role)
            cur.execute(
                """INSERT INTO hoopzaro_account_display_preferences (account_id, language, time_zone, hour_cycle)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (account_id) DO UPDATE SET
                       language = EXCLUDED.language, time_zone = EXCLUDED.time_zone, hour_cycle = EXCLUDED.hour_cycle""",
                (account, settings["language"], settings["timeZone"], settings["hourCycle"]),
            )
        return True
    except Exception as exc:
        _logger.warning("Display preferences write unavailable: %s", type(exc).__name__)
        return False
