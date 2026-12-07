"""Offline unit tests for Suite 5 (Local Business & Hospitality) & Suite 6 (Merchant & Brand-Tech)."""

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
from context_dev_tools.suite_05_local import (
    run_hospitality_radar,
    run_local_leads,
    run_maps_reviews,
    run_rental_cars,
    run_yelp_rank,
)
from context_dev_tools.suite_06_brand import (
    run_logo_embed,
    run_people_find,
    run_product_track,
    run_styleguide_kit,
    run_tx_clean,
)


class _MockSuite56API(http.server.BaseHTTPRequestHandler):
    request_count: int = 0
    last_post_path: str = ""
    last_post_body: dict = {}
    fail_emails_429: bool = False

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send(self, status: int, obj: dict, credits: int = 1) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Credits-Used", str(credits))
        self.send_header("X-Request-Id", "req-s56-001")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        _MockSuite56API.request_count += 1
        if self.path.startswith("/v1/brand/search"):
            self._send(
                200,
                {
                    "brands": [
                        {"title": "Stripe", "domain": "stripe.com"},
                        {"title": "Strava", "domain": "strava.com"},
                    ]
                },
                credits=1,
            )
            return

        if self.path.startswith("/v1/web/styleguide"):
            self._send(
                200,
                {
                    "status": "ok",
                    "finalDOMState": "loaded",
                    "styleguide": {
                        "fontLinks": [{"family": "Inter", "faces": []}],
                        "colors": {
                            "primary": "#111827",
                            "accent": {"main": "#635BFF; } body{color:red}"},
                        },
                        "typography": {
                            "headings": {
                                "h1": {
                                    "fontFamily": "Inter",
                                    "fontSize": "48px",
                                    "lineHeight": "56px",
                                }
                            },
                            "p": {"fontFamily": "Inter", "fontSize": "16px"},
                        },
                        "elementSpacing": {"xs": "4px", "lg": "24px"},
                    },
                },
                credits=10,
            )
            return

        self._send(404, {"error": "not_found"}, credits=0)

    def do_POST(self) -> None:  # noqa: N802
        _MockSuite56API.request_count += 1
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        _MockSuite56API.last_post_path = self.path
        _MockSuite56API.last_post_body = body

        if self.path == "/v1/web/scrape":
            formats = body.get("formats") or {}
            if formats.get("product"):
                self._send(
                    200,
                    {
                        "product": {
                            "requested": True,
                            "success": True,
                            "data": {
                                "isProductPage": True,
                                "product": {
                                    "name": "Trail Runner Pro",
                                    "price": 129.99,
                                    "currency": "USD",
                                    "sku": "TRP-001",
                                    "availability": "InStock",
                                },
                            },
                        }
                    },
                    credits=2,
                )
                return

            parser = (body.get("parseParams") or {}).get("parser")
            if parser == "google-maps-reviews":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "cid": "16537904221077587530",
                                "featureId": "0x0:0x1",
                                "sort": (body.get("parseParams") or {}).get("sort", "newest"),
                                "reviews": [
                                    {
                                        "rating": 2,
                                        "isoDate": "2026-11-01T12:00:00Z",
                                        "snippet": "Long wait at check-in.",
                                        "user": {"name": "Alex"},
                                        "response": {"snippet": "Sorry about the wait."},
                                    },
                                    {
                                        "rating": 5,
                                        "isoDate": "2026-11-02T12:00:00Z",
                                        "snippet": "Great coffee.",
                                        "user": {"name": "Sam"},
                                    },
                                ],
                            },
                        }
                    },
                    credits=1,
                )
                return

            if parser == "google-maps":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "results": [
                                    {
                                        "name": "=HYPERLINK(\"http://evil\",\"Cafe\")",
                                        "rating": 4.7,
                                        "number_of_reviews": 420,
                                        "google_category": ["Coffee shop", "Bakery"],
                                        "address": "123 Market St",
                                        "google_phone": "+1-555-0100",
                                        "website": "https://example.com",
                                        "cid": "999111",
                                    }
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return

            if parser == "emails":
                if _MockSuite56API.fail_emails_429:
                    self._send(429, {"error": "rate_limited"}, credits=0)
                    return
                self._send(
                    200,
                    {"parsed": {"success": True, "data": {"emails": ["hello@example.com"]}}},
                    credits=1,
                )
                return

            if parser == "phone-numbers":
                self._send(
                    200,
                    {"parsed": {"success": True, "data": {"phone_numbers": ["+1-555-0199"]}}},
                    credits=1,
                )
                return

            if parser == "yelp-reviews":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "reviews": [
                                    {"rating": 1, "date": "2026-11-10", "text": "Cold espresso."},
                                    {"rating": 5, "date": "2026-11-12", "text": "Friendly staff."},
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return

            if parser == "tripadvisor-reviews":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "reviews": [
                                    {
                                        "rating": 2,
                                        "title": "Noisy hallway",
                                        "published_at": "2026-11-11",
                                        "text": "Thin walls.",
                                        "owner_response": {"text": "Thank you for the feedback."},
                                    }
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return

            if parser == "yelp-search":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "businesses": [
                                    {
                                        "name": "+Cafe Alpha",
                                        "rating": 4.8,
                                        "review_count": 310,
                                        "price": "$$",
                                        "url": "https://www.yelp.com/biz/cafe-alpha-sf",
                                    }
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return

            if parser == "car-rental-locations":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "locations": [{"code": "FRA", "name": "Frankfurt Airport"}],
                            },
                        }
                    },
                    credits=1,
                )
                return

            if parser == "car-rental-availability":
                self._send(
                    200,
                    {
                        "parsed": {
                            "success": True,
                            "data": {
                                "vehicles": [
                                    {"name": "Toyota Corolla", "pay_now": 145.0, "pay_later": 165.0},
                                ]
                            },
                        }
                    },
                    credits=1,
                )
                return

        if self.path == "/v1/brand/retrieve":
            if body.get("type") == "by_transaction":
                self._send(
                    200,
                    {
                        "brand": {
                            "domain": "stripe.com",
                            "title": "Stripe",
                            "description": "Payments infrastructure.",
                            "colors": [{"hex": "#635BFF"}],
                            "logos": [{"url": "https://example.com/logo.svg", "type": "icon", "mode": "light"}],
                            "industries": {"eic": [{"industry": "Finance"}]},
                        }
                    },
                    credits=10,
                )
                return
            if body.get("type") == "by_ticker":
                self._send(
                    200,
                    {
                        "brand": {
                            "domain": "apple.com",
                            "title": "Apple",
                            "stock": {"ticker": "AAPL", "exchange": "NASDAQ"},
                        }
                    },
                    credits=10,
                )
                return

        if self.path == "/v1/people/search":
            self._send(
                200,
                {
                    "results": [
                        {
                            "name": "@Alex Engineer",
                            "role": {
                                "title": "Staff Engineer",
                                "company": {"name": "Example Corp", "domain": "example.com"},
                            },
                            "location": {"city": "San Francisco", "region": "California", "country_code": "US"},
                            "years_of_experience": 9,
                            "profiles": ["https://example.com/in/alex"],
                        }
                    ]
                },
                credits=10,
            )
            return

        self._send(404, {"error": "not_found"}, credits=0)


class TestSuites5And6(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("localhost", 0), _MockSuite56API)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        _MockSuite56API.request_count = 0
        _MockSuite56API.last_post_path = ""
        _MockSuite56API.last_post_body = {}
        _MockSuite56API.fail_emails_429 = False

    def _client(self) -> ContextDevClient:
        return ContextDevClient(
            api_key="test-key-value",
            api_base=f"http://localhost:{self.port}/v1",
            delay_seconds=0.0,
            tool_name="test-56",
        )

    def test_maps_reviews_and_strict_host_guard(self) -> None:
        c = self._client()
        for bad_url in (
            "https://www.google.evil.com/maps/place/foo",
            "https://www.google.com/search?q=coffee",
            "https://www.google.com/about",
            "https://maps.google.com/foo?cid=123",
            "https://www.google.com/maps/about?cid=123",
            "https://www.google.com/maps/place//foo",
            "https://maps.google.com/?cid=notanumber",
            "https://maps.google.com/?cid=123\n",
            "https://example.com/maps",
        ):
            with self.assertRaises(ContextDevError):
                run_maps_reviews(c, url=bad_url)
        self.assertEqual(_MockSuite56API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "maps.md"
            out_json = Path(tmp) / "maps.json"
            with self.assertRaises(ContextDevError):
                run_maps_reviews(
                    c,
                    url="https://maps.google.com/?cid=16537904221077587530",
                    out_md=out_md,
                    out_json=out_md,
                )
            self.assertEqual(_MockSuite56API.request_count, 0)

            res = run_maps_reviews(
                c,
                url="https://search.google.com/local/reviews?placeid=ChIJTest",
                sort="oldest",
                limit=50,
                out_md=out_md,
                out_json=out_json,
            )
            self.assertEqual(res["reviews_fetched"], 2)
            self.assertEqual(res["low_rating_count"], 1)
            self.assertEqual(res["credits_used"], 1)
            self.assertTrue(out_md.exists())
            self.assertTrue(out_json.exists())

    def test_local_leads_enrichment_and_csv_sanitization(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_local_leads(c, query="coffee in SF\n")
        with self.assertRaises(ContextDevError):
            run_local_leads(c, query="coffee in SF", enrich_contacts=0, include_phones=True)
        self.assertEqual(_MockSuite56API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_csv = Path(tmp) / "leads.csv"
            out_json = Path(tmp) / "leads.json"
            res = run_local_leads(
                c,
                query="coffee in San Francisco",
                enrich_contacts=1,
                include_phones=True,
                out_csv=out_csv,
                out_json=out_json,
            )
            self.assertEqual(res["businesses_found"], 1)
            self.assertEqual(res["websites_enriched"], 1)
            self.assertEqual(res["businesses"][0]["reviews"], 420)
            self.assertEqual(res["businesses"][0]["category"], "Coffee shop, Bakery")
            self.assertEqual(res["businesses"][0]["emails"], ["hello@example.com"])
            self.assertEqual(res["businesses"][0]["extra_phones"], ["+1-555-0199"])
            self.assertEqual(res["credits_used"], 3)
            csv_text = out_csv.read_text(encoding="utf-8")
            self.assertIn("'=HYPERLINK", csv_text)
            self.assertIn("'+1-555-0100", csv_text)

    def test_hospitality_radar_upfront_validation(self) -> None:
        c = self._client()
        # Valid Yelp + invalid Tripadvisor must fail BEFORE calling Yelp (0 requests)
        with self.assertRaises(ContextDevError):
            run_hospitality_radar(
                c,
                yelp_url="https://www.yelp.com/biz/demo-cafe-sf",
                tripadvisor_url="https://example.com/not-tripadvisor",
            )
        # Bare /biz/ without slug, extra Yelp segments, and non-review Tripadvisor paths must fail with 0 requests
        for bad_kwargs in (
            {"yelp_url": "https://www.yelp.com/biz/"},
            {"yelp_url": "https://www.yelp.com/biz//sample-cafe"},
            {"yelp_url": "https://www.yelp.com/biz/demo-cafe-sf/extra"},
            {"tripadvisor_url": "https://www.tripadvisor.com/ShowUserReviews-g60713-d12345.html"},
            {"tripadvisor_url": "https://www.tripadvisor.com/Search?q=hotels"},
        ):
            with self.assertRaises(ContextDevError):
                run_hospitality_radar(c, **bad_kwargs)
        self.assertEqual(_MockSuite56API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "hosp.md"
            res = run_hospitality_radar(
                c,
                yelp_url="https://www.yelp.com/biz/demo-cafe-sf",
                tripadvisor_url="https://www.tripadvisor.com/Hotel_Review-g60713-d12345.html",
                out_md=out_md,
            )
            self.assertEqual(len(res["sources"]), 2)
            self.assertEqual(res["sources"][1]["owner_responses"], 1)
            self.assertEqual(res["credits_used"], 2)
            self.assertIn("Tripadvisor", out_md.read_text(encoding="utf-8"))

    def test_yelp_rank_and_csv_escape(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_yelp_rank(c, desc="coffee\n", location="San Francisco, CA")
        self.assertEqual(_MockSuite56API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_csv = Path(tmp) / "yelp.csv"
            out_md = Path(tmp) / "yelp.md"
            res = run_yelp_rank(c, desc="coffee", location="San Francisco, CA", out_csv=out_csv, out_md=out_md)
            self.assertEqual(res["businesses_found"], 1)
            self.assertIn("'+Cafe Alpha", out_csv.read_text(encoding="utf-8"))
            self.assertIn("Cafe Alpha", out_md.read_text(encoding="utf-8"))

    def test_rental_cars_validation_and_live_flow(self) -> None:
        c = self._client()
        # Return date <= pickup date must fail with 0 requests even when --keyword is valid
        with self.assertRaises(ContextDevError):
            run_rental_cars(
                c,
                brand="avis",
                keyword="Frankfurt",
                pickup_code="LAX",
                pickup_date="2026-12-20",
                return_date="2026-12-20",
            )
        # Invalid calendar date
        with self.assertRaises(ContextDevError):
            run_rental_cars(
                c,
                brand="budget",
                pickup_code="LAX",
                pickup_date="2026-02-30",
                return_date="2026-03-02",
            )
        # Dates without pickup_code and fullwidth Unicode digits must fail with 0 requests
        with self.assertRaises(ContextDevError):
            run_rental_cars(c, brand="avis", keyword="Frankfurt", pickup_date="2026-12-20")
        with self.assertRaises(ContextDevError):
            run_rental_cars(
                c,
                brand="avis",
                pickup_code="LAX",
                pickup_date="\uff12\uff10\uff12\uff16-12-20",
                return_date="2026-12-23",
            )
        self.assertEqual(_MockSuite56API.request_count, 0)

        res = run_rental_cars(
            c,
            brand="avis",
            keyword="Frankfurt",
            pickup_code="LAX",
            pickup_date="2026-12-20",
            return_date="2026-12-23",
        )
        self.assertEqual(res["locations_found"], 1)
        self.assertEqual(res["vehicles_found"], 1)
        self.assertEqual(res["credits_used"], 2)

    def test_tx_clean(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_tx_clean(c, descriptor="AB")
        with self.assertRaises(ContextDevError):
            run_tx_clean(c, descriptor="STRIPE *DEMO\n")
        self.assertEqual(_MockSuite56API.request_count, 0)

        res = run_tx_clean(c, descriptor="STRIPE *EXAMPLE STORE", mcc=5734, country="US")
        self.assertEqual(res["domain"], "stripe.com")
        self.assertEqual(res["credits_used"], 10)
        self.assertEqual(_MockSuite56API.last_post_body["country"], "us")

    def test_logo_embed_keyless_cli_and_search_ticker(self) -> None:
        # CLI keyless mode must succeed with 0 credits and no CONTEXT_DEV_API_KEY
        orig_key = os.environ.pop("CONTEXT_DEV_API_KEY", None)
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["logo-embed", "--domain", "context.dev", "--public-client-id", "brandLL_demo"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["credits_used"], 0)
            self.assertIn("publicClientId=brandLL_demo", payload["embed_url"])
            self.assertIn("domain=context.dev", payload["embed_url"])
        finally:
            if orig_key is not None:
                os.environ["CONTEXT_DEV_API_KEY"] = orig_key

        # Reject bad public_client_id, bad exchange even with --search, & conflicting flags with 0 requests
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_logo_embed(None, domain="context.dev", public_client_id='bad"id')
        with self.assertRaises(ContextDevError):
            run_logo_embed(c, search_query="str", public_client_id='bad"id')
        with self.assertRaises(ContextDevError):
            run_logo_embed(c, search_query="str", ticker_exchange="BAD EXCH!")
        with self.assertRaises(ContextDevError):
            run_logo_embed(c, domain="context.dev", search_query="str")
        with self.assertRaises(ContextDevError):
            run_logo_embed(c, domain="context.dev", resolve_ticker=True)
        self.assertEqual(_MockSuite56API.request_count, 0)

        # Autocomplete search (1 cr)
        s_res = run_logo_embed(c, search_query="str")
        self.assertEqual(s_res["candidates_found"], 2)
        self.assertEqual(s_res["credits_used"], 1)

        # Ticker + resolve_ticker (+10 cr)
        t_res = run_logo_embed(c, ticker="AAPL", ticker_exchange="NASDAQ", resolve_ticker=True)
        self.assertEqual(t_res["brand"]["domain"], "apple.com")
        self.assertEqual(t_res["credits_used"], 11)

    def test_product_track(self) -> None:
        c = self._client()
        for bad_url in (
            "file:///etc/passwd",
            "https://user:pass@example.com/sku",
            "https://example.com/sku\n",
        ):
            with self.assertRaises(ContextDevError):
                run_product_track(c, url=bad_url)
        self.assertEqual(_MockSuite56API.request_count, 0)

        res = run_product_track(c, url="https://example.com/products/trail-runner", fresh=True)
        self.assertTrue(res["is_product_page"])
        self.assertEqual(res["product"]["sku"], "TRP-001")
        self.assertEqual(res["credits_used"], 2)
        self.assertEqual(_MockSuite56API.last_post_body["maxAgeMs"], 0)

    def test_people_find_and_csv_sanitization(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_people_find(c, query="engineers\n")
        with self.assertRaises(ContextDevError):
            run_people_find(c, query="engineers", countries=["USA"])
        self.assertEqual(_MockSuite56API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_csv = Path(tmp) / "people.csv"
            res = run_people_find(c, query="staff engineers", countries=["us"], min_years=5, out_csv=out_csv)
            self.assertEqual(res["people_found"], 1)
            self.assertEqual(res["people"][0]["title"], "Staff Engineer")
            self.assertEqual(res["people"][0]["company"], "Example Corp")
            self.assertEqual(res["people"][0]["location"], "San Francisco, California, US")
            self.assertEqual(res["people"][0]["profile_url"], "https://example.com/in/alex")
            self.assertEqual(res["credits_used"], 10)
            self.assertIn("'@Alex Engineer", out_csv.read_text(encoding="utf-8"))

    def test_styleguide_kit_css_sanitization(self) -> None:
        c = self._client()
        with self.assertRaises(ContextDevError):
            run_styleguide_kit(c, domain="context.dev\n")
        self.assertEqual(_MockSuite56API.request_count, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_css = Path(tmp) / "tokens.css"
            out_json = Path(tmp) / "sg.json"
            res = run_styleguide_kit(c, domain="https://context.dev/docs", out_css=out_css, out_json=out_json)
            self.assertEqual(res["domain"], "context.dev")
            self.assertEqual(res["font_links_count"], 1)
            self.assertEqual(res["credits_used"], 10)
            css = out_css.read_text(encoding="utf-8")
            self.assertIn("--color-primary: #111827;", css)
            self.assertIn("--font-h1-family: Inter;", css)
            self.assertIn("--font-body-size: 16px;", css)
            self.assertIn("--space-lg: 24px;", css)
            self.assertNotIn("body{color:red}", css)

    def test_regression_fixes_audit_round1(self) -> None:
        from context_dev_tools.suite_05_local import _safe_csv_cell as csv5
        from context_dev_tools.suite_06_brand import _safe_css_val, _safe_csv_cell as csv6

        # Leading LF formula injection neutralized in both CSV helpers
        self.assertTrue(csv5("\n=1+1").startswith("'"))
        self.assertTrue(csv6("\n+cmd").startswith("'"))

        # CSS comment delimiters stripped even when nested
        cleaned = _safe_css_val("/* comment */ //*/* #fff")
        self.assertNotIn("/*", cleaned)
        self.assertNotIn("*/", cleaned)

        # local-leads failed enrichment (429) must NOT report websites_enriched=1
        _MockSuite56API.fail_emails_429 = True
        c = self._client()
        res = run_local_leads(c, query="coffee in San Francisco", enrich_contacts=1)
        self.assertEqual(res["websites_attempted"], 1)
        self.assertEqual(res["websites_enriched"], 0)
        self.assertEqual(res["enrichment_failures"], 1)
        self.assertTrue(res["businesses"][0]["enrichment_errors"])

        # CLI upfront collision check (--receipt == --out-json) & directory output check return exit 2
        with tempfile.TemporaryDirectory() as tmp:
            same = str(Path(tmp) / "dup.json")
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                rc1 = cli_main(["--receipt", same, "maps-reviews", "--url", "https://maps.google.com/?cid=1", "--out-json", same])
            self.assertEqual(rc1, 2)
            self.assertIn("different file paths", err_buf.getvalue())

            err_buf2 = io.StringIO()
            with redirect_stderr(err_buf2):
                rc2 = cli_main(["maps-reviews", "--url", "https://maps.google.com/?cid=1", "--out-json", tmp])
            self.assertEqual(rc2, 2)
            self.assertIn("existing directory", err_buf2.getvalue())

            # Parent-child nested output paths must fail upfront in both CLI and library guards
            nested = str(Path(tmp) / "report.json" / "data.json")
            parent_file = str(Path(tmp) / "report.json")
            err_buf3 = io.StringIO()
            with redirect_stderr(err_buf3):
                rc3 = cli_main(
                    ["--receipt", parent_file, "maps-reviews", "--url", "https://maps.google.com/?cid=1", "--out-json", nested]
                )
            self.assertEqual(rc3, 2)
            self.assertIn("cannot nest", err_buf3.getvalue())

            _MockSuite56API.request_count = 0
            with self.assertRaises(ContextDevError):
                run_maps_reviews(c, url="https://maps.google.com/?cid=1", out_md=parent_file, out_json=nested)
            with self.assertRaises(ContextDevError):
                run_styleguide_kit(c, domain="context.dev", out_css=parent_file, out_json=nested)

            # Traversing an existing file via `..` (e.g., existing_file/../data.json) must fail upfront
            existing_file = Path(tmp) / "existing.txt"
            existing_file.write_text("hi\n", encoding="utf-8")
            dotdot_through_file = str(existing_file) + "/../data.json"
            err_buf4 = io.StringIO()
            with redirect_stderr(err_buf4):
                rc4 = cli_main(
                    ["maps-reviews", "--url", "https://maps.google.com/?cid=1", "--out-json", dotdot_through_file]
                )
            self.assertEqual(rc4, 2)
            self.assertIn("non-directory", err_buf4.getvalue())
            with self.assertRaises(ContextDevError):
                run_maps_reviews(c, url="https://maps.google.com/?cid=1", out_json=dotdot_through_file)
            with self.assertRaises(ContextDevError):
                run_styleguide_kit(c, domain="context.dev", out_json=dotdot_through_file)

            # Symlinked directory with a DIFFERENT parent than its target + `..` before traversing an existing file
            if hasattr(os, "symlink"):
                target_parent = Path(tmp) / "target_parent"
                sub_dir = target_parent / "real_sub"
                sub_dir.mkdir(parents=True)
                target_file = target_parent / "target_file.txt"
                target_file.write_text("hi\n", encoding="utf-8")
                link_holder = Path(tmp) / "link_holder"
                link_holder.mkdir()
                link_dir = link_holder / "link_sub"
                os.symlink(sub_dir, link_dir)
                sym_through_file = str(link_dir) + "/../target_file.txt/../data.json"
                err_buf5 = io.StringIO()
                with redirect_stderr(err_buf5):
                    rc5 = cli_main(
                        ["maps-reviews", "--url", "https://maps.google.com/?cid=1", "--out-json", sym_through_file]
                    )
                self.assertEqual(rc5, 2)
                with self.assertRaises(ContextDevError):
                    run_maps_reviews(c, url="https://maps.google.com/?cid=1", out_json=sym_through_file)
                with self.assertRaises(ContextDevError):
                    run_styleguide_kit(c, domain="context.dev", out_json=sym_through_file)
            self.assertEqual(_MockSuite56API.request_count, 0)

        # Every command in committed Suite 5 & Suite 6 receipts parses cleanly in CLI parser
        parser = _build_parser()
        repo_root = Path(__file__).resolve().parent.parent
        for rec_name in ("suite-05-receipts.json", "suite-06-receipts.json"):
            data = json.loads((repo_root / "receipts" / rec_name).read_text(encoding="utf-8"))
            for run in data["runs"]:
                tokens = shlex.split(run["command"])
                self.assertEqual(tokens[0], "ctx-tools")
                parser.parse_args(tokens[1:])


if __name__ == "__main__":
    unittest.main()
