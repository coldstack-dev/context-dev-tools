"""Suite 7: Designers, Frontend & Visual QA Tools for Context.dev.

Tools:
31. theme-diff  - Compare light vs. dark mode styleguides via /v1/web/styleguide (20 cr)
32. brand-kit   - Generate client brand brief, palette tokens & HTML email header via Brand API (10 cr)
33. ui-snap     - Capture viewport, full-page, or CSS-selector screenshots via /v1/web/scrape (1 cr; 2 cr with actions)
34. asset-audit - Audit page images, alt text coverage, dimensions & classifications (1 cr)
35. link-audit  - Extract internal vs. external page links and unlabeled anchors via links parser (1 cr)
"""

from __future__ import annotations

import base64
import binascii
import csv
import html
import io
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .client import (
    ContextDevClient,
    ContextDevError,
    atomic_write_bytes,
    atomic_write_text,
    validate_output_paths,
    validate_public_url,
)

_DOMAIN_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)
_HEX_COLOR_RE = re.compile(r"\A#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{5})?\Z")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")
ALLOWED_SHOT_FORMATS = {"png", "jpeg", "webp"}
ALLOWED_IMAGE_ENRICH = {"dimensions", "classification", "file"}


def _safe_csv_cell(val: Any) -> Any:
    if isinstance(val, str):
        stripped_orig = val.lstrip(" ")
        had_leading_formula = bool(stripped_orig) and stripped_orig[0] in _CSV_FORMULA_PREFIXES
        flat = val.replace("\r", " ").replace("\n", " ")
        stripped_flat = flat.lstrip(" ")
        if had_leading_formula or (stripped_flat and stripped_flat[0] in _CSV_FORMULA_PREFIXES):
            return "'" + flat
        return flat
    return val


def _reject_newlines(val: str, field_name: str) -> str:
    if any(ch in val for ch in ("\r", "\n")):
        raise ContextDevError(f"{field_name} must be a single line without CR/LF characters.")
    cleaned = val.strip(" ")
    if not cleaned:
        raise ContextDevError(f"{field_name} must not be empty.")
    return cleaned


def _normalize_domain(raw_domain: str) -> str:
    raw = _reject_newlines(raw_domain, "domain").lower()
    if "://" in raw:
        parsed = urllib.parse.urlsplit(validate_public_url(raw))
        clean = (parsed.hostname or "").lower()
    else:
        clean = raw
    if not _DOMAIN_RE.match(clean) or len(clean) > 253:
        raise ContextDevError(f"Expected a valid domain such as 'stripe.com', got: {raw_domain!r}")
    return clean


def _flatten_colors(colors: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(colors, dict):
        for k, v in colors.items():
            if isinstance(v, str) and v.strip():
                out[str(k)] = v.strip()
            elif isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    if isinstance(sub_v, str) and sub_v.strip():
                        out[f"{k}.{sub_k}"] = sub_v.strip()
    elif isinstance(colors, list):
        for idx, item in enumerate(colors, 1):
            val = item.get("hex") if isinstance(item, dict) else (item if isinstance(item, str) else None)
            if val:
                out[f"color_{idx}"] = str(val).strip()
    return out


def run_theme_diff(
    client: ContextDevClient,
    *,
    domain: str,
    zdr: bool = False,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Compare light vs. dark mode design tokens via GET /v1/web/styleguide (20 cr)."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    clean_domain = _normalize_domain(domain)

    def _fetch(scheme: str) -> dict[str, Any]:
        q: dict[str, Any] = {"domain": clean_domain, "colorScheme": scheme}
        if zdr:
            q["zdr"] = "enabled"
        return client.request_json(
            "GET",
            "/web/styleguide",
            query=q,
            expect_zdr=zdr,
            note=f"styleguide {clean_domain} ({scheme})",
        )

    light_resp = _fetch("light")
    dark_resp = _fetch("dark")

    light_sg = light_resp.get("styleguide") if isinstance(light_resp.get("styleguide"), dict) else {}
    dark_sg = dark_resp.get("styleguide") if isinstance(dark_resp.get("styleguide"), dict) else {}

    light_colors = _flatten_colors(light_sg.get("colors"))
    dark_colors = _flatten_colors(dark_sg.get("colors"))
    all_keys = sorted(set(light_colors) | set(dark_colors))
    diffs = []
    changed_count = 0
    for k in all_keys:
        lv = light_colors.get(k)
        dv = dark_colors.get(k)
        changed = lv != dv
        if changed:
            changed_count += 1
        diffs.append({"token": k, "light": lv, "dark": dv, "changed": changed})

    result = {
        "domain": clean_domain,
        "light_dom_state": light_resp.get("finalDOMState"),
        "dark_dom_state": dark_resp.get("finalDOMState"),
        "tokens_compared": len(diffs),
        "tokens_changed": changed_count,
        "credits_used": client.ledger.total_credits,
        "color_diff": diffs,
    }

    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Light vs. Dark Theme Audit: `{clean_domain}`",
            "",
            f"- **Tokens compared:** {len(diffs)} | **Changed in dark mode:** {changed_count} | **Credits used:** `{client.ledger.total_credits}`",
            "",
            "| Token | Light Mode | Dark Mode | Changed |",
            "|---|---|---|---|",
        ]
        for row in diffs:
            lines.append(
                f"| `{row['token']}` | `{row['light'] or '-'}` | `{row['dark'] or '-'}` | {'yes' if row['changed'] else 'no'} |"
            )
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return result


def run_brand_kit(
    client: ContextDevClient,
    *,
    domain: str,
    zdr: bool = False,
    out_md: str | Path | None = None,
    out_html: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a client brand brief and starter HTML email header via POST /v1/brand/retrieve (10 cr)."""
    validate_output_paths(("--out-md", out_md), ("--out-html", out_html), ("--out-json", out_json))
    clean_domain = _normalize_domain(domain)

    body: dict[str, Any] = {"type": "by_domain", "domain": clean_domain}
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/brand/retrieve",
        json_body=body,
        expect_zdr=zdr,
        note=f"brand by_domain {clean_domain}",
    )
    brand = resp.get("brand") if isinstance(resp, dict) else None
    if not isinstance(brand, dict):
        raise ContextDevError(f"Brand profile not found for domain: {clean_domain!r}")

    title = str(brand.get("title") or clean_domain)
    description = str(brand.get("description") or "")
    colors = [
        str(c.get("hex")).strip()
        for c in (brand.get("colors") or [])
        if isinstance(c, dict) and isinstance(c.get("hex"), str) and _HEX_COLOR_RE.match(c["hex"].strip())
    ]
    logos: list[dict[str, Any]] = []
    for l in brand.get("logos") or []:
        if not isinstance(l, dict) or not isinstance(l.get("url"), str):
            continue
        try:
            clean_u = validate_public_url(l["url"])
        except ContextDevError:
            continue
        logos.append({"url": clean_u, "type": l.get("type"), "mode": l.get("mode")})

    socials: list[dict[str, Any]] = []
    for s in brand.get("socials") or []:
        if not isinstance(s, dict) or not isinstance(s.get("url"), str):
            continue
        try:
            clean_u = validate_public_url(s["url"])
        except ContextDevError:
            continue
        socials.append({"type": s.get("type"), "url": clean_u})

    accent = colors[0] if colors else "#111827"
    logo_html = ""
    if logos:
        safe_logo_url = html.escape(logos[0]["url"], quote=True)
        logo_html = f'<img src="{safe_logo_url}" alt="{html.escape(title, quote=True)} logo" height="32" style="display:block;border:0;" />'

    email_html = (
        "<!doctype html>\n"
        '<html lang="en"><body style="margin:0;padding:24px;background:#f9fafb;font-family:system-ui,sans-serif;">\n'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:8px;overflow:hidden;border:1px solid #e5e7eb;">\n'
        f'  <tr><td style="padding:20px 24px;background:{accent};color:#ffffff;">\n'
        f"    {logo_html}\n"
        f'    <h1 style="margin:12px 0 0;font-size:20px;line-height:1.3;">{html.escape(title)}</h1>\n'
        "  </td></tr>\n"
        f'  <tr><td style="padding:24px;color:#111827;font-size:15px;line-height:1.6;">\n'
        f"    <p>{html.escape(description or f'Starter email template for {title}.')}</p>\n"
        "  </td></tr>\n"
        "</table>\n</body></html>\n"
    )

    result = {
        "domain": clean_domain,
        "title": title,
        "description": description,
        "colors": colors[:8],
        "logos": logos[:6],
        "socials": socials[:8],
        "credits_used": client.ledger.total_credits,
    }

    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_html is not None:
        atomic_write_text(out_html, email_html)
    if out_md is not None:
        safe_md_title = html.escape(title.replace("\r", " ").replace("\n", " "), quote=False)
        safe_md_desc = html.escape(
            (description or "N/A").replace("\r", " ").replace("\n", " "),
            quote=False,
        )
        lines = [
            f"# Client Brand Kit: {safe_md_title} (`{clean_domain}`)",
            "",
            f"- **Credits used:** `{client.ledger.total_credits}`",
            f"- **Description:** {safe_md_desc}",
            f"- **Palette:** {', '.join(f'`{c}`' for c in colors[:8]) or 'None returned'}",
            "",
            "## Logos",
        ]
        for lg in logos[:6]:
            safe_type = html.escape(str(lg.get("type") or "logo").replace("\r", " ").replace("\n", " "), quote=False)
            safe_mode = html.escape(str(lg.get("mode") or "default").replace("\r", " ").replace("\n", " "), quote=False)
            safe_url = html.escape(lg["url"].replace("\r", "").replace("\n", ""), quote=False)
            lines.append(f"- `{safe_type}` ({safe_mode}): {safe_url}")
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return result


def _validate_browser_actions(actions: Any) -> list[dict[str, Any]]:
    if not isinstance(actions, list) or len(actions) == 0 or len(actions) > 5:
        raise ContextDevError("actions must be a JSON list of 1 to 5 browser action objects.")
    for idx, act in enumerate(actions, 1):
        if not isinstance(act, dict):
            raise ContextDevError(f"Action #{idx} must be a JSON object.")
        atype = act.get("type")
        if atype == "perform":
            instr = act.get("action")
            if not isinstance(instr, str) or not instr.strip() or len(instr) > 500:
                raise ContextDevError(f"Action #{idx} (perform) requires non-empty string 'action' (1-500 chars).")
        elif atype == "wait":
            ms = act.get("milliseconds")
            if isinstance(ms, bool) or not isinstance(ms, int) or ms < 0 or ms > 30000:
                raise ContextDevError(f"Action #{idx} (wait) requires integer 'milliseconds' (0-30000).")
        elif atype == "waitFor":
            sel = act.get("selector")
            if not isinstance(sel, str) or not sel.strip() or len(sel) > 2048:
                raise ContextDevError(f"Action #{idx} (waitFor) requires non-empty string 'selector' (1-2048 chars).")
        elif atype == "scroll":
            if "direction" in act:
                direction = act["direction"]
                if not isinstance(direction, str) or direction not in {"down", "up", "left", "right"}:
                    raise ContextDevError(f"Action #{idx} (scroll) direction must be down, up, left, or right.")
            if "amount" in act:
                amt = act["amount"]
                valid_amt = (isinstance(amt, str) and amt in {"viewport", "max"}) or (
                    not isinstance(amt, bool) and isinstance(amt, int) and 1 <= amt <= 100000
                )
                if not valid_amt:
                    raise ContextDevError(
                        f"Action #{idx} (scroll) amount must be 'viewport', 'max', or int 1-100000."
                    )
            if "maxScrolls" in act:
                ms_cnt = act["maxScrolls"]
                if isinstance(ms_cnt, bool) or not isinstance(ms_cnt, int) or ms_cnt < 1 or ms_cnt > 50:
                    raise ContextDevError(f"Action #{idx} (scroll) maxScrolls must be an integer 1-50.")
            if "selector" in act:
                ssel = act["selector"]
                if not isinstance(ssel, str) or not ssel.strip() or len(ssel) > 2000:
                    raise ContextDevError(f"Action #{idx} (scroll) selector must be a non-empty string <= 2000 chars.")
        else:
            raise ContextDevError(
                f"Action #{idx} must have type 'perform', 'scroll', 'wait', or 'waitFor'."
            )
    return actions


def run_ui_snap(
    client: ContextDevClient,
    *,
    url: str,
    out_image: str | Path,
    area: str = "viewport",
    selector: str | None = None,
    img_format: str = "png",
    actions: list[dict[str, Any]] | None = None,
    zdr: bool = False,
) -> dict[str, Any]:
    """Capture a viewport, full-page, or element screenshot via POST /v1/web/scrape (1 cr; 2 cr with actions)."""
    validate_output_paths(("--out", out_image))
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    if img_format not in ALLOWED_SHOT_FORMATS:
        raise ContextDevError(f"Invalid format {img_format!r}; choose png, jpeg, or webp.")
    if selector is not None:
        clean_sel = _reject_newlines(selector, "selector")
        if area != "viewport":
            raise ContextDevError("Use --selector without --full-page.")
        shot_area: Any = {"selector": clean_sel}
    else:
        if area not in {"viewport", "fullPage"}:
            raise ContextDevError("area must be 'viewport' or 'fullPage'.")
        shot_area = area

    body: dict[str, Any] = {
        "url": clean_url,
        "formats": {"screenshot": True},
        "screenshotParams": {"area": shot_area, "format": img_format},
    }
    if actions is not None:
        body["sharedParams"] = {"actions": _validate_browser_actions(actions)}
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        timeout_override=max(client.timeout, 90.0),
        note=f"screenshot {img_format}",
    )
    shot = resp.get("screenshot")
    if not isinstance(shot, dict) or not shot.get("success") or not isinstance(shot.get("data"), str):
        err_code = (shot or {}).get("error_code") if isinstance(shot, dict) else None
        msg = (shot or {}).get("message") if isinstance(shot, dict) else "Screenshot capture failed"
        raise ContextDevError(f"Screenshot failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    data_url = shot["data"]
    if "," not in data_url:
        raise ContextDevError("Screenshot response did not contain a valid base64 data URL.")
    header, encoded = data_url.split(",", 1)
    header_low = header.lower().strip()
    if not re.match(r"\Adata:image/(?:png|jpeg|jpg|webp);base64\Z", header_low):
        raise ContextDevError(f"Screenshot response had unexpected data URL header: {header!r}")
    if not encoded.strip():
        raise ContextDevError("Screenshot response returned empty image payload.")
    try:
        raw_bytes = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ContextDevError(f"Invalid base64 screenshot payload: {exc}") from exc
    if not raw_bytes:
        raise ContextDevError("Screenshot response decoded to zero bytes.")

    atomic_write_bytes(out_image, raw_bytes)
    return {
        "url": clean_url,
        "format": img_format,
        "area": shot_area,
        "bytes_written": len(raw_bytes),
        "out_path": str(out_image),
        "credits_used": client.ledger.total_credits,
    }


def run_asset_audit(
    client: ContextDevClient,
    *,
    url: str,
    enrich: list[str] | None = None,
    dedupe_visual: bool = False,
    zdr: bool = False,
    out_csv: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Audit page image URLs, alt text coverage, and optional dimensions/classifications (1 cr)."""
    validate_output_paths(("--out-csv", out_csv), ("--out-json", out_json))
    clean_url = validate_public_url(_reject_newlines(url, "url"))

    image_params: dict[str, Any] = {}
    if enrich:
        clean_enrich = []
        for item in enrich:
            e = _reject_newlines(item, "enrich").lower()
            if e not in ALLOWED_IMAGE_ENRICH:
                raise ContextDevError(
                    f"Invalid enrich option {item!r}; choose from {', '.join(sorted(ALLOWED_IMAGE_ENRICH))}."
                )
            if e not in clean_enrich:
                clean_enrich.append(e)
        image_params["enrich"] = clean_enrich
    if dedupe_visual:
        image_params["dedupe"] = "visual"

    body: dict[str, Any] = {"url": clean_url, "formats": {"images": True}}
    if image_params:
        body["imageParams"] = image_params
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        note="scrape images audit",
    )
    img_wrap = resp.get("images")
    if not isinstance(img_wrap, dict) or not img_wrap.get("success"):
        err_code = (img_wrap or {}).get("error_code") if isinstance(img_wrap, dict) else None
        msg = (img_wrap or {}).get("message") if isinstance(img_wrap, dict) else "Image extraction failed"
        raise ContextDevError(f"Image audit failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    raw_imgs = [x for x in (img_wrap.get("data") or []) if isinstance(x, dict)]
    images: list[dict[str, Any]] = []
    missing_alt = 0
    for img in raw_imgs:
        alt = img.get("alt")
        if not isinstance(alt, str) or not alt.strip():
            missing_alt += 1
        dims = img.get("dimensions") if isinstance(img.get("dimensions"), dict) else {}
        images.append(
            {
                "url": img.get("url") or "",
                "alt": alt or "",
                "width": dims.get("width") or img.get("width"),
                "height": dims.get("height") or img.get("height"),
                "classification": img.get("classification") or "",
            }
        )

    if out_csv is not None:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["url", "alt", "width", "height", "classification"])
        writer.writeheader()
        for row in images:
            writer.writerow({k: _safe_csv_cell(v) for k, v in row.items()})
        atomic_write_text(out_csv, buf.getvalue())

    result = {
        "url": clean_url,
        "images_found": len(images),
        "missing_alt_count": missing_alt,
        "credits_used": client.ledger.total_credits,
        "images": images,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_link_audit(
    client: ContextDevClient,
    *,
    url: str,
    zdr: bool = False,
    out_csv: str | Path | None = None,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Extract and categorize internal vs. external links via the prebuilt `links` parser (1 cr)."""
    validate_output_paths(("--out-csv", out_csv), ("--out-md", out_md))
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    base_host = (urllib.parse.urlsplit(clean_url).hostname or "").lower()

    body: dict[str, Any] = {
        "url": clean_url,
        "formats": {"parse": True},
        "parseParams": {"type": "prebuilt", "parser": "links"},
    }
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        note="prebuilt links audit",
    )
    parsed = resp.get("parsed")
    if not isinstance(parsed, dict) or not parsed.get("success") or not isinstance(parsed.get("data"), dict):
        err_code = (parsed or {}).get("error_code") if isinstance(parsed, dict) else None
        msg = (parsed or {}).get("message") if isinstance(parsed, dict) else "Links extraction failed"
        raise ContextDevError(f"Links audit failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    raw_links = [x for x in (parsed["data"].get("links") or []) if isinstance(x, dict)]
    links: list[dict[str, Any]] = []
    internal_count = 0
    external_count = 0
    unlabeled_count = 0
    for item in raw_links:
        href = str(item.get("url") or "")
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            unlabeled_count += 1
            clean_text = ""
        else:
            clean_text = text.strip()
        lhost = (urllib.parse.urlsplit(href).hostname or "").lower()
        scope = "internal" if (lhost == base_host or lhost.endswith("." + base_host)) else "external"
        if scope == "internal":
            internal_count += 1
        else:
            external_count += 1
        links.append({"scope": scope, "text": clean_text, "url": href})

    if out_csv is not None:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["scope", "text", "url"])
        writer.writeheader()
        for row in links:
            writer.writerow({k: _safe_csv_cell(v) for k, v in row.items()})
        atomic_write_text(out_csv, buf.getvalue())

    if out_md is not None:
        lines = [
            f"# Link Audit: {clean_url}",
            "",
            f"- **Total links:** {len(links)} | **Internal:** {internal_count} | **External:** {external_count} | **Unlabeled:** {unlabeled_count} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for row in links[:50]:
            label = row["text"] or "(no label)"
            lines.append(f"- `[{row['scope']}]` {label} -> {row['url']}")
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return {
        "url": clean_url,
        "links_found": len(links),
        "internal_count": internal_count,
        "external_count": external_count,
        "unlabeled_count": unlabeled_count,
        "credits_used": client.ledger.total_credits,
        "links": links,
    }
