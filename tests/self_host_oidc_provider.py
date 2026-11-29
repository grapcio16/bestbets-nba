"""Private test provider for the self-host browser smoke."""

import argparse
from base64 import b64encode
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from secrets import token_urlsafe
from time import time
import tomllib
from urllib.parse import parse_qs, urlencode, urlsplit

from joserfc import jwt
from joserfc.jwk import RSAKey


ACCOUNTS = {
    "free": {"sub": "fixture-free", "name": "Staging Free", "email": "free@example.invalid"},
    "admin": {"sub": "fixture-admin", "name": "Staging Admin", "email": "admin@example.invalid"},
}


class TestProvider(HTTPServer):
    def __init__(self, args):
        with args.secrets.open("rb") as secrets:
            auth = tomllib.load(secrets)["auth"]
        self.issuer = args.issuer.rstrip("/")
        self.redirect_uri = auth["redirect_uri"]
        self.client_id = auth["client_id"]
        encoded = b64encode(f"{self.client_id}:{auth['client_secret']}".encode()).decode()
        self.token_auth = f"Basic {encoded}"
        self.key = RSAKey.generate_key(2048, parameters={"kid": "staging-oidc"}, private=True)
        self.requests = {}
        self.codes = {}
        super().__init__((args.bind, args.port), TestHandler)


class TestHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        # Callback URLs carry short-lived authorization codes and state.
        pass

    def respond(self, status, body, content_type="application/json"):
        if content_type == "application/json":
            body = json.dumps(body)
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        provider = self.server
        url = urlsplit(self.path)
        if url.path == "/.well-known/openid-configuration":
            self.respond(200, {
                "issuer": provider.issuer,
                "authorization_endpoint": f"http://127.0.0.1:{provider.server_port}/authorize",
                "token_endpoint": provider.issuer + "/token",
                "jwks_uri": provider.issuer + "/jwks",
                "id_token_signing_alg_values_supported": ["RS256"],
                "response_types_supported": ["code"],
                "subject_types_supported": ["public"],
                "token_endpoint_auth_methods_supported": ["client_secret_basic"],
            })
        elif url.path == "/jwks":
            self.respond(200, {"keys": [provider.key.as_dict(private=False)]})
        elif url.path == "/authorize":
            values = dict(parse_qs(url.query))
            if (values.get("client_id") != [provider.client_id]
                    or values.get("redirect_uri") != [provider.redirect_uri]
                    or values.get("response_type") != ["code"]
                    or not values.get("state") or not values.get("nonce")):
                self.respond(400, {"error": "invalid_request"})
                return
            request_id = token_urlsafe(24)
            provider.requests[request_id] = (values["state"][0], values["nonce"][0], time() + 120)
            buttons = "".join(
                f'<button name="account" value="{role}">{account["name"]}</button>'
                for role, account in ACCOUNTS.items()
            )
            self.respond(200, f'<title>Hoopzaro OIDC fixture</title><form action="/approve" method="post">'
                        f'<input type="hidden" name="request" value="{request_id}">{buttons}</form>', "text/html")
        else:
            self.respond(404, {"error": "not_found"})

    def do_POST(self):
        provider = self.server
        values = dict(parse_qs(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()))
        if self.path == "/approve":
            request = provider.requests.pop(values.get("request", [""])[0], None)
            account = ACCOUNTS.get(values.get("account", [""])[0])
            if not request or not account or request[2] < time():
                self.respond(400, {"error": "invalid_request"})
                return
            state, nonce, _ = request
            code = token_urlsafe(24)
            provider.codes[code] = (account, nonce, time() + 60)
            self.send_response(303)
            self.send_header("Location", provider.redirect_uri + "?" + urlencode({"code": code, "state": state}))
            self.end_headers()
        elif self.path == "/token":
            if (not compare_digest(self.headers.get("Authorization", ""), provider.token_auth)
                    or values.get("grant_type") != ["authorization_code"]
                    or values.get("redirect_uri") != [provider.redirect_uri]):
                self.respond(400, {"error": "invalid_request"})
                return
            grant = provider.codes.pop(values.get("code", [""])[0], None)
            if not grant or grant[2] < time():
                self.respond(400, {"error": "invalid_grant"})
                return
            account, nonce, _ = grant
            now = int(time())
            identity = jwt.encode({"alg": "RS256", "kid": "staging-oidc"}, {
                **account, "iss": provider.issuer, "aud": provider.client_id,
                "email_verified": True, "iat": now, "exp": now + 600, "nonce": nonce,
            }, provider.key)
            self.respond(200, {"id_token": identity, "access_token": token_urlsafe(24),
                               "token_type": "Bearer", "expires_in": 600})
        else:
            self.respond(404, {"error": "not_found"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--issuer", required=True)
    parser.add_argument("--secrets", type=Path, required=True)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8403)
    with TestProvider(parser.parse_args()) as server:
        server.serve_forever()
