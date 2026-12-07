"""Suite 1: Dev & Engineering Power Tools for Context.dev.

Tools:
1. quick-read      — Keyless r.context.dev reader & s.context.dev search (0 credits!)
2. docs-mirror     — Map + Crawl any docs site into local Markdown + SHA-256 MANIFEST.json
3. changelog-watch — Create/list/delete Context.dev Managed Page Monitors & verify HMAC webhooks
4. parse-doc       — Upload local PDF/DOCX/XLSX/scanned docs to /v1/parse (+OCR, page numbers, ZDR)
5. batch-scrape    — Submit async URL lists to /v1/batch/submit, poll, and export NDJSON
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any

from .client import (
    ContextDevClient,
    ContextDevError,
    safe_slug,
    validate_public_url,
    verify_webhook_signature,
)


def _atomic_write_text(dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".ctx-tmp-", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, dest)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def run_quick_read(
    client: ContextDevClient,
    *,
    mode: str,
    target: str,
    return_format: str = "markdown",
    as_json: bool = False,
    sites: list[str] | None = None,
    num: int | None = None,
    keyless: bool = True,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    """Read a page via r.context.dev or search via s.context.dev (0 credits keyless)."""
    payload, receipt = client.shortcut_get(
        mode,
        target,
        return_format=return_format,
        as_json=as_json,
        sites=sites,
        num=num,
        keyless=keyless,
    )
    output_text = json.dumps(payload, indent=2) if isinstance(payload, dict) else str(payload)
    if out_path is not None:
        _atomic_write_text(Path(out_path), output_text)
    return {
        "mode": mode,
        "target": target,
        "keyless": keyless,
        "chars": len(output_text),
        "credits_used": receipt.credits_used,
        "content": payload,
    }


def _safe_child_path(root: Path, filename: str) -> Path:
    root_resolved = root.resolve()
    candidate = (root_resolved / filename).resolve()
    if root_resolved != candidate and root_resolved not in candidate.parents:
        raise ContextDevError(f"Refusing path outside output directory: {filename!r}")
    return candidate


def run_docs_mirror(
    client: ContextDevClient,
    *,
    start_url: str,
    out_dir: str | Path,
    max_pages: int = 10,
    max_depth: int = 2,
    url_regex: str | None = None,
    include_map: bool = True,
    zdr: bool = False,
) -> dict[str, Any]:
    """Map and crawl a docs site into clean local Markdown + SHA-256 MANIFEST.json."""
    clean_url = validate_public_url(start_url)
    if max_pages < 1 or max_pages > 500:
        raise ContextDevError("max_pages must be between 1 and 500 (use batch-scrape for >500).")
    if max_depth < 0 or max_depth > 10:
        raise ContextDevError("max_depth must be between 0 and 10.")

    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    mapped_urls: list[dict[str, Any]] = []
    if include_map:
        domain = urllib.parse.urlsplit(clean_url).netloc
        map_q: dict[str, Any] = {"domain": domain, "maxLinks": min(max_pages * 3, 200)}
        if url_regex:
            map_q["urlRegex"] = url_regex
        if zdr:
            map_q["zdr"] = "enabled"
        map_resp = client.request_json(
            "GET",
            "/web/urls",
            query=map_q,
            expect_zdr=zdr,
            note=f"map {domain}",
        )
        mapped_urls = map_resp.get("urls") or []

    crawl_body: dict[str, Any] = {
        "url": clean_url,
        "maxPages": max_pages,
        "maxDepth": max_depth,
        "useMainContentOnly": True,
    }
    if url_regex:
        crawl_body["urlRegex"] = url_regex
    if zdr:
        crawl_body["zdr"] = "enabled"

    crawl_resp = client.request_json(
        "POST",
        "/web/crawl",
        json_body=crawl_body,
        expect_zdr=zdr,
        note=f"crawl maxPages={max_pages}",
    )

    pages = crawl_resp.get("results") or crawl_resp.get("pages") or crawl_resp.get("data") or []
    written: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            continue
        meta = page.get("metadata") if isinstance(page.get("metadata"), dict) else {}
        if meta.get("success") is False:
            continue
        page_url = str(meta.get("url") or page.get("url") or f"{clean_url}#{idx}")
        md_obj = page.get("markdown")
        if isinstance(md_obj, dict):
            markdown = md_obj.get("data") or ""
        else:
            markdown = str(md_obj or page.get("content") or "")
        if not markdown.strip():
            continue

        parsed = urllib.parse.urlsplit(page_url)
        stem = safe_slug(parsed.path.strip("/") or "index", fallback=f"page-{idx}")
        fname = f"{idx:03d}-{stem}.md"
        while fname in used_names:
            fname = f"{idx:03d}-{stem}-{len(used_names)}.md"
        used_names.add(fname)

        dest = _safe_child_path(out_root, fname)
        title = meta.get("title") or page.get("title") or page_url
        doc = f"---\nsource_url: {page_url}\ntitle: {json.dumps(str(title))}\n---\n\n{markdown.strip()}\n"
        _atomic_write_text(dest, doc)
        sha256 = hashlib.sha256(doc.encode("utf-8")).hexdigest()
        written.append(
            {
                "file": fname,
                "source_url": page_url,
                "title": str(title),
                "bytes": len(doc.encode("utf-8")),
                "sha256": sha256,
            }
        )

    manifest = {
        "start_url": clean_url,
        "mapped_url_count": len(mapped_urls),
        "pages_saved": len(written),
        "credits_used": client.ledger.total_credits,
        "files": written,
    }
    _atomic_write_text(
        _safe_child_path(out_root, "MANIFEST.json"),
        json.dumps(manifest, indent=2) + "\n",
    )
    return manifest


def _resolve_webhook_signing_key(
    *,
    secret_file: str | Path | None = None,
    direct_secret: str | None = None,
) -> str:
    if secret_file is not None:
        path = Path(secret_file).expanduser()
        if not path.is_file():
            raise ContextDevError(f"Webhook secret file not found: {path}")
        val = path.read_text(encoding="utf-8").strip()
        if val:
            return val
        raise ContextDevError(f"Webhook secret file is empty: {path}")
    env_val = os.environ.get("CONTEXT_WEBHOOK_SECRET", "").strip()
    if env_val:
        return env_val
    if direct_secret and direct_secret.strip():
        return direct_secret.strip()
    raise ContextDevError(
        "verify-webhook requires CONTEXT_WEBHOOK_SECRET in the environment, --secret-file, or --secret."
    )


def run_changelog_watch(
    client: ContextDevClient,
    *,
    action: str,
    url: str | None = None,
    name: str | None = None,
    instructions: str | None = None,
    webhook_url: str | None = None,
    include_selectors: list[str] | None = None,
    exclude_selectors: list[str] | None = None,
    frequency_days: int = 1,
    monitor_id: str | None = None,
    dry_run: bool = False,
    raw_body_file: str | Path | None = None,
    signature_header: str | None = None,
    webhook_secret: str | None = None,
    webhook_secret_file: str | Path | None = None,
) -> dict[str, Any]:
    """Create, list, delete, or verify webhooks for Context.dev Managed Page Monitors."""
    if action == "verify-webhook":
        if not raw_body_file or not signature_header:
            raise ContextDevError("verify-webhook requires --body-file and --signature.")
        signing_key = _resolve_webhook_signing_key(
            secret_file=webhook_secret_file,
            direct_secret=webhook_secret,
        )
        raw = Path(raw_body_file).read_bytes()
        valid = verify_webhook_signature(raw, signature_header, signing_key)
        return {"action": "verify-webhook", "valid": valid, "credits_used": 0}

    if action == "list":
        resp = client.request_json("GET", "/monitors", note="list monitors (0 cr)")
        monitors = resp.get("data") or []
        return {
            "action": "list",
            "count": len(monitors),
            "monitors": [
                {
                    "id": m.get("id"),
                    "name": m.get("name"),
                    "status": m.get("status"),
                    "target_type": (m.get("target") or {}).get("type"),
                    "next_run_at": m.get("next_run_at"),
                }
                for m in monitors
            ],
            "credits_used": client.ledger.total_credits,
        }

    if action == "delete":
        if not monitor_id:
            raise ContextDevError("delete requires --monitor-id")
        if dry_run:
            return {
                "action": "delete",
                "dry_run": True,
                "monitor_id": monitor_id,
                "deleted": False,
                "credits_used": 0,
            }
        safe_id = urllib.parse.quote(monitor_id.strip(), safe="")
        client.request_json("DELETE", f"/monitors/{safe_id}", note=f"delete monitor {safe_id}")
        return {"action": "delete", "monitor_id": monitor_id, "deleted": True, "credits_used": 0}

    if action == "create":
        if not url:
            raise ContextDevError("create requires --url")
        clean_url = validate_public_url(url)
        if frequency_days < 1 or frequency_days > 30:
            raise ContextDevError("frequency_days must be between 1 and 30.")

        target: dict[str, Any] = {"type": "page", "url": clean_url}
        if instructions:
            target["instructions"] = instructions
        if include_selectors:
            target["include_selectors"] = include_selectors
        if exclude_selectors:
            target["exclude_selectors"] = exclude_selectors

        payload: dict[str, Any] = {
            "name": name or f"Watch {urllib.parse.urlsplit(clean_url).netloc}",
            "target": target,
            "schedule": {"type": "interval", "frequency": frequency_days, "unit": "days"},
        }
        if webhook_url:
            payload["webhook"] = {"url": validate_public_url(webhook_url), "retry": {}}

        if dry_run:
            return {"action": "create", "dry_run": True, "payload": payload, "credits_used": 0}

        resp = client.request_json("POST", "/monitors", json_body=payload, note="create page monitor")
        return {
            "action": "create",
            "id": resp.get("id"),
            "status": resp.get("status"),
            "initial_run_id": resp.get("initial_run_id"),
            "next_run_at": resp.get("next_run_at"),
            "has_webhook_secret": bool((resp.get("webhook") or {}).get("secret")),
            "credits_used": client.ledger.total_credits,
            "note": "Initial baseline run executes asynchronously (1 credit per completed page run).",
        }

    raise ContextDevError(f"Unsupported changelog-watch action: {action!r}")


def run_parse_doc(
    client: ContextDevClient,
    *,
    file_path: str | Path,
    ocr: bool = False,
    start_page: int | None = None,
    end_page: int | None = None,
    numbered_pages: bool = True,
    zdr: bool = False,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    """Upload a local PDF/DOCX/XLSX/PPTX/image file to /v1/parse and save clean Markdown."""
    resp = client.parse_file_bytes(
        file_path,
        ocr=ocr,
        start_page=start_page,
        end_page=end_page,
        numbered_pages=numbered_pages,
        zdr=zdr,
    )
    markdown = str(resp.get("markdown") or "")
    if out_path is not None:
        _atomic_write_text(Path(out_path), markdown)
    return {
        "file": Path(file_path).name,
        "ocr": ocr,
        "numbered_pages": numbered_pages,
        "zdr": zdr,
        "chars": len(markdown),
        "credits_used": client.ledger.total_credits,
        "markdown": markdown,
    }


def run_batch_scrape(
    client: ContextDevClient,
    *,
    urls: list[str],
    out_path: str | Path,
    idempotency_key: str | None = None,
    poll: bool = True,
    poll_interval_seconds: float = 3.0,
    max_wait_seconds: float = 120.0,
) -> dict[str, Any]:
    """Submit a list of URLs to /v1/batch/submit, optionally poll, and atomically export NDJSON."""
    clean_urls = [validate_public_url(u) for u in urls if u.strip()]
    if not clean_urls:
        raise ContextDevError("Provide at least one valid http(s) URL.")
    if len(clean_urls) > 100_000:
        raise ContextDevError("Context.dev batches accept at most 100,000 URLs per job.")

    items = [{"url": u, "itemId": f"item-{i:04d}"} for i, u in enumerate(clean_urls, 1)]
    body = {
        "input": {
            "mode": "scrape",
            "data": {
                "formats": {"markdown": True},
                "urls": items,
            },
        }
    }
    headers: dict[str, str] = {}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    submit = client.request_json(
        "POST",
        "/batch/submit",
        json_body=body,
        extra_headers=headers,
        note=f"batch submit ({len(clean_urls)} urls)",
    )
    batch_id = str(submit.get("id") or "")
    if not batch_id:
        raise ContextDevError("Batch submission did not return a batch id.")

    status = str(submit.get("status") or "pending")
    detail = submit

    if status in {"failed", "cancelled"}:
        failure = detail.get("failure") if isinstance(detail, dict) else None
        raise ContextDevError(
            f"Batch {batch_id} immediately returned status {status!r} ({failure}). Output file was not modified.",
            error_code=f"BATCH_{status.upper()}",
        )

    if not poll:
        return {
            "batch_id": batch_id,
            "status": status,
            "submitted_urls": len(clean_urls),
            "records_saved": 0,
            "out_written": False,
            "credits": detail.get("credits") or {},
        }

    deadline = time.monotonic() + max_wait_seconds
    while status not in {"completed", "failed", "cancelled"}:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ContextDevError(
                f"Batch {batch_id} did not finish within {max_wait_seconds:.0f}s (last status: {status}). "
                "Existing output file was left untouched.",
                error_code="BATCH_TIMEOUT",
            )
        time.sleep(min(max(0.05, poll_interval_seconds), remaining))
        if time.monotonic() >= deadline:
            raise ContextDevError(
                f"Batch {batch_id} did not finish within {max_wait_seconds:.0f}s (last status: {status}). "
                "Existing output file was left untouched.",
                error_code="BATCH_TIMEOUT",
            )
        detail = client.request_json(
            "GET",
            f"/batch/{urllib.parse.quote(batch_id, safe='')}",
            note="poll batch (0 cr)",
        )
        if time.monotonic() >= deadline:
            raise ContextDevError(
                f"Batch {batch_id} did not finish within {max_wait_seconds:.2f}s (last status: {status}). "
                "Existing output file was left untouched.",
                error_code="BATCH_TIMEOUT",
            )
        status = str(detail.get("status") or status)

    if status != "completed":
        failure = detail.get("failure") if isinstance(detail, dict) else None
        raise ContextDevError(
            f"Batch {batch_id} ended with status {status!r} ({failure}). Output file was not modified.",
            error_code=f"BATCH_{status.upper()}",
        )

    records: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        q: dict[str, Any] = {"limit": 100}
        if cursor:
            q["cursor"] = cursor
        page = client.request_json(
            "GET",
            f"/batch/{urllib.parse.quote(batch_id, safe='')}/results",
            query=q,
            note="fetch batch results (0 cr)",
        )
        batch_items = page.get("data") or page.get("results") or []
        if isinstance(batch_items, list):
            records.extend(batch_items)
        if not page.get("has_more") or not page.get("next_cursor"):
            break
        cursor = str(page["next_cursor"])

    ndjson_text = "".join(json.dumps(rec, ensure_ascii=False) + "\n" for rec in records)
    dest = Path(out_path)
    _atomic_write_text(dest, ndjson_text)

    credits_info = detail.get("credits") if isinstance(detail, dict) else {}
    return {
        "batch_id": batch_id,
        "status": status,
        "submitted_urls": len(clean_urls),
        "records_saved": len(records),
        "out_written": True,
        "credits": credits_info or {},
        "out_path": str(dest),
    }
