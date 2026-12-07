"""Suite 6: Merchant, Commerce & Brand-Tech Workflows for Context.dev.

Tools:
26. tx-clean       - Resolve ugly bank/card descriptors into clean merchants via Brand by_transaction (10 cr)
27. logo-embed     - Generate Logo Link HTML/React/Sheets embeds (0 cr) + optional Brand autocomplete (1 cr) or ticker lookup (10 cr)
28. product-track  - Extract normalized SKU, price, variants & availability from any product page (2 cr)
29. people-find    - Search professionals by role/skills/location via /v1/people/search (10 cr fast; 0 cr empty)
30. styleguide-kit - Extract website design tokens via /v1/web/styleguide (10 cr) and emit tokens.css + JSON
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .client import (
    ContextDevClient,
    ContextDevError,
    atomic_write_text,
    safe_slug,
    validate_output_paths,
    validate_public_url,
)

_DOMAIN_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)
_TICKER_RE = re.compile(r"\A[A-Za-z0-9.]{1,15}\Z")
_EXCHANGE_RE = re.compile(r"\A[A-Za-z0-9_-]{1,20}\Z")
_CLIENT_ID_RE = re.compile(r"\A[A-Za-z0-9_-]{1,120}\Z")
_COUNTRY_RE = re.compile(r"\A[a-zA-Z]{2}\Z")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def _check_output_paths(*pairs: tuple[str, str | Path | None]) -> None:
    validate_output_paths(*pairs)


def _check_distinct_outputs(path_a: str | Path | None, path_b: str | Path | None, label_a: str, label_b: str) -> None:
    validate_output_paths((label_a, path_a), (label_b, path_b))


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


def run_tx_clean(
    client: ContextDevClient,
    *,
    descriptor: str,
    mcc: int | None = None,
    country: str | None = None,
    city: str | None = None,
    high_confidence_only: bool = False,
    zdr: bool = False,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Resolve a bank/card merchant descriptor via POST /v1/brand/retrieve (type: by_transaction)."""
    _check_output_paths(("--out-json", out_json))
    clean_tx = _reject_newlines(descriptor, "descriptor")
    if len(clean_tx) < 3 or len(clean_tx) > 500:
        raise ContextDevError("descriptor must be between 3 and 500 characters.")

    body: dict[str, Any] = {
        "type": "by_transaction",
        "transaction_info": clean_tx,
        "high_confidence_only": high_confidence_only,
    }
    if mcc is not None:
        if mcc < 1 or mcc > 9999:
            raise ContextDevError("mcc must be a 1-4 digit integer (e.g., 5734).")
        body["mcc"] = mcc
    if country is not None:
        c = _reject_newlines(country, "country").lower()
        if not _COUNTRY_RE.match(c):
            raise ContextDevError("country must be a 2-letter ISO code such as us.")
        body["country"] = c
    if city is not None:
        body["city"] = _reject_newlines(city, "city")
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/brand/retrieve",
        json_body=body,
        expect_zdr=zdr,
        note="brand by_transaction",
    )
    brand = resp.get("brand") if isinstance(resp, dict) else None
    if not isinstance(brand, dict):
        raise ContextDevError("Merchant descriptor could not be resolved.")

    result = {
        "descriptor": clean_tx,
        "domain": brand.get("domain"),
        "title": brand.get("title"),
        "description": brand.get("description"),
        "industries": (brand.get("industries") or {}).get("eic") if isinstance(brand.get("industries"), dict) else [],
        "logos": [
            {"url": l.get("url"), "type": l.get("type"), "mode": l.get("mode")}
            for l in (brand.get("logos") or [])
            if isinstance(l, dict)
        ][:4],
        "colors": [c.get("hex") for c in (brand.get("colors") or []) if isinstance(c, dict) and c.get("hex")][:6],
        "credits_used": client.ledger.total_credits,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_logo_embed(
    client: ContextDevClient | None,
    *,
    domain: str | None = None,
    ticker: str | None = None,
    ticker_exchange: str = "NASDAQ",
    public_client_id: str = "YOUR_LOGOLINK_CLIENT_ID",
    theme: str = "light",
    logo_type: str = "icon",
    search_query: str | None = None,
    resolve_ticker: bool = False,
) -> dict[str, Any]:
    """Generate Logo Link embeds (0 API credits) or run optional Brand autocomplete (1 cr) / ticker lookup (10 cr)."""
    if theme not in {"light", "dark"}:
        raise ContextDevError("theme must be 'light' or 'dark'.")
    if logo_type not in {"icon", "wordmark"}:
        raise ContextDevError("logo_type must be 'icon' or 'wordmark'.")
    cid = _reject_newlines(public_client_id, "public_client_id")
    if not _CLIENT_ID_RE.match(cid):
        raise ContextDevError("public_client_id must contain only letters, digits, hyphens, or underscores (1-120 chars).")
    ex = _reject_newlines(ticker_exchange, "ticker_exchange").upper()
    if not _EXCHANGE_RE.match(ex):
        raise ContextDevError(f"Invalid ticker_exchange: {ticker_exchange!r}")

    if search_query is not None:
        if domain or ticker or resolve_ticker:
            raise ContextDevError("Use --search by itself, without --domain, --ticker, or --resolve-ticker.")
        q = _reject_newlines(search_query, "search_query")
        if len(q) > 100:
            raise ContextDevError("search_query must be <= 100 characters.")
        if client is None:
            raise ContextDevError("API client required for --search.")
        resp = client.request_json("GET", "/brand/search", query={"query": q}, note="brand/search")
        candidates = resp.get("brands") or resp.get("results") or resp.get("data") or []
        return {
            "mode": "brand-search",
            "query": q,
            "candidates_found": len(candidates),
            "credits_used": client.ledger.total_credits,
            "candidates": candidates,
        }

    if bool(domain) == bool(ticker):
        raise ContextDevError("Provide exactly one of --domain or --ticker (or use --search).")
    if resolve_ticker and not ticker:
        raise ContextDevError("--resolve-ticker requires --ticker.")

    params: dict[str, str] = {"publicClientId": cid, "theme": theme, "type": logo_type}
    alt_label = ""
    ticker_brand: dict[str, Any] | None = None

    if domain:
        d = _reject_newlines(domain, "domain").lower()
        if not _DOMAIN_RE.match(d) or len(d) > 253:
            raise ContextDevError(f"Invalid domain: {domain!r}")
        params["domain"] = d
        alt_label = d
    else:
        t = _reject_newlines(str(ticker), "ticker").upper()
        if not _TICKER_RE.match(t):
            raise ContextDevError(f"Invalid stock ticker: {ticker!r}")
        params["ticker"] = t
        params["ticker_exchange"] = ex
        alt_label = t
        if resolve_ticker:
            if client is None:
                raise ContextDevError("API client required for --resolve-ticker.")
            b_resp = client.request_json(
                "POST",
                "/brand/retrieve",
                json_body={"type": "by_ticker", "ticker": t, "ticker_exchange": ex},
                note=f"brand by_ticker {t}",
            )
            b = b_resp.get("brand") if isinstance(b_resp, dict) else None
            if isinstance(b, dict):
                ticker_brand = {"title": b.get("title"), "domain": b.get("domain"), "stock": b.get("stock")}

    embed_url = f"https://logos.context.dev/?{urllib.parse.urlencode(params)}"
    result: dict[str, Any] = {
        "mode": "logo-link",
        "embed_url": embed_url,
        "html": f'<img src="{embed_url}" alt="{alt_label} logo" width="40" height="40" loading="lazy" />',
        "google_sheets": f'=IMAGE("{embed_url}")',
        "credits_used": client.ledger.total_credits if client is not None else 0,
    }
    if ticker_brand is not None:
        result["brand"] = ticker_brand
    return result


def run_product_track(
    client: ContextDevClient,
    *,
    url: str,
    dedupe_images: bool = True,
    fresh: bool = False,
    zdr: bool = False,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Extract structured e-commerce product details, price & variants via /v1/web/scrape (2 cr)."""
    _check_output_paths(("--out-json", out_json))
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    body: dict[str, Any] = {
        "url": clean_url,
        "formats": {"product": True},
        "productParams": {"dedupeImages": dedupe_images},
    }
    if fresh:
        body["maxAgeMs"] = 0
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        note="scrape product",
    )
    prod_wrap = resp.get("product")
    if not isinstance(prod_wrap, dict) or not prod_wrap.get("success"):
        err_code = (prod_wrap or {}).get("error_code") if isinstance(prod_wrap, dict) else None
        msg = (prod_wrap or {}).get("message") if isinstance(prod_wrap, dict) else "Product extraction failed"
        raise ContextDevError(f"Product extraction failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    pdata = prod_wrap.get("data") if isinstance(prod_wrap.get("data"), dict) else {}
    product = pdata.get("product") if isinstance(pdata.get("product"), dict) else None
    result = {
        "url": clean_url,
        "is_product_page": bool(pdata.get("isProductPage", False)),
        "credits_used": client.ledger.total_credits,
        "product": product,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_people_find(
    client: ContextDevClient,
    *,
    query: str,
    mode: str = "fast",
    countries: list[str] | None = None,
    min_years: int | None = None,
    zdr: bool = False,
    out_csv: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Search professionals via POST /v1/people/search (10 cr fast; 0 cr when empty)."""
    _check_distinct_outputs(out_csv, out_json, "--out-csv", "--out-json")
    clean_q = _reject_newlines(query, "query")
    if mode not in {"fast", "ultra"}:
        raise ContextDevError("mode must be 'fast' or 'ultra'.")
    if min_years is not None and (min_years < 0 or min_years > 70):
        raise ContextDevError("min_years must be between 0 and 70.")

    filters: dict[str, Any] = {}
    if countries:
        norm_c = []
        for c in countries:
            cc = _reject_newlines(c, "country").upper()
            if not _COUNTRY_RE.match(cc):
                raise ContextDevError(f"Invalid country code: {c!r}")
            norm_c.append(cc)
        filters["countries"] = norm_c
    if min_years is not None:
        filters["years_of_experience_min"] = min_years

    body: dict[str, Any] = {"query": clean_q, "mode": mode}
    if filters:
        body["filters"] = filters
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/people/search",
        json_body=body,
        expect_zdr=zdr,
        note=f"people/search ({mode})",
    )
    raw_people = resp.get("results") or resp.get("people") or resp.get("data") or []
    people: list[dict[str, Any]] = []
    for p in raw_people:
        if not isinstance(p, dict):
            continue
        role = p.get("role") if isinstance(p.get("role"), dict) else {}
        company_obj = role.get("company") if isinstance(role.get("company"), dict) else {}
        loc_raw = p.get("location")
        if isinstance(loc_raw, dict):
            loc_parts = [str(loc_raw.get(k)) for k in ("city", "region", "country_code") if loc_raw.get(k)]
            location_str = ", ".join(loc_parts)
        else:
            location_str = str(loc_raw or "")
        profiles = p.get("profiles") if isinstance(p.get("profiles"), list) else []
        first_profile = str(profiles[0]) if profiles else str(p.get("linkedin_url") or p.get("profile_url") or "")
        people.append(
            {
                "name": p.get("name") or p.get("full_name") or "",
                "title": role.get("title") or p.get("title") or p.get("headline") or "",
                "company": company_obj.get("name") or p.get("company") or p.get("employer") or "",
                "company_domain": company_obj.get("domain") or "",
                "location": location_str,
                "years_of_experience": p.get("years_of_experience"),
                "profile_url": first_profile,
            }
        )

    if out_csv is not None:
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=["name", "title", "company", "company_domain", "location", "years_of_experience", "profile_url"],
        )
        writer.writeheader()
        for row in people:
            writer.writerow({k: _safe_csv_cell(v) for k, v in row.items()})
        atomic_write_text(out_csv, buf.getvalue())

    result = {
        "query": clean_q,
        "mode": mode,
        "people_found": len(people),
        "credits_used": client.ledger.total_credits,
        "people": people,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def _safe_css_val(val: Any) -> str:
    cleaned = str(val)
    while "/*" in cleaned or "*/" in cleaned:
        cleaned = cleaned.replace("/*", " ").replace("*/", " ")
    cleaned = re.sub(r"[\r\n;{}]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _emit_tokens_css(domain: str, color_scheme: str, styleguide: dict[str, Any]) -> str:
    lines = [
        f"/* Generated by ctx-tools styleguide-kit for {domain} ({color_scheme} mode) */",
        ":root {",
    ]
    colors = styleguide.get("colors")
    if isinstance(colors, dict):
        for k, v in colors.items():
            if isinstance(v, str) and v.strip():
                lines.append(f"  --color-{safe_slug(k).lower()}: {_safe_css_val(v)};")
            elif isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    if isinstance(sub_v, str) and sub_v.strip():
                        lines.append(f"  --color-{safe_slug(k).lower()}-{safe_slug(sub_k).lower()}: {_safe_css_val(sub_v)};")
    elif isinstance(colors, list):
        for idx, c in enumerate(colors[:12], 1):
            val = c.get("hex") if isinstance(c, dict) else (c if isinstance(c, str) else None)
            if val:
                lines.append(f"  --color-{idx}: {_safe_css_val(val)};")

    typo = styleguide.get("typography")
    if isinstance(typo, dict):
        font_families = typo.get("fontFamilies") or typo.get("fonts")
        if isinstance(font_families, dict):
            for k, v in font_families.items():
                if isinstance(v, str) and v.strip():
                    lines.append(f"  --font-{safe_slug(k).lower()}: {_safe_css_val(v)};")
        elif isinstance(font_families, list):
            for idx, fam in enumerate(font_families[:6], 1):
                if isinstance(fam, str) and fam.strip():
                    lines.append(f"  --font-{idx}: {_safe_css_val(fam)};")
        headings = typo.get("headings")
        if isinstance(headings, dict):
            for tag, spec in list(headings.items())[:6]:
                if not isinstance(spec, dict):
                    continue
                slug_tag = safe_slug(tag).lower()
                if isinstance(spec.get("fontFamily"), str) and spec["fontFamily"].strip():
                    lines.append(f"  --font-{slug_tag}-family: {_safe_css_val(spec['fontFamily'])};")
                if isinstance(spec.get("fontSize"), (str, int, float)):
                    lines.append(f"  --font-{slug_tag}-size: {_safe_css_val(spec['fontSize'])};")
                if isinstance(spec.get("lineHeight"), (str, int, float)):
                    lines.append(f"  --font-{slug_tag}-line-height: {_safe_css_val(spec['lineHeight'])};")
        for body_key in ("p", "body"):
            body_spec = typo.get(body_key)
            if isinstance(body_spec, dict):
                if isinstance(body_spec.get("fontFamily"), str) and body_spec["fontFamily"].strip():
                    lines.append(f"  --font-body-family: {_safe_css_val(body_spec['fontFamily'])};")
                if isinstance(body_spec.get("fontSize"), (str, int, float)):
                    lines.append(f"  --font-body-size: {_safe_css_val(body_spec['fontSize'])};")
                break

    spacing = styleguide.get("elementSpacing") or styleguide.get("spacing")
    if isinstance(spacing, dict):
        for k, v in list(spacing.items())[:12]:
            if isinstance(v, (str, int, float)):
                lines.append(f"  --space-{safe_slug(k).lower()}: {_safe_css_val(v)};")

    lines.append("}")
    return "\n".join(lines) + "\n"


def _safe_md_code(val: Any) -> str:
    return _safe_css_val(val).replace("`", "").replace("<", "&lt;").replace(">", "&gt;")


def _emit_design_md(domain: str, color_scheme: str, styleguide: dict[str, Any], font_links: list[Any]) -> str:
    """Emit a clean, ready-to-drop DESIGN.md specification for coding agents."""
    lines = [
        f"# DESIGN.md ({domain} - {color_scheme} mode)",
        "",
        "Generated by `ctx-tools styleguide-kit` from Context.dev `/v1/web/styleguide`.",
        "",
        "## Color Tokens",
    ]
    colors = styleguide.get("colors")
    color_rows: list[str] = []
    if isinstance(colors, dict):
        for k, v in colors.items():
            if isinstance(v, str) and v.strip():
                color_rows.append(f"- `{safe_slug(k).lower()}`: `{_safe_md_code(v)}`")
            elif isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    if isinstance(sub_v, str) and sub_v.strip():
                        color_rows.append(f"- `{safe_slug(k).lower()}-{safe_slug(sub_k).lower()}`: `{_safe_md_code(sub_v)}`")
    elif isinstance(colors, list):
        for idx, c in enumerate(colors[:12], 1):
            val = c.get("hex") if isinstance(c, dict) else (c if isinstance(c, str) else None)
            if val:
                color_rows.append(f"- `color-{idx}`: `{_safe_md_code(val)}`")
    lines.extend(color_rows or ["- No colors extracted."])

    lines.extend(["", "## Typography"])
    typo_rows: list[str] = []
    typo = styleguide.get("typography")
    if isinstance(typo, dict):
        headings = typo.get("headings")
        if isinstance(headings, dict):
            for tag, spec in list(headings.items())[:6]:
                if isinstance(spec, dict):
                    fam = _safe_md_code(spec.get("fontFamily") or "inherit")
                    size = _safe_md_code(spec.get("fontSize") or "inherit")
                    lh = _safe_md_code(spec.get("lineHeight") or "normal")
                    typo_rows.append(f"- `{safe_slug(tag).lower()}`: family `{fam}`, size `{size}`, line-height `{lh}`")
        for body_key in ("p", "body"):
            body_spec = typo.get(body_key)
            if isinstance(body_spec, dict):
                fam = _safe_md_code(body_spec.get("fontFamily") or "inherit")
                size = _safe_md_code(body_spec.get("fontSize") or "inherit")
                typo_rows.append(f"- `body`: family `{fam}`, size `{size}`")
                break
    lines.extend(typo_rows or ["- No typography scale extracted."])

    lines.extend(["", "## Spacing"])
    space_rows: list[str] = []
    spacing = styleguide.get("elementSpacing") or styleguide.get("spacing")
    if isinstance(spacing, dict):
        for k, v in list(spacing.items())[:12]:
            if isinstance(v, (str, int, float)):
                space_rows.append(f"- `{safe_slug(k).lower()}`: `{_safe_md_code(v)}`")
    lines.extend(space_rows or ["- No spacing tokens extracted."])

    if font_links:
        lines.extend(["", f"## Font Sources ({len(font_links)} detected)"])
        for entry in font_links[:10]:
            if isinstance(entry, dict) and entry.get("family"):
                lines.append(f"- `{_safe_md_code(entry['family'])}`")
            elif isinstance(entry, str) and entry.strip():
                lines.append(f"- `{_safe_md_code(entry)}`")
    return "\n".join(lines) + "\n"


def run_styleguide_kit(
    client: ContextDevClient,
    *,
    domain: str,
    color_scheme: str = "light",
    zdr: bool = False,
    out_css: str | Path | None = None,
    out_design_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Extract a website's design system via GET /v1/web/styleguide (10 cr) and emit tokens.css / DESIGN.md."""
    _check_output_paths(("--out-css", out_css), ("--out-design-md", out_design_md), ("--out-json", out_json))
    raw = _reject_newlines(domain, "domain").lower()
    if "://" in raw:
        parsed = urllib.parse.urlsplit(validate_public_url(raw))
        clean_domain = (parsed.hostname or "").lower()
    else:
        clean_domain = raw
    if not _DOMAIN_RE.match(clean_domain) or len(clean_domain) > 253:
        raise ContextDevError(f"Expected a valid domain such as 'context.dev', got: {domain!r}")
    if color_scheme not in {"light", "dark"}:
        raise ContextDevError("color_scheme must be 'light' or 'dark'.")

    query: dict[str, Any] = {"domain": clean_domain, "colorScheme": color_scheme}
    if zdr:
        query["zdr"] = "enabled"

    resp = client.request_json(
        "GET",
        "/web/styleguide",
        query=query,
        expect_zdr=zdr,
        note=f"styleguide {clean_domain} ({color_scheme})",
    )
    sg = resp.get("styleguide") if isinstance(resp, dict) and isinstance(resp.get("styleguide"), dict) else {}
    css = _emit_tokens_css(clean_domain, color_scheme, sg)
    font_links = sg.get("fontLinks") if isinstance(sg.get("fontLinks"), list) else (
        resp.get("fontLinks") if isinstance(resp, dict) and isinstance(resp.get("fontLinks"), list) else []
    )

    if out_css is not None:
        atomic_write_text(out_css, css)
    if out_design_md is not None:
        atomic_write_text(out_design_md, _emit_design_md(clean_domain, color_scheme, sg, font_links))
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(resp, indent=2, ensure_ascii=False) + "\n")

    return {
        "domain": clean_domain,
        "color_scheme": color_scheme,
        "final_dom_state": resp.get("finalDOMState") if isinstance(resp, dict) else None,
        "font_links_count": len(font_links),
        "tokens_css_lines": len(css.splitlines()),
        "design_md_written": out_design_md is not None,
        "credits_used": client.ledger.total_credits,
        "tokens_css": css,
    }
