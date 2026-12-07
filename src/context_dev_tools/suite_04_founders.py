"""Suite 4: Indie Founder & GTM Launch Kit for Context.dev.

Tools:
16. g2-pain           - Pull 1-star & 2-star G2 reviews for any SaaS product (1 cr)
17. app-gaps          - Pull App Store (<=500) & Google Play (<=200) reviews and isolate low-star gaps (1-2 cr)
18. competitor-matrix - Company Search + News Search (+ optional JSON Scrape) into CSV & Markdown
19. email-onboard     - Turn a work email into logos, colors, headcount & industry via Brand API (10 cr)
20. answers-dossier   - Citation-locked research JSON via /v1/web/answers (10 cr fast / 100 cr ultra)
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .client import ContextDevClient, ContextDevError, atomic_write_text, validate_public_url

_EMAIL_LOCAL_RE = re.compile(r"\A[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}\Z")
_DOMAIN_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)
_G2_SLUG_RE = re.compile(r"\A[a-zA-Z0-9][a-zA-Z0-9_-]{0,120}\Z")
_IOS_APP_ID_RE = re.compile(r"/id[0-9]+(?:/|\Z)")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(val: Any) -> Any:
    if isinstance(val, str):
        stripped = val.lstrip(" ")
        if stripped and stripped[0] in _CSV_FORMULA_PREFIXES:
            return "'" + val
    return val


def _require_parsed(resp: dict[str, Any], parser_name: str) -> dict[str, Any]:
    parsed = resp.get("parsed")
    if not isinstance(parsed, dict) or not parsed.get("success"):
        err_code = (parsed or {}).get("error_code") if isinstance(parsed, dict) else None
        msg = (parsed or {}).get("message") if isinstance(parsed, dict) else "Missing parsed payload"
        raise ContextDevError(
            f"Pre-built parser {parser_name!r} failed ({err_code or 'PARSE_ERROR'}): {msg}",
            error_code=err_code,
        )
    data = parsed.get("data")
    if not isinstance(data, dict):
        raise ContextDevError(f"Pre-built parser {parser_name!r} returned empty data.")
    return data


def run_g2_pain(
    client: ContextDevClient,
    *,
    product_slug: str,
    stars: list[int] | None = None,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull latest G2 reviews filtered by star rating (default 1 and 2 stars) for 1 credit."""
    if any(ch in product_slug for ch in ("\r", "\n")):
        raise ContextDevError(f"Invalid G2 product slug: {product_slug!r} (example: 'notion' or 'jasper-ai').")
    slug = product_slug.strip(" ").strip("/")
    if not _G2_SLUG_RE.match(slug):
        raise ContextDevError(f"Invalid G2 product slug: {product_slug!r} (example: 'notion' or 'jasper-ai').")
    star_list = stars if stars is not None else [1, 2]
    for s in star_list:
        if s < 1 or s > 5:
            raise ContextDevError("Star ratings must be integers from 1 to 5.")

    base_url = f"https://www.g2.com/products/{urllib.parse.quote(slug)}/reviews"
    if star_list:
        qs = urllib.parse.urlencode([("filters[nps_score][]", str(s)) for s in star_list])
        url = f"{base_url}?{qs}"
    else:
        url = base_url

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": url,
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": "g2-reviews"},
        },
        note=f"g2-reviews {slug}",
    )
    data = _require_parsed(resp, "g2-reviews")
    product = data.get("product") or {"slug": slug, "name": slug}
    reviews = [r for r in (data.get("reviews") or []) if isinstance(r, dict)]

    cleaned = [
        {
            "id": r.get("id"),
            "rating": r.get("rating"),
            "title": r.get("title"),
            "published_at": r.get("published_at"),
            "reviewer_role": (r.get("reviewer") or {}).get("role"),
            "company_size": (r.get("reviewer") or {}).get("company_size"),
            "industry": (r.get("reviewer") or {}).get("industry"),
            "dislikes": r.get("dislikes"),
            "likes": r.get("likes"),
            "url": r.get("url"),
        }
        for r in reviews
    ]

    result = {
        "product": product,
        "source_url": url,
        "stars_filter": star_list,
        "reviews_found": len(cleaned),
        "credits_used": client.ledger.total_credits,
        "reviews": cleaned,
    }

    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# G2 Customer Pain Report: {product.get('name') or slug}",
            "",
            f"- **Source:** {url}",
            f"- **Reviews captured:** {len(cleaned)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for rev in cleaned:
            dis = str(rev.get("dislikes") or "").replace("\n", " ").strip()[:320]
            meta = " / ".join(x for x in [rev.get("reviewer_role"), rev.get("company_size"), rev.get("industry")] if x)
            lines.append(f"- **[{rev['rating']}★]** [{rev['title']}]({rev['url']}) ({meta or 'Verified User'})")
            if dis:
                lines.append(f'  - Dislikes: "{dis}"')
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return result


def run_app_gaps(
    client: ContextDevClient,
    *,
    app_store_url: str | None = None,
    google_play_url: str | None = None,
    max_rating: int = 2,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull iOS App Store (<=500) and/or Google Play (<=200) reviews and isolate low-star gaps."""
    if not app_store_url and not google_play_url:
        raise ContextDevError("Provide --app-store-url, --google-play-url, or both.")
    if max_rating < 1 or max_rating > 5:
        raise ContextDevError("max_rating must be between 1 and 5.")

    # Validate BOTH store URLs (host + required app ID) upfront before spending credits on either request
    clean_ios: str | None = None
    clean_gp: str | None = None
    if app_store_url:
        clean_ios = validate_public_url(app_store_url)
        ios_parts = urllib.parse.urlsplit(clean_ios)
        ios_host = (ios_parts.hostname or "").lower()
        if ios_host != "apps.apple.com" or not _IOS_APP_ID_RE.search(ios_parts.path):
            raise ContextDevError(
                f"Expected apps.apple.com URL containing /id<numeric_id>, got: {app_store_url!r}"
            )
    if google_play_url:
        clean_gp = validate_public_url(google_play_url)
        gp_parts = urllib.parse.urlsplit(clean_gp)
        gp_host = (gp_parts.hostname or "").lower()
        gp_ids = [v.strip() for v in urllib.parse.parse_qs(gp_parts.query).get("id", []) if v.strip()]
        if gp_host != "play.google.com" or not gp_ids:
            raise ContextDevError(
                f"Expected play.google.com app URL with non-empty ?id=<package>, got: {google_play_url!r}"
            )

    stores: list[dict[str, Any]] = []
    if clean_ios:
        resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": clean_ios,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "app-store-reviews"},
            },
            note="app-store-reviews",
        )
        data = _require_parsed(resp, "app-store-reviews")
        revs = [r for r in (data.get("reviews") or []) if isinstance(r, dict)]
        low = [r for r in revs if isinstance(r.get("rating"), (int, float)) and r["rating"] <= max_rating]
        stores.append(
            {
                "store": "app_store",
                "app_id": data.get("app_id"),
                "total_reviews": len(revs),
                "low_rating_count": len(low),
                "sample_complaints": [
                    {
                        "rating": r.get("rating"),
                        "title": r.get("title"),
                        "text": r.get("text"),
                        "created_at": r.get("created_at"),
                    }
                    for r in low[:25]
                ],
            }
        )

    if clean_gp:
        resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": clean_gp,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "google-play-reviews"},
            },
            note="google-play-reviews",
        )
        data = _require_parsed(resp, "google-play-reviews")
        revs = [r for r in (data.get("reviews") or []) if isinstance(r, dict)]
        low = [r for r in revs if isinstance(r.get("rating"), (int, float)) and r["rating"] <= max_rating]
        stores.append(
            {
                "store": "google_play",
                "app_id": data.get("app_id"),
                "total_reviews": len(revs),
                "low_rating_count": len(low),
                "sample_complaints": [
                    {
                        "rating": r.get("rating"),
                        "title": None,
                        "text": r.get("text"),
                        "thumbs_up": r.get("thumbs_up"),
                        "created_at": r.get("created_at"),
                    }
                    for r in low[:25]
                ],
            }
        )

    result = {
        "max_rating_filter": max_rating,
        "credits_used": client.ledger.total_credits,
        "stores": stores,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# App Store & Google Play Feature-Gap Report (<= {max_rating}★)",
            "",
            f"- **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for st in stores:
            lines.append(
                f"## {st['store']} (`{st['app_id']}`): {st['low_rating_count']} / {st['total_reviews']} reviews <= {max_rating}★"
            )
            for c in st["sample_complaints"][:12]:
                txt = str(c.get("text") or "").replace("\n", " ").strip()[:240]
                prefix = f"**{c['title']}**: " if c.get("title") else ""
                lines.append(f"- **[{c['rating']}★]** {prefix}{txt}")
            lines.append("")
        atomic_write_text(out_md, "\n".join(lines))

    return result


def run_competitor_matrix(
    client: ContextDevClient,
    *,
    query: str,
    mode: str = "fast",
    countries: list[str] | None = None,
    news_limit: int = 10,
    zdr: bool = False,
    out_csv: str | Path | None = None,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Discover competitors via /v1/company/search + recent coverage via /v1/news/search."""
    clean_q = query.strip()
    if not clean_q:
        raise ContextDevError("Provide a non-empty competitor landscape query.")
    if mode not in {"fast", "ultra"}:
        raise ContextDevError("mode must be 'fast' or 'ultra'.")
    if news_limit < 0 or news_limit > 100:
        raise ContextDevError("news_limit must be between 0 and 100.")
    if zdr and news_limit > 0:
        raise ContextDevError("News Search does not support ZDR; pass --news-limit 0 when using --zdr.")

    comp_body: dict[str, Any] = {"query": clean_q, "mode": mode}
    if countries:
        comp_body["filters"] = {"countries": [c.strip().upper() for c in countries if c.strip()]}
    if zdr:
        comp_body["zdr"] = "enabled"

    comp_resp = client.request_json(
        "POST",
        "/company/search",
        json_body=comp_body,
        expect_zdr=zdr,
        note=f"company/search ({mode})",
    )
    raw_companies = comp_resp.get("companies") or comp_resp.get("data") or comp_resp.get("results") or []
    companies: list[dict[str, Any]] = []
    for item in raw_companies:
        if not isinstance(item, dict):
            continue
        emp = item.get("employees") if isinstance(item.get("employees"), dict) else {}
        emp_str = str(emp.get("count") or "")
        if not emp_str and (emp.get("min") is not None or emp.get("max") is not None):
            emp_str = f"{emp.get('min') or '?'}-{emp.get('max') or '+'}"
        hq = item.get("headquarters") if isinstance(item.get("headquarters"), dict) else {}
        hq_str = ", ".join(str(x) for x in [hq.get("city"), hq.get("country_code")] if x)
        funding = item.get("funding") if isinstance(item.get("funding"), dict) else {}
        companies.append(
            {
                "name": item.get("name") or "",
                "domain": item.get("domain") or "",
                "hq": hq_str,
                "employees": emp_str,
                "funding_stage": funding.get("stage") or "",
                "funding_total_usd": funding.get("total_usd"),
                "description": str(item.get("description") or "").replace("\n", " ").strip()[:240],
            }
        )

    articles: list[dict[str, Any]] = []
    if news_limit > 0:
        news_resp = client.request_json(
            "POST",
            "/news/search",
            json_body={
                "searchBy": {"type": "natural_language", "query": clean_q},
                "limit": news_limit,
            },
            note=f"news/search limit={news_limit}",
        )
        raw_articles = news_resp.get("articles") or news_resp.get("data") or news_resp.get("results") or []
        for art in raw_articles:
            if not isinstance(art, dict):
                continue
            articles.append(
                {
                    "title": art.get("title"),
                    "url": art.get("url"),
                    "published_at": art.get("published_at"),
                    "type": art.get("type"),
                }
            )

    if out_csv is not None:
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=["name", "domain", "hq", "employees", "funding_stage", "funding_total_usd", "description"],
        )
        writer.writeheader()
        for row in companies:
            writer.writerow({k: _safe_csv_cell(v) for k, v in row.items()})
        atomic_write_text(out_csv, buf.getvalue())

    if out_md is not None:
        lines = [
            f"# Competitor Landscape Matrix: {clean_q}",
            "",
            f"- **Companies found:** {len(companies)} | **News articles:** {len(articles)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
            "| Company | Domain | HQ | Employees | Funding Stage |",
            "|---|---|---|---|---|",
        ]
        for c in companies:
            lines.append(
                f"| {c['name']} | {c['domain']} | {c['hq']} | {c['employees']} | {c['funding_stage']} |"
            )
        if articles:
            lines.append("\n## Matched News\n")
            for a in articles:
                lines.append(f"- [{a['title']}]({a['url']}) ({a.get('published_at') or 'n/a'})")
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return {
        "query": clean_q,
        "mode": mode,
        "companies_found": len(companies),
        "news_articles_found": len(articles),
        "credits_used": client.ledger.total_credits,
        "companies": companies,
        "news": articles,
    }


def run_email_onboard(
    client: ContextDevClient,
    *,
    email: str,
    zdr: bool = False,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Turn a work email into company branding & onboarding metadata via /v1/brand/retrieve (10 cr)."""
    if any(ch in email for ch in ("\r", "\n")):
        raise ContextDevError(f"Invalid email address: {email!r}")
    cleaned = email.strip(" ")
    if cleaned.count("@") != 1:
        raise ContextDevError(f"Invalid email address: {email!r}")
    local_part, domain_part = cleaned.split("@", 1)
    domain_lower = domain_part.lower()
    if (
        not _EMAIL_LOCAL_RE.match(local_part)
        or local_part.startswith(".")
        or local_part.endswith(".")
        or ".." in local_part
        or not _DOMAIN_RE.match(domain_lower)
        or len(domain_lower) > 253
    ):
        raise ContextDevError(f"Invalid email address: {email!r}")

    body: dict[str, Any] = {"type": "by_email", "email": cleaned}
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/brand/retrieve",
        json_body=body,
        expect_zdr=zdr,
        note="brand by_email",
    )
    brand = resp.get("brand") if isinstance(resp, dict) else None
    if not isinstance(brand, dict):
        raise ContextDevError("No company brand profile returned for this email domain.")

    result = {
        "domain": brand.get("domain"),
        "title": brand.get("title"),
        "description": brand.get("description"),
        "slogan": brand.get("slogan"),
        "colors": [c.get("hex") for c in (brand.get("colors") or []) if isinstance(c, dict) and c.get("hex")][:6],
        "logos": [
            {"url": l.get("url"), "type": l.get("type"), "mode": l.get("mode")}
            for l in (brand.get("logos") or [])
            if isinstance(l, dict)
        ][:4],
        "employees": brand.get("employees"),
        "industries": (brand.get("industries") or {}).get("eic") if isinstance(brand.get("industries"), dict) else [],
        "links": brand.get("links") or {},
        "credits_used": client.ledger.total_credits,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_answers_dossier(
    client: ContextDevClient,
    *,
    task: str,
    mode: str = "fast",
    json_format: dict[str, Any] | None = None,
    sources: list[str] | None = None,
    exclude_sources: list[str] | None = None,
    timeout_ms: int = 30000,
    zdr: bool = False,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Research a question via /v1/web/answers and return structured JSON with source URLs."""
    clean_task = task.strip()
    if not clean_task:
        raise ContextDevError("Provide a non-empty research task.")
    if mode not in {"fast", "ultra"}:
        raise ContextDevError("mode must be 'fast' or 'ultra'.")
    if timeout_ms < 1000 or timeout_ms > 300000:
        raise ContextDevError("timeout_ms must be between 1000 and 300000.")

    shape = json_format or {
        "summary": "",
        "key_facts": [""],
        "pricing_or_plans": [""],
    }
    body: dict[str, Any] = {
        "mode": mode,
        "task": clean_task,
        "json_format": shape,
        "timeoutOpts": {"milliseconds": timeout_ms, "behavior": "return-partial"},
    }
    controls: dict[str, Any] = {}
    if sources:
        controls["sources"] = sources
    if exclude_sources:
        controls["excludeSources"] = exclude_sources
    if controls:
        body["controls"] = controls
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/web/answers",
        json_body=body,
        expect_zdr=zdr,
        timeout_override=max(client.timeout, (timeout_ms / 1000.0) + 15.0),
        note=f"web/answers ({mode})",
    )
    result = {
        "task": clean_task,
        "mode": mode,
        "partial": bool(resp.get("partial", False)),
        "sources": resp.get("sources") or [],
        "json_content": resp.get("json_content"),
        "credits_used": client.ledger.total_credits,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result
