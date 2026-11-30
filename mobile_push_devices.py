"""Store opt-in push registrations for verified native accounts."""

from dataclasses import dataclass, field
from hashlib import sha256
import json
import logging
import os

import psycopg


LOGGER = logging.getLogger(__name__)
PUSH_TOPICS = frozenset(("fixture_reminders", "game_results", "injury_updates", "release_updates"))


class InvalidDevice(ValueError):
    pass


class DeviceConflict(RuntimeError):
    pass


class PushAccountDisabled(RuntimeError):
    pass


class PushDevicesUnavailable(RuntimeError):
    pass


async def device_payload(request):
    if request.headers.get("Content-Type", "").partition(";")[0].strip().lower() != "application/json":
        raise InvalidDevice
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 32768:
            raise InvalidDevice
        raw.extend(chunk)
    try:
        device = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise InvalidDevice from exc
    if not isinstance(device, dict) or set(device) != {"platform", "token", "topics"}:
        raise InvalidDevice
    platform, token, topics = device["platform"], device["token"], device["topics"]
    if (platform not in ("ios", "android")
            or not isinstance(token, str) or not 1 <= len(token) <= 4096
            or any(not "!" <= char <= "~" for char in token)
            or not isinstance(topics, list) or len(topics) > len(PUSH_TOPICS)
            or any(not isinstance(topic, str) or topic not in PUSH_TOPICS for topic in topics)
            or len(set(topics)) != len(topics)):
        raise InvalidDevice
    return platform, token, sorted(topics)


@dataclass(frozen=True)
class MobilePushDevices:
    url: str = field(repr=False)

    def _query(self, sql, args):
        try:
            with psycopg.connect(self.url, connect_timeout=4) as conn:
                # Observe account closures committed while the registration waits for its lock.
                conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                conn.execute("SET LOCAL statement_timeout = '4s'")
                result = conn.execute(sql, args)
                return result.fetchone() if result.description is not None else None
        except psycopg.errors.UniqueViolation:
            raise DeviceConflict from None
        except psycopg.Error as error:
            if error.sqlstate == "HZ001":
                raise PushAccountDisabled from None
            LOGGER.warning("Mobile push device storage unavailable: %s", type(error).__name__)
            raise PushDevicesUnavailable from None

    def put(self, installation_id, principal, platform, token, topics):
        if not topics:
            self.remove(installation_id, principal)
            return
        recorded = self._query("""
            INSERT INTO public.hz_mobile_push_devices
                (installation_id, account_id, platform, push_token, token_digest, topics)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (installation_id) DO UPDATE
            SET platform = EXCLUDED.platform, push_token = EXCLUDED.push_token,
                token_digest = EXCLUDED.token_digest, topics = EXCLUDED.topics
            WHERE hz_mobile_push_devices.account_id = EXCLUDED.account_id
            RETURNING installation_id
        """, (installation_id, principal, platform, token, sha256(token.encode("ascii")).digest(), topics))
        if recorded is None:
            raise DeviceConflict

    def remove(self, installation_id, principal):
        self._query("""
            DELETE FROM public.hz_mobile_push_devices
            WHERE installation_id = %s AND account_id = %s
        """, (installation_id, principal))


def configured_push_devices():
    url = os.environ.get("HOOPZARO_MOBILE_DEVICES_DATABASE_URL", "").strip()
    return MobilePushDevices(url) if url else None
