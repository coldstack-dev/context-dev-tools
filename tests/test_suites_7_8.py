"""Offline unit tests for Suite 7 (Designers & Visual QA) & Suite 8 (Researchers & Privacy)."""

from __future__ import annotations

import base64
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
from context_dev_tools.suite_07_design import (
    run_asset_audit,
    run_brand_kit,
    run_link_audit,
    run_theme_diff,
    run_ui_snap,
)
from context_dev_tools.suite_08_research import (
    run_entity_news,
    run_framework_distill,
    run_page_extract,
    run_policy_guard,
    run_scholar_brief,
)

_PNG_1X1_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


class _MockSuite78API(http.server.BaseHTTPRequestHandler):
    request_count: int = 0
    last_post_path: str = ""
    last_post_body: dict = {}

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send(self, status: int, obj: dict, credits: int = 1, zdr: bool = False) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Credits-Used", str(credits))
        self.send_header("X-Request-Id", "req-s78-001")
        if zdr:
            self.send_header("X-Context-ZDR", "true")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        _MockSuite78API.request_count += 1
        if self.path.startswith("/v1/web/styleguide"):
            is_dark = "colorScheme=dark" in self.path
            self._send(
                200,
                {
                    "status": "ok",
                    "finalDOMState": "loaded",
                    "styleguide": {
                        "colors": {
                            "background": "#0b1120" if is_dark else "#ffffff",
                            "text": "#f8fafc" if is_dark else "#111827",
                            "accent": "#635bff",
                        }
                    },
                },
                credits=10,
            )
            return
        if self.path.startswith("/v1/access-policies"):
            self._send(200, {"data": [{"id": "pol_demo1234", "name": "Research"}]}, credits=0)
            return
        self._send(404, {"error": "not_found"}, credits=0)

    def do_POST(self) -> None:  # noqa: N802
        _MockSuite78API.request_count += 1
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        _MockSuite78API.last_post_path = self.path
        _MockSuite78API.last_post_body = body

        if self.path == "/v1/brand/retrieve":
            self._send(
                200,
                {
                    "brand": {
                        "domain": "example.com",
                        "title": 'Acme <script>alert(1)</script> & Co',
                        "description": "Fast developer tools.",
                        "colors": [{"hex": "#2563eb"}, {"hex": "not-a-hex;color:red"}],
                        "logos": [
                            {"url": "javascript:alert(1)", "type": "icon", "mode": "light"},
                            {"url": "https://example.com/logo.svg", "type": "logo", "mode": "light"},
                        ],
                        "socials": [{"type": "github", "url": "https://github.com/example"}],
                    }
                },
                credits=10,
            )
            return

        if self.path == "/v1/web/scrape":
            fmts = body.get("formats") or {}
            if fmts.get("screenshot"):
                b64 = base64.b64encode(_PNG_1X1_BYTES).decode("ascii")
                self._send(
                    200,
                    {"screenshot": {"requested": True, "success": True, "data": f"data:image/png;base64,{b64}"}},
                    credits=2 if (body.get("sharedParams") or {}).get("actions") else 1,
                )
                return
            if fmts.get("images"):
                self._send(
                    200,
                    {
                        "images": {
                            "requested": True,
                            "success": True,
                            "data": [
                                {
                                    "url": "https://example.com/hero.png",
                                    "alt": "\n=HYPERLINK(\"http://evil\")",
                                    "dimensions": {"width": 1200, "height": 630},
                                    "classification": "hero",
                                },
                                {"url": "https://example.com/noalt.png", "alt": ""},
                            ],
                        }
                    },
                    credits=1,
                )
                return
            if fmts.get("parse") and (body.get("parseParams") or {}).get("parser") == "links":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "links": [
                                    {"url": "https://example.com/docs", "text": "+Docs"},
                                    {"url": "https://external.org/guide", "text": None},
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return
            if fmts.get("json"):
                self._send(
                    200,
                    {
                        "json": {
                            "requested": True,
                            "success": True,
                            "isTruncated": False,
                            "data": {"title": "Example Page", "free_credits": 1000},
                        }
                    },
                    credits=5,
                )
                return
            if fmts.get("highlights"):
                self._send(
                    200,
                    {
                        "highlights": {
                            "requested": True,
                            "success": True,
                            "data": ["[Key Framework] Focus on measurable shipping velocity."],
                        }
                    },
                    credits=2,
                )
                return
            if fmts.get("markdown"):
                self._send(
                    200,
                    {"markdown": {"requested": True, "success": True, "data": "# Safe Page\n\nClean content.\n"}},
                    credits=1,
                    zdr=body.get("zdr") == "enabled",
                )
                return

        if self.path == "/v1/scholar/search":
            self._send(
                200,
                {
                    "data": [
                        {
                            "id": "arxiv:2401.00001",
                            "title": "Efficient Retrieval Systems",
                            "published_at": "2024-01-15T00:00:00Z",
                            "url": "https://arxiv.org/abs/2401.00001",
                            "full_text_url": "https://arxiv.org/pdf/2401.00001.pdf",
                            "full_text_format": "pdf",
                            "snippet": "Matching academic passage.",
                        }
                    ],
                    "has_more": False,
                },
                credits=1,
            )
            return

        if self.path == "/v1/news/search":
            self._send(
                200,
                {
                    "data": [
                        {
                            "id": "art_1",
                            "story_id": "story_abc",
                            "title": "Acme Launches v2",
                            "url": "https://news.example.com/acme-v2",
                            "published_at": "2026-12-01T10:00:00Z",
                            "type": "editorial",
                            "source": {"name": "Tech Daily", "domain": "news.example.com"},
                            "match": {"level": "primary", "confidence": 0.98},
                        },
                        {
                            "id": "art_2",
                            "story_id": "story_abc",
                            "title": "Syndicated copy: Acme Launches v2",
                            "url": "https://mirror.example.com/acme-v2",
                            "published_at": "2026-12-01T10:05:00Z",
                            "type": "editorial",
                            "source": {"name": "Mirror", "domain": "mirror.example.com"},
                            "match": {"level": "primary", "confidence": 0.95},
                        },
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
                        {"url": "https://libgen.is/book/12345", "title": "Pirate Mirror"},
                        {"url": "https://sub.annas-archive.org/md5/abc", "title": "Another Pirate Mirror"},
                        {"url": "https://example.com/author-talk", "title": "Official Author Talk"},
                    ]
                },
                credits=1,
            )
            return

        if self.path == "/v1/access-policies":
            self._send(201, {"id": "pol_new1234", "name": body.get("name")}, credits=0)
            return

        self._send(404, {"error": "not_found"}, credits=0)


class TestSuites7And8(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("localhost", 0), _MockSuite78API)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        _MockSuite78API.request_count = 0
        _MockSuite78API.last_post_path = ""
        _MockSuite78API.last_post_body = {}

    def _client(self) -> ContextDevClient:
        return ContextDevClient(
            api_key="test-key-value",
            api_base=f"http://localhost:{self.port}/v1",
            delay_seconds=0.0,
            tool_name="test-78",
        )

    def test_theme_diff(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_theme_diff(c, domain="stripe.com\n")
        self.assertEqual(_MockSuite78API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "diff.md"
            out_json = Path(tmp) / "diff.json"
            res = run_theme_diff(c, domain="https://stripe.com/pricing", out_md=out_md, out_json=out_json)
            self.assertEqual(res["tokens_compared"], 3)
            self.assertEqual(res["tokens_changed"], 2)
            self.assertEqual(res["credits_used"], 20)
            self.assertIn("#0b1120", out_md.read_text(encoding="utf-8"))

    def test_brand_kit_escapes_html_and_filters_urls(self) -> None:
        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            out_html = Path(tmp) / "email.html"
            out_md = Path(tmp) / "kit.md"
            res = run_brand_kit(c, domain="example.com", out_md=out_md, out_html=out_html)
            self.assertEqual(res["colors"], ["#2563eb"])
            self.assertEqual(len(res["logos"]), 1)
            self.assertEqual(res["logos"][0]["url"], "https://example.com/logo.svg")
            html_text = out_html.read_text(encoding="utf-8")
            self.assertNotIn("<script>", html_text)
            self.assertNotIn("javascript:", html_text)
            self.assertIn("&lt;script&gt;", html_text)

    def test_ui_snap_and_actions_validation(self) -> None:
        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            shot = Path(tmp) / "page.png"
            with self.assertRaises(ContextDevError):
                run_ui_snap(c, url="https://example.com", out_image=shot, area="fullPage", selector="main")
            with self.assertRaises(ContextDevError):
                run_ui_snap(c, url="https://example.com", out_image=shot, actions=[{"type": "invalid"}])
            self.assertEqual(_MockSuite78API.request_count, 0)

            res = run_ui_snap(
                c,
                url="https://example.com",
                out_image=shot,
                area="fullPage",
                img_format="png",
            )
            self.assertEqual(res["bytes_written"], len(_PNG_1X1_BYTES))
            self.assertEqual(shot.read_bytes(), _PNG_1X1_BYTES)
            self.assertEqual(res["credits_used"], 1)

    def test_asset_and_link_audits_csv_sanitization(self) -> None:
        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            img_csv = Path(tmp) / "imgs.csv"
            r_img = run_asset_audit(c, url="https://example.com", enrich=["dimensions"], out_csv=img_csv)
            self.assertEqual(r_img["images_found"], 2)
            self.assertEqual(r_img["missing_alt_count"], 1)
            self.assertIn("'\n=HYPERLINK", img_csv.read_text(encoding="utf-8"))

            lnk_csv = Path(tmp) / "links.csv"
            lnk_md = Path(tmp) / "links.md"
            r_lnk = run_link_audit(c, url="https://example.com", out_csv=lnk_csv, out_md=lnk_md)
            self.assertEqual(r_lnk["internal_count"], 1)
            self.assertEqual(r_lnk["external_count"], 1)
            self.assertEqual(r_lnk["unlabeled_count"], 1)
            self.assertIn("'+Docs", lnk_csv.read_text(encoding="utf-8"))

    def test_scholar_brief_and_date_validation(self) -> None:
        c = self._client()
        # Fullwidth digits & inverted range rejected with 0 requests
        with self.assertRaises(ContextDevError):
            run_scholar_brief(c, query="retrieval", from_date="\uff12\uff10\uff12\uff14-01-01")
        with self.assertRaises(ContextDevError):
            run_scholar_brief(c, query="retrieval", from_date="2025-05-01", to_date="2025-04-01")
        self.assertEqual(_MockSuite78API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "scholar.md"
            res = run_scholar_brief(
                c,
                query="retrieval systems",
                sort="date_desc",
                from_date="2024-01-01",
                to_date="2024-12-31",
                out_md=out_md,
            )
            self.assertEqual(res["papers_found"], 1)
            self.assertEqual(res["credits_used"], 1)
            self.assertIn("arxiv.org/pdf/2401.00001.pdf", out_md.read_text(encoding="utf-8"))

    def test_entity_news_and_story_dedupe(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_entity_news(c, domain="example.com", ticker="AAPL")
        with self.assertRaises(ContextDevError):
            run_entity_news(c, domain="example.com", exchange="NASDAQ")
        with self.assertRaises(ContextDevError):
            run_entity_news(c, isin="BADISIN")
        self.assertEqual(_MockSuite78API.request_count, 0)

        res = run_entity_news(c, ticker="AAPL", exchange="NASDAQ", dedupe_stories=True)
        self.assertEqual(res["articles_returned"], 2)
        self.assertEqual(res["articles_unique"], 1)
        self.assertEqual(res["credits_used"], 1)

    def test_page_extract_schema_validation(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_page_extract(c, url="https://example.com", schema={"type": "array"})
        self.assertEqual(_MockSuite78API.request_count, 0)

        res = run_page_extract(
            c,
            url="https://example.com",
            schema={"type": "object", "properties": {"title": {"type": "string"}}},
            instructions="Only stated facts.",
        )
        self.assertEqual(res["data"]["free_credits"], 1000)
        self.assertEqual(res["credits_used"], 5)

    def test_framework_distill_blocks_pirate_mirrors(self) -> None:
        c = self._client()
        res = run_framework_distill(
            c,
            topic="software delivery frameworks",
            question="What is the main principle?",
            max_pages=2,
        )
        self.assertEqual(res["blocked_urls_count"], 2)
        self.assertEqual(res["pages_distilled"], 1)
        self.assertEqual(res["sources"][0]["url"], "https://example.com/author-talk")
        self.assertEqual(res["credits_used"], 3)

    def test_policy_guard_keyless_dry_run_and_local_deny(self) -> None:
        orig_key = os.environ.pop("CONTEXT_DEV_API_KEY", None)
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(
                    [
                        "policy-guard",
                        "create-policy",
                        "--name",
                        "Academic Only",
                        "--allow-domain",
                        "arxiv.org",
                        "--allow-domain",
                        "*.gov",
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["credits_used"], 0)
            self.assertEqual(payload["payload"]["allowed_domains"], ["arxiv.org", "*.gov"])

            # Local allowlist denies disallowed host with exit 2 and 0 requests
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                rc2 = cli_main(
                    [
                        "policy-guard",
                        "scrape",
                        "--url",
                        "https://blocked.example.net/page",
                        "--allow-domain",
                        "arxiv.org",
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc2, 2)
            self.assertIn("Local allowlist denied", err_buf.getvalue())
        finally:
            if orig_key is not None:
                os.environ["CONTEXT_DEV_API_KEY"] = orig_key

        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "safe.md"
            res = run_policy_guard(
                c,
                action="scrape",
                url="https://docs.example.gov/report",
                allow_domains=["*.gov"],
                zdr=True,
                out_md=out_md,
            )
            self.assertTrue(res["zdr_verified"])
            self.assertEqual(res["credits_used"], 1)
            self.assertIn("Safe Page", out_md.read_text(encoding="utf-8"))

        # Every command in committed Suite 7 & Suite 8 receipts parses cleanly in CLI parser
        parser = _build_parser()
        repo_root = Path(__file__).resolve().parent.parent
        for rec_name in ("suite-07-receipts.json", "suite-08-receipts.json"):
            data = json.loads((repo_root / "receipts" / rec_name).read_text(encoding="utf-8"))
            for run in data["runs"]:
                tokens = shlex.split(run["command"])
                self.assertEqual(tokens[0], "ctx-tools")
                parser.parse_args(tokens[1:])


if __name__ == "__main__":
    unittest.main()
