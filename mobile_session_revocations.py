"""Cross-worker revocation for verified mobile access tokens."""

from dataclasses import dataclass, field
import logging
import os

import psycopg


LOGGER = logging.getLogger(__name__)


class SessionRevocationsUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class MobileSessionRevocations:
    url: str = field(repr=False)

    def _execute(self, query, *parameters):
        try:
            with psycopg.connect(self.url, connect_timeout=4) as conn:
                conn.execute("SET LOCAL statement_timeout = '4s'")
                cursor = conn.execute(query, parameters)
                return cursor.fetchone() if cursor.description is not None else None
        except psycopg.Error as error:
            LOGGER.warning("Mobile session revocations unavailable: %s", type(error).__name__)
            raise SessionRevocationsUnavailable from error

    def contains(self, token_id):
        return self._execute("""
            SELECT 1 FROM public.hz_mobile_session_revocations WHERE token_id = %s
        """, token_id) is not None

    def revoke(self, token_id, expires_at):
        self._execute("""
            INSERT INTO public.hz_mobile_session_revocations (token_id, expires_at)
            VALUES (%s, to_timestamp(%s))
            ON CONFLICT (token_id) DO NOTHING
        """, token_id, expires_at)


def configured_session_revocations():
    url = os.environ.get("HOOPZARO_MOBILE_REVOCATION_DATABASE_URL", "").strip()
    return MobileSessionRevocations(url) if url else None
