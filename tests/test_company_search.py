"""Offline unit tests for company-search and company-lookalikes."""

from __future__ import annotations

import csv
import http.server
import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import ClassVar
from unittest import mock

from context_dev_tools.cli import main as cli_main
from context_dev_tools.client import ContextDevClient, ContextDevError
from context_dev_tools.company_search import (
    build_lookalike_query,
    normalize_domain,
    run_company_lookalikes,
    run_company_search,
)


def _company(name: str, domain: str, *, stage: str | None = None, date: str = "2024-03-01", total: int | None = None) -> dict:
    return {
        "name": name,
        "domain": domain,
        "socials": {"linkedin": f"https://linkedin.com/company/{name.lower()}"},
        "description": f"{name} builds tools for developers.",
        "industries": ["Software", "Developer Tools"],
        "founded_year": 2019,
        "headquarters": {"city": "San Francisco", "region": "California", "country_code": "US"},
        "employees": {"count": None, "min": 51, "max": 200},
        "funding": {
            "total_usd": total,
            "round_count": 1,
            "stage": stage,
            "latest_round": {"type": stage or "seed", "date": date, "amount_usd": total},
            "rounds": [{"type": stage or "seed", "date": date, "amount_usd": total}],
        },
    }


PAGE_1 = {
    "results": [
        _company("Alpha", "https://www.alpha.dev", stage="series_b", date="2025-06-01", total=60_000_000),
        _company("Beta", "beta.io", stage="seed", date="2021-01-15", total=2_000_000),
        _company("Linear", "linear.app", stage="series_b", date="2025-01-01", total=50_000_000),
    ],
    "next_cursor": "cur-2",
    "key_metadata": {"credits_consumed": 2, "credits_remaining": 998},
}
PAGE_2 = {
    "results": [
        _company("Alpha Dup", "alpha.dev", stage="series_b", total=60_000_000),
        _company("=Gamma", "gamma.co", stage="series_a", date="2024-11-20", total=12_000_000),
    ],
    "next_cursor": None,
    "key_metadata": {"credits_consumed": 2, "credits_remaining": 996},
}


class _MockAPI(http.server.BaseHTTPRequestHandler):
    bodies: ClassVar[list[dict]] = []
    paths: ClassVar[list[str]] = []
    error_status: int | None = None

    def log_message(self, format: str, *args: object) -> None:
        return

    def _send(self, status: int, obj: dict, credits: int) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Credits-Used", str(credits))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        _MockAPI.bodies.append(body)
        _MockAPI.paths.append(self.path)
        if _MockAPI.error_status is not None:
            code = {402: "INSUFFICIENT_CREDITS", 403: "ZDR_NOT_ENABLED", 429: "RATE_LIMITED"}[_MockAPI.error_status]
            self._send(_MockAPI.error_status, {"message": "nope", "error_code": code}, 0)
            return
        if self.path == "/v1/web/scrape":
            md = "# Linear\n\n[Skip to content](#main)\n\nLinear is a purpose-built tool for planning and building products.\n"
            self._send(200, {"markdown": {"success": True, "data": md}}, 1)
            return
        if self.path == "/v1/company/search":
            self._send(200, PAGE_2 if body.get("cursor") == "cur-2" else PAGE_1, 2)
            return
        self._send(404, {"message": "not found"}, 0)


class TestCompanySearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("localhost", 0), _MockAPI)
        cls.base = f"http://localhost:{cls.server.server_address[1]}/v1"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        _MockAPI.bodies = []
        _MockAPI.paths = []
        _MockAPI.error_status = None
        fixture_token = "fixture_bearer"
        self.client = ContextDevClient(api_key=fixture_token, api_base=self.base, delay_seconds=0)
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_client_payload_has_only_spec_fields(self) -> None:
        self.client.company_search(
            "  Developer tools startups  ",
            countries=["us", "GB"],
            employees_min=10,
            employees_max=200,
            zdr=False,
            tags=["smoke"],
        )
        self.assertEqual(_MockAPI.paths, ["/v1/company/search"])
        body = _MockAPI.bodies[0]
        self.assertEqual(set(body), {"query", "mode", "filters", "tags"})
        self.assertEqual(body["query"], "Developer tools startups")
        self.assertEqual(body["filters"], {"countries": ["US", "GB"], "employees_min": 10, "employees_max": 200})
        self.assertEqual(self.client.ledger.total_credits, 2)

    def test_client_rejects_bad_input_without_calling_api(self) -> None:
        bad_calls = [
            {"query": ""},
            {"query": "x" * 501},
            {"query": "ok", "mode": "turbo"},
            {"query": "ok", "countries": ["USA"]},
            {"query": "ok", "employees_min": -1},
            {"query": "ok", "employees_min": 300, "employees_max": 10},
            {"query": "ok", "cursor": "c" * 65},
            {"query": "ok", "tags": ["t" * 51]},
        ]
        for kwargs in bad_calls:
            with self.subTest(kwargs=kwargs), self.assertRaises(ContextDevError):
                self.client.company_search(**kwargs)
        self.assertEqual(_MockAPI.bodies, [])

    def test_ultra_allows_long_query_and_extends_timeout(self) -> None:
        captured = {}
        original = self.client.request_json

        def spy(*args, **kwargs):
            captured.update(kwargs)
            return original(*args, **kwargs)

        self.client.request_json = spy  # type: ignore[method-assign]
        self.client.company_search("x" * 4000, mode="ultra")
        self.assertEqual(_MockAPI.bodies[0]["mode"], "ultra")
        self.assertGreaterEqual(captured["timeout_override"], 45.0)
        with self.assertRaises(ContextDevError):
            self.client.company_search("x" * 5001, mode="ultra")

    def test_pagination_follows_cursor_and_dedupes_domains(self) -> None:
        result = run_company_search(self.client, query="Developer tools", pages=5)
        self.assertEqual(result["pages_fetched"], 2)
        self.assertFalse(result["has_more"])
        self.assertEqual(_MockAPI.bodies[1]["cursor"], "cur-2")
        self.assertEqual(_MockAPI.bodies[1]["query"], _MockAPI.bodies[0]["query"])
        domains = [c["domain"] for c in result["companies"]]
        self.assertEqual(domains, ["alpha.dev", "beta.io", "linear.app", "gamma.co"])
        self.assertEqual(result["credits_used"], 4)
        self.assertEqual(result["credits_remaining"], 996)

    def test_single_page_reports_has_more(self) -> None:
        result = run_company_search(self.client, query="Developer tools")
        self.assertEqual(len(_MockAPI.bodies), 1)
        self.assertTrue(result["has_more"])

    def test_page_cap(self) -> None:
        for pages in (0, 6):
            with self.subTest(pages=pages), self.assertRaises(ContextDevError):
                run_company_search(self.client, query="x", pages=pages)

    def test_funding_filters(self) -> None:
        result = run_company_search(
            self.client,
            query="Developer tools",
            pages=2,
            funding_stages=["Series B", "series-a"],
            raised_since="2024-06-01",
            min_funding_usd=10_000_000,
        )
        self.assertEqual([c["domain"] for c in result["companies"]], ["alpha.dev", "linear.app", "gamma.co"])
        self.assertEqual(result["dropped_by_funding_filters"], 1)
        with self.assertRaises(ContextDevError):
            run_company_search(self.client, query="x", raised_since="last year")

    def test_flattened_fields(self) -> None:
        row = run_company_search(self.client, query="x")["companies"][0]
        self.assertEqual(row["hq_city"], "San Francisco")
        self.assertEqual(row["hq_country"], "US")
        self.assertEqual(row["employees"], "51-200")
        self.assertEqual(row["funding_stage"], "series_b")
        self.assertEqual(row["latest_round_date"], "2025-06-01")
        self.assertEqual(row["funding_total_usd"], 60_000_000)

    def test_csv_markdown_json_outputs(self) -> None:
        paths = {k: self.dir / f"out.{k}" for k in ("md", "json", "csv")}
        run_company_search(
            self.client, query="Developer tools", pages=2,
            out_md=paths["md"], out_json=paths["json"], out_csv=paths["csv"],
        )
        rows = list(csv.DictReader(io.StringIO(paths["csv"].read_text(encoding="utf-8"))))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[3]["name"], "'=Gamma")
        md = paths["md"].read_text(encoding="utf-8")
        self.assertIn("| Alpha | alpha.dev | San Francisco, California, US | 51-200 | series_b | series_b 2025-06-01 |", md)
        self.assertEqual(json.loads(paths["json"].read_text(encoding="utf-8"))["companies_found"], 4)
        for text in (md, paths["csv"].read_text(encoding="utf-8")):
            self.assertNotIn("\u2014", text)

    def test_http_errors_surface_status(self) -> None:
        for status in (402, 403, 429):
            _MockAPI.error_status = status
            with self.subTest(status=status), self.assertRaises(ContextDevError) as ctx:
                run_company_search(self.client, query="x")
            self.assertEqual(ctx.exception.status, status)

    def test_lookalikes_excludes_seed_and_uses_description(self) -> None:
        result = run_company_lookalikes(
            self.client, domain="https://www.Linear.app/", description="Issue tracking for software teams.", region="Europe",
        )
        self.assertEqual(result["seed_domain"], "linear.app")
        self.assertNotIn("linear.app", [c["domain"] for c in result["companies"]])
        self.assertEqual(_MockAPI.paths, ["/v1/company/search"])
        self.assertEqual(
            _MockAPI.bodies[0]["query"],
            "Companies similar to linear.app: Issue tracking for software teams. Based in Europe",
        )

    def test_lookalikes_auto_profile_reads_homepage(self) -> None:
        result = run_company_lookalikes(self.client, domain="linear.app", auto_profile=True)
        self.assertEqual(_MockAPI.paths, ["/v1/web/scrape", "/v1/company/search"])
        self.assertEqual(_MockAPI.bodies[0]["url"], "https://linear.app")
        self.assertIn("purpose-built tool", result["seed_profile"])
        self.assertIn("purpose-built tool", _MockAPI.bodies[1]["query"])
        self.assertEqual(result["credits_used"], 3)

    def test_lookalikes_rejects_bad_domain(self) -> None:
        for bad in ("not a domain", "localhost", "ftp://x.com", "a.com\nb"):
            with self.subTest(bad=bad), self.assertRaises(ContextDevError):
                run_company_lookalikes(self.client, domain=bad)
        self.assertEqual(_MockAPI.bodies, [])

    def test_lookalike_query_respects_fast_limit(self) -> None:
        self.assertLessEqual(len(build_lookalike_query("a.com", "x" * 900, None, 500)), 500)
        self.assertEqual(normalize_domain("HTTPS://WWW.Example.COM/path"), "example.com")

    def test_cli_company_search(self) -> None:
        out_csv = self.dir / "c.csv"
        key = self.dir / "key"
        key.write_text("test-key", encoding="utf-8")
        key.chmod(0o600)
        stdout = io.StringIO()
        with mock.patch("context_dev_tools.cli.ContextDevClient") as cls, redirect_stdout(stdout):
            cls.return_value = self.client
            code = cli_main([
                "--key-file", str(key), "company-search", "--query", "Developer tools",
                "--country", "US", "--employees-min", "10", "--employees-max", "200", "--out-csv", str(out_csv),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue())["companies_found"], 3)
        self.assertEqual(_MockAPI.bodies[0]["filters"], {"countries": ["US"], "employees_min": 10, "employees_max": 200})
        self.assertTrue(out_csv.exists())

    def test_cli_reports_validation_error(self) -> None:
        key = self.dir / "key"
        key.write_text("test-key", encoding="utf-8")
        key.chmod(0o600)
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = cli_main(["--key-file", str(key), "company-lookalikes", "--domain", "linear.app", "--pages", "9"])
        self.assertEqual(code, 2)
        self.assertIn("pages must be between 1 and 5", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
