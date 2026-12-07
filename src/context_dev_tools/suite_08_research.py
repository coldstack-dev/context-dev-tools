"""Suite 8: Researchers, Analysts & Privacy Workflows for Context.dev.

Tools:
36. scholar-brief     - Search arXiv & Europe PMC papers with full-text links via /v1/scholar/search (1 cr/10 papers)
37. entity-news       - Track company news by domain, ticker, name, or ISIN via /v1/news/search (1 cr/10 articles)
38. page-extract      - Extract page facts into a strict JSON Schema via /v1/web/scrape formats.json (5 cr)
39. framework-distill - Search & distill public articles via Highlights while hard-blocking pirate mirrors (1+ cr)
40. policy-guard      - Domain allowlist/blocklist + ZDR scrape runner & Access Policy payload builder (0-1 cr)
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .client import (
    ContextDevClient,
    ContextDevError,
    atomic_write_text,
    validate_output_paths,
    validate_public_url,
)

_DOMAIN_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)
_POLICY_DOMAIN_RE = re.compile(
    r"\A(?:\*\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*|"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+)\Z"
)
_ISO_DATE_RE = re.compile(r"\A([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
_TICKER_RE = re.compile(r"\A(?=[A-Za-z0-9.-]{1,20}\Z)[A-Za-z0-9][A-Za-z0-9.-]*\Z")
_EXCHANGE_RE = re.compile(r"\A[A-Za-z0-9_-]{1,20}\Z")
_ISIN_RE = re.compile(r"\A[A-Z]{2}[A-Z0-9]{9}[0-9]\Z")
_POLICY_ID_RE = re.compile(r"\Apol_[A-Za-z0-9_-]{4,80}\Z")


def _valid_isin(code: str) -> bool:
    if not _ISIN_RE.match(code):
        return False
    digits_str = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in code)
    total = 0
    for idx, ch in enumerate(reversed(digits_str)):
        d = int(ch)
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _validate_policy_domain(dom: str, field_name: str) -> str:
    clean = _reject_newlines(dom, field_name).lower()
    bare = clean[2:] if clean.startswith("*.") else clean
    if not _POLICY_DOMAIN_RE.match(clean) or len(bare) > 253:
        raise ContextDevError(f"Invalid {field_name}: {dom!r}")
    return clean

PIRACY_BLOCKLIST_DOMAINS = frozenset(
    {
        "libgen.is",
        "libgen.rs",
        "libgen.li",
        "libgen.st",
        "annas-archive.org",
        "annas-archive.gs",
        "annas-archive.se",
        "z-lib.org",
        "z-lib.io",
        "zlibrary-global.se",
        "singlelogin.re",
        "pdfdrive.com",
        "oceanofpdf.com",
        "sci-hub.se",
        "sci-hub.st",
        "sci-hub.ru",
        "dokumen.pub",
        "vdoc.pub",
    }
)


def _reject_newlines(val: str, field_name: str) -> str:
    if any(ch in val for ch in ("\r", "\n")):
        raise ContextDevError(f"{field_name} must be a single line without CR/LF characters.")
    cleaned = val.strip(" ")
    if not cleaned:
        raise ContextDevError(f"{field_name} must not be empty.")
    return cleaned


def _date_to_utc_ms(date_str: str, label: str, *, end_of_day: bool = False) -> int:
    clean = _reject_newlines(date_str, label)
    m = _ISO_DATE_RE.match(clean)
    if not m:
        raise ContextDevError(f"{label} must use YYYY-MM-DD format, got: {date_str!r}")
    try:
        d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise ContextDevError(f"Invalid calendar date for {label}: {date_str!r}") from exc
    if end_of_day:
        t = dt.datetime(d.year, d.month, d.day, 23, 59, 59, 999000, tzinfo=dt.timezone.utc)
    else:
        t = dt.datetime(d.year, d.month, d.day, 0, 0, 0, 0, tzinfo=dt.timezone.utc)
    return int(t.timestamp() * 1000)


def _host_matches_rule(host: str, rule: str) -> bool:
    h = host.lower().rstrip(".")
    r = rule.lower().rstrip(".")
    if r.startswith("*."):
        suffix = r[2:]
        return h == suffix or h.endswith("." + suffix)
    return h == r or h.endswith("." + r)


def run_scholar_brief(
    client: ContextDevClient,
    *,
    query: str,
    sort: str = "relevance",
    limit: int = 10,
    from_date: str | None = None,
    to_date: str | None = None,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Search full-text arXiv & Europe PMC papers via POST /v1/scholar/search (1 cr / 10 papers)."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    clean_q = _reject_newlines(query, "query")
    if len(clean_q) < 2 or len(clean_q) > 1000:
        raise ContextDevError("query must be between 2 and 1,000 characters.")
    if sort not in {"relevance", "date_desc"}:
        raise ContextDevError("sort must be 'relevance' or 'date_desc'.")
    if limit < 1 or limit > 250:
        raise ContextDevError("limit must be between 1 and 250.")

    date_filter: dict[str, int] = {}
    if from_date is not None:
        date_filter["from"] = _date_to_utc_ms(from_date, "from_date", end_of_day=False)
    if to_date is not None:
        date_filter["to"] = _date_to_utc_ms(to_date, "to_date", end_of_day=True)
    if "from" in date_filter and "to" in date_filter and date_filter["to"] < date_filter["from"]:
        raise ContextDevError("--to-date must be on or after --from-date.")

    body: dict[str, Any] = {"query": clean_q, "sort": sort, "limit": limit}
    if date_filter:
        body["filterBy"] = {"date": date_filter}

    resp = client.request_json("POST", "/scholar/search", json_body=body, note=f"scholar/search limit={limit}")
    raw_papers = resp.get("data") or resp.get("results") or []
    papers = [
        {
            "id": p.get("id"),
            "title": p.get("title") or "",
            "published_at": p.get("published_at"),
            "url": p.get("url") or "",
            "full_text_url": p.get("full_text_url") or "",
            "full_text_format": p.get("full_text_format") or "",
            "snippet": p.get("snippet") or "",
        }
        for p in raw_papers
        if isinstance(p, dict)
    ]

    result = {
        "query": clean_q,
        "sort": sort,
        "papers_found": len(papers),
        "has_more": bool(resp.get("has_more", False)),
        "credits_used": client.ledger.total_credits,
        "papers": papers,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Scholar Research Brief: {clean_q}",
            "",
            f"- **Papers found:** {len(papers)} | **Sort:** `{sort}` | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for idx, p in enumerate(papers, 1):
            pub = p.get("published_at") or "undated"
            fmt = f" (`{p['full_text_format']}`)" if p.get("full_text_format") else ""
            lines.append(f"## {idx}. [{p['title'] or p['id']}]({p['url']})")
            lines.append(f"- **Published:** {pub} | **Full text{fmt}:** {p['full_text_url'] or 'N/A'}")
            if p.get("snippet"):
                lines.append(f"> {str(p['snippet']).replace(chr(10), ' ').strip()[:350]}")
            lines.append("")
        atomic_write_text(out_md, "\n".join(lines))
    return result


def run_entity_news(
    client: ContextDevClient,
    *,
    domain: str | None = None,
    ticker: str | None = None,
    exchange: str | None = None,
    name: str | None = None,
    isin: str | None = None,
    limit: int = 10,
    dedupe_stories: bool = True,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Search company news by domain, ticker, name, or ISIN via POST /v1/news/search (1 cr/10 articles)."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    provided = [bool(domain), bool(ticker), bool(name), bool(isin)]
    if sum(provided) != 1:
        raise ContextDevError("Provide exactly one of --domain, --ticker, --name, or --isin.")
    if exchange is not None and not ticker:
        raise ContextDevError("--exchange can only be used with --ticker.")
    if limit < 1 or limit > 100:
        raise ContextDevError("limit must be between 1 and 100.")

    entity: dict[str, Any]
    label: str
    if domain:
        d = _reject_newlines(domain, "domain").lower()
        if not _DOMAIN_RE.match(d) or len(d) > 253:
            raise ContextDevError(f"Invalid domain: {domain!r}")
        entity = {"type": "domain", "domain": d}
        label = d
    elif ticker:
        t = _reject_newlines(ticker, "ticker").upper()
        if not _TICKER_RE.match(t):
            raise ContextDevError(f"Invalid ticker: {ticker!r}")
        entity = {"type": "ticker", "ticker": t}
        if exchange is not None:
            ex = _reject_newlines(exchange, "exchange").upper()
            if not _EXCHANGE_RE.match(ex):
                raise ContextDevError(f"Invalid exchange: {exchange!r}")
            entity["exchange"] = ex
        label = t
    elif name:
        n = _reject_newlines(name, "name")
        if len(n) < 2 or len(n) > 200:
            raise ContextDevError("name must be between 2 and 200 characters.")
        entity = {"type": "name", "name": n}
        label = n
    else:
        code = _reject_newlines(str(isin), "isin").upper()
        if not _valid_isin(code):
            raise ContextDevError(f"Invalid ISIN (failed ISO 6166 format or check digit): {isin!r}")
        entity = {"type": "isin", "isin": code}
        label = code

    resp = client.request_json(
        "POST",
        "/news/search",
        json_body={"searchBy": {"type": "entity", "entity": entity}, "limit": limit},
        note=f"news/search entity={entity['type']}:{label}",
    )
    raw_articles = [a for a in (resp.get("data") or []) if isinstance(a, dict)]
    articles: list[dict[str, Any]] = []
    seen_stories: set[str] = set()
    for a in raw_articles:
        sid = a.get("story_id")
        if dedupe_stories and isinstance(sid, str) and sid:
            if sid in seen_stories:
                continue
            seen_stories.add(sid)
        src = a.get("source") if isinstance(a.get("source"), dict) else {}
        match = a.get("match") if isinstance(a.get("match"), dict) else {}
        articles.append(
            {
                "id": a.get("id"),
                "story_id": sid,
                "title": a.get("title") or "",
                "url": a.get("url") or "",
                "published_at": a.get("published_at"),
                "type": a.get("type"),
                "source": src.get("name") or src.get("domain") or "",
                "match_level": match.get("level"),
                "description": a.get("description") or "",
            }
        )

    result = {
        "entity": entity,
        "articles_returned": len(raw_articles),
        "articles_unique": len(articles),
        "credits_used": client.ledger.total_credits,
        "articles": articles,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Entity News Briefing: {label}",
            "",
            f"- **Articles returned:** {len(raw_articles)} | **Unique stories:** {len(articles)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for a in articles:
            pub = a.get("published_at") or "undated"
            lvl = f" [{a['match_level']}]" if a.get("match_level") else ""
            lines.append(f"- **[{a['title']}]({a['url']})** ({a['source']}, {pub}){lvl}")
        atomic_write_text(out_md, "\n".join(lines) + "\n")
    return result


def _validate_json_schema(schema: Any) -> dict[str, Any]:
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ContextDevError("JSON schema must be a top-level object with '\"type\": \"object\"'.")
    if "properties" in schema:
        props = schema["properties"]
        if not isinstance(props, dict) or any(not isinstance(v, dict) for v in props.values()):
            raise ContextDevError("JSON schema 'properties' must be an object mapping field names to schema objects.")
    if "required" in schema:
        req = schema["required"]
        if not isinstance(req, list) or any(not isinstance(k, str) or not k for k in req) or len(set(req)) != len(req):
            raise ContextDevError("JSON schema 'required' must be an array of unique non-empty field-name strings.")
    if "additionalProperties" in schema:
        ap = schema["additionalProperties"]
        if not isinstance(ap, (bool, dict)):
            raise ContextDevError("JSON schema 'additionalProperties' must be a boolean or schema object.")
    try:
        encoded_schema = json.dumps(schema, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ContextDevError(f"JSON schema is not valid strict JSON: {exc}") from exc
    if len(encoded_schema.encode("utf-8")) > 50_000:
        raise ContextDevError("Serialized JSON schema must be <= 50 KB.")
    return schema


def run_page_extract(
    client: ContextDevClient,
    *,
    url: str,
    schema: dict[str, Any],
    instructions: str | None = None,
    zdr: bool = False,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Extract structured facts from any webpage into a JSON Schema via /v1/web/scrape formats.json (5 cr)."""
    validate_output_paths(("--out-json", out_json))
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    _validate_json_schema(schema)

    json_params: dict[str, Any] = {"schema": schema}
    if instructions is not None:
        clean_inst = _reject_newlines(instructions, "instructions")
        if len(clean_inst) > 2000:
            raise ContextDevError("instructions must be <= 2,000 characters.")
        json_params["instructions"] = clean_inst

    body: dict[str, Any] = {
        "url": clean_url,
        "formats": {"json": True},
        "jsonParams": json_params,
    }
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        timeout_override=max(client.timeout, 90.0),
        note="scrape structured json",
    )
    jwrap = resp.get("json")
    if not isinstance(jwrap, dict) or not jwrap.get("success"):
        err_code = (jwrap or {}).get("error_code") if isinstance(jwrap, dict) else None
        msg = (jwrap or {}).get("message") if isinstance(jwrap, dict) else "JSON extraction failed"
        raise ContextDevError(f"JSON extraction failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    result = {
        "url": clean_url,
        "is_truncated": bool(jwrap.get("isTruncated", False)),
        "credits_used": client.ledger.total_credits,
        "data": jwrap.get("data"),
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_framework_distill(
    client: ContextDevClient,
    *,
    topic: str,
    question: str,
    max_pages: int = 2,
    max_chars: int = 2500,
    extra_block_domains: list[str] | None = None,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Search public talks/articles (1 cr) and distill passages via Highlights (2 cr/page) with hard piracy blocklist."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    clean_topic = _reject_newlines(topic, "topic")
    clean_q = _reject_newlines(question, "question")
    if len(clean_q) > 2000:
        raise ContextDevError("question must be <= 2,000 characters.")
    if max_pages < 1 or max_pages > 5:
        raise ContextDevError("max_pages must be between 1 and 5.")
    if max_chars < 100 or max_chars > 20000:
        raise ContextDevError("max_chars must be between 100 and 20,000.")

    blocked_rules = set(PIRACY_BLOCKLIST_DOMAINS)
    for dom in extra_block_domains or []:
        blocked_rules.add(_validate_policy_domain(dom, "block_domain"))

    s_resp = client.request_json(
        "POST",
        "/web/search",
        json_body={"query": clean_topic},
        note=f"framework search {clean_topic[:40]}",
    )
    raw_results = [r for r in (s_resp.get("results") or s_resp.get("data") or []) if isinstance(r, dict)]

    blocked_urls: list[str] = []
    candidates: list[dict[str, str]] = []
    for item in raw_results:
        u = str(item.get("url") or "").strip()
        if not u:
            continue
        try:
            clean_u = validate_public_url(u)
        except ContextDevError:
            continue
        host = (urllib.parse.urlsplit(clean_u).hostname or "").lower()
        if any(_host_matches_rule(host, rule) for rule in blocked_rules):
            blocked_urls.append(clean_u)
            continue
        candidates.append({"url": clean_u, "title": str(item.get("title") or clean_u)})

    distilled: list[dict[str, Any]] = []
    pages_succeeded = 0
    pages_failed = 0
    for cand in candidates[:max_pages]:
        try:
            h_resp = client.request_json(
                "POST",
                "/web/scrape",
                json_body={
                    "url": cand["url"],
                    "formats": {"highlights": True},
                    "highlightsParams": {"query": clean_q, "maxCharacters": max_chars},
                },
                note="scrape highlights distill",
            )
            observed_urls: list[str] = []
            if isinstance(h_resp, dict):
                meta = h_resp.get("metadata") if isinstance(h_resp.get("metadata"), dict) else {}
                for candidate_u in (
                    h_resp.get("url"),
                    h_resp.get("finalUrl"),
                    meta.get("url"),
                    meta.get("finalUrl"),
                ):
                    if isinstance(candidate_u, str) and candidate_u.strip():
                        observed_urls.append(candidate_u.strip())
            blocked_dest: tuple[str, str] | None = None
            for obs_u in observed_urls:
                obs_host = (urllib.parse.urlsplit(obs_u).hostname or "").lower()
                if obs_host and any(_host_matches_rule(obs_host, rule) for rule in blocked_rules):
                    blocked_dest = (obs_u, obs_host)
                    break
            if blocked_dest is not None:
                blocked_urls.append(blocked_dest[0])
                pages_failed += 1
                distilled.append(
                    {
                        "title": cand["title"],
                        "url": cand["url"],
                        "passages": [],
                        "error": f"Blocked redirect destination host: {blocked_dest[1]}",
                    }
                )
                continue
            hwrap = h_resp.get("highlights") if isinstance(h_resp, dict) else None
            if isinstance(hwrap, dict) and hwrap.get("success"):
                passages = [str(p) for p in (hwrap.get("data") or []) if isinstance(p, str)]
                distilled.append({"title": cand["title"], "url": cand["url"], "passages": passages})
                pages_succeeded += 1
            else:
                pages_failed += 1
                err_code = (hwrap or {}).get("error_code") if isinstance(hwrap, dict) else "HIGHLIGHTS_ERROR"
                distilled.append({"title": cand["title"], "url": cand["url"], "passages": [], "error": str(err_code)})
        except ContextDevError as exc:
            pages_failed += 1
            distilled.append({"title": cand["title"], "url": cand["url"], "passages": [], "error": str(exc)})

    result = {
        "topic": clean_topic,
        "question": clean_q,
        "search_candidates": len(raw_results),
        "blocked_urls_count": len(blocked_urls),
        "pages_attempted": len(distilled),
        "pages_distilled": pages_succeeded,
        "pages_failed": pages_failed,
        "credits_used": client.ledger.total_credits,
        "sources": distilled,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Public-Web Distillation: {clean_topic}",
            "",
            f"- **Question:** {clean_q}",
            f"- **Pages distilled:** {pages_succeeded} / {len(distilled)} attempted ({pages_failed} failed) | **Piracy/blocked URLs skipped:** {len(blocked_urls)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for s in distilled:
            lines.append(f"## [{s['title']}]({s['url']})")
            for p in s.get("passages") or []:
                lines.append(p)
                lines.append("")
            if s.get("error"):
                lines.append(f"*Skipped due to fetch error: {s['error']}*")
                lines.append("")
        atomic_write_text(out_md, "\n".join(lines))
    return result


def run_policy_guard(
    client: ContextDevClient | None,
    *,
    action: str,
    url: str | None = None,
    name: str | None = None,
    allow_domains: list[str] | None = None,
    block_domains: list[str] | None = None,
    policy_ids: list[str] | None = None,
    applies_to: str = "request",
    zdr: bool = False,
    dry_run: bool = False,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Enforce local allowlist/blocklist + optional server-side Access Policies & ZDR (0-1 cr)."""
    validate_output_paths(("--out-md", out_md))
    if action not in {"scrape", "create-policy", "list-policies"}:
        raise ContextDevError("action must be 'scrape', 'create-policy', or 'list-policies'.")
    if applies_to not in {"request", "api_keys", "organization"}:
        raise ContextDevError("applies_to must be 'request', 'api_keys', or 'organization'.")

    norm_allow: list[str] = [_validate_policy_domain(d, "allow_domain") for d in (allow_domains or [])]
    norm_block: list[str] = [_validate_policy_domain(d, "block_domain") for d in (block_domains or [])]

    norm_pids: list[str] = []
    for pid in policy_ids or []:
        p = _reject_newlines(pid, "policy_id")
        if not _POLICY_ID_RE.match(p):
            raise ContextDevError(f"Invalid policy_id (expected pol_...): {pid!r}")
        norm_pids.append(p)

    if action == "create-policy":
        if url or out_md or norm_pids or zdr:
            raise ContextDevError("create-policy does not accept --url, --out-md, --policy-id, or --zdr.")
        if bool(norm_allow) == bool(norm_block):
            raise ContextDevError("create-policy requires exactly one of --allow-domain or --block-domain.")
        clean_name = _reject_newlines(name or "Research Domain Policy", "name")
        payload: dict[str, Any] = {"name": clean_name, "applies_to": applies_to}
        if norm_allow:
            payload["allowed_domains"] = norm_allow
        else:
            payload["blocked_domains"] = norm_block
        if dry_run:
            return {"dry_run": True, "endpoint": "POST /v1/access-policies", "payload": payload, "credits_used": 0}
        if client is None:
            raise ContextDevError("API client required for live create-policy.")
        resp = client.request_json("POST", "/access-policies", json_body=payload, note="create access policy")
        return {"dry_run": False, "policy": resp, "credits_used": client.ledger.total_credits}

    if name is not None or applies_to != "request":
        raise ContextDevError("--name and --applies-to are only supported with action 'create-policy'.")

    if action == "list-policies":
        if url or out_md or norm_allow or norm_block or norm_pids or zdr or dry_run:
            raise ContextDevError("list-policies does not accept scrape or policy-creation flags.")
        if client is None:
            raise ContextDevError("API client required for list-policies.")
        resp = client.request_json("GET", "/access-policies", note="list access policies")
        return {"policies": resp, "credits_used": client.ledger.total_credits}

    # action == "scrape"
    if not url:
        raise ContextDevError("scrape action requires --url.")
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    host = (urllib.parse.urlsplit(clean_url).hostname or "").lower()

    if norm_allow and not any(_host_matches_rule(host, rule) for rule in norm_allow):
        raise ContextDevError(f"Local allowlist denied host {host!r} (allowed: {', '.join(norm_allow)}).")
    if norm_block and any(_host_matches_rule(host, rule) for rule in norm_block):
        raise ContextDevError(f"Local blocklist denied host {host!r}.")

    body: dict[str, Any] = {"url": clean_url, "formats": {"markdown": True}}
    if norm_pids:
        body["policies"] = norm_pids
    if zdr:
        body["zdr"] = "enabled"

    if dry_run:
        return {
            "dry_run": True,
            "allowed_locally": True,
            "host": host,
            "endpoint": "POST /v1/web/scrape",
            "payload": body,
            "credits_used": 0,
        }
    if client is None:
        raise ContextDevError("API client required for live scrape.")

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        note="policy-guard scrape",
    )
    md_wrap = resp.get("markdown") if isinstance(resp, dict) else None
    if not isinstance(md_wrap, dict) or not md_wrap.get("success"):
        err_code = (md_wrap or {}).get("error_code") if isinstance(md_wrap, dict) else None
        msg = (md_wrap or {}).get("message") if isinstance(md_wrap, dict) else "Markdown scrape failed"
        raise ContextDevError(f"Scrape failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    md_text = str(md_wrap.get("data") or "")
    if out_md is not None:
        atomic_write_text(out_md, md_text)

    return {
        "url": clean_url,
        "host": host,
        "zdr_verified": zdr,
        "policies_applied": norm_pids,
        "markdown_chars": len(md_text),
        "credits_used": client.ledger.total_credits,
        "markdown": md_text,
    }
