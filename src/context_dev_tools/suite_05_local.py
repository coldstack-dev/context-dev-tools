"""Suite 5: Local Business & Hospitality Intelligence for Context.dev.

Tools:
21. maps-reviews      - Pull up to 1,000 Google Maps reviews sorted newest/oldest/relevant/highest/lowest (1 cr)
22. local-leads       - Pull Google Maps businesses (1 cr) + optional website emails/phone-numbers enrichment
23. hospitality-radar - Pull Yelp & Tripadvisor reviews, owner response rates & low-star pain (1-2 cr)
24. yelp-rank         - Pull top 20 organic Yelp local rankings for any category & city (1 cr)
25. rental-cars       - Search Avis/Budget branch codes (1 cr) & live pay-now vs pay-later rates (1 cr)
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .client import ContextDevClient, ContextDevError, atomic_write_text, validate_public_url

ALLOWED_GMAPS_SORTS = {"newest", "oldest", "relevant", "highest", "lowest"}
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")
_ISO_DATE_RE = re.compile(r"\A([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
_BRANCH_CODE_RE = re.compile(r"\A[A-Za-z0-9]{2,12}\Z")
_GMAPS_HOST_RE = re.compile(
    r"\A(?:(?:www|maps|search)\.)?google\.(?:com|co\.[a-z]{2}|com\.[a-z]{2}|[a-z]{2})\Z"
)
_TRIPADVISOR_HOST_RE = re.compile(
    r"\A(?:[a-z0-9-]+\.)?tripadvisor\.(?:com|co\.[a-z]{2}|com\.[a-z]{2}|[a-z]{2,3})\Z"
)
_TRIPADVISOR_REVIEW_PATH_RE = re.compile(
    r"\A/(?:Hotel|Restaurant|Attraction)_Review-g[0-9]+-d[0-9]+(?:-[^/]+)?\.html\Z"
)


def _check_output_paths(*pairs: tuple[str, str | Path | None]) -> None:
    seen: dict[Path, str] = {}
    for label, raw in pairs:
        if raw is None:
            continue
        p = Path(raw).resolve()
        if p.exists() and p.is_dir():
            raise ContextDevError(f"{label} points to an existing directory, not a file: {raw}")
        if p in seen:
            raise ContextDevError(f"{seen[p]} and {label} must resolve to different file paths.")
        seen[p] = label


def _check_distinct_outputs(path_a: str | Path | None, path_b: str | Path | None, label_a: str, label_b: str) -> None:
    _check_output_paths((label_a, path_a), (label_b, path_b))


def _safe_csv_cell(val: Any) -> Any:
    if isinstance(val, str):
        stripped = val.lstrip(" ")
        if stripped and stripped[0] in _CSV_FORMULA_PREFIXES:
            return "'" + val
    return val


def _reject_newlines(val: str, field_name: str) -> str:
    if any(ch in val for ch in ("\r", "\n")):
        raise ContextDevError(f"{field_name} must be a single line without CR/LF characters.")
    cleaned = val.strip(" ")
    if not cleaned:
        raise ContextDevError(f"{field_name} must not be empty.")
    return cleaned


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


def _is_google_maps_reviews_url(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if not _GMAPS_HOST_RE.match(host):
        return False
    path = parts.path or "/"
    qs = urllib.parse.parse_qs(parts.query)
    if host.startswith("search."):
        return path == "/local/reviews" and bool(qs.get("placeid") and qs["placeid"][0].strip())
    if path.startswith("/maps/place/") or path.startswith("/maps/search/"):
        return len(path.rstrip("/").split("/")) >= 4
    if host.startswith("maps.") or path.startswith("/maps"):
        return bool(qs.get("cid") and qs["cid"][0].strip())
    return False


def run_maps_reviews(
    client: ContextDevClient,
    *,
    url: str,
    sort: str = "newest",
    limit: int = 50,
    max_rating: int = 2,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull up to 1,000 Google Maps reviews for a place URL or CID (1 credit)."""
    _check_distinct_outputs(out_md, out_json, "--out-md", "--out-json")
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    if not _is_google_maps_reviews_url(clean_url):
        raise ContextDevError(
            "Expected a Google Maps place (/maps/place/...), search (/maps/search/...), "
            f"CID (?cid=...), or local reviews (/local/reviews?placeid=...) URL, got: {url!r}"
        )
    if sort not in ALLOWED_GMAPS_SORTS:
        raise ContextDevError(f"Invalid sort {sort!r}; expected one of: {', '.join(sorted(ALLOWED_GMAPS_SORTS))}")
    if limit < 1 or limit > 1000:
        raise ContextDevError("limit must be between 1 and 1000.")
    if max_rating < 1 or max_rating > 5:
        raise ContextDevError("max_rating must be between 1 and 5.")

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": clean_url,
            "formats": {"parse": True},
            "parseParams": {
                "type": "prebuilt",
                "parser": "google-maps-reviews",
                "sort": sort,
                "limit": limit,
            },
        },
        timeout_override=max(client.timeout, 90.0),
        note=f"google-maps-reviews sort={sort} limit={limit}",
    )
    data = _require_parsed(resp, "google-maps-reviews")
    reviews = [r for r in (data.get("reviews") or []) if isinstance(r, dict)]
    low = [r for r in reviews if isinstance(r.get("rating"), (int, float)) and r["rating"] <= max_rating]

    result = {
        "source_url": clean_url,
        "cid": data.get("cid"),
        "feature_id": data.get("featureId"),
        "sort": data.get("sort") or sort,
        "reviews_fetched": len(reviews),
        "low_rating_count": len(low),
        "credits_used": client.ledger.total_credits,
        "reviews": [
            {
                "rating": r.get("rating"),
                "author": (r.get("user") or {}).get("name") if isinstance(r.get("user"), dict) else r.get("author"),
                "date": r.get("isoDate") or r.get("date"),
                "snippet": r.get("snippet") or r.get("text"),
                "has_owner_response": bool(r.get("response")),
            }
            for r in reviews[:50]
        ],
    }

    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Google Maps Review Audit (sort={sort})",
            "",
            f"- **Source:** {clean_url}",
            f"- **Fetched:** {len(reviews)} | **<= {max_rating}★:** {len(low)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for r in result["reviews"][:25]:
            txt = str(r.get("snippet") or "").replace("\n", " ").strip()[:240]
            lines.append(f"- **[{r['rating']}★]** ({r.get('author') or 'Reviewer'}) {txt}")
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return result


def run_local_leads(
    client: ContextDevClient,
    *,
    query: str,
    enrich_contacts: int = 0,
    include_phones: bool = False,
    out_csv: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull Google Maps business records (1 cr) and optionally enrich website emails/phones."""
    _check_distinct_outputs(out_csv, out_json, "--out-csv", "--out-json")
    clean_q = _reject_newlines(query, "query")
    if enrich_contacts < 0 or enrich_contacts > 10:
        raise ContextDevError("enrich_contacts must be between 0 and 10.")
    if include_phones and enrich_contacts == 0:
        raise ContextDevError("--include-phones requires --enrich-contacts >= 1.")

    maps_url = f"https://www.google.com/maps/search/{urllib.parse.quote(clean_q)}/"
    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": maps_url,
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": "google-maps"},
        },
        note="google-maps search",
    )
    data = _require_parsed(resp, "google-maps")
    raw_places = data.get("results") or data.get("places") or []
    businesses: list[dict[str, Any]] = []
    for item in raw_places:
        if not isinstance(item, dict):
            continue
        raw_cats = item.get("google_category")
        if isinstance(raw_cats, list):
            category_str = ", ".join(str(c) for c in raw_cats if c)
        else:
            category_str = str(item.get("type") or item.get("category") or "")
        reviews_val = item.get("number_of_reviews")
        if reviews_val is None:
            reviews_val = item.get("ratingCount") or item.get("reviews_count") or item.get("reviewCount")
        businesses.append(
            {
                "name": item.get("name") or item.get("title") or "",
                "rating": item.get("rating"),
                "reviews": reviews_val,
                "category": category_str,
                "address": item.get("address") or "",
                "phone": item.get("google_phone") or item.get("phoneNumber") or item.get("phone") or "",
                "website": item.get("website") or "",
                "cid": item.get("cid") or "",
                "emails": [],
                "extra_phones": [],
                "enrichment_errors": [],
            }
        )

    attempted = 0
    enriched = 0
    enrichment_failures = 0
    for biz in businesses:
        if attempted >= enrich_contacts:
            break
        site = str(biz.get("website") or "").strip()
        if not site:
            continue
        try:
            clean_site = validate_public_url(site)
        except ContextDevError:
            continue
        attempted += 1
        site_succeeded = False
        try:
            em_resp = client.request_json(
                "POST",
                "/web/scrape",
                json_body={
                    "url": clean_site,
                    "formats": {"parse": True},
                    "parseParams": {"type": "prebuilt", "parser": "emails"},
                },
                note="emails parser",
            )
            em_parsed = em_resp.get("parsed") or {}
            if em_parsed.get("success") and isinstance(em_parsed.get("data"), dict):
                biz["emails"] = em_parsed["data"].get("emails") or []
                site_succeeded = True
            else:
                enrichment_failures += 1
                biz["enrichment_errors"].append(
                    f"emails: {em_parsed.get('error_code') or 'PARSE_ERROR'}"
                )
        except ContextDevError as exc:
            enrichment_failures += 1
            biz["enrichment_errors"].append(f"emails: {exc}")
        if include_phones:
            try:
                ph_resp = client.request_json(
                    "POST",
                    "/web/scrape",
                    json_body={
                        "url": clean_site,
                        "formats": {"parse": True},
                        "parseParams": {"type": "prebuilt", "parser": "phone-numbers"},
                    },
                    note="phone-numbers parser",
                )
                ph_parsed = ph_resp.get("parsed") or {}
                if ph_parsed.get("success") and isinstance(ph_parsed.get("data"), dict):
                    biz["extra_phones"] = ph_parsed["data"].get("phone_numbers") or ph_parsed["data"].get("phones") or []
                    site_succeeded = True
                else:
                    enrichment_failures += 1
                    biz["enrichment_errors"].append(
                        f"phone-numbers: {ph_parsed.get('error_code') or 'PARSE_ERROR'}"
                    )
            except ContextDevError as exc:
                enrichment_failures += 1
                biz["enrichment_errors"].append(f"phone-numbers: {exc}")
        if site_succeeded:
            enriched += 1

    if out_csv is not None:
        buf = io.StringIO()
        fields = ["name", "rating", "reviews", "category", "address", "phone", "website", "emails", "extra_phones", "cid"]
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        for b in businesses:
            row = {
                "name": b["name"],
                "rating": b["rating"],
                "reviews": b["reviews"],
                "category": b["category"],
                "address": b["address"],
                "phone": b["phone"],
                "website": b["website"],
                "emails": "; ".join(str(e) for e in b["emails"]),
                "extra_phones": "; ".join(str(p) for p in b["extra_phones"]),
                "cid": b["cid"],
            }
            writer.writerow({k: _safe_csv_cell(v) for k, v in row.items()})
        atomic_write_text(out_csv, buf.getvalue())

    result = {
        "query": clean_q,
        "source_url": maps_url,
        "businesses_found": len(businesses),
        "websites_attempted": attempted,
        "websites_enriched": enriched,
        "enrichment_failures": enrichment_failures,
        "credits_used": client.ledger.total_credits,
        "businesses": businesses,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_hospitality_radar(
    client: ContextDevClient,
    *,
    yelp_url: str | None = None,
    tripadvisor_url: str | None = None,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull Yelp and/or Tripadvisor business reviews & owner response metrics (1-2 credits)."""
    _check_distinct_outputs(out_md, out_json, "--out-md", "--out-json")
    if not yelp_url and not tripadvisor_url:
        raise ContextDevError("Provide --yelp-url, --tripadvisor-url, or both.")

    # Validate BOTH URLs upfront before spending credits on either
    clean_yelp: str | None = None
    clean_ta: str | None = None
    if yelp_url:
        clean_yelp = validate_public_url(_reject_newlines(yelp_url, "yelp_url"))
        yp = urllib.parse.urlsplit(clean_yelp)
        yh = (yp.hostname or "").lower()
        biz_parts = [p for p in yp.path.split("/") if p]
        if yh not in {"yelp.com", "www.yelp.com", "m.yelp.com"} or len(biz_parts) != 2 or biz_parts[0] != "biz":
            raise ContextDevError(f"Expected a yelp.com/biz/<slug> URL, got: {yelp_url!r}")
    if tripadvisor_url:
        clean_ta = validate_public_url(_reject_newlines(tripadvisor_url, "tripadvisor_url"))
        tp = urllib.parse.urlsplit(clean_ta)
        th = (tp.hostname or "").lower()
        if not _TRIPADVISOR_HOST_RE.match(th) or not _TRIPADVISOR_REVIEW_PATH_RE.match(tp.path):
            raise ContextDevError(
                "Expected a Tripadvisor Hotel_Review/Restaurant_Review/Attraction_Review URL, "
                f"got: {tripadvisor_url!r}"
            )

    sources: list[dict[str, Any]] = []
    if clean_yelp:
        resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": clean_yelp,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "yelp-reviews"},
            },
            note="yelp-reviews",
        )
        data = _require_parsed(resp, "yelp-reviews")
        revs = [r for r in (data.get("reviews") or []) if isinstance(r, dict)]
        sources.append(
            {
                "platform": "yelp",
                "url": clean_yelp,
                "reviews_fetched": len(revs),
                "low_star_count": sum(1 for r in revs if isinstance(r.get("rating"), (int, float)) and r["rating"] <= 2),
                "reviews": [
                    {
                        "rating": r.get("rating"),
                        "date": r.get("date") or r.get("created_at") or r.get("published_at"),
                        "text": r.get("text") or r.get("comment"),
                    }
                    for r in revs[:20]
                ],
            }
        )

    if clean_ta:
        resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": clean_ta,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "tripadvisor-reviews"},
            },
            note="tripadvisor-reviews",
        )
        data = _require_parsed(resp, "tripadvisor-reviews")
        revs = [r for r in (data.get("reviews") or []) if isinstance(r, dict)]
        responded = sum(1 for r in revs if r.get("owner_response"))
        sources.append(
            {
                "platform": "tripadvisor",
                "url": clean_ta,
                "reviews_fetched": len(revs),
                "owner_responses": responded,
                "low_star_count": sum(1 for r in revs if isinstance(r.get("rating"), (int, float)) and r["rating"] <= 2),
                "reviews": [
                    {
                        "rating": r.get("rating"),
                        "title": r.get("title"),
                        "date": r.get("published_at") or r.get("date"),
                        "text": r.get("text"),
                        "has_owner_response": bool(r.get("owner_response")),
                    }
                    for r in revs[:20]
                ],
            }
        )

    result = {
        "credits_used": client.ledger.total_credits,
        "sources": sources,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            "# Hospitality Review Radar",
            "",
            f"- **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for s in sources:
            lines.append(
                f"## {s['platform'].title()} ({s['reviews_fetched']} reviews, {s['low_star_count']} <= 2★)"
            )
            for r in s["reviews"][:10]:
                txt = str(r.get("text") or "").replace("\n", " ").strip()[:240]
                lines.append(f"- **[{r['rating']}★]** {txt}")
            lines.append("")
        atomic_write_text(out_md, "\n".join(lines))
    return result


def run_yelp_rank(
    client: ContextDevClient,
    *,
    desc: str,
    location: str,
    out_csv: str | Path | None = None,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Pull organic Yelp search rankings (up to 20 businesses) for a category & city (1 cr)."""
    _check_distinct_outputs(out_csv, out_md, "--out-csv", "--out-md")
    clean_desc = _reject_newlines(desc, "desc")
    clean_loc = _reject_newlines(location, "location")
    qs = urllib.parse.urlencode({"find_desc": clean_desc, "find_loc": clean_loc})
    url = f"https://www.yelp.com/search?{qs}"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": url,
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": "yelp-search"},
        },
        note="yelp-search",
    )
    data = _require_parsed(resp, "yelp-search")
    raw = [b for b in (data.get("businesses") or []) if isinstance(b, dict)]
    businesses = [
        {
            "rank": idx,
            "name": b.get("name") or "",
            "rating": b.get("rating"),
            "review_count": b.get("review_count"),
            "price": b.get("price") or "",
            "url": b.get("url") or "",
        }
        for idx, b in enumerate(raw, 1)
    ]

    if out_csv is not None:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["rank", "name", "rating", "review_count", "price", "url"])
        writer.writeheader()
        for row in businesses:
            writer.writerow({k: _safe_csv_cell(v) for k, v in row.items()})
        atomic_write_text(out_csv, buf.getvalue())

    if out_md is not None:
        lines = [
            f"# Yelp Organic Rankings: {clean_desc} in {clean_loc}",
            "",
            f"- **Businesses found:** {len(businesses)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
            "| Rank | Business | Rating | Reviews | Price |",
            "|---:|---|---:|---:|---|",
        ]
        for b in businesses:
            lines.append(f"| {b['rank']} | [{b['name']}]({b['url']}) | {b['rating']} | {b['review_count']} | {b['price']} |")
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return {
        "desc": clean_desc,
        "location": clean_loc,
        "source_url": url,
        "businesses_found": len(businesses),
        "credits_used": client.ledger.total_credits,
        "businesses": businesses,
    }


def _parse_iso_date(val: str, label: str) -> dt.date:
    clean = _reject_newlines(val, label)
    m = _ISO_DATE_RE.match(clean)
    if not m:
        raise ContextDevError(f"{label} must use YYYY-MM-DD format, got: {val!r}")
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise ContextDevError(f"Invalid calendar date for {label}: {val!r}") from exc


def run_rental_cars(
    client: ContextDevClient,
    *,
    brand: str = "avis",
    keyword: str | None = None,
    pickup_code: str | None = None,
    return_code: str | None = None,
    pickup_date: str | None = None,
    return_date: str | None = None,
    country: str = "US",
    age: int = 30,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Search Avis/Budget branch codes (1 cr) and/or live vehicle availability & rates (1 cr)."""
    _check_output_paths(("--out-json", out_json))
    b = _reject_newlines(brand, "brand").lower()
    if b not in {"avis", "budget"}:
        raise ContextDevError("brand must be 'avis' or 'budget'.")
    if not keyword and not pickup_code:
        raise ContextDevError("Provide --keyword (for branch lookup) and/or --pickup-code with dates (for availability).")
    if age < 18 or age > 99:
        raise ContextDevError("age must be between 18 and 99.")

    clean_country = _reject_newlines(country, "country").upper()
    if not re.match(r"\A[A-Z]{2}\Z", clean_country):
        raise ContextDevError("country must be a 2-letter ISO code such as US.")

    # Validate availability args upfront before making any API call
    if not pickup_code and (return_code or pickup_date or return_date):
        raise ContextDevError("--return-code, --pickup-date, and --return-date require --pickup-code.")
    avail_url: str | None = None
    if pickup_code:
        p_code = _reject_newlines(pickup_code, "pickup_code").upper()
        r_code = _reject_newlines(return_code or pickup_code, "return_code").upper()
        if not _BRANCH_CODE_RE.match(p_code) or not _BRANCH_CODE_RE.match(r_code):
            raise ContextDevError("Branch codes must be 2-12 alphanumeric characters (e.g., LAX).")
        if not pickup_date or not return_date:
            raise ContextDevError("Availability search requires --pickup-date and --return-date (YYYY-MM-DD).")
        p_dt = _parse_iso_date(pickup_date, "pickup_date")
        r_dt = _parse_iso_date(return_date, "return_date")
        if r_dt <= p_dt:
            raise ContextDevError("--return-date must be strictly after --pickup-date.")
        qs = urllib.parse.urlencode(
            {
                "pickup_location_code": p_code,
                "return_location_code": r_code,
                "pickup_day": str(p_dt.day),
                "pickup_month": str(p_dt.month),
                "pickup_year": str(p_dt.year),
                "pickup_hour": "10",
                "pickup_minute": "00",
                "pickup_am_pm": "AM",
                "return_day": str(r_dt.day),
                "return_month": str(r_dt.month),
                "return_year": str(r_dt.year),
                "return_hour": "10",
                "return_minute": "00",
                "return_am_pm": "AM",
                "age": str(age),
                "residency_value": clean_country,
                "country": clean_country,
            }
        )
        avail_url = f"https://www.{b}.com/en/reservation/vehicle-availability?{qs}"

    loc_url: str | None = None
    if keyword:
        kw = _reject_newlines(keyword, "keyword")
        loc_url = f"https://www.{b}.com/en/locations?{urllib.parse.urlencode({'keyword': kw})}"

    locations: list[dict[str, Any]] = []
    if loc_url:
        l_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": loc_url,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "car-rental-locations"},
            },
            note=f"car-rental-locations ({b})",
        )
        ldata = _require_parsed(l_resp, "car-rental-locations")
        locations = [x for x in (ldata.get("locations") or []) if isinstance(x, dict)]

    vehicles: list[dict[str, Any]] = []
    if avail_url:
        a_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": avail_url,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "car-rental-availability"},
            },
            note=f"car-rental-availability ({b})",
        )
        adata = _require_parsed(a_resp, "car-rental-availability")
        vehicles = [x for x in (adata.get("vehicles") or []) if isinstance(x, dict)]

    result = {
        "brand": b,
        "locations_found": len(locations),
        "vehicles_found": len(vehicles),
        "credits_used": client.ledger.total_credits,
        "locations": locations[:15],
        "vehicles": vehicles[:20],
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result
