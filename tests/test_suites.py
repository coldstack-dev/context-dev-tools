"""Offline end-to-end tests for Suite 1 (Dev) & Suite 2 (Social) using a local mock server."""

from __future__ import annotations

import hashlib
import hmac
import http.server
import io
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from context_dev_tools.cli import main as cli_main
from context_dev_tools.client import ContextDevClient, ContextDevError
from context_dev_tools.suite_01_dev import (
    run_batch_scrape,
    run_changelog_watch,
    run_docs_mirror,
    run_parse_doc,
)
from context_dev_tools.suite_02_social import (
    run_instagram_radar,
    run_reddit_mine,
    run_tiktok_spy,
    run_weekly_radar,
    run_youtube_vault,
)


class _MockContextAPI(http.server.BaseHTTPRequestHandler):
    search_call_count = 0
    delete_called = False
    last_crawl_body: dict = {}
    last_parse_query: dict = {}
    last_search_body: dict = {}
    last_reddit_url: str = ""
    batch_mode: str = "completed"
    submit_status: str = "queued"
    batch_poll_delay: float = 0.0

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send(self, status: int, obj: dict, credits: int = 1) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Credits-Used", str(credits))
        self.send_header("X-Request-Id", "req-mock-001")
        self.end_headers()
        self.wfile.write(raw)

    def do_DELETE(self) -> None:  # noqa: N802
        _MockContextAPI.delete_called = True
        self._send(200, {"deleted": True}, credits=0)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/v1/web/urls"):
            self._send(200, {"urls": [{"url": "https://docs.example.com/start", "title": "Start"}]}, credits=1)
            return
        if self.path.startswith("/v1/monitors"):
            self._send(
                200,
                {"data": [{"id": "mon_1", "name": "Pricing", "status": "active", "target": {"type": "page"}}]},
                credits=0,
            )
            return
        if self.path == "/v1/batch/batch_1":
            if _MockContextAPI.batch_poll_delay > 0:
                time.sleep(_MockContextAPI.batch_poll_delay)
            self._send(
                200,
                {"id": "batch_1", "status": _MockContextAPI.batch_mode, "credits": {"net": 2}},
                credits=0,
            )
            return
        if self.path.startswith("/v1/batch/batch_1/results"):
            self._send(
                200,
                {
                    "data": [
                        {"itemId": "item-0001", "url": "https://example.com/a", "markdown": {"data": "# A"}},
                        {"itemId": "item-0002", "url": "https://example.com/b", "markdown": {"data": "# B"}},
                    ],
                    "has_more": False,
                },
                credits=0,
            )
            return
        self._send(404, {"message": "unknown"}, credits=0)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if self.path.startswith("/v1/parse"):
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            _MockContextAPI.last_parse_query = qs
            self._send(200, {"markdown": "<!-- page 1 -->\n\n# Parsed Doc"}, credits=2)
            return
        body = json.loads(raw.decode("utf-8"))
        if self.path == "/v1/web/crawl":
            _MockContextAPI.last_crawl_body = body
            self._send(
                200,
                {
                    "results": [
                        {
                            "metadata": {"url": "https://docs.example.com/intro", "title": "Intro", "success": True},
                            "markdown": "# Intro\nWelcome.",
                        },
                        {
                            "metadata": {
                                "url": "https://docs.example.com/../../escape",
                                "title": "Edge",
                                "success": True,
                            },
                            "markdown": "# Edge",
                        },
                    ]
                },
                credits=2,
            )
            return
        if self.path == "/v1/monitors":
            self._send(
                201,
                {"id": "mon_99", "status": "active", "initial_run_id": "run_1", "webhook": {"secret": "whsec_x"}},
                credits=0,
            )
            return
        if self.path == "/v1/batch/submit":
            self._send(200, {"id": "batch_1", "status": _MockContextAPI.submit_status}, credits=0)
            return
        if self.path == "/v1/web/search":
            _MockContextAPI.last_search_body = body
            _MockContextAPI.search_call_count += 1
            results = [
                {"url": "https://example.com/post-1", "title": "Post 1", "description": "First"},
                {"url": "https://example.com/post-2", "title": "Post 2", "description": "Second"},
            ]
            if _MockContextAPI.search_call_count >= 2:
                results.append({"url": "https://example.com/post-3", "title": "Post 3", "description": "Brand new"})
            self._send(200, {"results": results}, credits=1)
            return
        if self.path == "/v1/web/scrape":
            pp = body.get("parseParams") or {}
            parser = pp.get("parser")
            if parser in {"reddit-search", "reddit-subreddit"}:
                _MockContextAPI.last_reddit_url = body.get("url", "")
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": parser,
                            "success": True,
                            "data": {
                                "posts": [
                                    {
                                        "title": "Autocompact loses rules",
                                        "subreddit": "rust",
                                        "score": 250,
                                        "comment_count": 40,
                                        "url": "https://www.reddit.com/r/rust/comments/abc/test/",
                                    }
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return
            if parser == "reddit-post":
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": "reddit-post",
                            "success": True,
                            "data": {
                                "post": {"title": "Autocompact loses rules", "url": body["url"]},
                                "comments": [
                                    {
                                        "author": "dev1",
                                        "score": 50,
                                        "body": "Handoff > autocompact",
                                        "url": "https://reddit.com/c1",
                                        "is_deleted": False,
                                        "replies": [
                                            {
                                                "author": "dev2",
                                                "score": 90,
                                                "body": "Nested top reply",
                                                "url": "https://reddit.com/c2",
                                                "is_deleted": False,
                                                "replies": [],
                                            }
                                        ],
                                    }
                                ],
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
                            "type": "tiktok-feed",
                            "success": True,
                            "data": {
                                "videos": [
                                    {
                                        "url": "https://www.tiktok.com/@u/video/1",
                                        "caption": "AI writing tells",
                                        "like_count": 5000,
                                        "comment_count": 120,
                                        "is_paid_partnership": True,
                                    }
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return
            if parser == "tiktok-comments":
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": "tiktok-comments",
                            "success": True,
                            "data": {
                                "comments": [
                                    {"author": {"username": "reader"}, "like_count": 999, "text": "Not just X but Y"}
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return
            if parser == "instagram-feed":
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": "instagram-feed",
                            "success": True,
                            "data": {"posts": [{"url": "https://www.instagram.com/p/abc/", "view_count": 1000}]},
                        }
                    },
                    credits=1,
                )
                return
            if parser == "instagram-post":
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": "instagram-post",
                            "success": True,
                            "data": {
                                "caption": "Solo founder grind",
                                "comment_count": 42,
                                "comments": [{"author": {"username": "founder1"}, "text": "So true", "like_count": 5}],
                            },
                        }
                    },
                    credits=1,
                )
                return
            if "youtube.com" in body.get("url", ""):
                resp = {"markdown": {"success": True, "data": "# Demo Video\n[00:00] Hello"}}
                credits = 1
                if body.get("formats", {}).get("highlights"):
                    resp["highlights"] = {"success": True, "data": ["[00:00] Hello"]}
                    credits = 2
                self._send(200, resp, credits=credits)
                return
        self._send(404, {"message": "unmatched"}, credits=0)


class SuitesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("localhost", 0), _MockContextAPI)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _client(self, tool: str) -> ContextDevClient:
        bearer = "fixture_" + "bearer"
        return ContextDevClient(
            api_key=bearer,
            api_base=f"http://localhost:{self.port}/v1",
            delay_seconds=0.0,
            tool_name=tool,
        )

    def test_suite1_docs_mirror_uses_url_regex_and_blocks_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "docs"
            res = run_docs_mirror(
                self._client("docs-mirror"),
                start_url="https://docs.example.com/intro",
                out_dir=out,
                max_pages=5,
                url_regex="/docs/",
            )
            self.assertEqual(_MockContextAPI.last_crawl_body.get("urlRegex"), "/docs/")
            self.assertNotIn("includePaths", _MockContextAPI.last_crawl_body)
            self.assertEqual(res["pages_saved"], 2)
            self.assertEqual(res["credits_used"], 3)
            self.assertTrue((out / "MANIFEST.json").is_file())
            for entry in res["files"]:
                p = (out / entry["file"]).resolve()
                self.assertIn(out.resolve(), p.parents)

    def test_suite1_changelog_watch_dry_run_delete_and_webhook_cli_exit_codes(self) -> None:
        _MockContextAPI.delete_called = False
        dry_del = run_changelog_watch(
            self._client("changelog-watch"),
            action="delete",
            monitor_id="mon_1",
            dry_run=True,
        )
        self.assertTrue(dry_del["dry_run"])
        self.assertFalse(dry_del["deleted"])
        self.assertFalse(_MockContextAPI.delete_called)

        with tempfile.TemporaryDirectory() as tmp:
            bf = Path(tmp) / "payload.json"
            raw = b'{"event":"change.detected"}'
            bf.write_bytes(raw)
            hmac_val = "whsec_" + "cli_fixture"
            ts = int(time.time())
            good_sig = f"t={ts},v1=" + hmac.new(hmac_val.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
            bad_sig = f"t={ts},v1=" + ("0" * 64)

            with mock.patch.dict(os.environ, {"CONTEXT_WEBHOOK_SECRET": hmac_val}):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc_ok = cli_main(["changelog-watch", "verify-webhook", "--body-file", str(bf), "--signature", good_sig])
                self.assertEqual(rc_ok, 0)
                self.assertTrue(json.loads(buf.getvalue())["valid"])

                buf2 = io.StringIO()
                with redirect_stdout(buf2):
                    rc_bad = cli_main(["changelog-watch", "verify-webhook", "--body-file", str(bf), "--signature", bad_sig])
                self.assertEqual(rc_bad, 1)
                self.assertFalse(json.loads(buf2.getvalue())["valid"])

    def test_suite1_parse_doc_json_pdf_range_and_batch_preserves_existing_file_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "sample.pdf"
            pdf.write_bytes(b"%PDF-1.4\n")
            out_md = Path(tmp) / "sample.md"
            parsed = run_parse_doc(
                self._client("parse-doc"),
                file_path=pdf,
                ocr=True,
                start_page=2,
                end_page=5,
                out_path=out_md,
            )
            self.assertEqual(parsed["credits_used"], 2)
            self.assertEqual(_MockContextAPI.last_parse_query.get("pdf"), ['{"start":2,"end":5}'])
            self.assertIn("<!-- page 1 -->", out_md.read_text(encoding="utf-8"))

            ndjson = Path(tmp) / "batch.ndjson"
            ndjson.write_text("KEEP_EXISTING\n", encoding="utf-8")

            # --no-poll must not truncate existing output
            pending = run_batch_scrape(
                self._client("batch-scrape"),
                urls=["https://example.com/a"],
                out_path=ndjson,
                poll=False,
            )
            self.assertFalse(pending["out_written"])
            self.assertEqual(ndjson.read_text(encoding="utf-8"), "KEEP_EXISTING\n")

            # failed batch raises and preserves existing file
            _MockContextAPI.batch_mode = "failed"
            with self.assertRaises(ContextDevError):
                run_batch_scrape(
                    self._client("batch-scrape"),
                    urls=["https://example.com/a"],
                    out_path=ndjson,
                    poll_interval_seconds=0.05,
                )
            self.assertEqual(ndjson.read_text(encoding="utf-8"), "KEEP_EXISTING\n")

            # --no-poll must fail if submit immediately returns failed/cancelled
            _MockContextAPI.submit_status = "failed"
            with self.assertRaises(ContextDevError):
                run_batch_scrape(
                    self._client("batch-scrape"),
                    urls=["https://example.com/a"],
                    out_path=ndjson,
                    poll=False,
                )
            _MockContextAPI.submit_status = "queued"
            self.assertEqual(ndjson.read_text(encoding="utf-8"), "KEEP_EXISTING\n")

            # Short max_wait_seconds must not sleep 3s or write output after deadline
            t0 = time.monotonic()
            with self.assertRaises(ContextDevError) as timeout_ctx:
                run_batch_scrape(
                    self._client("batch-scrape"),
                    urls=["https://example.com/a"],
                    out_path=ndjson,
                    poll_interval_seconds=3.0,
                    max_wait_seconds=0.1,
                )
            self.assertEqual(timeout_ctx.exception.error_code, "BATCH_TIMEOUT")
            self.assertLess(time.monotonic() - t0, 1.0)
            self.assertEqual(ndjson.read_text(encoding="utf-8"), "KEEP_EXISTING\n")

            # Poll returning completed AFTER deadline must still time out without writing output
            _MockContextAPI.batch_mode = "completed"
            _MockContextAPI.batch_poll_delay = 0.15
            try:
                with self.assertRaises(ContextDevError) as late_ctx:
                    run_batch_scrape(
                        self._client("batch-scrape"),
                        urls=["https://example.com/a"],
                        out_path=ndjson,
                        poll_interval_seconds=0.01,
                        max_wait_seconds=0.10,
                    )
                self.assertEqual(late_ctx.exception.error_code, "BATCH_TIMEOUT")
                self.assertEqual(ndjson.read_text(encoding="utf-8"), "KEEP_EXISTING\n")
            finally:
                _MockContextAPI.batch_poll_delay = 0.0

            # completed batch atomically writes records
            _MockContextAPI.batch_mode = "completed"
            batch = run_batch_scrape(
                self._client("batch-scrape"),
                urls=["https://example.com/a", "https://example.com/b"],
                out_path=ndjson,
                poll_interval_seconds=0.05,
            )
            self.assertEqual(batch["status"], "completed")
            self.assertEqual(batch["records_saved"], 2)
            self.assertEqual(len(ndjson.read_text(encoding="utf-8").splitlines()), 2)

    def test_suite2_social_edge_cases_and_atomic_weekly_radar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Bare subreddit starting with 'r' must not be mangled into 'ust'
            md_path = Path(tmp) / "reddit.md"
            r = run_reddit_mine(
                self._client("reddit-mine"),
                query="async",
                subreddit="rust",
                deep_posts=1,
                out_md=md_path,
            )
            self.assertIn("/r/rust/search?", _MockContextAPI.last_reddit_url)
            self.assertEqual(r["deep_threads"][0]["top_comments"][0]["body"], "Nested top reply")

            t = run_tiktok_spy(self._client("tiktok-spy"), tag="aiwriting", top_comments_for=1)
            self.assertEqual(t["paid_partnerships_detected"], 1)

            ig = run_instagram_radar(self._client("instagram-radar"), tag="solofounder", deep_posts=1)
            self.assertEqual(ig["detailed_posts"][0]["comment_count"], 42)
            self.assertEqual(ig["detailed_posts"][0]["comments_sampled"], 1)

            # YouTube strict hostname validation + highlights included in markdown output
            yt = run_youtube_vault(
                self._client("youtube-vault"),
                url="https://www.youtube.com/watch?v=demo123",
                ask="What is said?",
            )
            self.assertIn("## Focused Highlights", yt["markdown"])
            with self.assertRaises(ContextDevError):
                run_youtube_vault(self._client("youtube-vault"), url="https://youtube.com.evil.example/watch?v=1")

            # Weekly radar: uses freshness, deduplicates duplicate queries, idempotent across runs
            _MockContextAPI.search_call_count = 0
            state = Path(tmp) / "state.json"
            d1 = Path(tmp) / "d1.md"
            d2 = Path(tmp) / "d2.md"
            w1 = run_weekly_radar(
                self._client("weekly-radar"),
                queries=["context.dev", "context.dev"],
                state_file=state,
                out_md=d1,
                freshness="last_week",
            )
            self.assertEqual(w1["queries_run"], 1)
            self.assertEqual(_MockContextAPI.last_search_body.get("freshness"), "last_week")
            self.assertNotIn("timeRange", _MockContextAPI.last_search_body)
            self.assertEqual(w1["new_urls"], 2)

            # Colliding state_file and out_md must be rejected upfront
            with self.assertRaises(ContextDevError):
                run_weekly_radar(
                    self._client("weekly-radar"),
                    queries=["context.dev"],
                    state_file=d1,
                    out_md=d1,
                )

            w2 = run_weekly_radar(
                self._client("weekly-radar"),
                queries=["context.dev"],
                state_file=state,
                out_md=d2,
            )
            self.assertEqual(w2["new_urls"], 1)
            self.assertIn("Post 3", d2.read_text(encoding="utf-8"))
            self.assertNotIn("Post 1", d2.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
