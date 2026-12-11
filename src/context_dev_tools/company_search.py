"""Company Search and Lookalikes for Context.dev.

Tools:
company-search     - Find companies from a plain-English description via /v1/company/search (2 cr fast, 10 cr ultra per page)
company-lookalikes - Find companies similar to a seed domain, with the seed left out of the results
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .client import (
    COMPANY_SEARCH_QUERY_LIMITS,
    ContextDevClient,
    ContextDevError,
    atomic_write_text,
    validate_output_paths,
    validate_public_url,
)

MAX_PAGES = 5
CSV_FIELDS = [
    "name",
    "domain",
    "description",
    "industries",
    "founded_year",
    "hq_city",
    "hq_region",
    "hq_country",
    "employees",
    "funding_stage",
    "funding_total_usd",
    "latest_round_type",
    "latest_round_date",
    "latest_round_usd",
    "linkedin",
]

_DOMAIN_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def normalize_domain(raw: str) -> str:
    """Lowercase a domain or URL down to its bare host, without a leading www."""
    text = str(raw or "").strip().lower()
    if "://" in text:
        text = urllib.parse.urlsplit(text).hostname or ""
    text = text.split("/", 1)[0].rstrip(".")
    return text.removeprefix("www.")


def _seed_domain(raw: str) -> str:
    if any(ch in raw for ch in ("\r", "\n")):
        raise ContextDevError("domain must be a single line.")
    if "://" in raw:
        validate_public_url(raw)
    clean = normalize_domain(raw)
    if not _DOMAIN_RE.match(clean) or len(clean) > 253:
        raise ContextDevError(f"Expected a public domain such as 'linear.app', got: {raw!r}")
    return clean


def _parse_date(raw: str | None, label: str) -> str | None:
    if raw is None:
        return None
    try:
        return datetime.date.fromisoformat(raw.strip()).isoformat()
    except ValueError as exc:
        raise ContextDevError(f"{label} must be a date like 2025-01-31, got: {raw!r}") from exc


def _dict(val: Any) -> dict[str, Any]:
    return val if isinstance(val, dict) else {}


def _flatten(company: dict[str, Any]) -> dict[str, Any]:
    hq = _dict(company.get("headquarters"))
    emp = _dict(company.get("employees"))
    funding = _dict(company.get("funding"))
    latest = _dict(funding.get("latest_round"))
    if emp.get("count") is not None:
        employees = str(emp["count"])
    elif emp.get("min") is not None:
        employees = f"{emp['min']}-{emp['max']}" if emp.get("max") is not None else f"{emp['min']}+"
    else:
        employees = ""
    industries = company.get("industries") if isinstance(company.get("industries"), list) else []
    return {
        "name": company.get("name") or "",
        "domain": normalize_domain(company.get("domain") or ""),
        "description": company.get("description") or "",
        "industries": "; ".join(str(i) for i in industries),
        "founded_year": company.get("founded_year"),
        "hq_city": hq.get("city") or "",
        "hq_region": hq.get("region") or "",
        "hq_country": hq.get("country_code") or "",
        "employees": employees,
        "funding_stage": funding.get("stage") or "",
        "funding_total_usd": funding.get("total_usd"),
        "latest_round_type": latest.get("type") or "",
        "latest_round_date": latest.get("date") or "",
        "latest_round_usd": latest.get("amount_usd"),
        "linkedin": _dict(company.get("socials")).get("linkedin") or "",
    }


def _matches_funding(
    company: dict[str, Any],
    stages: set[str],
    raised_since: str | None,
    min_funding_usd: int | None,
) -> bool:
    funding = _dict(company.get("funding"))
    latest = _dict(funding.get("latest_round"))
    if stages:
        known = {str(funding.get("stage") or "").lower(), str(latest.get("type") or "").lower()}
        if not stages & known:
            return False
    if raised_since is not None:
        rounds = funding.get("rounds") if isinstance(funding.get("rounds"), list) else []
        dates = [str(r.get("date") or "") for r in rounds if isinstance(r, dict)]
        dates.append(str(latest.get("date") or ""))
        if not any(d and d >= raised_since for d in dates):
            return False
    if min_funding_usd is not None:
        total = funding.get("total_usd")
        if not isinstance(total, (int, float)) or total < min_funding_usd:
            return False
    return True


def _safe_csv_cell(val: Any) -> Any:
    if isinstance(val, str) and val.lstrip(" ")[:1] in _CSV_FORMULA_PREFIXES and val.strip():
        return "'" + val
    return val


def _md_cell(val: Any) -> str:
    return re.sub(r"\s+", " ", str(val if val is not None else "")).replace("|", "\\|").strip()


def _to_markdown(title: str, rows: list[dict[str, Any]], credits: int) -> str:
    lines = [f"# {_md_cell(title)}", "", f"{len(rows)} companies found. Credits used: {credits}.", ""]
    if rows:
        lines += [
            "| Company | Domain | HQ | Employees | Funding stage | Latest round |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for r in rows:
            hq = ", ".join(x for x in (r["hq_city"], r["hq_region"], r["hq_country"]) if x)
            latest = " ".join(x for x in (r["latest_round_type"], r["latest_round_date"]) if x)
            cells = (r["name"], r["domain"], hq, r["employees"], r["funding_stage"], latest)
            lines.append("| " + " | ".join(_md_cell(c) for c in cells) + " |")
    return "\n".join(lines) + "\n"


def _write_outputs(
    result: dict[str, Any],
    title: str,
    out_md: str | Path | None,
    out_json: str | Path | None,
    out_csv: str | Path | None,
) -> None:
    rows = result["companies"]
    if out_csv is not None:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _safe_csv_cell(row[k]) for k in CSV_FIELDS})
        atomic_write_text(out_csv, buf.getvalue())
    if out_md is not None:
        atomic_write_text(out_md, _to_markdown(title, rows, result["credits_used"]))
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")


def run_company_search(
    client: ContextDevClient,
    *,
    query: str,
    mode: str = "fast",
    countries: list[str] | None = None,
    employees_min: int | None = None,
    employees_max: int | None = None,
    funding_stages: list[str] | None = None,
    raised_since: str | None = None,
    min_funding_usd: int | None = None,
    pages: int = 1,
    exclude_domains: list[str] | None = None,
    zdr: bool = False,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
    out_csv: str | Path | None = None,
) -> dict[str, Any]:
    """Run Company Search over up to MAX_PAGES pages, dedupe by domain, and apply funding filters locally."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json), ("--out-csv", out_csv))
    if not 1 <= pages <= MAX_PAGES:
        raise ContextDevError(f"pages must be between 1 and {MAX_PAGES}.")
    if min_funding_usd is not None and min_funding_usd < 0:
        raise ContextDevError("min_funding_usd must be 0 or more.")
    since = _parse_date(raised_since, "raised_since")
    stages = {s.strip().lower().replace(" ", "_").replace("-", "_") for s in (funding_stages or []) if s.strip()}
    skip = {normalize_domain(d) for d in (exclude_domains or [])}

    seen: set[str] = set()
    companies: list[dict[str, Any]] = []
    dropped = 0
    cursor: str | None = None
    pages_fetched = 0
    credits_remaining = None
    for _ in range(pages):
        resp = client.company_search(
            query,
            mode=mode,
            countries=countries,
            employees_min=employees_min,
            employees_max=employees_max,
            cursor=cursor,
            zdr=zdr,
        )
        pages_fetched += 1
        credits_remaining = _dict(resp.get("key_metadata")).get("credits_remaining", credits_remaining)
        for raw in resp.get("results") or []:
            if not isinstance(raw, dict):
                continue
            row = _flatten(raw)
            key = row["domain"] or row["name"].strip().lower()
            if not key or key in seen or row["domain"] in skip:
                continue
            seen.add(key)
            if not _matches_funding(raw, stages, since, min_funding_usd):
                dropped += 1
                continue
            companies.append(row)
        cursor = resp.get("next_cursor") or None
        if not cursor:
            break

    result: dict[str, Any] = {
        "query": query.strip(),
        "mode": mode,
        "pages_fetched": pages_fetched,
        "has_more": bool(cursor),
        "companies_found": len(companies),
        "dropped_by_funding_filters": dropped,
        "credits_used": client.ledger.total_credits,
        "credits_remaining": credits_remaining,
        "companies": companies,
    }
    _write_outputs(result, f"Company search: {query.strip()}", out_md, out_json, out_csv)
    return result


def _first_paragraph(markdown: str, limit: int = 300) -> str:
    for line in markdown.splitlines():
        text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line).strip(" *_>-#\t")
        if len(text) >= 40 and not text.lower().startswith(("skip to", "cookie", "http")):
            return text[:limit]
    return ""


def _auto_profile(client: ContextDevClient, domain: str, zdr: bool) -> str:
    body: dict[str, Any] = {"url": f"https://{domain}", "formats": {"markdown": True}}
    if zdr:
        body["zdr"] = "enabled"
    resp = client.request_json("POST", "/web/scrape", json_body=body, expect_zdr=zdr, note="lookalike seed profile")
    mwrap = _dict(resp.get("markdown"))
    if not mwrap.get("success") or not isinstance(mwrap.get("data"), str):
        raise ContextDevError(f"Could not read {domain} to build a profile. Pass --description instead.")
    return _first_paragraph(mwrap["data"])


def build_lookalike_query(domain: str, description: str | None, region: str | None, max_len: int) -> str:
    query = f"Companies similar to {domain}"
    if description:
        query += f": {description.strip().rstrip('.')}"
    if region:
        query += f". Based in {region.strip()}"
    return query[:max_len].rstrip()


def run_company_lookalikes(
    client: ContextDevClient,
    *,
    domain: str,
    description: str | None = None,
    region: str | None = None,
    auto_profile: bool = False,
    mode: str = "fast",
    countries: list[str] | None = None,
    employees_min: int | None = None,
    employees_max: int | None = None,
    pages: int = 1,
    zdr: bool = False,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
    out_csv: str | Path | None = None,
) -> dict[str, Any]:
    """Find companies like a seed domain. --auto-profile reads the seed homepage first (1 cr) to describe it."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json), ("--out-csv", out_csv))
    seed = _seed_domain(domain)
    if mode not in COMPANY_SEARCH_QUERY_LIMITS:
        raise ContextDevError("mode must be 'fast' or 'ultra'.")
    if not 1 <= pages <= MAX_PAGES:
        raise ContextDevError(f"pages must be between 1 and {MAX_PAGES}.")
    profile = (description or "").strip()
    if not profile and auto_profile:
        profile = _auto_profile(client, seed, zdr)
    query = build_lookalike_query(seed, profile or None, region, COMPANY_SEARCH_QUERY_LIMITS[mode])

    result = run_company_search(
        client,
        query=query,
        mode=mode,
        countries=countries,
        employees_min=employees_min,
        employees_max=employees_max,
        pages=pages,
        exclude_domains=[seed],
        zdr=zdr,
    )
    result = {"seed_domain": seed, "seed_profile": profile, **result}
    _write_outputs(result, f"Companies like {seed}", out_md, out_json, out_csv)
    return result
