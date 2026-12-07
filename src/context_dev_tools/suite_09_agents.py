"""Suite 9: Coding Agents, MCP & Zero-Bloat AI Workflows for Context.dev.

Tools:
41. mcp-config      - Generate keyless https://mcp.context.dev/mcp configs for Claude/Cursor/Codex/VS Code/Windsurf (0 cr)
42. highlights-save - Extract focused Highlights passages & measure exact char/token savings vs. full Markdown (2 cr)
43. profile-reader  - List Browser Profiles (0 cr) & scrape authenticated portals via sharedParams.profile (dry-run 0 cr)
44. kb-sync         - Incrementally sync web docs into local Markdown + SHA-256 SYNC_MANIFEST.json (1 cr/new page)
45. fallback-read   - Self-healing fallback ladder: r.context.dev (0 cr) -> keyless /web/scrape (0 cr) -> keyed scrape (1-2 cr)
"""

from __future__ import annotations

import hashlib
import json
import os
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

ALLOWED_MCP_CLIENTS = {"claude-code", "cursor", "codex", "vscode", "windsurf", "all"}
_PROFILE_ID_RE = re.compile(r"\Aprof_[A-Za-z0-9_-]{4,100}\Z")
MCP_ENDPOINT = "https://mcp.context.dev/mcp"


def _reject_newlines(val: str, field_name: str) -> str:
    if any(ch in val for ch in ("\r", "\n")):
        raise ContextDevError(f"{field_name} must be a single line without CR/LF characters.")
    cleaned = val.strip(" ")
    if not cleaned:
        raise ContextDevError(f"{field_name} must not be empty.")
    return cleaned


def run_mcp_config(
    client: ContextDevClient | None,
    *,
    target_client: str = "all",
    verify_keyless: bool = False,
    verify_url: str = "https://docs.context.dev/quickstart",
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Generate keyless Context.dev MCP config snippets (0 cr) and optionally verify keyless /web/scrape (0 cr)."""
    validate_output_paths(("--out-json", out_json))
    t = _reject_newlines(target_client, "client").lower()
    if t not in ALLOWED_MCP_CLIENTS:
        raise ContextDevError(f"Invalid client {target_client!r}; choose from {', '.join(sorted(ALLOWED_MCP_CLIENTS))}.")

    clean_verify_url = validate_public_url(_reject_newlines(verify_url, "verify_url"))

    all_configs: dict[str, Any] = {
        "claude-code": {
            "command": f"claude mcp add --transport http context {MCP_ENDPOINT}",
            "json": {"mcpServers": {"context": {"type": "http", "url": MCP_ENDPOINT}}},
        },
        "cursor": {
            "path": "~/.cursor/mcp.json",
            "json": {"mcpServers": {"context": {"url": MCP_ENDPOINT}}},
        },
        "codex": {
            "command": f"codex mcp add context --url {MCP_ENDPOINT}",
            "toml": f'[mcp_servers.context]\nurl = "{MCP_ENDPOINT}"\n',
        },
        "vscode": {
            "path": ".vscode/mcp.json",
            "json": {"servers": {"context": {"type": "http", "url": MCP_ENDPOINT}}},
        },
        "windsurf": {
            "path": "~/.codeium/windsurf/mcp_config.json",
            "json": {"mcpServers": {"context": {"serverUrl": MCP_ENDPOINT}}},
        },
    }
    selected = all_configs if t == "all" else {t: all_configs[t]}

    verification: dict[str, Any] | None = None
    if verify_keyless:
        if client is None:
            raise ContextDevError("HTTP client required for --verify-keyless.")
        keyless_client = ContextDevClient(
            api_key=None,
            api_base=client.api_base,
            delay_seconds=client.delay_seconds,
            timeout=client.timeout,
            tool_name="mcp-config",
        )
        resp = keyless_client.request_json(
            "POST",
            "/web/scrape",
            json_body={"url": clean_verify_url, "formats": {"markdown": True}},
            send_auth=False,
            note="keyless /web/scrape verify (0 cr)",
        )
        md = (resp.get("markdown") or {}) if isinstance(resp, dict) else {}
        verification = {
            "url": clean_verify_url,
            "success": bool(md.get("success")),
            "markdown_chars": len(str(md.get("data") or "")),
            "credits_used": keyless_client.ledger.total_credits,
        }
        client.ledger.calls.extend(keyless_client.ledger.calls)

    result: dict[str, Any] = {
        "mcp_endpoint": MCP_ENDPOINT,
        "client": t,
        "keyless_tools": ["web-search", "web-scrape"],
        "credits_used": client.ledger.total_credits if client is not None else 0,
        "configs": selected,
    }
    if verification is not None:
        result["keyless_verification"] = verification

    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_highlights_save(
    client: ContextDevClient,
    *,
    url: str,
    query: str,
    max_chars: int = 2000,
    compare_markdown: bool = True,
    zdr: bool = False,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull focused Highlights passages and measure exact context-window savings vs. full Markdown (2 cr)."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    clean_q = _reject_newlines(query, "query")
    if len(clean_q) > 2000:
        raise ContextDevError("query must be <= 2,000 characters.")
    if max_chars < 100 or max_chars > 20000:
        raise ContextDevError("max_chars must be between 100 and 20,000.")

    formats: dict[str, bool] = {"highlights": True}
    if compare_markdown:
        formats["markdown"] = True

    body: dict[str, Any] = {
        "url": clean_url,
        "formats": formats,
        "highlightsParams": {"query": clean_q, "maxCharacters": max_chars},
    }
    if zdr:
        body["zdr"] = "enabled"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        note="highlights token-saver",
    )
    hwrap = resp.get("highlights") if isinstance(resp, dict) else None
    if not isinstance(hwrap, dict) or not hwrap.get("success"):
        err_code = (hwrap or {}).get("error_code") if isinstance(hwrap, dict) else None
        msg = (hwrap or {}).get("message") if isinstance(hwrap, dict) else "Highlights extraction failed"
        raise ContextDevError(f"Highlights failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    passages = [str(p) for p in (hwrap.get("data") or []) if isinstance(p, str)]
    hl_text = "\n\n".join(passages)
    hl_chars = len(hl_text)

    md_chars: int | None = None
    savings_pct: float | None = None
    if compare_markdown:
        mwrap = resp.get("markdown") if isinstance(resp, dict) else None
        if isinstance(mwrap, dict) and mwrap.get("success") and isinstance(mwrap.get("data"), str):
            md_chars = len(mwrap["data"])
            if md_chars > 0:
                savings_pct = round(max(0.0, (1.0 - (hl_chars / md_chars)) * 100.0), 1)

    result = {
        "url": clean_url,
        "query": clean_q,
        "passages_count": len(passages),
        "highlights_chars": hl_chars,
        "full_markdown_chars": md_chars,
        "estimated_char_savings_pct": savings_pct,
        "credits_used": client.ledger.total_credits,
        "passages": passages,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Focused Highlights: {clean_url}",
            "",
            f"- **Query:** {clean_q}",
            f"- **Highlights chars:** {hl_chars} | **Full Markdown chars:** {md_chars if md_chars is not None else 'N/A'} | **Savings:** {f'{savings_pct}%' if savings_pct is not None else 'N/A'} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for p in passages:
            lines.append(p)
            lines.append("")
        atomic_write_text(out_md, "\n".join(lines))
    return result


def run_profile_reader(
    client: ContextDevClient | None,
    *,
    action: str,
    url: str | None = None,
    profile_id: str | None = None,
    create_new_profile: bool = False,
    dry_run: bool = False,
    zdr: bool = False,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """List saved Browser Profiles (0 cr) or scrape an authenticated page via sharedParams.profile."""
    validate_output_paths(("--out-md", out_md))
    if action not in {"list", "scrape"}:
        raise ContextDevError("action must be 'list' or 'scrape'.")

    if action == "list":
        if url or profile_id or create_new_profile or dry_run or zdr or out_md is not None:
            raise ContextDevError("list action does not accept scrape or profile-creation flags.")
        if client is None:
            raise ContextDevError("API client required for list action.")
        resp = client.request_json("GET", "/org/browser/profiles", note="list browser profiles (0 cr)")
        profiles = resp.get("profiles") or resp.get("data") or []
        return {
            "profiles_count": len(profiles) if isinstance(profiles, list) else 0,
            "profiles": profiles,
            "credits_used": client.ledger.total_credits,
        }

    # action == "scrape"
    if not url:
        raise ContextDevError("scrape action requires --url.")
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    if bool(profile_id) == bool(create_new_profile):
        raise ContextDevError("Provide exactly one of --profile-id prof_... or --new-profile.")

    profile_spec: dict[str, Any]
    if create_new_profile:
        profile_spec = {"type": "new"}
    else:
        pid = _reject_newlines(str(profile_id), "profile_id")
        if not _PROFILE_ID_RE.match(pid):
            raise ContextDevError(f"Invalid profile_id (expected prof_...): {profile_id!r}")
        profile_spec = {"type": "existing", "id": pid}

    body: dict[str, Any] = {
        "url": clean_url,
        "formats": {"markdown": True},
        "sharedParams": {"profile": profile_spec},
    }
    if zdr:
        body["zdr"] = "enabled"

    if dry_run:
        return {
            "dry_run": True,
            "endpoint": "POST /v1/web/scrape",
            "payload": body,
            "credits_used": 0,
        }
    if client is None:
        raise ContextDevError("API client required for live profile scrape.")

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        expect_zdr=zdr,
        timeout_override=max(client.timeout, 90.0),
        note="browser profile scrape",
    )
    mwrap = resp.get("markdown") if isinstance(resp, dict) else None
    if not isinstance(mwrap, dict) or not mwrap.get("success"):
        err_code = (mwrap or {}).get("error_code") if isinstance(mwrap, dict) else None
        msg = (mwrap or {}).get("message") if isinstance(mwrap, dict) else "Authenticated scrape failed"
        raise ContextDevError(f"Profile scrape failed ({err_code or 'ERROR'}): {msg}", error_code=err_code)

    md_text = str(mwrap.get("data") or "")
    if out_md is not None:
        atomic_write_text(out_md, md_text)
    return {
        "url": clean_url,
        "profile": profile_spec,
        "markdown_chars": len(md_text),
        "credits_used": client.ledger.total_credits,
        "markdown": md_text,
    }


def run_kb_sync(
    client: ContextDevClient,
    *,
    start_url: str,
    out_dir: str | Path,
    url_regex: str | None = None,
    max_new_pages: int = 3,
    force: bool = False,
    zdr: bool = False,
) -> dict[str, Any]:
    """Incrementally sync new web docs into a local Markdown folder + SHA-256 SYNC_MANIFEST.json."""
    clean_url = validate_public_url(_reject_newlines(start_url, "start_url"))
    out_dir_str = str(out_dir)
    if not out_dir_str.strip():
        raise ContextDevError("--out-dir must not be empty.")
    target_dir = Path(out_dir_str)
    if target_dir.exists() and not target_dir.is_dir():
        raise ContextDevError(f"--out-dir points to an existing file, not a directory: {out_dir}")
    validate_output_paths(("--out-dir manifest", target_dir / "SYNC_MANIFEST.json"))
    if max_new_pages < 1 or max_new_pages > 50:
        raise ContextDevError("max_new_pages must be between 1 and 50.")

    clean_regex: str | None = None
    if url_regex is not None:
        clean_regex = _reject_newlines(url_regex, "url_regex")
        try:
            re.compile(clean_regex)
        except re.error as exc:
            raise ContextDevError(f"Invalid --url-regex: {exc}") from exc

    manifest_path = target_dir / "SYNC_MANIFEST.json"
    if manifest_path.is_symlink():
        raise ContextDevError(f"Refused symlinked SYNC_MANIFEST.json in {target_dir}: {manifest_path}")
    existing_manifest: dict[str, Any] = {}
    if manifest_path.exists():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("pages"), dict):
                existing_manifest = loaded["pages"]
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ContextDevError(f"Corrupt SYNC_MANIFEST.json in {target_dir}: {exc}") from exc

    parsed_start = urllib.parse.urlsplit(clean_url)
    start_domain = (parsed_start.hostname or "").lower()
    q: dict[str, Any] = {"domain": start_domain}
    if clean_regex:
        q["urlRegex"] = clean_regex
    if zdr:
        q["zdr"] = "enabled"

    map_resp = client.request_json("GET", "/web/urls", query=q, expect_zdr=zdr, note="kb-sync map urls")
    raw_urls = map_resp.get("urls") or map_resp.get("data") or []
    discovered: list[str] = []
    seen_disc: set[str] = set()
    for item in raw_urls:
        u = item.get("url") if isinstance(item, dict) else (item if isinstance(item, str) else None)
        if not isinstance(u, str) or not u.strip():
            continue
        try:
            cu = validate_public_url(u)
        except ContextDevError:
            continue
        if cu not in seen_disc:
            seen_disc.add(cu)
            discovered.append(cu)

    to_fetch = [u for u in discovered if force or u not in existing_manifest][:max_new_pages]
    target_dir.mkdir(parents=True, exist_ok=True)
    target_resolved = target_dir.resolve()

    # Preflight ALL deterministic destination paths BEFORE spending credits on page scrapes
    manifest_resolved = manifest_path.resolve()
    planned_targets: list[tuple[str, str, Path]] = []
    used_names: set[str] = set()
    existing_owned: list[tuple[str, Path]] = []
    for prev_url, prev_meta in existing_manifest.items():
        if isinstance(prev_meta, dict) and isinstance(prev_meta.get("file"), str) and prev_meta["file"]:
            existing_owned.append((prev_url, (target_dir / prev_meta["file"]).resolve()))
    batch_resolved: set[Path] = {manifest_resolved}
    for page_url in to_fetch:
        parsed_u = urllib.parse.urlsplit(page_url)
        stem = safe_slug(f"{parsed_u.hostname or 'page'}-{parsed_u.path.strip('/') or 'index'}")[:80]
        h8 = hashlib.sha256(page_url.encode("utf-8")).hexdigest()[:8]
        fname = f"{stem}-{h8}.md"
        suffix = 2
        while fname in used_names:
            fname = f"{stem}-{h8}-{suffix}.md"
            suffix += 1
        used_names.add(fname)
        raw_dest = target_dir / fname
        if raw_dest.is_symlink():
            raise ContextDevError(f"Refused symlinked sync destination inside out_dir: {raw_dest}")
        dest = raw_dest.resolve()
        if target_resolved not in dest.parents:
            raise ContextDevError(f"Refused unsafe path outside out_dir: {dest}")
        if dest.exists() and dest.is_dir():
            raise ContextDevError(f"Sync destination conflicts with existing directory: {dest}")
        if dest in batch_resolved:
            raise ContextDevError(f"Sync destination collides with manifest or another synced page: {dest}")
        if dest.exists():
            for prev in batch_resolved:
                if prev.exists():
                    try:
                        if os.path.samefile(dest, prev):
                            raise ContextDevError(f"Sync destination aliases manifest or another synced page: {dest}")
                    except OSError:
                        pass
        for prev_url, prev_path in existing_owned:
            if prev_url == page_url and dest == prev_path:
                continue
            if dest == prev_path:
                raise ContextDevError(f"Sync destination collides with previously synced page: {dest}")
            if dest.exists() and prev_path.exists():
                try:
                    if os.path.samefile(dest, prev_path):
                        raise ContextDevError(f"Sync destination aliases previously synced page: {dest}")
                except OSError:
                    pass
        batch_resolved.add(dest)
        planned_targets.append((page_url, fname, dest))

    synced = 0
    failed = 0
    updated_pages = dict(existing_manifest)
    for page_url, fname, dest in planned_targets:
        body: dict[str, Any] = {"url": page_url, "formats": {"markdown": True}}
        if zdr:
            body["zdr"] = "enabled"
        try:
            s_resp = client.request_json("POST", "/web/scrape", json_body=body, expect_zdr=zdr, note="kb-sync scrape")
            mwrap = s_resp.get("markdown") if isinstance(s_resp, dict) else None
            if not isinstance(mwrap, dict) or not mwrap.get("success"):
                failed += 1
                continue
            raw_md = mwrap.get("data")
            if not isinstance(raw_md, str) or not raw_md.strip():
                failed += 1
                continue
            sha256 = hashlib.sha256(raw_md.encode("utf-8")).hexdigest()
            frontmatter = f"---\nsource_url: {page_url}\nsha256: {sha256}\n---\n\n"
            atomic_write_text(dest, frontmatter + raw_md)
            updated_pages[page_url] = {"file": fname, "sha256": sha256, "bytes": len(raw_md.encode("utf-8"))}
            synced += 1
        except (ContextDevError, OSError):
            failed += 1

    atomic_write_text(
        manifest_path,
        json.dumps({"start_url": clean_url, "pages": updated_pages}, indent=2, ensure_ascii=False) + "\n",
    )
    return {
        "start_url": clean_url,
        "urls_discovered": len(discovered),
        "pages_attempted": len(to_fetch),
        "pages_synced": synced,
        "pages_failed": failed,
        "total_tracked_pages": len(updated_pages),
        "out_dir": str(target_dir),
        "credits_used": client.ledger.total_credits,
    }


def run_fallback_read(
    client: ContextDevClient,
    *,
    url: str,
    query: str | None = None,
    allow_keyed: bool = False,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Self-healing read ladder: r.context.dev (0 cr) -> keyless /web/scrape (0 cr) -> keyed scrape (1-2 cr)."""
    validate_output_paths(("--out-md", out_md))
    clean_url = validate_public_url(_reject_newlines(url, "url"))
    clean_q: str | None = None
    if query is not None:
        clean_q = _reject_newlines(query, "query")
        if len(clean_q) > 2000:
            raise ContextDevError("query must be <= 2,000 characters.")

    attempts: list[dict[str, Any]] = []

    # Rung 1: Keyless r.context.dev (0 cr) when no highlights query is forced
    if clean_q is None:
        try:
            body_text, _ = client.shortcut_get(
                "read",
                clean_url,
                return_format="markdown",
                keyless=True,
            )
            if isinstance(body_text, str) and body_text.strip():
                if out_md is not None:
                    atomic_write_text(out_md, body_text)
                return {
                    "url": clean_url,
                    "rung_succeeded": "r.context.dev-keyless",
                    "chars": len(body_text),
                    "credits_used": client.ledger.total_credits,
                    "attempts": attempts + [{"rung": "r.context.dev-keyless", "ok": True}],
                    "content": body_text,
                }
            attempts.append({"rung": "r.context.dev-keyless", "ok": False, "error": "empty response"})
        except ContextDevError as exc:
            attempts.append({"rung": "r.context.dev-keyless", "ok": False, "error": str(exc)})

        # Rung 2: Keyless POST /v1/web/scrape (0 cr)
        try:
            resp = client.request_json(
                "POST",
                "/web/scrape",
                json_body={"url": clean_url, "formats": {"markdown": True}},
                send_auth=False,
                note="rung-2 /web/scrape keyless (0 cr)",
            )
            mwrap = resp.get("markdown") if isinstance(resp, dict) else None
            if isinstance(mwrap, dict) and mwrap.get("success") and str(mwrap.get("data") or "").strip():
                md_text = str(mwrap["data"])
                if out_md is not None:
                    atomic_write_text(out_md, md_text)
                return {
                    "url": clean_url,
                    "rung_succeeded": "scrape-keyless",
                    "chars": len(md_text),
                    "credits_used": client.ledger.total_credits,
                    "attempts": attempts + [{"rung": "scrape-keyless", "ok": True}],
                    "content": md_text,
                }
            attempts.append({"rung": "scrape-keyless", "ok": False, "error": "markdown unsuccessful"})
        except ContextDevError as exc:
            attempts.append({"rung": "scrape-keyless", "ok": False, "error": str(exc)})

    # Rung 3: Keyed POST /v1/web/scrape (1 cr Markdown or 2 cr Highlights)
    if not allow_keyed and clean_q is None:
        raise ContextDevError(
            "All keyless rungs failed and --allow-keyed was not enabled. Re-run with --allow-keyed to escalate."
        )
    if not client.has_api_key:
        raise ContextDevError("Keyed fallback rung requires CONTEXT_DEV_API_KEY or --key-file.")

    if clean_q is not None:
        body: dict[str, Any] = {
            "url": clean_url,
            "formats": {"highlights": True},
            "highlightsParams": {"query": clean_q, "maxCharacters": 3000},
        }
        rung_name = "scrape-keyed-highlights"
    else:
        body = {"url": clean_url, "formats": {"markdown": True}}
        rung_name = "scrape-keyed-markdown"

    resp = client.request_json("POST", "/web/scrape", json_body=body, note=f"rung-3 {rung_name}")
    if clean_q is not None:
        hwrap = resp.get("highlights") if isinstance(resp, dict) else None
        if not isinstance(hwrap, dict) or not hwrap.get("success"):
            raise ContextDevError("Keyed highlights fallback rung failed.")
        content = "\n\n".join(str(p) for p in (hwrap.get("data") or []) if isinstance(p, str))
    else:
        mwrap = resp.get("markdown") if isinstance(resp, dict) else None
        if not isinstance(mwrap, dict) or not mwrap.get("success"):
            raise ContextDevError("Keyed markdown fallback rung failed.")
        content = str(mwrap.get("data") or "")

    if out_md is not None:
        atomic_write_text(out_md, content)
    return {
        "url": clean_url,
        "rung_succeeded": rung_name,
        "chars": len(content),
        "credits_used": client.ledger.total_credits,
        "attempts": attempts + [{"rung": rung_name, "ok": True}],
        "content": content,
    }
