"""Send test-only Stripe events to the WSGI application over loopback."""

from hashlib import sha256
import hmac
from http.client import HTTPConnection
import json
import os
from threading import Thread
import time
import unittest
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, make_server

from billing_sandbox_adapter import VERSION
from billing_sandbox_webhook import application

SECRET = "whsec_local_fixture"


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


class WebhookHTTPTests(unittest.TestCase):
    def test_signed_intake_and_rejected_requests(self):
        event = {"id": "evt_fixture", "object": "event", "type": "invoice.paid",
                 "livemode": False, "api_version": VERSION, "account": "acct_fixture",
                 "data": {"object": {"id": "in_fixture", "object": "invoice"}}}
        env = {
            "HOOPZARO_BILLING_SANDBOX_WEBHOOK_ENABLED": "true",
            "HOOPZARO_BILLING_SANDBOX_WEBHOOK_SECRET": SECRET,
            "HOOPZARO_BILLING_SANDBOX_STRIPE_ACCOUNT": "acct_fixture",
        }

        def signature(body, timestamp=None):
            timestamp = int(time.time()) if timestamp is None else timestamp
            mac = hmac.new(SECRET.encode(), str(timestamp).encode() + b"." + body, sha256)
            return f"t={timestamp},v1={mac.hexdigest()}"

        with make_server("127.0.0.1", 0, application, handler_class=QuietHandler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def request(body, header, method="POST"):
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    conn.request(method, "/stripe/sandbox", body, {"Stripe-Signature": header})
                    response = conn.getresponse()
                    response.read()
                    return response.status
                finally:
                    conn.close()

            try:
                with patch.dict(os.environ, env), patch("billing_sandbox_webhook.record_event") as record:
                    raw = json.dumps(event).encode()
                    self.assertEqual(request(raw, signature(raw)), 204)
                    self.assertEqual(request(raw, signature(raw), method="GET"), 404)
                    self.assertEqual(request(raw + b" ", signature(raw)), 400)
                    self.assertEqual(request(raw, signature(raw, int(time.time()) - 600)), 400)
                    for change in ({"livemode": True}, {"account": "acct_other"},
                                   {"api_version": "invalid"}):
                        wrong = json.dumps({**event, **change}).encode()
                        self.assertEqual(request(wrong, signature(wrong)), 400)
                    record.assert_called_once_with("evt_fixture", "invoice.paid")
                    record.side_effect = RuntimeError("fixture storage offline")
                    self.assertEqual(request(raw, signature(raw)), 503)
            finally:
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
