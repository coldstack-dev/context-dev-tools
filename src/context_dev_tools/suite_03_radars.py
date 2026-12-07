"""Suite 3: Automated Zero-Server Radars & Watchdogs for Context.dev.

Tools:
11. pricing-watch  - Semantic Managed Page or Extract Monitor for pricing/feature pages
12. sitemap-watch  - Managed Sitemap Monitor catching new/removed URLs by path pattern
13. search-watch   - Managed Search Monitor alerting only on new web coverage
14. careers-watch  - Auto-discover a company's careers URL via Brand API and monitor hiring signals
15. tos-watch      - Semantic Managed Page Monitor tuned for Terms-of-Service & Privacy Policy diffs
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

from .client import ContextDevClient, ContextDevError, validate_public_url

_DOMAIN_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)

DEFAULT_PRICING_INSTRUCTIONS = (
    "Report changes to plan prices, billing tiers, usage limits, free-tier quotas, "
    "or major feature packaging. Ignore copyright years, typos, and layout tweaks."
)
DEFAULT_CAREERS_INSTRUCTIONS = (
    "Report newly added engineering, AI, or product roles and new office locations. "
    "Ignore minor wording edits or layout changes."
)
DEFAULT_TOS_INSTRUCTIONS = (
    "Report substantive changes to data retention, AI training rights, privacy disclosures, "
    "arbitration clauses, liability caps, or billing terms. Ignore formatting and typo fixes."
)


def _validate_frequency(frequency_days: int) -> None:
    if frequency_days < 1 or frequency_days > 30:
        raise ContextDevError("frequency_days must be between 1 and 30.")


def _attach_webhook(payload: dict[str, Any], webhook_url: str | None) -> None:
    if webhook_url:
        payload["webhook"] = {"url": validate_public_url(webhook_url), "retry": {}}


def _create_monitor(
    client: ContextDevClient,
    *,
    tool_label: str,
    payload: dict[str, Any],
    dry_run: bool,
) -> dict[str, Any]:
    if dry_run:
        return {"tool": tool_label, "dry_run": True, "payload": payload, "credits_used": 0}
    resp = client.request_json("POST", "/monitors", json_body=payload, note=f"create {tool_label}")
    return {
        "tool": tool_label,
        "id": resp.get("id"),
        "name": resp.get("name"),
        "status": resp.get("status"),
        "target_type": (resp.get("target") or {}).get("type"),
        "initial_run_id": resp.get("initial_run_id"),
        "next_run_at": resp.get("next_run_at"),
        "has_webhook_secret": bool((resp.get("webhook") or {}).get("secret")),
        "credits_used": client.ledger.total_credits,
    }


def run_pricing_watch(
    client: ContextDevClient,
    *,
    url: str,
    mode: str = "page",
    name: str | None = None,
    instructions: str | None = None,
    frequency_days: int = 7,
    max_pages: int = 10,
    max_depth: int = 1,
    webhook_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a Managed Page (1 cr/run) or Extract (10 cr/run) Monitor for pricing pages."""
    clean_url = validate_public_url(url)
    _validate_frequency(frequency_days)
    if mode not in {"page", "extract"}:
        raise ContextDevError("mode must be 'page' or 'extract'.")

    inst = (instructions or DEFAULT_PRICING_INSTRUCTIONS).strip()
    if mode == "page":
        target: dict[str, Any] = {"type": "page", "url": clean_url, "instructions": inst}
    else:
        if max_pages < 1 or max_pages > 50:
            raise ContextDevError("max_pages for extract monitors must be between 1 and 50.")
        if max_depth < 0 or max_depth > 10:
            raise ContextDevError("max_depth for extract monitors must be between 0 and 10.")
        target = {
            "type": "extract",
            "url": clean_url,
            "instructions": inst,
            "max_pages": max_pages,
            "max_depth": max_depth,
        }

    host = urllib.parse.urlsplit(clean_url).netloc
    payload: dict[str, Any] = {
        "name": name or f"Pricing Watch: {host}",
        "target": target,
        "schedule": {"type": "interval", "frequency": frequency_days, "unit": "days"},
    }
    _attach_webhook(payload, webhook_url)
    return _create_monitor(client, tool_label="pricing-watch", payload=payload, dry_run=dry_run)


def run_sitemap_watch(
    client: ContextDevClient,
    *,
    url: str,
    name: str | None = None,
    include: list[str] | None = None,
    exclude: list[str] | None = None,
    max_urls: int = 5000,
    frequency_days: int = 1,
    webhook_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a Managed Sitemap Monitor (1 cr/run) watching for added/removed URLs."""
    clean_url = validate_public_url(url)
    _validate_frequency(frequency_days)
    if max_urls < 1 or max_urls > 10000:
        raise ContextDevError("max_urls must be between 1 and 10000.")

    target: dict[str, Any] = {"type": "sitemap", "url": clean_url, "max_urls": max_urls}
    if include:
        if len(include) > 50:
            raise ContextDevError("At most 50 include patterns are supported.")
        target["include"] = include
    if exclude:
        if len(exclude) > 50:
            raise ContextDevError("At most 50 exclude patterns are supported.")
        target["exclude"] = exclude

    host = urllib.parse.urlsplit(clean_url).netloc
    payload: dict[str, Any] = {
        "name": name or f"Sitemap Watch: {host}",
        "target": target,
        "schedule": {"type": "interval", "frequency": frequency_days, "unit": "days"},
    }
    _attach_webhook(payload, webhook_url)
    return _create_monitor(client, tool_label="sitemap-watch", payload=payload, dry_run=dry_run)


def run_search_watch(
    client: ContextDevClient,
    *,
    query: str,
    name: str | None = None,
    instructions: str | None = None,
    exact: bool = False,
    confidence_threshold: float | None = None,
    frequency_days: int = 3,
    webhook_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a Managed Search Monitor (2 cr/run) reporting only newly discovered web results."""
    clean_query = query.strip()
    if not clean_query or len(clean_query) > 500:
        raise ContextDevError("query must be between 1 and 500 characters.")
    _validate_frequency(frequency_days)
    if exact and instructions:
        raise ContextDevError("Exact search monitors cannot also pass --instructions.")
    if confidence_threshold is not None and not (0.0 <= confidence_threshold <= 1.0):
        raise ContextDevError("confidence_threshold must be between 0.0 and 1.0.")

    target: dict[str, Any] = {"type": "search", "query": clean_query}
    if instructions:
        target["instructions"] = instructions.strip()

    payload: dict[str, Any] = {
        "name": name or f"Search Watch: {clean_query[:48]}",
        "target": target,
        "schedule": {"type": "interval", "frequency": frequency_days, "unit": "days"},
    }
    if exact:
        payload["change_detection"] = {"type": "exact"}
    elif confidence_threshold is not None:
        payload["change_detection"] = {"type": "semantic", "confidence_threshold": confidence_threshold}

    _attach_webhook(payload, webhook_url)
    return _create_monitor(client, tool_label="search-watch", payload=payload, dry_run=dry_run)


def run_careers_watch(
    client: ContextDevClient,
    *,
    domain: str,
    name: str | None = None,
    instructions: str | None = None,
    frequency_days: int = 7,
    webhook_url: str | None = None,
    create_monitor: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Discover a company's careers URL via /v1/brand/retrieve (10 cr) and optionally watch it."""
    if any(ch in domain for ch in ("\r", "\n")):
        raise ContextDevError(f"Expected a single-line domain such as 'stripe.com', got: {domain!r}")
    raw = domain.strip(" ").lower()
    if "://" in raw:
        parsed = urllib.parse.urlsplit(validate_public_url(raw))
        clean_domain = (parsed.hostname or "").lower()
    else:
        if any(ch in raw for ch in ("@", " ", "/", "?", "#")):
            raise ContextDevError(f"Expected a bare domain such as 'stripe.com', got: {domain!r}")
        clean_domain = raw
    if not _DOMAIN_RE.match(clean_domain) or len(clean_domain) > 253:
        raise ContextDevError(f"Expected a valid domain such as 'stripe.com', got: {domain!r}")
    _validate_frequency(frequency_days)
    if webhook_url:
        validate_public_url(webhook_url)

    if dry_run:
        preview_monitor: dict[str, Any] = {
            "name": name or f"Careers Watch: {clean_domain}",
            "target": {
                "type": "page",
                "url": f"https://{clean_domain}/careers (resolved from Brand API links.careers)",
                "instructions": (instructions or DEFAULT_CAREERS_INSTRUCTIONS).strip(),
            },
            "schedule": {"type": "interval", "frequency": frequency_days, "unit": "days"},
        }
        _attach_webhook(preview_monitor, webhook_url)
        return {
            "tool": "careers-watch",
            "dry_run": True,
            "domain": clean_domain,
            "brand_lookup_payload": {"type": "by_domain", "domain": clean_domain},
            "monitor_preview": preview_monitor if create_monitor else None,
            "credits_used": 0,
        }

    brand_resp = client.request_json(
        "POST",
        "/brand/retrieve",
        json_body={"type": "by_domain", "domain": clean_domain},
        note=f"brand lookup {clean_domain}",
    )
    brand = brand_resp.get("brand") if isinstance(brand_resp, dict) else None
    if not isinstance(brand, dict):
        raise ContextDevError(f"No brand profile returned for {clean_domain!r}.")

    links = brand.get("links") if isinstance(brand.get("links"), dict) else {}
    careers_url = links.get("careers")
    result: dict[str, Any] = {
        "domain": clean_domain,
        "company": brand.get("title") or clean_domain,
        "employees": brand.get("employees"),
        "careers_url": careers_url,
        "pricing_url": links.get("pricing"),
        "blog_url": links.get("blog"),
        "credits_used": client.ledger.total_credits,
    }

    if not careers_url or not create_monitor:
        result["monitor"] = None
        return result

    clean_careers = validate_public_url(str(careers_url))
    payload: dict[str, Any] = {
        "name": name or f"Careers Watch: {brand.get('title') or clean_domain}",
        "target": {
            "type": "page",
            "url": clean_careers,
            "instructions": (instructions or DEFAULT_CAREERS_INSTRUCTIONS).strip(),
        },
        "schedule": {"type": "interval", "frequency": frequency_days, "unit": "days"},
    }
    _attach_webhook(payload, webhook_url)
    result["monitor"] = _create_monitor(client, tool_label="careers-watch", payload=payload, dry_run=False)
    result["credits_used"] = client.ledger.total_credits
    return result


def run_tos_watch(
    client: ContextDevClient,
    *,
    url: str,
    name: str | None = None,
    instructions: str | None = None,
    frequency_days: int = 7,
    webhook_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a Managed Page Monitor (1 cr/run) pre-tuned for Terms-of-Service & Privacy Policy diffs."""
    clean_url = validate_public_url(url)
    _validate_frequency(frequency_days)
    host = urllib.parse.urlsplit(clean_url).netloc
    payload: dict[str, Any] = {
        "name": name or f"ToS Watch: {host}",
        "target": {
            "type": "page",
            "url": clean_url,
            "instructions": (instructions or DEFAULT_TOS_INSTRUCTIONS).strip(),
        },
        "schedule": {"type": "interval", "frequency": frequency_days, "unit": "days"},
    }
    _attach_webhook(payload, webhook_url)
    return _create_monitor(client, tool_label="tos-watch", payload=payload, dry_run=dry_run)
