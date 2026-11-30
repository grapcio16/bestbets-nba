"""Durable intake for verified account deletion requests."""

from dataclasses import dataclass, field
import logging
import os
from uuid import uuid4

import psycopg


LOGGER = logging.getLogger(__name__)


class DeletionRequestsUnavailable(Exception):
    pass


@dataclass(frozen=True)
class AccountDeletionRequests:
    url: str = field(repr=False)

    def register(self, principal, idempotency_key):
        if not principal or principal == "guest":
            raise ValueError("Verified account required")
        try:
            with psycopg.connect(self.url, connect_timeout=4) as conn:
                conn.execute("SET LOCAL statement_timeout = '4s'")
                request = conn.execute("""
                    INSERT INTO public.hz_account_deletion_requests
                        (request_id, account_id, idempotency_key)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (account_id) DO NOTHING
                    RETURNING request_id
                """, (uuid4(), principal, idempotency_key)).fetchone()
                if request is None:
                    request = conn.execute("""
                        SELECT request_id FROM public.hz_account_deletion_requests
                        WHERE account_id = %s
                    """, (principal,)).fetchone()
            if request is not None:
                return request[0]
        except psycopg.Error as error:
            LOGGER.warning("Account deletion intake unavailable: %s", type(error).__name__)
        raise DeletionRequestsUnavailable


    def receipt(self, principal):
        try:
            with psycopg.connect(self.url, connect_timeout=4) as conn:
                conn.execute("SET LOCAL statement_timeout = '4s'")
                return conn.execute("""
                    SELECT request_id, requested_at
                    FROM public.hz_account_deletion_requests
                    WHERE account_id = %s
                """, (principal,)).fetchone()
        except psycopg.Error as error:
            LOGGER.warning("Account deletion receipt unavailable: %s", type(error).__name__)
            raise DeletionRequestsUnavailable from None


    def mobile_disabled(self, principal):
        try:
            with psycopg.connect(self.url, connect_timeout=4) as conn:
                conn.execute("SET LOCAL statement_timeout = '4s'")
                row = conn.execute("""
                    SELECT mobile_disabled_at IS NOT NULL
                    FROM public.hz_account_deletion_requests
                    WHERE account_id = %s
                """, (principal,)).fetchone()
                return row is not None and row[0]
        except psycopg.Error as error:
            LOGGER.warning("Mobile account closure status unavailable: %s", type(error).__name__)
            raise DeletionRequestsUnavailable from None


def configured_deletion_requests():
    url = os.environ.get("HOOPZARO_ACCOUNT_DELETION_DATABASE_URL", "").strip()
    return AccountDeletionRequests(url) if url else None
