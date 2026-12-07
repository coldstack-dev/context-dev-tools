"""Unified CLI (`ctx-tools`) for ColdStack-dev/context-dev-tools."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .client import ContextDevClient, ContextDevError, resolve_api_key
from .suite_01_dev import (
    run_batch_scrape,
    run_changelog_watch,
    run_docs_mirror,
    run_parse_doc,
    run_quick_read,
)
from .suite_02_social import (
    ALLOWED_FRESHNESS,
    run_instagram_radar,
    run_reddit_mine,
    run_tiktok_spy,
    run_weekly_radar,
    run_youtube_vault,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ctx-tools",
        description="Plain-English, zero-dependency CLI toolkits for Context.dev.",
    )
    parser.add_argument("--version", action="version", version=f"ctx-tools {__version__}")
    parser.add_argument(
        "--key-file",
        default=None,
        help="Optional path to a 0600 file containing your Context.dev API key (default: CONTEXT_DEV_API_KEY env).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Polite minimum delay in seconds between API requests (default: 0.5).",
    )
    parser.add_argument(
        "--receipt",
        default=None,
        help="Optional path to save a sanitized JSON credit receipt for this run.",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # Utility: balance (0 cr)
    sub.add_parser("balance", help="Check your Context.dev credit balance (0 credits).")

    # Suite 1: Dev & Engineering
    p_qr = sub.add_parser("quick-read", help="[Suite 1] Keyless r.context.dev reader or s.context.dev search (0 cr).")
    p_qr.add_argument("mode", choices=["read", "search"], help="Read a URL or search the web.")
    p_qr.add_argument("target", help="URL (for read) or search query (for search).")
    p_qr.add_argument("--format", dest="return_format", choices=["markdown", "text", "html"], default="markdown")
    p_qr.add_argument("--json", dest="as_json", action="store_true", help="Request JSON output.")
    p_qr.add_argument("--site", action="append", default=None, help="Filter search to domain (repeatable).")
    p_qr.add_argument("--num", type=int, default=None, help="Result count for search (1-10 keyless, up to 100 keyed).")
    p_qr.add_argument("--keyed", action="store_true", help="Send API key to lift keyless limits.")
    p_qr.add_argument("--out", default=None, help="Write response to file instead of stdout.")

    p_dm = sub.add_parser("docs-mirror", help="[Suite 1] Map + crawl docs into local Markdown + SHA-256 manifest.")
    p_dm.add_argument("url", help="Starting docs URL to crawl.")
    p_dm.add_argument("--out-dir", required=True, help="Directory to write mirrored Markdown files.")
    p_dm.add_argument("--max-pages", type=int, default=10, help="Max pages to crawl (1-500, default: 10).")
    p_dm.add_argument("--max-depth", type=int, default=2, help="Max link depth (default: 2).")
    p_dm.add_argument("--url-regex", default=None, help="Optional regex passed to map & crawl urlRegex.")
    p_dm.add_argument("--no-map", action="store_true", help="Skip the initial 1-credit /v1/web/urls map call.")
    p_dm.add_argument("--zdr", action="store_true", help="Request Zero Data Retention (requires ZDR entitlement).")

    p_cw = sub.add_parser("changelog-watch", help="[Suite 1] Managed Page Monitors + HMAC webhook verification.")
    p_cw.add_argument("action", choices=["create", "list", "delete", "verify-webhook"])
    p_cw.add_argument("--url", default=None, help="Page URL to monitor (for create).")
    p_cw.add_argument("--name", default=None, help="Human-readable monitor name.")
    p_cw.add_argument("--instructions", default=None, help="Semantic instructions describing changes that matter.")
    p_cw.add_argument("--webhook-url", default=None, help="HTTPS webhook receiver URL.")
    p_cw.add_argument("--include-selector", action="append", default=None, help="CSS selector to watch.")
    p_cw.add_argument("--exclude-selector", action="append", default=None, help="CSS selector to ignore.")
    p_cw.add_argument("--frequency-days", type=int, default=1, help="Check interval in days (default: 1).")
    p_cw.add_argument("--monitor-id", default=None, help="Monitor ID (for delete).")
    p_cw.add_argument("--dry-run", action="store_true", help="Preview create/delete without calling API (0 cr).")
    p_cw.add_argument("--body-file", default=None, help="Raw webhook payload file (for verify-webhook).")
    p_cw.add_argument("--signature", default=None, help="X-Context-Signature header value (for verify-webhook).")
    p_cw.add_argument(
        "--secret-file",
        default=None,
        help="File containing webhook signing secret (preferred over --secret; or set CONTEXT_WEBHOOK_SECRET).",
    )
    p_cw.add_argument(
        "--secret",
        default=None,
        help="Inline webhook signing secret (prefer CONTEXT_WEBHOOK_SECRET env or --secret-file in production).",
    )

    p_pd = sub.add_parser("parse-doc", help="[Suite 1] Parse local PDF/DOCX/XLSX/image bytes to Markdown (+OCR).")
    p_pd.add_argument("file", help="Path to local document or image.")
    p_pd.add_argument("--ocr", action="store_true", help="Enable OCR for scanned PDFs/images (+1 cr/recovered page).")
    p_pd.add_argument("--start-page", type=int, default=None, help="1-based start page for PDFs.")
    p_pd.add_argument("--end-page", type=int, default=None, help="1-based end page for PDFs.")
    p_pd.add_argument("--no-page-numbers", action="store_true", help="Omit <!-- page N --> citation markers.")
    p_pd.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_pd.add_argument("--out", default=None, help="Write Markdown output to file.")

    p_bs = sub.add_parser("batch-scrape", help="[Suite 1] Submit an async URL batch to /v1/batch/submit.")
    p_bs.add_argument("--urls-file", required=True, help="Text file with one http(s) URL per line.")
    p_bs.add_argument("--out", required=True, help="Output NDJSON path (written atomically on completion).")
    p_bs.add_argument("--idempotency-key", default=None, help="Safe retry key header.")
    p_bs.add_argument("--no-poll", action="store_true", help="Return immediately after submit without polling.")
    p_bs.add_argument("--max-wait", type=float, default=120.0, help="Max polling seconds (default: 120).")

    # Suite 2: Social Media & VoC Mining
    p_rm = sub.add_parser("reddit-mine", help="[Suite 2] Mine Reddit posts & nested comment trees (1 cr/call).")
    p_rm.add_argument("--query", default=None, help="Search query.")
    p_rm.add_argument("--subreddit", default=None, help="Subreddit name (e.g., ClaudeCode or rust).")
    p_rm.add_argument("--sort", default="top", help="Sort order (top, hot, new, relevance, comments).")
    p_rm.add_argument("--time", dest="time_range", default="month", help="Time range (day, week, month, year, all).")
    p_rm.add_argument("--limit", type=int, default=25, help="Max posts to fetch (1-1000).")
    p_rm.add_argument("--deep-posts", type=int, default=3, help="Fetch full comment trees for top N posts.")
    p_rm.add_argument("--comment-limit", type=int, default=100, help="Max comments per deep post (1-1000).")
    p_rm.add_argument("--out-md", default=None, help="Optional Markdown summary output path.")
    p_rm.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_tt = sub.add_parser("tiktok-spy", help="[Suite 2] Pull TikTok hashtag/profile feeds, sponsor flags & comments.")
    p_tt.add_argument("--tag", default=None, help="TikTok hashtag (without #).")
    p_tt.add_argument("--profile", default=None, help="TikTok username (without @).")
    p_tt.add_argument("--top-comments-for", type=int, default=2, help="Fetch top 20 comments for top N videos.")
    p_tt.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_ig = sub.add_parser("instagram-radar", help="[Suite 2] Pull Instagram hashtag/profile posts & top comments.")
    p_ig.add_argument("--tag", default=None, help="Instagram hashtag (without #).")
    p_ig.add_argument("--profile", default=None, help="Instagram username (without @).")
    p_ig.add_argument("--deep-posts", type=int, default=1, help="Fetch comments for top N posts.")
    p_ig.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_yt = sub.add_parser("youtube-vault", help="[Suite 2] Scrape YouTube timestamped transcript (1 cr) or highlights (2 cr).")
    p_yt.add_argument("url", help="YouTube video, Short, or Live URL.")
    p_yt.add_argument("--ask", default=None, help="Optional question for focused Highlights (+1 cr).")
    p_yt.add_argument("--out-md", default=None, help="Optional Markdown output path.")

    p_wr = sub.add_parser("weekly-radar", help="[Suite 2] Idempotent [NEW]-only search digest diffed against state.json.")
    p_wr.add_argument("--query", action="append", default=[], help="Search query (repeatable).")
    p_wr.add_argument("--queries-file", default=None, help="Text file with one query per line.")
    p_wr.add_argument("--state-file", default="state.json", help="JSON state file tracking seen URLs.")
    p_wr.add_argument("--out-md", required=True, help="Output Markdown digest path.")
    p_wr.add_argument(
        "--freshness",
        choices=sorted(ALLOWED_FRESHNESS),
        default=None,
        help="Optional search freshness filter (last_24_hours, last_week, last_month, last_year).",
    )

    return parser


def _needs_key(args: argparse.Namespace) -> bool:
    if args.command == "quick-read" and not args.keyed:
        return False
    if args.command == "changelog-watch" and (
        args.action == "verify-webhook" or (args.action in {"create", "delete"} and args.dry_run)
    ):
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        credential = resolve_api_key(args.key_file, required=_needs_key(args))
        client = ContextDevClient(
            api_key=credential,
            delay_seconds=args.delay,
            tool_name=args.command,
        )

        result: dict[str, Any]
        exit_code = 0
        if args.command == "balance":
            result = client.request_json("GET", "/org/usage", note="check balance (0 cr)")
        elif args.command == "quick-read":
            result = run_quick_read(
                client,
                mode=args.mode,
                target=args.target,
                return_format=args.return_format,
                as_json=args.as_json,
                sites=args.site,
                num=args.num,
                keyless=not args.keyed,
                out_path=args.out,
            )
            if args.out is None:
                content = result["content"]
                print(json.dumps(content, indent=2) if isinstance(content, dict) else content)
                if args.receipt:
                    client.ledger.save(args.receipt)
                return 0
            result = {k: v for k, v in result.items() if k != "content"}
        elif args.command == "docs-mirror":
            result = run_docs_mirror(
                client,
                start_url=args.url,
                out_dir=args.out_dir,
                max_pages=args.max_pages,
                max_depth=args.max_depth,
                url_regex=args.url_regex,
                include_map=not args.no_map,
                zdr=args.zdr,
            )
        elif args.command == "changelog-watch":
            result = run_changelog_watch(
                client,
                action=args.action,
                url=args.url,
                name=args.name,
                instructions=args.instructions,
                webhook_url=args.webhook_url,
                include_selectors=args.include_selector,
                exclude_selectors=args.exclude_selector,
                frequency_days=args.frequency_days,
                monitor_id=args.monitor_id,
                dry_run=args.dry_run,
                raw_body_file=args.body_file,
                signature_header=args.signature,
                webhook_secret=args.secret,
                webhook_secret_file=args.secret_file,
            )
            if args.action == "verify-webhook" and not result.get("valid"):
                exit_code = 1
        elif args.command == "parse-doc":
            result = run_parse_doc(
                client,
                file_path=args.file,
                ocr=args.ocr,
                start_page=args.start_page,
                end_page=args.end_page,
                numbered_pages=not args.no_page_numbers,
                zdr=args.zdr,
                out_path=args.out,
            )
            if args.out is None:
                print(result["markdown"])
                if args.receipt:
                    client.ledger.save(args.receipt)
                return 0
            result = {k: v for k, v in result.items() if k != "markdown"}
        elif args.command == "batch-scrape":
            raw_lines = Path(args.urls_file).read_text(encoding="utf-8").splitlines()
            urls = [ln.strip() for ln in raw_lines if ln.strip() and not ln.strip().startswith("#")]
            result = run_batch_scrape(
                client,
                urls=urls,
                out_path=args.out,
                idempotency_key=args.idempotency_key,
                poll=not args.no_poll,
                max_wait_seconds=args.max_wait,
            )
        elif args.command == "reddit-mine":
            result = run_reddit_mine(
                client,
                query=args.query,
                subreddit=args.subreddit,
                sort=args.sort,
                time_range=args.time_range,
                limit=args.limit,
                deep_posts=args.deep_posts,
                comment_limit=args.comment_limit,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "tiktok-spy":
            result = run_tiktok_spy(
                client,
                tag=args.tag,
                profile=args.profile,
                top_comments_for=args.top_comments_for,
                out_json=args.out_json,
            )
        elif args.command == "instagram-radar":
            result = run_instagram_radar(
                client,
                tag=args.tag,
                profile=args.profile,
                deep_posts=args.deep_posts,
                out_json=args.out_json,
            )
        elif args.command == "youtube-vault":
            result = run_youtube_vault(
                client,
                url=args.url,
                ask=args.ask,
                out_md=args.out_md,
            )
            if args.out_md is None:
                print(result["markdown"])
                if args.receipt:
                    client.ledger.save(args.receipt)
                return 0
            result = {k: v for k, v in result.items() if k != "markdown"}
        elif args.command == "weekly-radar":
            queries = list(args.query)
            if args.queries_file:
                q_lines = Path(args.queries_file).read_text(encoding="utf-8").splitlines()
                queries.extend(ln.strip() for ln in q_lines if ln.strip() and not ln.strip().startswith("#"))
            result = run_weekly_radar(
                client,
                queries=queries,
                state_file=args.state_file,
                out_md=args.out_md,
                freshness=args.freshness,
            )
        else:
            parser.error(f"Unknown command: {args.command}")

        if args.receipt:
            client.ledger.save(args.receipt)

        print(json.dumps(result, indent=2, ensure_ascii=False))
        return exit_code
    except ContextDevError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
