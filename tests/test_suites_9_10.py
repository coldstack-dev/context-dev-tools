"""Offline unit tests for Suite 9 (Coding Agents & MCP) & Suite 10 (Solo Creators & Newsletters)."""

from __future__ import annotations

import http.server
import io
import json
import os
import shlex
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from context_dev_tools.cli import _build_parser, main as cli_main
from context_dev_tools.client import ContextDevClient, ContextDevError
from context_dev_tools.suite_09_agents import (
    run_fallback_read,
    run_highlights_save,
    run_kb_sync,
    run_mcp_config,
    run_profile_reader,
)
from context_dev_tools.suite_10_creators import (
    run_guest_prep,
    run_newsletter_engine,
    run_question_bank,
    run_sponsor_card,
    run_tutorial_check,
)


class _MockSuite910API(http.server.BaseHTTPRequestHandler):
    request_count: int = 0
    fail_reader: bool = False
    fail_keyless_scrape: bool = False

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send(self, status: int, obj: dict, credits: int = 1) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Credits-Used", str(credits))
        self.send_header("X-Request-Id", "req-s910-001")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        _MockSuite910API.request_count += 1
        if self.path.startswith("/v1/org/browser/profiles"):
            self._send(200, {"profiles": [{"id": "prof_demo1234", "name": "Staging Portal"}]}, credits=0)
            return
        if self.path.startswith("/v1/web/urls"):
            self._send(
                200,
                {
                    "urls": [
                        {"url": "https://docs.example.com/quickstart"},
                        {"url": "https://docs.example.com/auth"},
                    ]
                },
                credits=1,
            )
            return
        # Reader shortcut mock
        if self.path.startswith("/https://"):
            if _MockSuite910API.fail_reader:
                self.send_response(429)
                self.end_headers()
                return
            body = b"# Quickstart\n\nKeyless reader output.\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Credits-Used", "0")
            self.end_headers()
            self.wfile.write(body)
            return
        self._send(404, {"error": "not_found"}, credits=0)

    def do_POST(self) -> None:  # noqa: N802
        _MockSuite910API.request_count += 1
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        has_auth = bool(self.headers.get("Authorization"))

        if self.path == "/v1/web/scrape":
            if not has_auth and _MockSuite910API.fail_keyless_scrape:
                self._send(429, {"error": "rate_limited"}, credits=0)
                return
            fmts = body.get("formats") or {}
            if fmts.get("highlights"):
                resp_obj: dict = {
                    "highlights": {
                        "requested": True,
                        "success": True,
                        "data": ["[Free Plan] 1,000 renewing monthly credits."],
                    }
                }
                if fmts.get("markdown"):
                    resp_obj["markdown"] = {"requested": True, "success": True, "data": "A" * 4000}
                self._send(200, resp_obj, credits=2)
                return
            if fmts.get("parse"):
                parser = (body.get("parseParams") or {}).get("parser")
                if parser == "reddit-subreddit":
                    self._send(
                        200,
                        {
                            "parsed": {
                                "success": True,
                                "data": {
                                    "posts": [
                                        {
                                            "title": "  \n=How do you handle rate limits?",
                                            "score": 140,
                                            "num_comments": 22,
                                            "permalink": "https://www.reddit.com/r/python/comments/1/test/",
                                        },
                                        {
                                            "title": "Released v2.0 today",
                                            "score": 80,
                                            "num_comments": 5,
                                            "permalink": "https://www.reddit.com/r/python/comments/2/rel/",
                                        },
                                    ]
                                },
                            }
                        },
                        credits=1,
                    )
                    return
                if parser == "tiktok-feed":
                    self._send(
                        200,
                        {
                            "parsed": {
                                "success": True,
                                "data": [
                                    {
                                        "description": "Why does nobody use stdlib anymore?",
                                        "play_count": 5000,
                                        "url": "https://www.tiktok.com/@demo/video/1",
                                    }
                                ],
                            }
                        },
                        credits=1,
                    )
                    return
            if fmts.get("markdown"):
                self._send(
                    200,
                    {"markdown": {"requested": True, "success": True, "data": "# Synced Doc\n\nClean text.\n"}},
                    credits=0 if not has_auth else 1,
                )
                return

        if self.path == "/v1/news/search":
            self._send(
                200,
                {
                    "data": [
                        {
                            "title": "AI Tooling Update <script>x</script>",
                            "url": "https://news.example.com/1",
                            "source": {"name": "Dev Weekly"},
                            "published_at": "2026-12-06T00:00:00Z",
                        }
                    ]
                },
                credits=1,
            )
            return

        if self.path == "/v1/web/search":
            self._send(
                200,
                {
                    "results": [
                        {
                            "title": "Podcast Interview",
                            "url": "https://podcast.example.com/ep1",
                            "description": "Deep dive on developer tools.",
                        }
                    ]
                },
                credits=1,
            )
            return

        if self.path == "/v1/brand/retrieve":
            self._send(
                200,
                {
                    "brand": {
                        "domain": "context.dev",
                        "title": "Context <dev>",
                        "description": "Web data API for agents.",
                        "colors": [{"hex": "#2563eb"}],
                        "employees": {"range": "11 to 50"},
                    }
                },
                credits=10,
            )
            return

        self._send(404, {"error": "not_found"}, credits=0)


class TestSuites9And10(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("localhost", 0), _MockSuite910API)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        _MockSuite910API.request_count = 0
        _MockSuite910API.fail_reader = False
        _MockSuite910API.fail_keyless_scrape = False

    def _client(self, *, api_key: str | None = "test-key-value") -> ContextDevClient:
        base = f"http://localhost:{self.port}"
        return ContextDevClient(
            api_key=api_key,
            api_base=f"{base}/v1",
            reader_base=base,
            delay_seconds=0.0,
            tool_name="test-910",
        )

    def test_mcp_config_keyless_cli_and_verify(self) -> None:
        orig_key = os.environ.pop("CONTEXT_DEV_API_KEY", None)
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["mcp-config", "--client", "codex"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["credits_used"], 0)
            self.assertIn("codex", payload["configs"])
            self.assertEqual(_MockSuite910API.request_count, 0)
        finally:
            if orig_key is not None:
                os.environ["CONTEXT_DEV_API_KEY"] = orig_key

        c = self._client(api_key=None)
        res = run_mcp_config(c, target_client="claude-code", verify_keyless=True)
        self.assertTrue(res["keyless_verification"]["success"])
        self.assertEqual(res["credits_used"], 0)

    def test_highlights_save(self) -> None:
        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "hl.md"
            res = run_highlights_save(c, url="https://example.com", query="Free credits?", out_md=out_md)
            self.assertEqual(res["full_markdown_chars"], 4000)
            self.assertGreater(res["estimated_char_savings_pct"], 95.0)
            self.assertEqual(res["credits_used"], 2)
            self.assertTrue(out_md.exists())

    def test_profile_reader_dry_run_and_list(self) -> None:
        orig_key = os.environ.pop("CONTEXT_DEV_API_KEY", None)
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(
                    [
                        "profile-reader",
                        "scrape",
                        "--url",
                        "https://portal.example.com/docs",
                        "--profile-id",
                        "prof_demo1234",
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(buf.getvalue())["credits_used"], 0)
        finally:
            if orig_key is not None:
                os.environ["CONTEXT_DEV_API_KEY"] = orig_key

        c = self._client()
        with self.assertRaises(ContextDevError):
            run_profile_reader(c, action="list", url="https://example.com")
        with self.assertRaises(ContextDevError):
            run_profile_reader(c, action="scrape", url="https://example.com", profile_id="bad_id")
        self.assertEqual(_MockSuite910API.request_count, 0)

        res = run_profile_reader(c, action="list")
        self.assertEqual(res["profiles_count"], 1)
        self.assertEqual(res["credits_used"], 0)

    def test_kb_sync_incremental_idempotency(self) -> None:
        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "kb"
            r1 = run_kb_sync(c, start_url="https://docs.example.com", out_dir=out_dir, max_new_pages=2)
            self.assertEqual(r1["pages_synced"], 2)
            self.assertTrue((out_dir / "SYNC_MANIFEST.json").exists())

            # Second run without --force should skip already-synced URLs (0 new scrapes!)
            r2 = run_kb_sync(c, start_url="https://docs.example.com", out_dir=out_dir, max_new_pages=2)
            self.assertEqual(r2["pages_attempted"], 0)
            self.assertEqual(r2["pages_synced"], 0)

            # Out-dir traversing an existing file must fail upfront with 0 new requests
            f = Path(tmp) / "plain.txt"
            f.write_text("hi\n", encoding="utf-8")
            before = _MockSuite910API.request_count
            with self.assertRaises(ContextDevError):
                run_kb_sync(c, start_url="https://docs.example.com", out_dir=str(f) + "/../sub")
            self.assertEqual(_MockSuite910API.request_count, before)

    def test_fallback_read_escalation(self) -> None:
        # Rung 1 succeeds keyless (0 cr)
        c1 = self._client(api_key=None)
        r1 = run_fallback_read(c1, url="https://docs.example.com/quickstart")
        self.assertEqual(r1["rung_succeeded"], "r.context.dev-keyless")
        self.assertEqual(r1["credits_used"], 0)

        # Rung 1 fails -> Rung 2 keyless /web/scrape succeeds (0 cr)
        _MockSuite910API.fail_reader = True
        c2 = self._client(api_key=None)
        r2 = run_fallback_read(c2, url="https://docs.example.com/quickstart")
        self.assertEqual(r2["rung_succeeded"], "scrape-keyless")
        self.assertEqual(r2["credits_used"], 0)

        # Both keyless rungs fail -> refuses without allow_keyed, succeeds with allow_keyed
        _MockSuite910API.fail_keyless_scrape = True
        c3 = self._client(api_key="test-key-value")
        with self.assertRaises(ContextDevError):
            run_fallback_read(c3, url="https://docs.example.com/quickstart", allow_keyed=False)
        r3 = run_fallback_read(c3, url="https://docs.example.com/quickstart", allow_keyed=True)
        self.assertEqual(r3["rung_succeeded"], "scrape-keyed-markdown")
        self.assertEqual(r3["credits_used"], 1)

    def test_suite10_creator_tools_and_sanitization(self) -> None:
        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            # 46. newsletter-engine
            nl_md = Path(tmp) / "nl.md"
            r_nl = run_newsletter_engine(c, topic="AI dev tools", subreddit="r/python", out_md=nl_md)
            self.assertEqual(r_nl["news_count"], 1)
            self.assertEqual(r_nl["reddit_count"], 2)
            self.assertNotIn("<script>", nl_md.read_text(encoding="utf-8"))

            # 47. guest-prep
            gp_md = Path(tmp) / "gp.md"
            r_gp = run_guest_prep(c, guest_name="Jane Builder", company_domain="context.dev", out_md=gp_md)
            self.assertEqual(r_gp["appearances_found"], 1)
            self.assertEqual(r_gp["company"]["domain"], "context.dev")

            # 48. question-bank (CSV flattens CR/LF & prefixes leading space+LF)
            qb_csv = Path(tmp) / "qb.csv"
            r_qb = run_question_bank(c, subreddit="python", tiktok_tag="#python", out_csv=qb_csv)
            self.assertEqual(r_qb["questions_found"], 2)
            qb_text = qb_csv.read_text(encoding="utf-8")
            self.assertEqual(len(qb_text.splitlines()), 3)
            self.assertIn("'=How do you handle rate limits?", qb_text)

            # 49. sponsor-card escapes HTML
            sc_html = Path(tmp) / "sponsor.html"
            sc_md = Path(tmp) / "sponsor.md"
            r_sc = run_sponsor_card(c, domain="context.dev", public_client_id="brandLL_demo", out_html=sc_html, out_md=sc_md)
            self.assertEqual(r_sc["accent_color"], "#2563eb")
            self.assertIn("Context &lt;dev&gt;", sc_html.read_text(encoding="utf-8"))
            self.assertIn("Context &lt;dev&gt;", sc_md.read_text(encoding="utf-8"))

            # 50. tutorial-check
            tc_md = Path(tmp) / "tc.md"
            r_tc = run_tutorial_check(
                c,
                docs_url="https://docs.context.dev/account/credits",
                claims=["Free plan includes 1,000 monthly credits."],
                out_md=tc_md,
            )
            self.assertEqual(r_tc["claims_with_evidence"], 1)
            self.assertIn("EVIDENCE FOUND", tc_md.read_text(encoding="utf-8"))

            # CLI input-file overwrite guard for --claims-file
            claims_file = Path(tmp) / "claims.txt"
            claims_file.write_text("Free plan has 1000 credits\n", encoding="utf-8")
            err = io.StringIO()
            with redirect_stderr(err):
                rc = cli_main(
                    [
                        "tutorial-check",
                        "--docs-url",
                        "https://docs.context.dev/account/credits",
                        "--claims-file",
                        str(claims_file),
                        "--out-md",
                        str(claims_file),
                    ]
                )
            self.assertEqual(rc, 2)
            self.assertIn("must not overwrite input", err.getvalue())

        # Every command in committed Suite 9 & Suite 10 receipts parses cleanly in CLI parser
        parser = _build_parser()
        repo_root = Path(__file__).resolve().parent.parent
        for rec_name in ("suite-09-receipts.json", "suite-10-receipts.json"):
            data = json.loads((repo_root / "receipts" / rec_name).read_text(encoding="utf-8"))
            for run in data["runs"]:
                tokens = shlex.split(run["command"])
                self.assertEqual(tokens[0], "ctx-tools")
                parser.parse_args(tokens[1:])


if __name__ == "__main__":
    unittest.main()
