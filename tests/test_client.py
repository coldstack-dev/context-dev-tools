"""Offline unit tests for ContextDevClient, redirect credential safety, and webhook HMAC verification."""

from __future__ import annotations

import hashlib
import hmac
import http.server
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from context_dev_tools.client import (
    ContextDevClient,
    ContextDevError,
    resolve_api_key,
    safe_slug,
    validate_public_url,
    verify_webhook_signature,
)


def _dummy_hmac_key() -> str:
    return "whsec_" + "unit_test_fixture"


class _StubHandler(http.server.BaseHTTPRequestHandler):
    redirect_target_port: int = 0
    last_auth_on_target: str | None = None

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, body: dict, headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/v1/redirect-other-origin":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.redirect_target_port}/v1/landed")
            self.end_headers()
            return
        if self.path == "/v1/landed":
            _StubHandler.last_auth_on_target = self.headers.get("Authorization")
            self._send_json(200, {"landed": True}, {"X-Credits-Used": "0"})
            return
        if self.path.startswith("/v1/org/usage"):
            self._send_json(
                200,
                {"credits_remaining": 1000, "plan": "free"},
                {"X-Credits-Used": "0", "X-Request-Id": "req-usage-1"},
            )
            return
        if self.path.startswith("/read/"):
            auth_present = "Authorization" in self.headers
            body = f"Title: Example\nAuth:{auth_present}\nFormat:{self.headers.get('X-Return-Format')}"
            raw = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Request-Id", "req-read-1")
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path.startswith("/v1/zdr-missing"):
            self._send_json(200, {"ok": True}, {"X-Credits-Used": "1"})
            return
        if self.path.startswith("/v1/zdr-ok"):
            self._send_json(200, {"ok": True}, {"X-Credits-Used": "1", "X-Context-ZDR": "true"})
            return
        self._send_json(404, {"message": "Not found", "error_code": "NOT_FOUND"})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)
        if self.path.startswith("/v1/over-budget"):
            self._send_json(
                402,
                {"message": "Insufficient credits", "error_code": "USAGE_EXCEEDED", "request_id": "req-402"},
            )
            return
        if self.path.startswith("/v1/rate-limited"):
            self._send_json(
                429,
                {"message": "Too many concurrent requests", "error_code": "RATE_LIMITED"},
                {"Retry-After": "3"},
            )
            return
        self._send_json(200, {"ok": True, "key_metadata": {"credits_consumed": 2}})


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("localhost", 0), _StubHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

        cls.other_server = http.server.ThreadingHTTPServer(("localhost", 0), _StubHandler)
        _StubHandler.redirect_target_port = cls.other_server.server_address[1]
        cls.other_thread = threading.Thread(target=cls.other_server.serve_forever, daemon=True)
        cls.other_thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.other_server.shutdown()
        cls.other_server.server_close()

    def _client(self, bearer: str | None = "fixture_bearer") -> ContextDevClient:
        return ContextDevClient(
            api_key=bearer,
            api_base=f"http://localhost:{self.port}/v1",
            reader_base=f"http://localhost:{self.port}/read",
            search_base=f"http://localhost:{self.port}/search",
            delay_seconds=0.0,
            tool_name="unit-test",
        )

    def test_validate_public_url_rejects_bad_schemes_and_userinfo(self) -> None:
        self.assertEqual(validate_public_url("https://example.com/a"), "https://example.com/a")
        with self.assertRaises(ContextDevError):
            validate_public_url("file:///etc/passwd")
        with self.assertRaises(ContextDevError):
            validate_public_url("javascript:alert(1)")
        with self.assertRaises(ContextDevError):
            validate_public_url(f"https://{'u'}:{'p'}@example.com/a")

    def test_safe_slug_blocks_traversal(self) -> None:
        self.assertNotIn("..", safe_slug("../../etc/passwd"))
        self.assertNotIn("/", safe_slug("a/b/c"))
        self.assertEqual(safe_slug("..."), "item")

    def test_resolve_api_key_enforces_0600_on_posix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "k.key"
            p.write_text("  fixture_value \n", encoding="utf-8")
            if os.name == "posix":
                os.chmod(p, 0o644)
                with self.assertRaises(ContextDevError):
                    resolve_api_key(p)
                os.chmod(p, 0o600)
            self.assertEqual(resolve_api_key(p), "fixture_value")
            with self.assertRaises(ContextDevError):
                resolve_api_key(Path(tmp) / "missing.key")

    def test_cross_origin_redirect_strips_authorization(self) -> None:
        _StubHandler.last_auth_on_target = "UNSET"
        client = self._client(bearer="fixture_secret_token")
        resp = client.request_json("GET", "/redirect-other-origin")
        self.assertTrue(resp["landed"])
        self.assertIsNone(_StubHandler.last_auth_on_target)

    def test_keyless_and_keyed_shortcut_headers(self) -> None:
        client = self._client(bearer="should_not_be_sent")
        text, receipt = client.shortcut_get("read", "https://example.com", keyless=True)
        self.assertIn("Auth:False", str(text))
        self.assertEqual(receipt.credits_used, 0)

        # Keyed without X-Credits-Used header does not fabricate 1 credit
        _, receipt_keyed = client.shortcut_get("read", "https://example.com", keyless=False)
        self.assertEqual(receipt_keyed.credits_used, 0)
        self.assertIn("absent", receipt_keyed.note or "")

    def test_error_status_402_and_429_preserved(self) -> None:
        client = self._client()
        with self.assertRaises(ContextDevError) as ctx402:
            client.request_json("POST", "/over-budget", json_body={})
        self.assertEqual(ctx402.exception.status, 402)
        self.assertEqual(ctx402.exception.error_code, "USAGE_EXCEEDED")

        with self.assertRaises(ContextDevError) as ctx429:
            client.request_json("POST", "/rate-limited", json_body={})
        self.assertEqual(ctx429.exception.status, 429)
        self.assertEqual(ctx429.exception.retry_after, 3.0)

    def test_zdr_header_verification_fails_closed(self) -> None:
        client = self._client()
        with self.assertRaises(ContextDevError) as ctx:
            client.request_json("GET", "/zdr-missing", expect_zdr=True)
        self.assertEqual(ctx.exception.error_code, "ZDR_UNCONFIRMED")

        resp = client.request_json("GET", "/zdr-ok", expect_zdr=True)
        self.assertTrue(resp["ok"])
        self.assertTrue(client.ledger.calls[-1].zdr_confirmed)

    def test_verify_webhook_signature_strict(self) -> None:
        signing_key = _dummy_hmac_key()
        body = b'{"event":"change.detected","id":"evt_1"}'
        ts = int(time.time())
        digest = hmac.new(signing_key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
        header = f"t={ts},v1={digest}"

        self.assertTrue(verify_webhook_signature(body, header, signing_key, now=float(ts)))
        self.assertFalse(verify_webhook_signature(body + b" ", header, signing_key, now=float(ts)))
        self.assertFalse(verify_webhook_signature(body, header, signing_key, now=float(ts + 301)))
        self.assertFalse(verify_webhook_signature(body, f"t={ts},t={ts},v1={digest}", signing_key, now=float(ts)))
        self.assertFalse(verify_webhook_signature(body, header, "whsec_other", now=float(ts)))


if __name__ == "__main__":
    unittest.main()
