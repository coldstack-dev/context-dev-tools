"""Suite 10: Solo Creators, Newsletter Writers & Indie Educators for Context.dev.

Tools:
46. newsletter-engine - Combine /v1/news/search + reddit-subreddit (+ optional YouTube) into a weekly outline (2-3 cr)
47. guest-prep        - Build a 1-page podcast/YouTube guest dossier from web search + optional Brand/YouTube (1-13 cr)
48. question-bank     - Mine audience questions from Reddit (+ optional TikTok) into a CSV/Markdown content bank (1-2 cr)
49. sponsor-card      - Generate sponsor media-kit card + Logo Link embed + HTML snippet from domain (0-10 cr)
50. tutorial-check    - Fact-check tutorial claims against official docs via Highlights (2 cr/claim)
"""

from __future__ import annotations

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
    atomic_write_text,
    validate_output_paths,
    validate_public_url,
)

_SUBREDDIT_RE = re.compile(r"\A[A-Za-z0-9_]{2,30}\Z")
_HASHTAG_RE = re.compile(r"\A[A-Za-z0-9_]{1,60}\Z")
_DOMAIN_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)
_CLIENT_ID_RE = re.compile(r"\A[A-Za-z0-9_-]{1,120}\Z")
_HEX_COLOR_RE = re.compile(r"\A#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{5})?\Z")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
_QUESTION_PREFIX_RE = re.compile(
    r"\A(?:how|why|what|when|where|which|who|can|could|should|is|are|do|does|did|has|have|anyone|anybody)\b",
    re.IGNORECASE,
)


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


def _normalize_subreddit(raw: str) -> str:
    s = _reject_newlines(raw, "subreddit")
    if s.lower().startswith("r/"):
        s = s[2:]
    if not _SUBREDDIT_RE.match(s):
        raise ContextDevError(f"Invalid subreddit name: {raw!r}")
    return s


def _validate_youtube_url(raw: str) -> str:
    clean = validate_public_url(_reject_newlines(raw, "youtube_url"))
    parts = urllib.parse.urlsplit(clean)
    host = (parts.hostname or "").lower()
    if host not in _YOUTUBE_HOSTS:
        raise ContextDevError(f"Expected a YouTube video URL, got: {raw!r}")
    path = parts.path or ""
    if host == "youtu.be":
        segs = [s for s in path.split("/") if s]
        if len(segs) == 1 and not path.startswith("//") and "//" not in path:
            return clean
        raise ContextDevError(f"Expected a youtu.be/<video_id> URL, got: {raw!r}")
    if path == "/watch":
        qs = urllib.parse.parse_qs(parts.query)
        if qs.get("v") and qs["v"][0].strip():
            return clean
        raise ContextDevError(f"Expected a YouTube /watch?v=<id> URL, got: {raw!r}")
    m_vid = re.match(r"\A/(?:shorts|live|embed)/([A-Za-z0-9_-]{6,32})/?\Z", path)
    if m_vid and m_vid.group(1).lower() != "videoseries":
        return clean
    raise ContextDevError(f"Expected a YouTube video, Short, Live, or embed URL, got: {raw!r}")


_MD_SPECIAL_RE = re.compile(r"([\\`*_~\[\]()#!|+\-=>.])")


def _safe_md_inline(text: Any) -> str:
    flat = str(text or "").replace("\r", " ").replace("\n", " ").strip()
    escaped_html = html.escape(flat, quote=False)
    return _MD_SPECIAL_RE.sub(r"\\\1", escaped_html)


def _safe_md_url(raw_url: Any) -> str:
    s = str(raw_url or "").strip()
    try:
        clean = validate_public_url(s)
    except ContextDevError:
        return ""
    return (
        clean.replace("\\", "%5C")
        .replace(" ", "%20")
        .replace("(", "%28")
        .replace(")", "%29")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )


def _safe_md_fenced(text: Any) -> str:
    body = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace("~~~~", "~~~ ~")
    return f"~~~~text\n{body}\n~~~~"


def run_newsletter_engine(
    client: ContextDevClient,
    *,
    topic: str,
    subreddit: str,
    youtube_url: str | None = None,
    news_limit: int = 8,
    reddit_limit: int = 10,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Combine News Search (1 cr) + Reddit subreddit top/week (1 cr) + optional YouTube (1 cr) into an outline."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    clean_topic = _reject_newlines(topic, "topic")
    if len(clean_topic) < 2 or len(clean_topic) > 1000:
        raise ContextDevError("topic must be between 2 and 1,000 characters.")
    sub = _normalize_subreddit(subreddit)
    clean_yt = _validate_youtube_url(youtube_url) if youtube_url is not None else None
    if news_limit < 1 or news_limit > 50:
        raise ContextDevError("news_limit must be between 1 and 50.")
    if reddit_limit < 1 or reddit_limit > 100:
        raise ContextDevError("reddit_limit must be between 1 and 100.")

    n_resp = client.request_json(
        "POST",
        "/news/search",
        json_body={"searchBy": {"type": "natural_language", "query": clean_topic}, "limit": news_limit},
        note="newsletter news/search",
    )
    news_items = [
        {
            "title": a.get("title") or "",
            "url": a.get("url") or "",
            "source": (a.get("source") or {}).get("name") if isinstance(a.get("source"), dict) else "",
            "published_at": a.get("published_at"),
        }
        for a in (n_resp.get("data") or [])
        if isinstance(a, dict)
    ]

    r_url = f"https://www.reddit.com/r/{sub}/top/?t=week"
    r_resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": r_url,
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": "reddit-subreddit", "limit": reddit_limit},
        },
        note=f"newsletter reddit r/{sub}",
    )
    r_parsed = r_resp.get("parsed") if isinstance(r_resp, dict) else None
    if not isinstance(r_parsed, dict) or not r_parsed.get("success") or not isinstance(r_parsed.get("data"), dict):
        err_code = (r_parsed or {}).get("error_code") if isinstance(r_parsed, dict) else None
        msg = (r_parsed or {}).get("message") if isinstance(r_parsed, dict) else "Reddit subreddit parse failed"
        raise ContextDevError(f"Reddit parse failed ({err_code or 'PARSE_ERROR'}): {msg}", error_code=err_code)
    r_data = r_parsed["data"]
    raw_posts = r_data.get("posts")
    if not isinstance(raw_posts, list):
        raise ContextDevError("Reddit parse response was missing a valid 'posts' list.")
    reddit_posts = [
        {
            "title": p.get("title") or "",
            "score": p.get("score"),
            "num_comments": p.get("num_comments"),
            "url": p.get("permalink") or p.get("url") or "",
        }
        for p in raw_posts[:reddit_limit]
        if isinstance(p, dict)
    ]

    yt_excerpt: str | None = None
    if clean_yt:
        y_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={"url": clean_yt, "formats": {"markdown": True}},
            note="newsletter youtube transcript",
        )
        mwrap = y_resp.get("markdown") if isinstance(y_resp, dict) else None
        if isinstance(mwrap, dict) and mwrap.get("success"):
            yt_excerpt = str(mwrap.get("data") or "")[:1500]

    result = {
        "topic": clean_topic,
        "subreddit": sub,
        "news_count": len(news_items),
        "reddit_count": len(reddit_posts),
        "youtube_included": yt_excerpt is not None,
        "credits_used": client.ledger.total_credits,
        "news": news_items,
        "reddit_posts": reddit_posts,
        "youtube_excerpt_chars": len(yt_excerpt) if yt_excerpt is not None else 0,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Weekly Newsletter Outline: {_safe_md_inline(clean_topic)}",
            "",
            f"- **News stories:** {len(news_items)} | **r/{sub} top posts:** {len(reddit_posts)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
            "## Top Industry News",
        ]
        for a in news_items:
            u = _safe_md_url(a["url"])
            title_s = _safe_md_inline(a["title"])
            src_s = _safe_md_inline(a["source"])
            lines.append(f"- [{title_s}]({u}) ({src_s})" if u else f"- {title_s} ({src_s})")
        lines.extend(["", f"## Community Pulse (r/{sub})"])
        for p in reddit_posts:
            u = _safe_md_url(p["url"])
            title_s = _safe_md_inline(p["title"])
            meta = f"({_safe_md_inline(p.get('score'))} pts, {_safe_md_inline(p.get('num_comments'))} comments)"
            lines.append(f"- [{title_s}]({u}) {meta}" if u else f"- {title_s} {meta}")
        if yt_excerpt:
            lines.extend(["", "## Featured Video Notes", "", _safe_md_fenced(yt_excerpt)])
        atomic_write_text(out_md, "\n".join(lines) + "\n")
    return result


def run_guest_prep(
    client: ContextDevClient,
    *,
    guest_name: str,
    company_domain: str | None = None,
    youtube_url: str | None = None,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Build a podcast/YouTube guest prep dossier from web search (1 cr) + optional Brand (10 cr) & YouTube (2 cr)."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    clean_guest = _reject_newlines(guest_name, "guest_name")
    clean_domain: str | None = None
    if company_domain is not None:
        d = _reject_newlines(company_domain, "company_domain").lower()
        if not _DOMAIN_RE.match(d) or len(d) > 253:
            raise ContextDevError(f"Invalid company_domain: {company_domain!r}")
        clean_domain = d
    clean_yt = _validate_youtube_url(youtube_url) if youtube_url is not None else None

    s_resp = client.request_json(
        "POST",
        "/web/search",
        json_body={"query": f'"{clean_guest}" interview OR podcast OR talk'},
        note="guest-prep web search",
    )
    appearances = [
        {
            "title": r.get("title") or "",
            "url": r.get("url") or "",
            "description": r.get("description") or "",
        }
        for r in (s_resp.get("results") or s_resp.get("data") or [])[:10]
        if isinstance(r, dict)
    ]

    company: dict[str, Any] | None = None
    if clean_domain:
        b_resp = client.request_json(
            "POST",
            "/brand/retrieve",
            json_body={"type": "by_domain", "domain": clean_domain},
            note=f"guest-prep brand {clean_domain}",
        )
        b = b_resp.get("brand") if isinstance(b_resp, dict) else None
        if isinstance(b, dict):
            company = {
                "title": b.get("title"),
                "domain": b.get("domain"),
                "description": b.get("description"),
                "employees": (b.get("employees") or {}).get("range") if isinstance(b.get("employees"), dict) else None,
            }

    yt_highlights: list[str] = []
    if clean_yt:
        y_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": clean_yt,
                "formats": {"highlights": True},
                "highlightsParams": {
                    "query": f"Key opinions, stories, and memorable quotes from {clean_guest}",
                    "maxCharacters": 2000,
                },
            },
            note="guest-prep youtube highlights",
        )
        hwrap = y_resp.get("highlights") if isinstance(y_resp, dict) else None
        if isinstance(hwrap, dict) and hwrap.get("success"):
            yt_highlights = [str(p) for p in (hwrap.get("data") or []) if isinstance(p, str)]

    result = {
        "guest_name": clean_guest,
        "appearances_found": len(appearances),
        "company": company,
        "youtube_highlights_count": len(yt_highlights),
        "credits_used": client.ledger.total_credits,
        "appearances": appearances,
        "youtube_highlights": yt_highlights,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Guest Prep Dossier: {_safe_md_inline(clean_guest)}",
            "",
            f"- **Appearances found:** {len(appearances)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        if company:
            lines.extend(
                [
                    "## Company Context",
                    f"- **Name:** {_safe_md_inline(company.get('title'))} ({_safe_md_inline(company.get('domain'))})",
                    f"- **Summary:** {_safe_md_inline(company.get('description'))}",
                    "",
                ]
            )
        lines.append("## Recent Talks & Interviews")
        for a in appearances:
            u = _safe_md_url(a["url"])
            t_s = _safe_md_inline(a["title"])
            d_s = _safe_md_inline(a["description"])[:180]
            lines.append(f"- [{t_s}]({u}) - {d_s}" if u else f"- {t_s} - {d_s}")
        if yt_highlights:
            lines.extend(["", "## Past Video Highlights", ""])
            for h in yt_highlights:
                lines.append(_safe_md_fenced(h))
                lines.append("")
        atomic_write_text(out_md, "\n".join(lines) + "\n")
    return result


def run_question_bank(
    client: ContextDevClient,
    *,
    subreddit: str,
    tiktok_tag: str | None = None,
    limit: int = 25,
    out_csv: str | Path | None = None,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Mine real audience questions from Reddit (1 cr) + optional TikTok tag (1 cr) into a content bank."""
    validate_output_paths(("--out-csv", out_csv), ("--out-md", out_md))
    sub = _normalize_subreddit(subreddit)
    clean_tag: str | None = None
    if tiktok_tag is not None:
        raw_t = _reject_newlines(tiktok_tag, "tiktok_tag")
        t = raw_t[1:] if raw_t.startswith("#") else raw_t
        if not _HASHTAG_RE.match(t):
            raise ContextDevError(f"Invalid tiktok_tag: {tiktok_tag!r}")
        clean_tag = t
    if limit < 1 or limit > 200:
        raise ContextDevError("limit must be between 1 and 200.")

    r_resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": f"https://www.reddit.com/r/{sub}/top/?t=month",
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": "reddit-subreddit", "limit": limit},
        },
        note=f"question-bank reddit r/{sub}",
    )
    r_parsed = r_resp.get("parsed") if isinstance(r_resp, dict) else None
    if not isinstance(r_parsed, dict) or not r_parsed.get("success") or not isinstance(r_parsed.get("data"), dict):
        err_code = (r_parsed or {}).get("error_code") if isinstance(r_parsed, dict) else None
        msg = (r_parsed or {}).get("message") if isinstance(r_parsed, dict) else "Reddit subreddit parse failed"
        raise ContextDevError(f"Reddit parse failed ({err_code or 'PARSE_ERROR'}): {msg}", error_code=err_code)
    r_data = r_parsed["data"]
    raw_posts = r_data.get("posts")
    if not isinstance(raw_posts, list):
        raise ContextDevError("Reddit parse response was missing a valid 'posts' list.")
    posts = [p for p in raw_posts if isinstance(p, dict)]

    questions: list[dict[str, Any]] = []
    for p in posts:
        title = str(p.get("title") or "").strip()
        if "?" in title or _QUESTION_PREFIX_RE.match(title):
            questions.append(
                {
                    "platform": f"reddit/r/{sub}",
                    "question": title,
                    "engagement": p.get("score") or 0,
                    "url": p.get("permalink") or p.get("url") or "",
                }
            )

    tiktok_scanned = 0
    if clean_tag:
        t_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": f"https://www.tiktok.com/tag/{clean_tag}",
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "tiktok-feed"},
            },
            note=f"question-bank tiktok #{clean_tag}",
        )
        t_parsed = t_resp.get("parsed") if isinstance(t_resp, dict) else None
        if not isinstance(t_parsed, dict) or not t_parsed.get("success"):
            err_code = (t_parsed or {}).get("error_code") if isinstance(t_parsed, dict) else None
            msg = (t_parsed or {}).get("message") if isinstance(t_parsed, dict) else "TikTok feed parse failed"
            raise ContextDevError(f"TikTok parse failed ({err_code or 'PARSE_ERROR'}): {msg}", error_code=err_code)
        t_data = t_parsed.get("data")
        if isinstance(t_data, list):
            videos = t_data
        elif isinstance(t_data, dict):
            raw_v = t_data.get("videos") if "videos" in t_data else t_data.get("items")
            if not isinstance(raw_v, list):
                raise ContextDevError("TikTok feed response was missing a valid videos list.")
            videos = raw_v
        else:
            raise ContextDevError("TikTok feed response returned malformed data.")
        for v in videos:
            if not isinstance(v, dict):
                continue
            tiktok_scanned += 1
            desc = str(v.get("description") or v.get("desc") or "").strip()
            if "?" in desc or _QUESTION_PREFIX_RE.match(desc):
                questions.append(
                    {
                        "platform": f"tiktok/#{clean_tag}",
                        "question": desc[:240],
                        "engagement": v.get("play_count") or v.get("digg_count") or 0,
                        "url": v.get("url") or v.get("share_url") or "",
                    }
                )

    if out_csv is not None:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["platform", "question", "engagement", "url"])
        writer.writeheader()
        for row in questions:
            writer.writerow({k: _safe_csv_cell(v) for k, v in row.items()})
        atomic_write_text(out_csv, buf.getvalue())

    if out_md is not None:
        lines = [
            f"# Audience Question Bank (r/{sub})",
            "",
            f"- **Reddit posts scanned:** {len(posts)} | **TikTok videos scanned:** {tiktok_scanned} | **Questions extracted:** {len(questions)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for q in questions[:40]:
            lines.append(
                f"- `[{q['platform']}]` **{_safe_md_inline(q['question'])}** ({_safe_md_inline(q['engagement'])})"
            )
        atomic_write_text(out_md, "\n".join(lines) + "\n")

    return {
        "subreddit": sub,
        "tiktok_tag": clean_tag,
        "posts_scanned": len(posts),
        "tiktok_scanned": tiktok_scanned,
        "questions_found": len(questions),
        "credits_used": client.ledger.total_credits,
        "questions": questions,
    }


def run_sponsor_card(
    client: ContextDevClient,
    *,
    domain: str,
    public_client_id: str = "YOUR_LOGOLINK_CLIENT_ID",
    cta_url: str | None = None,
    out_html: str | Path | None = None,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a sponsor card with Brand metadata + zero-rehost Logo Link embed (10 cr std; 0 cr on context.dev)."""
    validate_output_paths(("--out-html", out_html), ("--out-md", out_md))
    d = _reject_newlines(domain, "domain").lower()
    if not _DOMAIN_RE.match(d) or len(d) > 253:
        raise ContextDevError(f"Invalid domain: {domain!r}")
    cid = _reject_newlines(public_client_id, "public_client_id")
    if not _CLIENT_ID_RE.match(cid):
        raise ContextDevError("public_client_id must contain only letters, digits, hyphens, or underscores (1-120 chars).")
    target_cta = validate_public_url(_reject_newlines(cta_url, "cta_url")) if cta_url is not None else f"https://{d}"

    resp = client.request_json(
        "POST",
        "/brand/retrieve",
        json_body={"type": "by_domain", "domain": d},
        note=f"sponsor-card brand {d}",
    )
    brand = resp.get("brand") if isinstance(resp, dict) else None
    if not isinstance(brand, dict):
        raise ContextDevError(f"Sponsor brand not found for domain: {d!r}")

    title = str(brand.get("title") or d)
    description = str(brand.get("description") or f"Sponsored by {title}.")
    colors = [
        str(c.get("hex")).strip()
        for c in (brand.get("colors") or [])
        if isinstance(c, dict) and isinstance(c.get("hex"), str) and _HEX_COLOR_RE.match(c["hex"].strip())
    ]
    accent = colors[0] if colors else "#111827"
    logo_link = f"https://logos.context.dev/?{urllib.parse.urlencode({'publicClientId': cid, 'domain': d, 'theme': 'light', 'type': 'icon'})}"

    card_html = (
        '<div style="border:1px solid #e5e7eb;border-left:4px solid '
        f'{accent};border-radius:8px;padding:16px;font-family:system-ui,sans-serif;max-width:560px;">\n'
        '  <div style="display:flex;align-items:center;gap:12px;">\n'
        f'    <img src="{html.escape(logo_link, quote=True)}" alt="{html.escape(title, quote=True)} logo" width="36" height="36" loading="lazy" />\n'
        f'    <strong><a href="{html.escape(target_cta, quote=True)}" style="color:#111827;text-decoration:none;">{html.escape(title)}</a></strong>\n'
        "  </div>\n"
        f'  <p style="margin:10px 0 0;color:#374151;font-size:14px;line-height:1.5;">{html.escape(description)}</p>\n'
        "</div>\n"
    )

    if out_html is not None:
        atomic_write_text(out_html, card_html)
    if out_md is not None:
        safe_cta = _safe_md_url(target_cta)
        md = (
            f"### Sponsored by [{_safe_md_inline(title)}]({safe_cta})\n\n"
            f"{_safe_md_inline(description)}\n\n"
            f"- **Accent:** `{accent}`\n"
            f"- **Logo Link:** `{logo_link}`\n"
        )
        atomic_write_text(out_md, md)

    return {
        "domain": d,
        "title": title,
        "accent_color": accent,
        "cta_url": target_cta,
        "logo_link": logo_link,
        "credits_used": client.ledger.total_credits,
        "card_html": card_html,
    }


def run_tutorial_check(
    client: ContextDevClient,
    *,
    docs_url: str,
    claims: list[str],
    max_chars: int = 1200,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Fact-check tutorial claims against an official docs URL via Highlights (2 cr/claim)."""
    validate_output_paths(("--out-md", out_md), ("--out-json", out_json))
    clean_url = validate_public_url(_reject_newlines(docs_url, "docs_url"))
    if not claims or len(claims) > 10:
        raise ContextDevError("Provide between 1 and 10 claims to check.")
    clean_claims: list[str] = []
    for cl in claims:
        c_str = _reject_newlines(cl, "claim")
        if len(c_str) > 2000:
            raise ContextDevError("Each claim must be <= 2,000 characters.")
        clean_claims.append(c_str)
    if max_chars < 100 or max_chars > 20000:
        raise ContextDevError("max_chars must be between 100 and 20,000.")

    checks: list[dict[str, Any]] = []
    supported = 0
    failed = 0
    for claim in clean_claims:
        try:
            resp = client.request_json(
                "POST",
                "/web/scrape",
                json_body={
                    "url": clean_url,
                    "formats": {"highlights": True},
                    "highlightsParams": {"query": claim, "maxCharacters": max_chars},
                },
                note="tutorial-check highlights",
            )
            hwrap = resp.get("highlights") if isinstance(resp, dict) else None
            if isinstance(hwrap, dict) and hwrap.get("success") and isinstance(hwrap.get("data"), list):
                evidence = [p.strip() for p in hwrap["data"] if isinstance(p, str) and p.strip()]
                has_ev = len(evidence) > 0
                if has_ev:
                    supported += 1
                checks.append({"claim": claim, "evidence_found": has_ev, "evidence": evidence})
            else:
                failed += 1
                checks.append({"claim": claim, "evidence_found": False, "evidence": [], "error": "highlights_failed"})
        except ContextDevError as exc:
            failed += 1
            checks.append({"claim": claim, "evidence_found": False, "evidence": [], "error": str(exc)})

    result = {
        "docs_url": clean_url,
        "claims_checked": len(clean_claims),
        "claims_with_evidence": supported,
        "claims_failed": failed,
        "credits_used": client.ledger.total_credits,
        "checks": checks,
    }
    if out_json is not None:
        atomic_write_text(out_json, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if out_md is not None:
        lines = [
            f"# Tutorial Fact-Check: {_safe_md_url(clean_url) or _safe_md_inline(clean_url)}",
            "",
            f"- **Claims checked:** {len(clean_claims)} | **With evidence:** {supported} | **Errors:** {failed} | **Credits used:** `{client.ledger.total_credits}`",
            "",
        ]
        for idx, chk in enumerate(checks, 1):
            badge = "EVIDENCE FOUND" if chk["evidence_found"] else "REVIEW NEEDED"
            lines.append(f"## {idx}. [{badge}] {_safe_md_inline(chk['claim'])}")
            for ev in chk.get("evidence") or []:
                lines.append(_safe_md_fenced(ev[:400]))
                lines.append("")
            if chk.get("error"):
                lines.append(f"*Error: {_safe_md_inline(chk['error'])}*")
            lines.append("")
        atomic_write_text(out_md, "\n".join(lines))
    return result
