"""Unified CLI (`ctx-tools`) for ColdStack-dev/context-dev-tools."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .client import ContextDevClient, ContextDevError, resolve_api_key, validate_output_paths
from .company_search import MAX_PAGES, run_company_lookalikes, run_company_search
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
from .suite_03_radars import (
    run_careers_watch,
    run_pricing_watch,
    run_search_watch,
    run_sitemap_watch,
    run_tos_watch,
)
from .suite_04_founders import (
    run_answers_dossier,
    run_app_gaps,
    run_competitor_matrix,
    run_email_onboard,
    run_g2_pain,
)
from .suite_05_local import (
    ALLOWED_GMAPS_SORTS,
    run_hospitality_radar,
    run_local_leads,
    run_maps_reviews,
    run_rental_cars,
    run_yelp_rank,
)
from .suite_06_brand import (
    run_logo_embed,
    run_people_find,
    run_product_track,
    run_styleguide_kit,
    run_tx_clean,
)
from .suite_07_design import (
    ALLOWED_IMAGE_ENRICH,
    ALLOWED_SHOT_FORMATS,
    run_asset_audit,
    run_brand_kit,
    run_link_audit,
    run_theme_diff,
    run_ui_snap,
)
from .suite_08_research import (
    run_entity_news,
    run_framework_distill,
    run_page_extract,
    run_policy_guard,
    run_scholar_brief,
)
from .suite_09_agents import (
    ALLOWED_MCP_CLIENTS,
    run_fallback_read,
    run_highlights_save,
    run_kb_sync,
    run_mcp_config,
    run_profile_reader,
)
from .suite_10_creators import (
    run_guest_prep,
    run_newsletter_engine,
    run_question_bank,
    run_sponsor_card,
    run_tutorial_check,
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

    # Suite 3: Automated Zero-Server Radars & Watchdogs
    p_pw = sub.add_parser("pricing-watch", help="[Suite 3] Managed Page or Extract Monitor for pricing/feature pages.")
    p_pw.add_argument("--url", required=True, help="Pricing or root website URL to monitor.")
    p_pw.add_argument("--mode", choices=["page", "extract"], default="page", help="page (1 cr/run) or extract (10 cr/run).")
    p_pw.add_argument("--name", default=None, help="Monitor display name.")
    p_pw.add_argument("--instructions", default=None, help="Custom semantic change instructions.")
    p_pw.add_argument("--frequency-days", type=int, default=7, help="Interval in days (1-30, default: 7).")
    p_pw.add_argument("--max-pages", type=int, default=10, help="Max pages for extract mode (1-50).")
    p_pw.add_argument("--max-depth", type=int, default=1, help="Max depth for extract mode (0-10).")
    p_pw.add_argument("--webhook-url", default=None, help="Optional HTTPS webhook receiver URL.")
    p_pw.add_argument("--dry-run", action="store_true", help="Print payload without creating monitor (0 cr).")

    p_sw = sub.add_parser("sitemap-watch", help="[Suite 3] Managed Sitemap Monitor catching new/removed URLs (1 cr/run).")
    p_sw.add_argument("--url", required=True, help="Site URL or direct sitemap.xml URL.")
    p_sw.add_argument("--name", default=None, help="Monitor display name.")
    p_sw.add_argument("--include", action="append", default=None, help="Path pattern to include, e.g. /blog/* (repeatable).")
    p_sw.add_argument("--exclude", action="append", default=None, help="Path pattern to exclude (repeatable).")
    p_sw.add_argument("--max-urls", type=int, default=5000, help="Max sitemap URLs to read (1-10000).")
    p_sw.add_argument("--frequency-days", type=int, default=1, help="Interval in days (1-30, default: 1).")
    p_sw.add_argument("--webhook-url", default=None, help="Optional HTTPS webhook receiver URL.")
    p_sw.add_argument("--dry-run", action="store_true", help="Print payload without creating monitor (0 cr).")

    p_qw = sub.add_parser("search-watch", help="[Suite 3] Managed Search Monitor for new web coverage (2 cr/run).")
    p_qw.add_argument("--query", required=True, help="Search query (supports site:, -site:, quotes).")
    p_qw.add_argument("--name", default=None, help="Monitor display name.")
    p_qw.add_argument("--instructions", default=None, help="Semantic filter describing developments that matter.")
    p_qw.add_argument("--exact", action="store_true", help="Report every new result without AI semantic filtering.")
    p_qw.add_argument("--confidence-threshold", type=float, default=None, help="Semantic threshold (0.0-1.0).")
    p_qw.add_argument("--frequency-days", type=int, default=3, help="Interval in days (1-30, default: 3).")
    p_qw.add_argument("--webhook-url", default=None, help="Optional HTTPS webhook receiver URL.")
    p_qw.add_argument("--dry-run", action="store_true", help="Print payload without creating monitor (0 cr).")

    p_kw = sub.add_parser("careers-watch", help="[Suite 3] Discover company careers URL via Brand API and monitor hiring.")
    p_kw.add_argument("--domain", required=True, help="Company domain, e.g. stripe.com.")
    p_kw.add_argument("--name", default=None, help="Monitor display name.")
    p_kw.add_argument("--instructions", default=None, help="Custom hiring change instructions.")
    p_kw.add_argument("--frequency-days", type=int, default=7, help="Interval in days (1-30, default: 7).")
    p_kw.add_argument("--webhook-url", default=None, help="Optional HTTPS webhook receiver URL.")
    p_kw.add_argument("--discover-only", action="store_true", help="Only discover links via Brand API; skip monitor creation.")
    p_kw.add_argument("--dry-run", action="store_true", help="Print preview payloads without calling Brand or Monitors APIs (0 cr).")

    p_tw = sub.add_parser("tos-watch", help="[Suite 3] Managed Page Monitor tuned for Terms & Privacy Policy diffs (1 cr/run).")
    p_tw.add_argument("--url", required=True, help="Terms of Service or Privacy Policy URL.")
    p_tw.add_argument("--name", default=None, help="Monitor display name.")
    p_tw.add_argument("--instructions", default=None, help="Custom policy change instructions.")
    p_tw.add_argument("--frequency-days", type=int, default=7, help="Interval in days (1-30, default: 7).")
    p_tw.add_argument("--webhook-url", default=None, help="Optional HTTPS webhook receiver URL.")
    p_tw.add_argument("--dry-run", action="store_true", help="Print payload without creating monitor (0 cr).")

    # Suite 4: Indie Founder & GTM Launch Kit
    p_g2 = sub.add_parser("g2-pain", help="[Suite 4] Pull 1-star & 2-star G2 reviews for any SaaS product (1 cr).")
    p_g2.add_argument("--slug", required=True, help="G2 product slug, e.g. notion or jasper-ai.")
    p_g2.add_argument("--star", dest="stars", type=int, action="append", default=None, help="Star filter 1-5 (repeatable; default 1 & 2).")
    p_g2.add_argument("--out-md", default=None, help="Optional Markdown report path.")
    p_g2.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_ag = sub.add_parser("app-gaps", help="[Suite 4] Pull App Store (<=500) & Google Play (<=200) low-star review gaps.")
    p_ag.add_argument("--app-store-url", default=None, help="Apple App Store URL (apps.apple.com/.../id...).")
    p_ag.add_argument("--google-play-url", default=None, help="Google Play URL (play.google.com/store/apps/details?id=...).")
    p_ag.add_argument("--max-rating", type=int, default=2, help="Include complaints at or below this star rating (1-5, default: 2).")
    p_ag.add_argument("--out-md", default=None, help="Optional Markdown report path.")
    p_ag.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_cm = sub.add_parser("competitor-matrix", help="[Suite 4] Company Search + News Search into CSV & Markdown landscape.")
    p_cm.add_argument("--query", required=True, help="Market or competitor query.")
    p_cm.add_argument("--mode", choices=["fast", "ultra"], default="fast", help="fast (2 cr) or ultra (10 cr).")
    p_cm.add_argument("--country", dest="countries", action="append", default=None, help="Two-letter HQ country filter (repeatable).")
    p_cm.add_argument("--news-limit", type=int, default=10, help="Number of news articles to include (0-100, default: 10).")
    p_cm.add_argument("--zdr", action="store_true", help="Enable Zero Data Retention (requires --news-limit 0).")
    p_cm.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    p_cm.add_argument("--out-md", default=None, help="Optional Markdown report path.")

    p_eo = sub.add_parser("email-onboard", help="[Suite 4] Resolve a work email to company logo, palette & industry (10 cr).")
    p_eo.add_argument("--email", required=True, help="Work email address (free/disposable emails rejected by API).")
    p_eo.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_eo.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_ad = sub.add_parser("answers-dossier", help="[Suite 4] Citation-locked JSON research via /v1/web/answers (10 cr fast).")
    p_ad.add_argument("--task", required=True, help="Research question or dossier prompt.")
    p_ad.add_argument("--mode", choices=["fast", "ultra"], default="fast", help="fast (10 cr) or ultra (100 cr).")
    p_ad.add_argument("--format-file", default=None, help="Optional JSON file defining example output shape.")
    p_ad.add_argument("--source", dest="sources", action="append", default=None, help="Restrict research to domain/path (repeatable).")
    p_ad.add_argument("--exclude-source", dest="exclude_sources", action="append", default=None, help="Exclude domain/path (repeatable).")
    p_ad.add_argument("--timeout-ms", type=int, default=30000, help="Research deadline in ms (default: 30000).")
    p_ad.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_ad.add_argument("--out-json", default=None, help="Optional JSON output path.")

    # Suite 5: Local Business & Hospitality Intelligence
    p_mr = sub.add_parser("maps-reviews", help="[Suite 5] Pull up to 1,000 Google Maps reviews (1 cr).")
    p_mr.add_argument("--url", required=True, help="Google Maps place, CID, search, or local reviews URL.")
    p_mr.add_argument("--sort", choices=sorted(ALLOWED_GMAPS_SORTS), default="newest", help="Sort order (default: newest).")
    p_mr.add_argument("--limit", type=int, default=50, help="Number of reviews to fetch (1-1000, default: 50).")
    p_mr.add_argument("--max-rating", type=int, default=2, help="Count reviews at or below this rating (1-5, default: 2).")
    p_mr.add_argument("--out-md", default=None, help="Optional Markdown summary output path.")
    p_mr.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_ll = sub.add_parser("local-leads", help="[Suite 5] Pull Google Maps businesses (1 cr) + optional contact enrichment.")
    p_ll.add_argument("--query", required=True, help="Local search query, e.g. 'coffee in San Francisco'.")
    p_ll.add_argument("--enrich-contacts", type=int, default=0, help="Enrich emails on first N websites (0-10, 1 cr each).")
    p_ll.add_argument("--include-phones", action="store_true", help="Also run phone-numbers parser on enriched websites (+1 cr each).")
    p_ll.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    p_ll.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_hr = sub.add_parser("hospitality-radar", help="[Suite 5] Pull Yelp & Tripadvisor reviews & owner response rates (1-2 cr).")
    p_hr.add_argument("--yelp-url", default=None, help="Yelp business URL (yelp.com/biz/<slug>).")
    p_hr.add_argument("--tripadvisor-url", default=None, help="Tripadvisor property/restaurant review URL.")
    p_hr.add_argument("--out-md", default=None, help="Optional Markdown report path.")
    p_hr.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_yr = sub.add_parser("yelp-rank", help="[Suite 5] Pull top 20 organic Yelp local rankings for a category & city (1 cr).")
    p_yr.add_argument("--desc", required=True, help="Business category or search term, e.g. coffee or plumbers.")
    p_yr.add_argument("--location", required=True, help="City/state or ZIP, e.g. 'San Francisco, CA'.")
    p_yr.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    p_yr.add_argument("--out-md", default=None, help="Optional Markdown report path.")

    p_rc = sub.add_parser("rental-cars", help="[Suite 5] Search Avis/Budget branch codes (1 cr) & live availability (1 cr).")
    p_rc.add_argument("--brand", choices=["avis", "budget"], default="avis", help="Rental brand (default: avis).")
    p_rc.add_argument("--keyword", default=None, help="City/airport search keyword for branch code lookup (1 cr).")
    p_rc.add_argument("--pickup-code", default=None, help="Pickup branch/airport code, e.g. LAX (1 cr with dates).")
    p_rc.add_argument("--return-code", default=None, help="Return branch code (defaults to --pickup-code).")
    p_rc.add_argument("--pickup-date", default=None, help="Pickup date (YYYY-MM-DD).")
    p_rc.add_argument("--return-date", default=None, help="Return date (YYYY-MM-DD, after --pickup-date).")
    p_rc.add_argument("--country", default="US", help="Two-letter residency/country code (default: US).")
    p_rc.add_argument("--age", type=int, default=30, help="Driver age (18-99, default: 30).")
    p_rc.add_argument("--out-json", default=None, help="Optional JSON output path.")

    # Suite 6: Merchant, Commerce & Brand-Tech Workflows
    p_tx = sub.add_parser("tx-clean", help="[Suite 6] Resolve ugly bank/card descriptors into clean merchants (10 cr).")
    p_tx.add_argument("--descriptor", required=True, help="Raw statement descriptor, e.g. 'STRIPE *EXAMPLE STORE'.")
    p_tx.add_argument("--mcc", type=int, default=None, help="Optional 1-4 digit Merchant Category Code, e.g. 5734.")
    p_tx.add_argument("--country", default=None, help="Optional 2-letter ISO country code, e.g. us.")
    p_tx.add_argument("--city", default=None, help="Optional merchant city.")
    p_tx.add_argument("--high-confidence-only", action="store_true", help="Only return high-confidence matches.")
    p_tx.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_tx.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_le = sub.add_parser("logo-embed", help="[Suite 6] Generate Logo Link embeds (0 cr) + optional Brand search (1 cr) / ticker lookup (10 cr).")
    p_le.add_argument("--domain", default=None, help="Company domain, e.g. context.dev.")
    p_le.add_argument("--ticker", default=None, help="Stock ticker, e.g. AAPL.")
    p_le.add_argument("--exchange", default="NASDAQ", help="Stock exchange for --ticker (default: NASDAQ).")
    p_le.add_argument("--public-client-id", default="YOUR_LOGOLINK_CLIENT_ID", help="Public Logo Link client ID.")
    p_le.add_argument("--theme", choices=["light", "dark"], default="light", help="Surface theme (default: light).")
    p_le.add_argument("--type", dest="logo_type", choices=["icon", "wordmark"], default="icon", help="Logo asset type.")
    p_le.add_argument("--search", default=None, help="Run /v1/brand/search autocomplete query instead (1 cr Free/Dev, 0 cr Pro+).")
    p_le.add_argument("--resolve-ticker", action="store_true", help="Also resolve full Brand metadata via by_ticker (10 cr).")

    p_pt = sub.add_parser("product-track", help="[Suite 6] Extract normalized product price, SKU, variants & stock (2 cr).")
    p_pt.add_argument("--url", required=True, help="Public e-commerce product page URL.")
    p_pt.add_argument("--no-dedupe-images", action="store_true", help="Disable product image deduplication.")
    p_pt.add_argument("--fresh", action="store_true", help="Bypass cache with maxAgeMs=0.")
    p_pt.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_pt.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_pf = sub.add_parser("people-find", help="[Suite 6] Search professionals by role/skills/location (10 cr fast; 0 cr empty).")
    p_pf.add_argument("--query", required=True, help="Natural-language people search query.")
    p_pf.add_argument("--mode", choices=["fast", "ultra"], default="fast", help="Search mode (default: fast).")
    p_pf.add_argument("--country", dest="countries", action="append", default=None, help="Two-letter country filter (repeatable).")
    p_pf.add_argument("--min-years", type=int, default=None, help="Minimum years of professional experience (0-70).")
    p_pf.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_pf.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    p_pf.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_sg = sub.add_parser("styleguide-kit", help="[Suite 6] Extract website design tokens via /v1/web/styleguide (10 cr) -> tokens.css / DESIGN.md.")
    p_sg.add_argument("--domain", required=True, help="Website domain or URL, e.g. context.dev.")
    p_sg.add_argument("--color-scheme", choices=["light", "dark"], default="light", help="Color scheme (default: light).")
    p_sg.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_sg.add_argument("--out-css", default=None, help="Write tokens.css to file (otherwise prints CSS to stdout).")
    p_sg.add_argument("--out-design-md", default=None, help="Optional DESIGN.md output path for coding agents.")
    p_sg.add_argument("--out-json", default=None, help="Optional full styleguide JSON output path.")

    # Suite 7: Designers, Frontend & Visual QA
    p_td = sub.add_parser("theme-diff", help="[Suite 7] Compare light vs. dark mode design tokens (20 cr).")
    p_td.add_argument("--domain", required=True, help="Website domain or URL, e.g. stripe.com.")
    p_td.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_td.add_argument("--out-md", default=None, help="Optional Markdown diff report path.")
    p_td.add_argument("--out-json", default=None, help="Optional JSON diff output path.")

    p_bk = sub.add_parser("brand-kit", help="[Suite 7] Generate client brand brief & HTML email header (10 cr).")
    p_bk.add_argument("--domain", required=True, help="Company domain, e.g. context.dev.")
    p_bk.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_bk.add_argument("--out-md", default=None, help="Optional Markdown brand brief path.")
    p_bk.add_argument("--out-html", default=None, help="Optional starter HTML email header path.")
    p_bk.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_us = sub.add_parser("ui-snap", help="[Suite 7] Capture viewport, full-page, or element screenshot (1 cr; 2 cr w/ actions).")
    p_us.add_argument("--url", required=True, help="Public page URL to capture.")
    p_us.add_argument("--out", required=True, help="Output image file path (png/jpeg/webp).")
    p_us.add_argument("--full-page", action="store_true", help="Capture full scrollable page instead of viewport.")
    p_us.add_argument("--selector", default=None, help="Capture a single visible element matching this CSS selector.")
    p_us.add_argument("--format", dest="img_format", choices=sorted(ALLOWED_SHOT_FORMATS), default="png", help="Image format.")
    p_us.add_argument("--actions-file", default=None, help="Optional JSON file with 1-5 sharedParams.actions (paid plan).")
    p_us.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")

    p_aa = sub.add_parser("asset-audit", help="[Suite 7] Audit page images, alt coverage & dimensions (1 cr).")
    p_aa.add_argument("--url", required=True, help="Public page URL to audit.")
    p_aa.add_argument("--enrich", action="append", choices=sorted(ALLOWED_IMAGE_ENRICH), default=None, help="Optional enrichment.")
    p_aa.add_argument("--dedupe-visual", action="store_true", help="Deduplicate visually identical images.")
    p_aa.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_aa.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    p_aa.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_la = sub.add_parser("link-audit", help="[Suite 7] Audit internal/external page links & missing labels (1 cr).")
    p_la.add_argument("--url", required=True, help="Public page URL to audit.")
    p_la.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_la.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    p_la.add_argument("--out-md", default=None, help="Optional Markdown report path.")

    # Suite 8: Researchers, Analysts & Privacy
    p_sb = sub.add_parser("scholar-brief", help="[Suite 8] Search arXiv & Europe PMC papers with full-text links (1 cr/10).")
    p_sb.add_argument("--query", required=True, help="Research query or arxiv:/pmcid:/pmid:/doi: ID.")
    p_sb.add_argument("--sort", choices=["relevance", "date_desc"], default="relevance", help="Sort order.")
    p_sb.add_argument("--limit", type=int, default=10, help="Number of papers (1-250, default: 10).")
    p_sb.add_argument("--from-date", default=None, help="Inclusive start date (YYYY-MM-DD UTC).")
    p_sb.add_argument("--to-date", default=None, help="Inclusive end date (YYYY-MM-DD UTC).")
    p_sb.add_argument("--out-md", default=None, help="Optional Markdown brief path.")
    p_sb.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_en = sub.add_parser("entity-news", help="[Suite 8] Track company news by domain, ticker, name, or ISIN (1 cr/10).")
    p_en.add_argument("--domain", default=None, help="Company domain, e.g. stripe.com.")
    p_en.add_argument("--ticker", default=None, help="Stock ticker, e.g. AAPL.")
    p_en.add_argument("--exchange", default=None, help="Optional stock exchange for --ticker.")
    p_en.add_argument("--name", default=None, help="Company name.")
    p_en.add_argument("--isin", default=None, help="12-character ISIN.")
    p_en.add_argument("--limit", type=int, default=10, help="Max articles to fetch (1-100, default: 10).")
    p_en.add_argument("--no-dedupe-stories", action="store_true", help="Keep syndicated duplicate story_id copies.")
    p_en.add_argument("--out-md", default=None, help="Optional Markdown briefing path.")
    p_en.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_pe = sub.add_parser("page-extract", help="[Suite 8] Extract structured facts into a strict JSON Schema (5 cr).")
    p_pe.add_argument("--url", required=True, help="Public page URL to extract from.")
    p_pe.add_argument("--schema-file", required=True, help="Path to JSON Schema file (top-level type: object, <=50 KB).")
    p_pe.add_argument("--instructions", default=None, help="Optional extraction instructions (<=2,000 chars).")
    p_pe.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_pe.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_fd = sub.add_parser("framework-distill", help="[Suite 8] Public-web Highlights distiller with hard piracy blocklist.")
    p_fd.add_argument("--topic", required=True, help="Search topic or book/framework query.")
    p_fd.add_argument("--question", required=True, help="Focused question for Highlights extraction.")
    p_fd.add_argument("--max-pages", type=int, default=2, help="Clean pages to distill (1-5, default: 2).")
    p_fd.add_argument("--max-chars", type=int, default=2500, help="Max Highlight chars per page (100-20000).")
    p_fd.add_argument("--block-domain", action="append", default=None, help="Additional domain to block (repeatable).")
    p_fd.add_argument("--out-md", default=None, help="Optional Markdown digest path.")
    p_fd.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_pg = sub.add_parser("policy-guard", help="[Suite 8] Domain allowlist/blocklist + ZDR scrape & Access Policy builder.")
    p_pg.add_argument("action", choices=["scrape", "create-policy", "list-policies"])
    p_pg.add_argument("--url", default=None, help="Target URL (for scrape).")
    p_pg.add_argument("--name", default=None, help="Policy display name (for create-policy).")
    p_pg.add_argument("--allow-domain", action="append", default=None, help="Allowed domain or *.tld rule (repeatable).")
    p_pg.add_argument("--block-domain", action="append", default=None, help="Blocked domain or *.tld rule (repeatable).")
    p_pg.add_argument("--policy-id", action="append", default=None, help="Server-side Access Policy ID pol_... (repeatable).")
    p_pg.add_argument("--applies-to", choices=["request", "api_keys", "organization"], default="request")
    p_pg.add_argument("--zdr", action="store_true", help="Enable Zero Data Retention and verify X-Context-ZDR: true.")
    p_pg.add_argument("--dry-run", action="store_true", help="Validate & preview request without calling API (0 cr).")
    p_pg.add_argument("--out-md", default=None, help="Write Markdown output to file (for scrape).")

    # Suite 9: Coding Agents, MCP & Zero-Bloat AI Workflows
    p_mc = sub.add_parser("mcp-config", help="[Suite 9] Generate keyless https://mcp.context.dev/mcp client configs (0 cr).")
    p_mc.add_argument("--client", choices=sorted(ALLOWED_MCP_CLIENTS), default="all", help="Target coding agent client.")
    p_mc.add_argument("--verify-keyless", action="store_true", help="Run a live 0-cr keyless /v1/web/scrape check.")
    p_mc.add_argument("--verify-url", default="https://docs.context.dev/quickstart", help="URL for --verify-keyless.")
    p_mc.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_hs = sub.add_parser("highlights-save", help="[Suite 9] Extract Highlights passages & measure char/token savings (2 cr).")
    p_hs.add_argument("--url", required=True, help="Public page URL to read.")
    p_hs.add_argument("--query", required=True, help="Focused question for Highlights.")
    p_hs.add_argument("--max-chars", type=int, default=2000, help="Max Highlight chars (100-20000, default: 2000).")
    p_hs.add_argument("--no-compare-markdown", action="store_true", help="Skip requesting full Markdown comparison.")
    p_hs.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_hs.add_argument("--out-md", default=None, help="Optional Markdown output path.")
    p_hs.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_pr = sub.add_parser("profile-reader", help="[Suite 9] List Browser Profiles (0 cr) or scrape via sharedParams.profile.")
    p_pr.add_argument("action", choices=["list", "scrape"])
    p_pr.add_argument("--url", default=None, help="Target URL (for scrape).")
    p_pr.add_argument("--profile-id", default=None, help="Existing Browser Profile ID (prof_...).")
    p_pr.add_argument("--new-profile", action="store_true", help="Create a new Browser Profile session (paid/grant).")
    p_pr.add_argument("--dry-run", action="store_true", help="Preview scrape payload without calling API (0 cr).")
    p_pr.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_pr.add_argument("--out-md", default=None, help="Optional Markdown output path.")

    p_ks = sub.add_parser("kb-sync", help="[Suite 9] Incrementally sync new web docs into local Markdown + SHA-256 manifest.")
    p_ks.add_argument("--url", required=True, help="Starting docs/site URL to map & sync.")
    p_ks.add_argument("--out-dir", required=True, help="Local directory for synced Markdown + SYNC_MANIFEST.json.")
    p_ks.add_argument("--url-regex", default=None, help="Optional regex filter passed to /v1/web/urls.")
    p_ks.add_argument("--max-new-pages", type=int, default=3, help="Max new pages to scrape this run (1-50, default: 3).")
    p_ks.add_argument("--force", action="store_true", help="Re-scrape pages already in SYNC_MANIFEST.json.")
    p_ks.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")

    p_fr = sub.add_parser("fallback-read", help="[Suite 9] Self-healing read ladder: r.context.dev (0 cr) -> keyless -> keyed.")
    p_fr.add_argument("--url", required=True, help="Public page URL to read.")
    p_fr.add_argument("--query", default=None, help="Optional Highlights question (jumps straight to keyed Highlights, 2 cr).")
    p_fr.add_argument("--allow-keyed", action="store_true", help="Escalate to keyed /v1/web/scrape if keyless rungs fail.")
    p_fr.add_argument("--out-md", default=None, help="Optional Markdown output path.")

    # Suite 10: Solo Creators, Newsletter Writers & Indie Educators
    p_ne = sub.add_parser("newsletter-engine", help="[Suite 10] Weekly newsletter outline from News + Reddit (+ optional YouTube).")
    p_ne.add_argument("--topic", required=True, help="Industry or newsletter topic query.")
    p_ne.add_argument("--subreddit", required=True, help="Subreddit for weekly community pulse (e.g., ClaudeCode).")
    p_ne.add_argument("--youtube-url", default=None, help="Optional featured YouTube video URL (+1 cr).")
    p_ne.add_argument("--news-limit", type=int, default=8, help="Number of news stories (1-50, default: 8).")
    p_ne.add_argument("--reddit-limit", type=int, default=10, help="Number of Reddit posts (1-100, default: 10).")
    p_ne.add_argument("--out-md", default=None, help="Optional Markdown outline path.")
    p_ne.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_gp = sub.add_parser("guest-prep", help="[Suite 10] Build a podcast/YouTube guest dossier from search + Brand/YouTube.")
    p_gp.add_argument("--guest", required=True, help="Guest full name.")
    p_gp.add_argument("--company-domain", default=None, help="Optional company domain for Brand lookup (+10 cr std).")
    p_gp.add_argument("--youtube-url", default=None, help="Optional past YouTube interview URL for Highlights (+2 cr).")
    p_gp.add_argument("--out-md", default=None, help="Optional Markdown dossier path.")
    p_gp.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_qb = sub.add_parser("question-bank", help="[Suite 10] Mine audience questions from Reddit (+ optional TikTok) to CSV/MD.")
    p_qb.add_argument("--subreddit", required=True, help="Subreddit to scan for audience questions.")
    p_qb.add_argument("--tiktok-tag", default=None, help="Optional TikTok hashtag (without #) (+1 cr).")
    p_qb.add_argument("--limit", type=int, default=25, help="Max Reddit posts to scan (1-200, default: 25).")
    p_qb.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    p_qb.add_argument("--out-md", default=None, help="Optional Markdown output path.")

    p_sc = sub.add_parser("sponsor-card", help="[Suite 10] Generate sponsor HTML card + Logo Link embed from domain.")
    p_sc.add_argument("--domain", required=True, help="Sponsor domain, e.g. context.dev.")
    p_sc.add_argument("--public-client-id", default="YOUR_LOGOLINK_CLIENT_ID", help="Logo Link public client ID.")
    p_sc.add_argument("--cta-url", default=None, help="Optional tracking/landing URL for sponsor CTA.")
    p_sc.add_argument("--out-html", default=None, help="Optional HTML sponsor card output path.")
    p_sc.add_argument("--out-md", default=None, help="Optional Markdown sponsor snippet path.")

    p_tc = sub.add_parser("tutorial-check", help="[Suite 10] Fact-check tutorial claims against official docs via Highlights.")
    p_tc.add_argument("--docs-url", required=True, help="Official documentation URL to check against.")
    p_tc.add_argument("--claim", action="append", default=[], help="Tutorial claim/question to check (repeatable).")
    p_tc.add_argument("--claims-file", default=None, help="Optional text file with one claim per line.")
    p_tc.add_argument("--max-chars", type=int, default=1200, help="Max Highlight chars per claim (100-20000).")
    p_tc.add_argument("--out-md", default=None, help="Optional Markdown checklist path.")
    p_tc.add_argument("--out-json", default=None, help="Optional JSON output path.")

    p_cs = sub.add_parser("company-search", help="Find companies from a plain-English description (2 cr fast, 10 cr ultra per page; 0 cr empty).")
    p_cs.add_argument("--query", required=True, help="Who you want to find, e.g. 'B2B developer tools startups in San Francisco'.")
    p_cs.add_argument("--mode", choices=["fast", "ultra"], default="fast", help="fast (about 2s) or ultra (slower, more careful). Default: fast.")
    p_cs.add_argument("--country", dest="countries", action="append", default=None, help="Two-letter HQ country code such as US (repeatable).")
    p_cs.add_argument("--employees-min", type=int, default=None, help="Smallest headcount to include.")
    p_cs.add_argument("--employees-max", type=int, default=None, help="Largest headcount to include.")
    p_cs.add_argument("--funding-stage", dest="funding_stages", action="append", default=None, help="Keep only this funding stage, e.g. series_b (repeatable, checked locally).")
    p_cs.add_argument("--raised-since", default=None, help="Keep only companies with a round on or after this date (YYYY-MM-DD, checked locally).")
    p_cs.add_argument("--min-funding-usd", type=int, default=None, help="Keep only companies with at least this much total funding (checked locally).")
    p_cs.add_argument("--pages", type=int, default=1, help=f"Result pages to fetch (1-{MAX_PAGES}, default: 1). Each page costs credits.")
    p_cs.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_cs.add_argument("--out-md", default=None, help="Optional Markdown table output path.")
    p_cs.add_argument("--out-json", default=None, help="Optional JSON output path.")
    p_cs.add_argument("--out-csv", default=None, help="Optional CSV output path.")

    p_cl = sub.add_parser("company-lookalikes", help="Find companies similar to a seed domain (2 cr fast per page, +1 cr with --auto-profile).")
    p_cl.add_argument("--domain", required=True, help="Seed company domain, e.g. linear.app. It is left out of the results.")
    p_cl.add_argument("--description", default=None, help="Optional short description of what the seed company does.")
    p_cl.add_argument("--region", default=None, help="Optional region to add to the search, e.g. 'Europe'.")
    p_cl.add_argument("--auto-profile", action="store_true", help="Read the seed homepage first (1 cr) to describe it when --description is not given.")
    p_cl.add_argument("--mode", choices=["fast", "ultra"], default="fast", help="fast (about 2s) or ultra (slower, more careful). Default: fast.")
    p_cl.add_argument("--country", dest="countries", action="append", default=None, help="Two-letter HQ country code such as US (repeatable).")
    p_cl.add_argument("--employees-min", type=int, default=None, help="Smallest headcount to include.")
    p_cl.add_argument("--employees-max", type=int, default=None, help="Largest headcount to include.")
    p_cl.add_argument("--pages", type=int, default=1, help=f"Result pages to fetch (1-{MAX_PAGES}, default: 1). Each page costs credits.")
    p_cl.add_argument("--zdr", action="store_true", help="Request Zero Data Retention.")
    p_cl.add_argument("--out-md", default=None, help="Optional Markdown table output path.")
    p_cl.add_argument("--out-json", default=None, help="Optional JSON output path.")
    p_cl.add_argument("--out-csv", default=None, help="Optional CSV output path.")

    return parser


def _needs_key(args: argparse.Namespace) -> bool:
    if args.command == "quick-read" and not args.keyed:
        return False
    if args.command == "changelog-watch" and (
        args.action == "verify-webhook" or (args.action in {"create", "delete"} and args.dry_run)
    ):
        return False
    if args.command in {"pricing-watch", "sitemap-watch", "search-watch", "careers-watch", "tos-watch"} and args.dry_run:
        return False
    if args.command == "logo-embed" and not args.search and not args.resolve_ticker:
        return False
    if args.command == "policy-guard" and args.dry_run and args.action in {"create-policy", "scrape"}:
        return False
    if args.command == "mcp-config":
        return False
    if args.command == "profile-reader" and args.action == "scrape" and args.dry_run:
        return False
    if args.command == "fallback-read" and not args.allow_keyed and not args.query:
        return False
    return True


def _validate_cli_output_paths(args: argparse.Namespace) -> None:
    output_attrs = (
        ("receipt", "--receipt"),
        ("out", "--out"),
        ("out_md", "--out-md"),
        ("out_json", "--out-json"),
        ("out_csv", "--out-csv"),
        ("out_css", "--out-css"),
        ("out_design_md", "--out-design-md"),
        ("out_html", "--out-html"),
        ("state_file", "--state-file"),
    )
    input_attrs = (
        ("key_file", "--key-file"),
        ("schema_file", "--schema-file"),
        ("actions_file", "--actions-file"),
        ("format_file", "--format-file"),
        ("urls_file", "--urls-file"),
        ("queries_file", "--queries-file"),
        ("claims_file", "--claims-file"),
        ("body_file", "--body-file"),
        ("secret_file", "--secret-file"),
        ("file", "file"),
    )
    extra_outputs: list[tuple[str, str | Path | None]] = [(flag, getattr(args, attr, None)) for attr, flag in output_attrs]
    if args.command == "kb-sync" and getattr(args, "out_dir", None):
        out_dir_raw = str(args.out_dir)
        if not out_dir_raw.strip():
            raise ContextDevError("--out-dir must not be empty.")
        out_dir_resolved = Path(out_dir_raw).resolve()
        extra_outputs.append(("--out-dir manifest", Path(out_dir_raw) / "SYNC_MANIFEST.json"))
        for check_attr, check_flag in (("receipt", "--receipt"), ("key_file", "--key-file")):
            c_val = getattr(args, check_attr, None)
            if not c_val:
                continue
            p_chk = Path(str(c_val)).expanduser().resolve() if check_flag == "--key-file" else Path(str(c_val)).resolve()
            if p_chk == out_dir_resolved or out_dir_resolved in p_chk.parents:
                raise ContextDevError(f"{check_flag} must not reside inside kb-sync --out-dir: {c_val}")
    validate_output_paths(
        *extra_outputs,
        input_pairs=tuple((flag, getattr(args, attr, None)) for attr, flag in input_attrs),
    )


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        _validate_cli_output_paths(args)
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
        elif args.command == "pricing-watch":
            result = run_pricing_watch(
                client,
                url=args.url,
                mode=args.mode,
                name=args.name,
                instructions=args.instructions,
                frequency_days=args.frequency_days,
                max_pages=args.max_pages,
                max_depth=args.max_depth,
                webhook_url=args.webhook_url,
                dry_run=args.dry_run,
            )
        elif args.command == "sitemap-watch":
            result = run_sitemap_watch(
                client,
                url=args.url,
                name=args.name,
                include=args.include,
                exclude=args.exclude,
                max_urls=args.max_urls,
                frequency_days=args.frequency_days,
                webhook_url=args.webhook_url,
                dry_run=args.dry_run,
            )
        elif args.command == "search-watch":
            result = run_search_watch(
                client,
                query=args.query,
                name=args.name,
                instructions=args.instructions,
                exact=args.exact,
                confidence_threshold=args.confidence_threshold,
                frequency_days=args.frequency_days,
                webhook_url=args.webhook_url,
                dry_run=args.dry_run,
            )
        elif args.command == "careers-watch":
            result = run_careers_watch(
                client,
                domain=args.domain,
                name=args.name,
                instructions=args.instructions,
                frequency_days=args.frequency_days,
                webhook_url=args.webhook_url,
                create_monitor=not args.discover_only,
                dry_run=args.dry_run,
            )
        elif args.command == "tos-watch":
            result = run_tos_watch(
                client,
                url=args.url,
                name=args.name,
                instructions=args.instructions,
                frequency_days=args.frequency_days,
                webhook_url=args.webhook_url,
                dry_run=args.dry_run,
            )
        elif args.command == "g2-pain":
            result = run_g2_pain(
                client,
                product_slug=args.slug,
                stars=args.stars,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "app-gaps":
            result = run_app_gaps(
                client,
                app_store_url=args.app_store_url,
                google_play_url=args.google_play_url,
                max_rating=args.max_rating,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "competitor-matrix":
            result = run_competitor_matrix(
                client,
                query=args.query,
                mode=args.mode,
                countries=args.countries,
                news_limit=args.news_limit,
                zdr=args.zdr,
                out_csv=args.out_csv,
                out_md=args.out_md,
            )
        elif args.command == "email-onboard":
            result = run_email_onboard(
                client,
                email=args.email,
                zdr=args.zdr,
                out_json=args.out_json,
            )
        elif args.command == "answers-dossier":
            fmt = None
            if args.format_file:
                try:
                    loaded = json.loads(Path(args.format_file).read_text(encoding="utf-8"))
                except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                    raise ContextDevError(f"Failed to read JSON --format-file: {exc}") from exc
                if not isinstance(loaded, dict):
                    raise ContextDevError("--format-file must contain a JSON object.")
                fmt = loaded
            result = run_answers_dossier(
                client,
                task=args.task,
                mode=args.mode,
                json_format=fmt,
                sources=args.sources,
                exclude_sources=args.exclude_sources,
                timeout_ms=args.timeout_ms,
                zdr=args.zdr,
                out_json=args.out_json,
            )
        elif args.command == "maps-reviews":
            result = run_maps_reviews(
                client,
                url=args.url,
                sort=args.sort,
                limit=args.limit,
                max_rating=args.max_rating,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "local-leads":
            result = run_local_leads(
                client,
                query=args.query,
                enrich_contacts=args.enrich_contacts,
                include_phones=args.include_phones,
                out_csv=args.out_csv,
                out_json=args.out_json,
            )
        elif args.command == "hospitality-radar":
            result = run_hospitality_radar(
                client,
                yelp_url=args.yelp_url,
                tripadvisor_url=args.tripadvisor_url,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "yelp-rank":
            result = run_yelp_rank(
                client,
                desc=args.desc,
                location=args.location,
                out_csv=args.out_csv,
                out_md=args.out_md,
            )
        elif args.command == "rental-cars":
            result = run_rental_cars(
                client,
                brand=args.brand,
                keyword=args.keyword,
                pickup_code=args.pickup_code,
                return_code=args.return_code,
                pickup_date=args.pickup_date,
                return_date=args.return_date,
                country=args.country,
                age=args.age,
                out_json=args.out_json,
            )
        elif args.command == "tx-clean":
            result = run_tx_clean(
                client,
                descriptor=args.descriptor,
                mcc=args.mcc,
                country=args.country,
                city=args.city,
                high_confidence_only=args.high_confidence_only,
                zdr=args.zdr,
                out_json=args.out_json,
            )
        elif args.command == "logo-embed":
            use_client = client if (args.search or args.resolve_ticker) else None
            result = run_logo_embed(
                use_client,
                domain=args.domain,
                ticker=args.ticker,
                ticker_exchange=args.exchange,
                public_client_id=args.public_client_id,
                theme=args.theme,
                logo_type=args.logo_type,
                search_query=args.search,
                resolve_ticker=args.resolve_ticker,
            )
        elif args.command == "product-track":
            result = run_product_track(
                client,
                url=args.url,
                dedupe_images=not args.no_dedupe_images,
                fresh=args.fresh,
                zdr=args.zdr,
                out_json=args.out_json,
            )
        elif args.command == "people-find":
            result = run_people_find(
                client,
                query=args.query,
                mode=args.mode,
                countries=args.countries,
                min_years=args.min_years,
                zdr=args.zdr,
                out_csv=args.out_csv,
                out_json=args.out_json,
            )
        elif args.command == "styleguide-kit":
            result = run_styleguide_kit(
                client,
                domain=args.domain,
                color_scheme=args.color_scheme,
                zdr=args.zdr,
                out_css=args.out_css,
                out_design_md=args.out_design_md,
                out_json=args.out_json,
            )
            if args.out_css is None and args.out_design_md is None:
                print(result["tokens_css"], end="")
                if args.receipt:
                    client.ledger.save(args.receipt)
                return 0
            result = {k: v for k, v in result.items() if k != "tokens_css"}
        elif args.command == "theme-diff":
            result = run_theme_diff(
                client,
                domain=args.domain,
                zdr=args.zdr,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "brand-kit":
            result = run_brand_kit(
                client,
                domain=args.domain,
                zdr=args.zdr,
                out_md=args.out_md,
                out_html=args.out_html,
                out_json=args.out_json,
            )
        elif args.command == "ui-snap":
            actions = None
            if args.actions_file is not None:
                try:
                    loaded_actions = json.loads(Path(args.actions_file).read_text(encoding="utf-8"))
                except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                    raise ContextDevError(f"Failed to read JSON --actions-file: {exc}") from exc
                if not isinstance(loaded_actions, list):
                    raise ContextDevError("--actions-file must contain a JSON array of 1 to 5 browser action objects.")
                actions = loaded_actions
            result = run_ui_snap(
                client,
                url=args.url,
                out_image=args.out,
                area="fullPage" if args.full_page else "viewport",
                selector=args.selector,
                img_format=args.img_format,
                actions=actions,
                zdr=args.zdr,
            )
        elif args.command == "asset-audit":
            result = run_asset_audit(
                client,
                url=args.url,
                enrich=args.enrich,
                dedupe_visual=args.dedupe_visual,
                zdr=args.zdr,
                out_csv=args.out_csv,
                out_json=args.out_json,
            )
        elif args.command == "link-audit":
            result = run_link_audit(
                client,
                url=args.url,
                zdr=args.zdr,
                out_csv=args.out_csv,
                out_md=args.out_md,
            )
        elif args.command == "scholar-brief":
            result = run_scholar_brief(
                client,
                query=args.query,
                sort=args.sort,
                limit=args.limit,
                from_date=args.from_date,
                to_date=args.to_date,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "entity-news":
            result = run_entity_news(
                client,
                domain=args.domain,
                ticker=args.ticker,
                exchange=args.exchange,
                name=args.name,
                isin=args.isin,
                limit=args.limit,
                dedupe_stories=not args.no_dedupe_stories,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "page-extract":
            try:
                loaded_schema = json.loads(Path(args.schema_file).read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise ContextDevError(f"Failed to read JSON --schema-file: {exc}") from exc
            result = run_page_extract(
                client,
                url=args.url,
                schema=loaded_schema,
                instructions=args.instructions,
                zdr=args.zdr,
                out_json=args.out_json,
            )
        elif args.command == "framework-distill":
            result = run_framework_distill(
                client,
                topic=args.topic,
                question=args.question,
                max_pages=args.max_pages,
                max_chars=args.max_chars,
                extra_block_domains=args.block_domain,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "policy-guard":
            use_client = None if (args.dry_run and args.action in {"create-policy", "scrape"}) else client
            result = run_policy_guard(
                use_client,
                action=args.action,
                url=args.url,
                name=args.name,
                allow_domains=args.allow_domain,
                block_domains=args.block_domain,
                policy_ids=args.policy_id,
                applies_to=args.applies_to,
                zdr=args.zdr,
                dry_run=args.dry_run,
                out_md=args.out_md,
            )
            if args.action == "scrape" and not args.dry_run:
                if args.out_md is None:
                    print(result["markdown"])
                    if args.receipt:
                        client.ledger.save(args.receipt)
                    return 0
                result = {k: v for k, v in result.items() if k != "markdown"}
        elif args.command == "mcp-config":
            use_client = client if args.verify_keyless else None
            result = run_mcp_config(
                use_client,
                target_client=args.client,
                verify_keyless=args.verify_keyless,
                verify_url=args.verify_url,
                out_json=args.out_json,
            )
        elif args.command == "highlights-save":
            result = run_highlights_save(
                client,
                url=args.url,
                query=args.query,
                max_chars=args.max_chars,
                compare_markdown=not args.no_compare_markdown,
                zdr=args.zdr,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "profile-reader":
            use_client = None if (args.action == "scrape" and args.dry_run) else client
            result = run_profile_reader(
                use_client,
                action=args.action,
                url=args.url,
                profile_id=args.profile_id,
                create_new_profile=args.new_profile,
                dry_run=args.dry_run,
                zdr=args.zdr,
                out_md=args.out_md,
            )
            if args.action == "scrape" and not args.dry_run:
                if args.out_md is None:
                    print(result["markdown"])
                    if args.receipt:
                        client.ledger.save(args.receipt)
                    return 0
                result = {k: v for k, v in result.items() if k != "markdown"}
        elif args.command == "kb-sync":
            result = run_kb_sync(
                client,
                start_url=args.url,
                out_dir=args.out_dir,
                url_regex=args.url_regex,
                max_new_pages=args.max_new_pages,
                force=args.force,
                zdr=args.zdr,
            )
        elif args.command == "fallback-read":
            result = run_fallback_read(
                client,
                url=args.url,
                query=args.query,
                allow_keyed=args.allow_keyed,
                out_md=args.out_md,
            )
            if args.out_md is None:
                print(result["content"])
                if args.receipt:
                    client.ledger.save(args.receipt)
                return 0
            result = {k: v for k, v in result.items() if k != "content"}
        elif args.command == "newsletter-engine":
            result = run_newsletter_engine(
                client,
                topic=args.topic,
                subreddit=args.subreddit,
                youtube_url=args.youtube_url,
                news_limit=args.news_limit,
                reddit_limit=args.reddit_limit,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "guest-prep":
            result = run_guest_prep(
                client,
                guest_name=args.guest,
                company_domain=args.company_domain,
                youtube_url=args.youtube_url,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "question-bank":
            result = run_question_bank(
                client,
                subreddit=args.subreddit,
                tiktok_tag=args.tiktok_tag,
                limit=args.limit,
                out_csv=args.out_csv,
                out_md=args.out_md,
            )
        elif args.command == "sponsor-card":
            result = run_sponsor_card(
                client,
                domain=args.domain,
                public_client_id=args.public_client_id,
                cta_url=args.cta_url,
                out_html=args.out_html,
                out_md=args.out_md,
            )
            if args.out_html is not None:
                result = {k: v for k, v in result.items() if k != "card_html"}
        elif args.command == "tutorial-check":
            claims = list(args.claim)
            if args.claims_file is not None:
                try:
                    c_lines = Path(args.claims_file).read_text(encoding="utf-8").splitlines()
                except (OSError, UnicodeError) as exc:
                    raise ContextDevError(f"Failed to read --claims-file: {exc}") from exc
                claims.extend(ln.strip() for ln in c_lines if ln.strip() and not ln.strip().startswith("#"))
            result = run_tutorial_check(
                client,
                docs_url=args.docs_url,
                claims=claims,
                max_chars=args.max_chars,
                out_md=args.out_md,
                out_json=args.out_json,
            )
        elif args.command == "company-search":
            result = run_company_search(
                client,
                query=args.query,
                mode=args.mode,
                countries=args.countries,
                employees_min=args.employees_min,
                employees_max=args.employees_max,
                funding_stages=args.funding_stages,
                raised_since=args.raised_since,
                min_funding_usd=args.min_funding_usd,
                pages=args.pages,
                zdr=args.zdr,
                out_md=args.out_md,
                out_json=args.out_json,
                out_csv=args.out_csv,
            )
        elif args.command == "company-lookalikes":
            result = run_company_lookalikes(
                client,
                domain=args.domain,
                description=args.description,
                region=args.region,
                auto_profile=args.auto_profile,
                mode=args.mode,
                countries=args.countries,
                employees_min=args.employees_min,
                employees_max=args.employees_max,
                pages=args.pages,
                zdr=args.zdr,
                out_md=args.out_md,
                out_json=args.out_json,
                out_csv=args.out_csv,
            )
        else:
            parser.error(f"Unknown command: {args.command}")

        if args.receipt:
            client.ledger.save(args.receipt)

        print(json.dumps(result, indent=2, ensure_ascii=False))
        return exit_code
    except (ContextDevError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
