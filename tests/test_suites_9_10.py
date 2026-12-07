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
    empty_markdown: bool = False
    whitespace_highlights: bool = False
    malformed_highlights: bool = False
    malformed_reddit_posts: bool = False
    malformed_tiktok_data: bool = False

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
                if _MockSuite910API.malformed_highlights:
                    self._send(200, {"highlights": {"requested": True, "success": True, "data": "not-a-list"}}, credits=2)
                    return
                hl_data = ["   \n\t  "] if _MockSuite910API.whitespace_highlights else [
                    "[Free Plan] 1,000 renewing monthly credits."
                ]
                resp_obj: dict = {
                    "highlights": {
                        "requested": True,
                        "success": True,
                        "data": hl_data,
                    }
                }
                if fmts.get("markdown"):
                    resp_obj["markdown"] = {"requested": True, "success": True, "data": "A" * 4000}
                self._send(200, resp_obj, credits=2)
                return
            if fmts.get("parse"):
                parser = (body.get("parseParams") or {}).get("parser")
                if parser == "reddit-subreddit":
                    posts_val: object = "not-a-list" if _MockSuite910API.malformed_reddit_posts else [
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
                    self._send(200, {"parsed": {"success": True, "data": {"posts": posts_val}}}, credits=1)
                    return
                if parser == "tiktok-feed":
                    tt_val: object = {"videos": "bad"} if _MockSuite910API.malformed_tiktok_data else [
                        {
                            "description": "Why does nobody use stdlib anymore?",
                            "play_count": 5000,
                            "url": "https://www.tiktok.com/@demo/video/1",
                        }
                    ]
                    self._send(200, {"parsed": {"success": True, "data": tt_val}}, credits=1)
                    return
            if fmts.get("markdown"):
                md_val = "   " if _MockSuite910API.empty_markdown else "# Synced Doc\n\nClean text.\n"
                self._send(
                    200,
                    {"markdown": {"requested": True, "success": True, "data": md_val}},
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
        _MockSuite910API.empty_markdown = False
        _MockSuite910API.whitespace_highlights = False
        _MockSuite910API.malformed_highlights = False
        _MockSuite910API.malformed_reddit_posts = False
        _MockSuite910API.malformed_tiktok_data = False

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

    def test_regression_audit_round1_suites_9_10_and_design_md(self) -> None:
        from context_dev_tools.suite_06_brand import _emit_design_md
        from context_dev_tools.suite_10_creators import _safe_md_inline

        c = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            # 1. kb-sync rejects --receipt inside --out-dir upfront with 0 requests
            kb_dir = Path(tmp) / "kb_out"
            rec_inside = kb_dir / "receipt.json"
            err = io.StringIO()
            with redirect_stderr(err):
                rc = cli_main(
                    ["--receipt", str(rec_inside), "kb-sync", "--url", "https://docs.example.com", "--out-dir", str(kb_dir)]
                )
            self.assertEqual(rc, 2)
            self.assertIn("must not reside inside kb-sync --out-dir", err.getvalue())

            # 2. Hard-linked input file vs --receipt rejected upfront (and save is atomic)
            claims_orig = Path(tmp) / "claims.txt"
            claims_orig.write_text("Claim one\n", encoding="utf-8")
            if hasattr(os, "link"):
                hard_link = Path(tmp) / "receipt_hardlink.json"
                os.link(claims_orig, hard_link)
                err_hl = io.StringIO()
                with redirect_stderr(err_hl):
                    rc_hl = cli_main(
                        [
                            "--receipt",
                            str(hard_link),
                            "tutorial-check",
                            "--docs-url",
                            "https://docs.context.dev/account/credits",
                            "--claims-file",
                            str(claims_orig),
                        ]
                    )
                self.assertEqual(rc_hl, 2)
                self.assertIn("hard link", err_hl.getvalue())

            # 3. Markdown inline escaper escapes Markdown delimiters as well as HTML
            escaped = _safe_md_inline("[click](https://evil.example) *bold* `code` <b>x</b>")
            self.assertIn(r"\[click\]\(https://evil\.example\)", escaped)
            self.assertIn("&lt;b&gt;", escaped)

            # 4. Creator input validation rejects YouTube channel/playlist, empty flags, and double-hash tags with 0 requests
            with self.assertRaises(ContextDevError):
                run_newsletter_engine(c, topic="ai", subreddit="python", youtube_url="https://www.youtube.com/@handle")
            with self.assertRaises(ContextDevError):
                run_newsletter_engine(c, topic="ai", subreddit="python", youtube_url="https://www.youtube.com/playlist?list=123")
            with self.assertRaises(ContextDevError):
                run_newsletter_engine(c, topic="ai", subreddit="python", youtube_url="")
            with self.assertRaises(ContextDevError):
                run_guest_prep(c, guest_name="Jane", youtube_url="")
            with self.assertRaises(ContextDevError):
                run_question_bank(c, subreddit="python", tiktok_tag="##doublehash")
            with self.assertRaises(ContextDevError):
                run_sponsor_card(c, domain="context.dev", cta_url="")
            self.assertEqual(_MockSuite910API.request_count, 0)

            # 5. Malformed responses & whitespace-only highlights handled honestly
            _MockSuite910API.empty_markdown = True
            r_empty_kb = run_kb_sync(c, start_url="https://docs.example.com", out_dir=Path(tmp) / "kb_empty", max_new_pages=1)
            self.assertEqual(r_empty_kb["pages_synced"], 0)
            self.assertEqual(r_empty_kb["pages_failed"], 1)

            _MockSuite910API.whitespace_highlights = True
            r_ws = run_tutorial_check(c, docs_url="https://docs.example.com", claims=["Claim?"])
            self.assertEqual(r_ws["claims_with_evidence"], 0)

            _MockSuite910API.whitespace_highlights = False
            _MockSuite910API.malformed_highlights = True
            r_bad_hl = run_tutorial_check(c, docs_url="https://docs.example.com", claims=["Claim?"])
            self.assertEqual(r_bad_hl["claims_failed"], 1)

            _MockSuite910API.malformed_reddit_posts = True
            with self.assertRaises(ContextDevError):
                run_question_bank(c, subreddit="python")
            _MockSuite910API.malformed_reddit_posts = False
            _MockSuite910API.malformed_tiktok_data = True
            with self.assertRaises(ContextDevError):
                run_question_bank(c, subreddit="python", tiktok_tag="#python")

            # DESIGN.md generator output check (including backtick + HTML neutralization)
            dmd = _emit_design_md(
                "stripe.com",
                "light",
                {
                    "colors": {"accent": "#533afd`<b>x</b>"},
                    "typography": {"headings": {"h1": {"fontFamily": "sohne-var", "fontSize": "48px", "lineHeight": "55px"}}},
                    "elementSpacing": {"md": "30px"},
                },
                [{"family": "sohne-var"}],
            )
            self.assertIn("# DESIGN.md (stripe.com - light mode)", dmd)
            self.assertNotIn("<b>", dmd)
            self.assertIn("&lt;b&gt;", dmd)
            self.assertIn("`h1`: family `sohne-var`", dmd)

            # Round-2 regressions: symlinked kb-sync destination, Markdown HR/trailing-backslash/domain escaping,
            # YouTube /embed/videoseries rejection, and 100-USE-CASES-COVERAGE.md count reconciliation
            from context_dev_tools.suite_10_creators import _safe_md_url

            self.assertEqual(_safe_md_inline("---"), r"\-\-\-")
            self.assertTrue(_safe_md_url("https://example.com/path\\").endswith("%5C"))

            _MockSuite910API.request_count = 0
            with self.assertRaises(ContextDevError):
                run_newsletter_engine(
                    c,
                    topic="ai",
                    subreddit="python",
                    youtube_url="https://www.youtube.com/embed/videoseries?list=PL12345",
                )
            with self.assertRaises(ContextDevError):
                run_guest_prep(
                    c,
                    guest_name="Jane",
                    youtube_url="https://www.youtube.com/embed/videoseries?list=PL12345",
                )
            self.assertEqual(_MockSuite910API.request_count, 0)

            if hasattr(os, "symlink"):
                import hashlib
                from context_dev_tools.client import safe_slug

                kb_sym = Path(tmp) / "kb_sym"
                kb_sym.mkdir()
                u_first = "https://docs.example.com/quickstart"
                stem = safe_slug("docs.example.com-quickstart")[:80]
                h8 = hashlib.sha256(u_first.encode("utf-8")).hexdigest()[:8]
                os.symlink(kb_sym / "SYNC_MANIFEST.json", kb_sym / f"{stem}-{h8}.md")
                with self.assertRaises(ContextDevError):
                    run_kb_sync(c, start_url="https://docs.example.com", out_dir=kb_sym, max_new_pages=1)

                # Symlinked SYNC_MANIFEST.json rejected upfront with 0 requests
                kb_sym_man = Path(tmp) / "kb_sym_man"
                kb_sym_man.mkdir()
                real_man = Path(tmp) / "real_manifest.json"
                real_man.write_text('{"pages": {}}\n', encoding="utf-8")
                os.symlink(real_man, kb_sym_man / "SYNC_MANIFEST.json")
                before_sym_man = _MockSuite910API.request_count
                with self.assertRaises(ContextDevError):
                    run_kb_sync(c, start_url="https://docs.example.com", out_dir=kb_sym_man, max_new_pages=1)
                self.assertEqual(_MockSuite910API.request_count, before_sym_man)

            # New page destination hard-linked to a previously synced page rejected before scraping
            if hasattr(os, "link"):
                import hashlib
                from context_dev_tools.client import safe_slug

                _MockSuite910API.empty_markdown = False
                kb_hl = Path(tmp) / "kb_hl"
                r_first = run_kb_sync(c, start_url="https://docs.example.com", out_dir=kb_hl, max_new_pages=1)
                self.assertEqual(r_first["pages_synced"], 1)
                u1 = "https://docs.example.com/quickstart"
                u2 = "https://docs.example.com/auth"
                f1 = kb_hl / f"{safe_slug('docs.example.com-quickstart')[:80]}-{hashlib.sha256(u1.encode()).hexdigest()[:8]}.md"
                f2 = kb_hl / f"{safe_slug('docs.example.com-auth')[:80]}-{hashlib.sha256(u2.encode()).hexdigest()[:8]}.md"
                os.link(f1, f2)
                before_hl = _MockSuite910API.request_count
                with self.assertRaises(ContextDevError):
                    run_kb_sync(c, start_url="https://docs.example.com", out_dir=kb_hl, max_new_pages=1)
                # Only 1 request (/web/urls map) allowed; 0 page scrapes!
                self.assertEqual(_MockSuite910API.request_count, before_hl + 1)

                # --force with legacy stored filename for page 1 hard-linked to page 2 planned dest: 0 page scrapes!
                kb_hl_force = Path(tmp) / "kb_hl_force"
                kb_hl_force.mkdir()
                legacy_p1 = kb_hl_force / "legacy-quickstart.md"
                legacy_p1.write_text("# Old Quickstart\n", encoding="utf-8")
                (kb_hl_force / "SYNC_MANIFEST.json").write_text(
                    json.dumps(
                        {
                            "start_url": "https://docs.example.com",
                            "pages": {u1: {"file": "legacy-quickstart.md", "sha256": "abc", "bytes": 17}},
                        }
                    ),
                    encoding="utf-8",
                )
                f2_force = kb_hl_force / f"{safe_slug('docs.example.com-auth')[:80]}-{hashlib.sha256(u2.encode()).hexdigest()[:8]}.md"
                os.link(legacy_p1, f2_force)
                before_hl_force = _MockSuite910API.request_count
                with self.assertRaises(ContextDevError):
                    run_kb_sync(c, start_url="https://docs.example.com", out_dir=kb_hl_force, max_new_pages=2, force=True)
                self.assertEqual(_MockSuite910API.request_count, before_hl_force + 1)

                # Normal --force refresh of a page to its own existing file still succeeds
                f2.unlink()
                r_force_ok = run_kb_sync(c, start_url="https://docs.example.com", out_dir=kb_hl, max_new_pages=1, force=True)
                self.assertEqual(r_force_ok["pages_synced"], 1)

            cov_text = (Path(__file__).resolve().parent.parent / "100-USE-CASES-COVERAGE.md").read_text(encoding="utf-8")
            live_rows = sum(1 for ln in cov_text.splitlines() if "| Live |" in ln)
            planned_rows = sum(1 for ln in cov_text.splitlines() if "| Planned |" in ln)
            self.assertEqual(live_rows, 86)
            self.assertEqual(planned_rows, 14)
            self.assertIn("**86 / 100**", cov_text)
            self.assertIn("**14 / 100**", cov_text)


if __name__ == "__main__":
    unittest.main()
