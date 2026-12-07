"""Offline unit tests for Suite 3 (Zero-Server Radars) & Suite 4 (Indie Founder & GTM Kit)."""

from __future__ import annotations

import http.server
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from context_dev_tools.cli import main as cli_main
from context_dev_tools.client import ContextDevClient, ContextDevError
from context_dev_tools.suite_03_radars import (
    run_careers_watch,
    run_pricing_watch,
    run_search_watch,
    run_sitemap_watch,
    run_tos_watch,
)
from context_dev_tools.suite_04_founders import (
    run_answers_dossier,
    run_app_gaps,
    run_competitor_matrix,
    run_email_onboard,
    run_g2_pain,
)


class _MockSuite34API(http.server.BaseHTTPRequestHandler):
    last_monitor_body: dict = {}
    last_answers_body: dict = {}
    brand_calls: int = 0
    scrape_calls: int = 0

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send(self, status: int, obj: dict, credits: int = 1) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Credits-Used", str(credits))
        self.send_header("X-Request-Id", "req-s34-001")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path == "/v1/monitors":
            _MockSuite34API.last_monitor_body = body
            self._send(
                201,
                {
                    "id": "mon_s3_01",
                    "name": body.get("name"),
                    "status": "active",
                    "target": body.get("target"),
                    "initial_run_id": "run_01",
                    "next_run_at": "2026-12-08T00:00:00Z",
                },
                credits=0,
            )
            return

        if self.path == "/v1/brand/retrieve":
            _MockSuite34API.brand_calls += 1
            self._send(
                200,
                {
                    "brand": {
                        "domain": "stripe.com",
                        "title": "Stripe",
                        "description": "Financial infrastructure for the internet.",
                        "colors": [{"hex": "#635BFF"}],
                        "logos": [{"url": "https://example.com/logo.svg", "type": "logo", "mode": "light"}],
                        "employees": {"range": "5001 to 10000"},
                        "industries": {"eic": [{"industry": "Finance", "subindustry": "Payments"}]},
                        "links": {"careers": "https://stripe.com/jobs", "pricing": "https://stripe.com/pricing"},
                    }
                },
                credits=10,
            )
            return

        if self.path == "/v1/company/search":
            self._send(
                200,
                {
                    "companies": [
                        {
                            "name": "=HYPERLINK(\"http://evil\",\"Acme\")",
                            "domain": "acme.example",
                            "headquarters": {"city": "San Francisco", "country_code": "US"},
                            "employees": {"min": 11, "max": 50},
                            "funding": {"stage": "seed", "total_usd": 5000000},
                            "description": "Builds developer APIs.",
                        }
                    ]
                },
                credits=2,
            )
            return

        if self.path == "/v1/news/search":
            limit = int(body.get("limit") or 10)
            self._send(
                200,
                {
                    "articles": [
                        {
                            "title": f"Acme AI Update {i}",
                            "url": f"https://news.example/acme-{i}",
                            "published_at": "2026-12-06T12:00:00Z",
                            "type": "editorial",
                        }
                        for i in range(1, limit + 1)
                    ]
                },
                credits=1,
            )
            return

        if self.path == "/v1/web/answers":
            _MockSuite34API.last_answers_body = body
            self._send(
                200,
                {
                    "json_content": {"summary": "Context.dev offers 1,000 free monthly credits.", "plans": ["Free"]},
                    "sources": ["https://www.context.dev/pricing"],
                    "partial": False,
                },
                credits=10,
            )
            return

        if self.path == "/v1/web/scrape":
            _MockSuite34API.scrape_calls += 1
            parser = (body.get("parseParams") or {}).get("parser")
            if parser == "g2-reviews":
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": "g2-reviews",
                            "success": True,
                            "data": {
                                "product": {"slug": "notion", "name": "Notion"},
                                "reviews": [
                                    {
                                        "id": "r1",
                                        "rating": 1.5,
                                        "title": "Too complex",
                                        "url": "https://www.g2.com/products/notion/reviews/r1",
                                        "dislikes": "Hard to format pages.",
                                        "likes": "Templates",
                                        "reviewer": {"role": "PM", "company_size": "11-50", "industry": "SaaS"},
                                    }
                                ],
                            },
                        }
                    },
                    credits=1,
                )
                return
            if parser == "app-store-reviews":
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": "app-store-reviews",
                            "success": True,
                            "data": {
                                "app_id": "1232780281",
                                "reviews": [
                                    {"rating": 5, "title": "Great", "text": "Love it", "created_at": "2026-12-06"},
                                    {"rating": 1, "title": "Paywall", "text": "Surprise upgrade", "created_at": "2026-12-06"},
                                ],
                            },
                        }
                    },
                    credits=1,
                )
                return
            if parser == "google-play-reviews":
                self._send(
                    200,
                    {
                        "parsed": {
                            "type": "google-play-reviews",
                            "success": True,
                            "data": {
                                "app_id": "notion.id",
                                "reviews": [
                                    {"rating": 2, "text": "Slow sync on Android", "thumbs_up": 12, "created_at": "2026-12-06"}
                                ],
                            },
                        }
                    },
                    credits=1,
                )
                return

        self._send(404, {"message": "unmatched"}, credits=0)


class Suites34Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("localhost", 0), _MockSuite34API)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _client(self, tool: str) -> ContextDevClient:
        bearer = "fixture_" + "s34"
        return ContextDevClient(
            api_key=bearer,
            api_base=f"http://localhost:{self.port}/v1",
            delay_seconds=0.0,
            tool_name=tool,
        )

    def test_suite3_all_five_radars_and_validation(self) -> None:
        # 1. pricing-watch (extract mode + dry-run via CLI needs no key)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["pricing-watch", "--url", "https://example.com/pricing", "--mode", "extract", "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["payload"]["target"]["type"], "extract")

        pw = run_pricing_watch(self._client("pricing-watch"), url="https://example.com/pricing")
        self.assertEqual(pw["id"], "mon_s3_01")
        self.assertEqual(_MockSuite34API.last_monitor_body["target"]["type"], "page")

        # 2. sitemap-watch
        sw = run_sitemap_watch(
            self._client("sitemap-watch"),
            url="https://example.com/sitemap.xml",
            include=["/blog/*"],
            exclude=["/blog/tag/*"],
        )
        self.assertEqual(sw["target_type"], "sitemap")
        self.assertEqual(_MockSuite34API.last_monitor_body["target"]["include"], ["/blog/*"])

        # 3. search-watch exact vs instructions validation
        with self.assertRaises(ContextDevError):
            run_search_watch(
                self._client("search-watch"),
                query="context.dev",
                instructions="Only launches",
                exact=True,
            )
        qw = run_search_watch(self._client("search-watch"), query="context.dev", exact=True)
        self.assertEqual(qw["target_type"], "search")
        self.assertEqual(_MockSuite34API.last_monitor_body["change_detection"]["type"], "exact")

        # 4. careers-watch --dry-run spends 0 credits (no Brand call, no key needed) and validates domains
        _MockSuite34API.brand_calls = 0
        buf_cw = io.StringIO()
        with redirect_stdout(buf_cw):
            rc_cw = cli_main(["careers-watch", "--domain", "stripe.com", "--dry-run"])
        self.assertEqual(rc_cw, 0)
        self.assertEqual(json.loads(buf_cw.getvalue())["credits_used"], 0)
        self.assertEqual(_MockSuite34API.brand_calls, 0)
        with self.assertRaises(ContextDevError):
            run_careers_watch(self._client("careers-watch"), domain="bad domain.com")
        with self.assertRaises(ContextDevError):
            run_careers_watch(self._client("careers-watch"), domain="context.dev\n")
        with self.assertRaises(ContextDevError):
            run_careers_watch(self._client("careers-watch"), domain="http://[invalid")
        self.assertEqual(_MockSuite34API.brand_calls, 0)

        kw = run_careers_watch(self._client("careers-watch"), domain="stripe.com")
        self.assertEqual(kw["careers_url"], "https://stripe.com/jobs")
        self.assertEqual(kw["credits_used"], 10)
        self.assertEqual(kw["monitor"]["id"], "mon_s3_01")

        # 5. tos-watch
        tw = run_tos_watch(self._client("tos-watch"), url="https://example.com/terms")
        self.assertEqual(tw["id"], "mon_s3_01")
        self.assertIn("data retention", _MockSuite34API.last_monitor_body["target"]["instructions"])

    def test_suite4_all_five_founder_tools_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)

            # 16. g2-pain
            g2_md = t / "g2.md"
            g2 = run_g2_pain(self._client("g2-pain"), product_slug="notion", out_md=g2_md)
            self.assertEqual(g2["reviews_found"], 1)
            self.assertEqual(g2["credits_used"], 1)
            self.assertIn("Hard to format pages.", g2_md.read_text(encoding="utf-8"))
            with self.assertRaises(ContextDevError):
                run_g2_pain(self._client("g2-pain"), product_slug="../bad/slug")
            _MockSuite34API.scrape_calls = 0
            with self.assertRaises(ContextDevError):
                run_g2_pain(self._client("g2-pain"), product_slug="notion\n")
            self.assertEqual(_MockSuite34API.scrape_calls, 0)

            # 17. app-gaps validates BOTH URLs (including required app IDs) before spending either credit
            _MockSuite34API.scrape_calls = 0
            with self.assertRaises(ContextDevError):
                run_app_gaps(
                    self._client("app-gaps"),
                    app_store_url="https://apps.apple.com/us/app/notion/id1232780281",
                    google_play_url="https://play.google.com/store/apps/details",
                )
            self.assertEqual(_MockSuite34API.scrape_calls, 0)

            gaps_md = t / "gaps.md"
            ag = run_app_gaps(
                self._client("app-gaps"),
                app_store_url="https://apps.apple.com/us/app/notion/id1232780281",
                google_play_url="https://play.google.com/store/apps/details?id=notion.id",
                max_rating=2,
                out_md=gaps_md,
            )
            self.assertEqual(ag["credits_used"], 2)
            self.assertEqual(ag["stores"][0]["low_rating_count"], 1)
            self.assertEqual(ag["stores"][1]["low_rating_count"], 1)

            # 18. competitor-matrix preserves all 12 articles and neutralizes CSV formula injection
            with self.assertRaises(ContextDevError):
                run_competitor_matrix(self._client("competitor-matrix"), query="ai", news_limit=5, zdr=True)
            cm_csv = t / "comp.csv"
            cm_md = t / "comp.md"
            cm = run_competitor_matrix(
                self._client("competitor-matrix"),
                query="web scraping APIs",
                countries=["US"],
                news_limit=12,
                out_csv=cm_csv,
                out_md=cm_md,
            )
            self.assertEqual(cm["companies_found"], 1)
            self.assertEqual(cm["news_articles_found"], 12)
            self.assertEqual(len(cm["news"]), 12)
            self.assertIn("Acme AI Update 12", cm_md.read_text(encoding="utf-8"))
            self.assertIn("## Matched News", cm_md.read_text(encoding="utf-8"))
            self.assertIn("'=HYPERLINK", cm_csv.read_text(encoding="utf-8"))

            # 19. email-onboard rejects consecutive dots and embedded/trailing newlines with 0 requests
            _MockSuite34API.brand_calls = 0
            with self.assertRaises(ContextDevError):
                run_email_onboard(self._client("email-onboard"), email="demo@bad..example.com")
            with self.assertRaises(ContextDevError):
                run_email_onboard(self._client("email-onboard"), email="demo\n@context.dev")
            with self.assertRaises(ContextDevError):
                run_email_onboard(self._client("email-onboard"), email="demo@context.dev\n")
            self.assertEqual(_MockSuite34API.brand_calls, 0)
            eo = run_email_onboard(self._client("email-onboard"), email="support@context.dev")
            self.assertEqual(eo["title"], "Stripe")
            self.assertEqual(eo["credits_used"], 10)

            # 20. answers-dossier + non-UTF8 --format-file handled cleanly by CLI (exit code 2)
            bad_utf8 = t / "bad.bin"
            bad_utf8.write_bytes(b"\xff\xfe\x00")
            key_f = t / "k.key"
            key_f.write_text("fixture_key\n", encoding="utf-8")
            os.chmod(key_f, 0o600)
            rc_bad_fmt = cli_main(["--key-file", str(key_f), "answers-dossier", "--task", "test", "--format-file", str(bad_utf8)])
            self.assertEqual(rc_bad_fmt, 2)
            with self.assertRaises(ContextDevError):
                run_answers_dossier(self._client("answers-dossier"), task="test", timeout_ms=500)
            ad = run_answers_dossier(
                self._client("answers-dossier"),
                task="Summarize Context.dev free tier",
                sources=["context.dev/pricing"],
            )
            self.assertEqual(ad["credits_used"], 10)
            self.assertEqual(_MockSuite34API.last_answers_body["controls"]["sources"], ["context.dev/pricing"])
            self.assertEqual(ad["sources"], ["https://www.context.dev/pricing"])


if __name__ == "__main__":
    unittest.main()
