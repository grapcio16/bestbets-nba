"""Verified push device registration with isolated synthetic accounts."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
from pathlib import Path
from time import monotonic, sleep
from unittest import TestCase, skipUnless
from unittest.mock import create_autospec
from uuid import uuid4

import psycopg
from starlette.testclient import TestClient

from account_deletion_requests import AccountDeletionRequests
from mobile_account_api import account_api
from mobile_push_devices import MobilePushDevices, PushDevicesUnavailable
import test_mobile_account_api as mobile_auth


API_DSN = "postgresql://hz_mobile_devices_api:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
DEVICE_URL = "/v1/devices/"


class MobilePushDeviceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        mobile_auth.MobileAccessTests.setUpClass()
        cls.identity = mobile_auth.MobileAccessTests()
        cls.config = cls.identity.config

    def auth(self, subject=None):
        return {"Authorization": f"Bearer {self.identity.token(subject or str(uuid4()))}"}

    def test_validation_and_unavailable_storage(self):
        devices = create_autospec(MobilePushDevices, instance=True)
        devices.put.side_effect = PushDevicesUnavailable
        valid = {"platform": "ios", "token": "fixture-token", "topics": ["game_results"]}
        route = DEVICE_URL + str(uuid4())
        headers = self.auth()
        with TestClient(account_api(self.config, None, push_devices=devices)) as client:
            self.assertEqual(client.put(route, json=valid).status_code, 401)
            self.assertEqual(client.delete(DEVICE_URL + "bad-id", headers=headers).status_code, 422)
            for change in (
                {"platform": "desktop"}, {"token": "white space"}, {"token": "x" * 4097},
                {"topics": ["unknown"]}, {"topics": ["game_results", "game_results"]},
                {"topics": [{}]}, {"account_id": "other"},
            ):
                self.assertEqual(client.put(route, json={**valid, **change}, headers=headers).status_code, 422)
            self.assertEqual(client.put(route, content=b"x" * 32769, headers={
                **headers, "Content-Type": "application/json",
            }).status_code, 422)
            devices.put.assert_not_called()
            self.assertEqual(client.put(route, json=valid, headers=headers).status_code, 503)
        with TestClient(account_api(self.config, None)) as client:
            self.assertEqual(client.delete(route, headers=headers).status_code, 503)

    def test_closed_account_cannot_register_devices(self):
        deletion = create_autospec(AccountDeletionRequests, instance=True)
        deletion.mobile_disabled.return_value = True
        devices = create_autospec(MobilePushDevices, instance=True)
        config = {**self.config, "mobile_deletion_closure": True}
        with TestClient(account_api(config, None, deletion, push_devices=devices)) as client:
            response = client.delete(DEVICE_URL + str(uuid4()), headers=self.auth())
            self.assertEqual(response.status_code, 403)
        devices.remove.assert_not_called()

    @skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture database required")
    def test_registration_rotation_opt_out_and_account_isolation(self):
        migration = Path(__file__).with_name("migrations") / "20261130_mobile_push_devices.sql"
        with psycopg.connect(mobile_auth.OWNER) as conn:
            conn.execute("""
                DO $$ BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hz_mobile_devices_api') THEN
                        CREATE ROLE hz_mobile_devices_api LOGIN PASSWORD 'fixture';
                    END IF;
                END $$;
            """)
            conn.execute(migration.read_text())

        subject, installation = str(uuid4()), uuid4()
        owner, other = self.auth(subject), self.auth()
        route = DEVICE_URL + str(installation)
        payload = {"platform": "android", "token": (uuid4().hex * 128), "topics": ["injury_updates", "game_results"]}
        replacement = uuid4().hex
        store = MobilePushDevices(API_DSN)

        def stored():
            with psycopg.connect(mobile_auth.OWNER) as conn:
                return conn.execute("""
                    SELECT account_id, push_token, topics FROM public.hz_mobile_push_devices
                    WHERE installation_id = %s
                """, (installation,)).fetchone()

        with TestClient(account_api(self.config, None, push_devices=store)) as client:
            with ThreadPoolExecutor(max_workers=4) as threads:
                statuses = list(threads.map(lambda _: client.put(route, json=payload, headers=owner).status_code, range(8)))
            self.assertEqual(statuses, [204] * 8)
            self.assertEqual(client.put(route, json=payload, headers=other).status_code, 409)
            self.assertEqual(client.put(DEVICE_URL + str(uuid4()), json=payload, headers=other).status_code, 409)
            self.assertEqual(client.delete(route, headers=other).status_code, 204)
            self.assertEqual(stored(), (f"https://oidc-fixture.example.invalid|{subject}", payload["token"],
                                        ["game_results", "injury_updates"]))

            rotated = client.put(route, json={**payload, "token": replacement, "topics": ["release_updates"]}, headers=owner)
            self.assertEqual(rotated.status_code, 204)
            self.assertEqual(rotated.headers["Cache-Control"], "no-store")
            self.assertEqual(stored()[1:], (replacement, ["release_updates"]))
            self.assertEqual(client.put(route, json={**payload, "topics": []}, headers=owner).status_code, 204)
            self.assertIsNone(stored())
            self.assertEqual(client.put(route, json={**payload, "platform": "ios"}, headers=other).status_code, 204)
            for _ in range(2):
                self.assertEqual(client.delete(route, headers=other).status_code, 204)

    @skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture database required")
    def test_operator_purges_devices_and_rejects_registration_already_in_flight(self):
        migrations = Path(__file__).with_name("migrations")
        with psycopg.connect(mobile_auth.OWNER) as conn:
            for role in ("hz_account_deletion_api", "hz_account_deletion_operator", "hz_mobile_devices_api"):
                conn.execute(f"""
                    DO $$ BEGIN
                        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{role}') THEN
                            CREATE ROLE {role} LOGIN PASSWORD 'fixture';
                        END IF;
                    END $$;
                """)
            for migration in (
                "20261130_account_deletion_requests.sql", "20261130_account_mobile_closure.sql",
                "20261130_mobile_push_devices.sql", "20261130_mobile_push_devices_closure.sql",
            ):
                conn.execute((migrations / migration).read_text())

        owner, other = str(uuid4()), str(uuid4())
        now = int(datetime.now(timezone.utc).timestamp())
        owner_token = self.identity.token(owner, oidc={"auth_time": now})
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        other_headers = self.auth(other)
        route, opt_in = DEVICE_URL + str(uuid4()), DEVICE_URL + str(uuid4())
        owner_payload = {"platform": "ios", "token": uuid4().hex, "topics": ["game_results"]}
        other_payload = {**owner_payload, "token": uuid4().hex}
        deletion = AccountDeletionRequests(mobile_auth.DELETION_DSN)
        devices = MobilePushDevices(API_DSN)
        config = {**self.config, "mobile_deletion_closure": True}
        operator_dsn = "postgresql://hz_account_deletion_operator:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
        disable = "SELECT public.hz_disable_mobile_account_for_deletion(%s)"

        with TestClient(account_api(config, None, deletion, push_devices=devices)) as client:
            self.assertEqual(client.put(route, json=owner_payload, headers=owner_headers).status_code, 204)
            self.assertEqual(client.put(opt_in, json=other_payload, headers=other_headers).status_code, 204)
            receipt = self.identity.delete_request(client, owner_token, uuid4())
            self.assertEqual(receipt.status_code, 202)
            request_id = receipt.json()["request_id"]
            with ThreadPoolExecutor(max_workers=1) as worker:
                with psycopg.connect(operator_dsn) as operator:
                    disabled_at = operator.execute(disable, (request_id,)).fetchone()[0]
                    self.assertIsNotNone(disabled_at)
                    in_flight = worker.submit(client.put, route, json=owner_payload, headers=owner_headers)
                    with psycopg.connect(mobile_auth.OWNER, autocommit=True) as monitor:
                        deadline = monotonic() + 3
                        while True:
                            blocked = monitor.execute("""
                                SELECT EXISTS (
                                    SELECT FROM pg_stat_activity
                                    WHERE usename = 'hz_mobile_devices_api'
                                      AND wait_event = 'advisory'
                                      AND %s = ANY(pg_blocking_pids(pid))
                                )
                            """, (operator.info.backend_pid,)).fetchone()[0]
                            if blocked or monotonic() >= deadline:
                                break
                            sleep(0.02)
                    self.assertTrue(blocked, "Registration must reach PostgreSQL before closure commits")
                response = in_flight.result(timeout=5)
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json(), {"error": "mobile_access_disabled"})

        with psycopg.connect(operator_dsn) as operator:
            self.assertEqual(operator.execute(disable, (request_id,)).fetchone()[0], disabled_at)
        with psycopg.connect(mobile_auth.OWNER) as conn:
            active = conn.execute("""
                SELECT account_id FROM public.hz_mobile_push_devices
                WHERE account_id IN (%s, %s)
            """, (f"https://oidc-fixture.example.invalid|{owner}", f"https://oidc-fixture.example.invalid|{other}")).fetchall()
            self.assertEqual(active, [(f"https://oidc-fixture.example.invalid|{other}",)])
