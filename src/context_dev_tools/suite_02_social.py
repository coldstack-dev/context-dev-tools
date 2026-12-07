"""Suite 2: Social Media & Voice-of-the-Customer Mining Tools for Context.dev.

Tools:
6. reddit-mine     — Search Reddit or a subreddit + pull up to 1,000 nested comments per post (1 cr/call)
7. tiktok-spy      — Pull TikTok hashtag/profile feeds, flag paid sponsors, and mine top comments (1 cr/call)
8. instagram-radar — Pull Instagram hashtag/profile feeds + deep post comments (1 cr/call)
9. youtube-vault   — Scrape timestamped YouTube transcripts (1 cr) or focused Q&A highlights (2 cr)
10. weekly-radar   — Idempotent [NEW]-only search digest diffed against local state.json (1 cr/query)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

from .client import ContextDevClient, ContextDevError, validate_public_url

ALLOWED_FRESHNESS = {"last_24_hours", "last_week", "last_month", "last_year"}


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


def _normalize_subreddit(name: str) -> str:
    cleaned = name.strip().strip("/")
    if cleaned.lower().startswith("r/"):
        cleaned = cleaned[2:]
    cleaned = cleaned.strip("/")
    if not cleaned:
        raise ContextDevError(f"Invalid subreddit name: {name!r}")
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


def _flatten_reddit_comments(comments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flat: list[dict[str, Any]] = []
    stack = list(reversed(comments))
    while stack:
        item = stack.pop()
        if not isinstance(item, dict):
            continue
        if not item.get("is_deleted") and item.get("body"):
            flat.append(item)
        replies = item.get("replies")
        if isinstance(replies, list):
            for rep in reversed(replies):
                stack.append(rep)
    return flat


def run_reddit_mine(
    client: ContextDevClient,
    *,
    query: str | None = None,
    subreddit: str | None = None,
    sort: str = "top",
    time_range: str = "month",
    limit: int = 25,
    deep_posts: int = 3,
    comment_limit: int = 100,
    out_md: str | Path | None = None,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Mine Reddit posts and deep nested comment trees without login or Reddit API keys."""
    if not query and not subreddit:
        raise ContextDevError("Provide --query, --subreddit, or both.")
    if limit < 1 or limit > 1000:
        raise ContextDevError("limit must be between 1 and 1000.")
    if comment_limit < 1 or comment_limit > 1000:
        raise ContextDevError("comment_limit must be between 1 and 1000.")
    if deep_posts < 0 or deep_posts > 25:
        raise ContextDevError("deep_posts must be between 0 and 25.")

    if query:
        q_enc = urllib.parse.urlencode({"q": query, "sort": sort, "t": time_range})
        if subreddit:
            sub = _normalize_subreddit(subreddit)
            url = f"https://www.reddit.com/r/{urllib.parse.quote(sub)}/search?{q_enc}"
        else:
            url = f"https://www.reddit.com/search?{q_enc}"
        parser = "reddit-search"
    else:
        sub = _normalize_subreddit(str(subreddit))
        tab = sort if sort in {"hot", "new", "top", "rising", "controversial"} else "top"
        url = f"https://www.reddit.com/r/{urllib.parse.quote(sub)}/{tab}/"
        if tab in {"top", "controversial"}:
            url += f"?t={urllib.parse.quote(time_range)}"
        parser = "reddit-subreddit"

    listing = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": url,
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": parser, "limit": limit},
        },
        note=f"{parser} limit={limit}",
    )
    data = _require_parsed(listing, parser)
    posts = data.get("posts") or []
    ranked = sorted(
        [p for p in posts if isinstance(p, dict)],
        key=lambda p: (p.get("score") or 0) + (p.get("comment_count") or 0) * 2,
        reverse=True,
    )

    deep_threads: list[dict[str, Any]] = []
    for post in ranked[:deep_posts]:
        post_url = post.get("url")
        if not post_url:
            continue
        sep = "&" if "?" in post_url else "?"
        thread_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": f"{post_url}{sep}sort=top",
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "reddit-post", "limit": comment_limit},
            },
            note=f"reddit-post comments<={comment_limit}",
        )
        tdata = _require_parsed(thread_resp, "reddit-post")
        flat = _flatten_reddit_comments(tdata.get("comments") or [])
        flat.sort(key=lambda c: c.get("score") or 0, reverse=True)
        deep_threads.append(
            {
                "post": tdata.get("post") or post,
                "comments_fetched": len(flat),
                "top_comments": [
                    {
                        "author": c.get("author"),
                        "score": c.get("score"),
                        "body": c.get("body"),
                        "url": c.get("url"),
                    }
                    for c in flat[:15]
                ],
            }
        )

    result = {
        "source_url": url,
        "parser": parser,
        "posts_found": len(ranked),
        "deep_threads_fetched": len(deep_threads),
        "credits_used": client.ledger.total_credits,
        "posts": [
            {
                "title": p.get("title"),
                "subreddit": p.get("subreddit"),
                "score": p.get("score"),
                "comment_count": p.get("comment_count"),
                "url": p.get("url"),
            }
            for p in ranked[:20]
        ],
        "deep_threads": deep_threads,
    }

    if out_json is not None:
        _atomic_write_text(Path(out_json), json.dumps(result, indent=2, ensure_ascii=False) + "\n")

    if out_md is not None:
        lines = [
            "# Reddit Pain & Feature Mine",
            "",
            f"- **Source:** {url}",
            f"- **Posts scanned:** {len(ranked)} | **Deep comment trees:** {len(deep_threads)} | **Credits used:** `{client.ledger.total_credits}`",
            "",
            "## Top Posts",
        ]
        for p in result["posts"][:10]:
            lines.append(
                f"- **[{p['score']}↑ / {p['comment_count']}c]** `r/{p['subreddit']}` — [{p['title']}]({p['url']})"
            )
        if deep_threads:
            lines.append("\n## Top Verbatim Comments")
            for th in deep_threads:
                post = th["post"]
                lines.append(f"\n### [{post.get('title')}]({post.get('url')})")
                for c in th["top_comments"][:6]:
                    excerpt = str(c.get("body") or "").replace("\n", " ").strip()[:300]
                    lines.append(f'- **[{c["score"]}↑ u/{c["author"]}]** "{excerpt}" ([link]({c["url"]}))')
        _atomic_write_text(Path(out_md), "\n".join(lines) + "\n")

    return result


def run_tiktok_spy(
    client: ContextDevClient,
    *,
    tag: str | None = None,
    profile: str | None = None,
    top_comments_for: int = 2,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull TikTok hashtag or profile videos, detect paid partnerships, and mine top comments."""
    if bool(tag) == bool(profile):
        raise ContextDevError("Provide exactly one of --tag or --profile.")
    if top_comments_for < 0 or top_comments_for > 15:
        raise ContextDevError("top_comments_for must be between 0 and 15.")

    if tag:
        clean_tag = tag.lstrip("#").strip()
        url = f"https://www.tiktok.com/tag/{urllib.parse.quote(clean_tag)}"
    else:
        clean_user = str(profile).lstrip("@").strip()
        url = f"https://www.tiktok.com/@{urllib.parse.quote(clean_user)}"

    feed_resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": url,
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": "tiktok-feed"},
        },
        note="tiktok-feed",
    )
    data = _require_parsed(feed_resp, "tiktok-feed")
    videos = [v for v in (data.get("videos") or []) if isinstance(v, dict)]
    videos.sort(
        key=lambda v: (v.get("comment_count") or v.get("comments_count") or 0) * 10
        + (v.get("like_count") or v.get("likes_count") or 0),
        reverse=True,
    )

    comment_threads: list[dict[str, Any]] = []
    for vid in videos[:top_comments_for]:
        vurl = vid.get("url")
        if not vurl:
            continue
        c_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": vurl,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "tiktok-comments"},
            },
            note="tiktok-comments",
        )
        cdata = _require_parsed(c_resp, "tiktok-comments")
        comments = sorted(
            [c for c in (cdata.get("comments") or []) if isinstance(c, dict)],
            key=lambda c: c.get("like_count") or 0,
            reverse=True,
        )
        comment_threads.append(
            {
                "video_url": vurl,
                "caption": vid.get("caption") or vid.get("description"),
                "paid_partnership": bool(vid.get("is_paid_partnership") or vid.get("paid_partnership")),
                "top_comments": [
                    {
                        "author": (c.get("author") or {}).get("username"),
                        "likes": c.get("like_count"),
                        "text": c.get("text"),
                    }
                    for c in comments[:10]
                ],
            }
        )

    result = {
        "source_url": url,
        "videos_found": len(videos),
        "paid_partnerships_detected": sum(
            1 for v in videos if v.get("is_paid_partnership") or v.get("paid_partnership")
        ),
        "credits_used": client.ledger.total_credits,
        "top_videos": [
            {
                "url": v.get("url"),
                "caption": v.get("caption") or v.get("description"),
                "likes": v.get("like_count") or v.get("likes_count"),
                "comments": v.get("comment_count") or v.get("comments_count"),
                "paid_partnership": bool(v.get("is_paid_partnership") or v.get("paid_partnership")),
            }
            for v in videos[:15]
        ],
        "comment_threads": comment_threads,
    }
    if out_json is not None:
        _atomic_write_text(Path(out_json), json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_instagram_radar(
    client: ContextDevClient,
    *,
    tag: str | None = None,
    profile: str | None = None,
    deep_posts: int = 1,
    out_json: str | Path | None = None,
) -> dict[str, Any]:
    """Pull Instagram hashtag/profile posts and optionally inspect top post/Reel comments."""
    if bool(tag) == bool(profile):
        raise ContextDevError("Provide exactly one of --tag or --profile.")
    if deep_posts < 0 or deep_posts > 10:
        raise ContextDevError("deep_posts must be between 0 and 10.")

    if tag:
        clean = tag.lstrip("#").strip()
        url = f"https://www.instagram.com/explore/tags/{urllib.parse.quote(clean)}/"
        parser = "instagram-feed"
    else:
        clean = str(profile).lstrip("@").strip()
        url = f"https://www.instagram.com/{urllib.parse.quote(clean)}/"
        parser = "instagram-profile"

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body={
            "url": url,
            "formats": {"parse": True},
            "parseParams": {"type": "prebuilt", "parser": parser},
        },
        note=parser,
    )
    data = _require_parsed(resp, parser)
    posts = data.get("posts") or data.get("latest_posts") or []
    posts = [p for p in posts if isinstance(p, dict)]
    posts.sort(key=lambda p: (p.get("view_count") or p.get("like_count") or 0), reverse=True)

    detailed: list[dict[str, Any]] = []
    for post in posts[:deep_posts]:
        purl = post.get("url")
        if not purl:
            continue
        p_resp = client.request_json(
            "POST",
            "/web/scrape",
            json_body={
                "url": purl,
                "formats": {"parse": True},
                "parseParams": {"type": "prebuilt", "parser": "instagram-post"},
            },
            note="instagram-post",
        )
        pdata = _require_parsed(p_resp, "instagram-post")
        comments = pdata.get("comments") or []
        detailed.append(
            {
                "url": purl,
                "caption": pdata.get("caption"),
                "comment_count": pdata.get("comment_count"),
                "comments_sampled": len(comments),
                "top_comments": [
                    {
                        "author": (c.get("author") or {}).get("username"),
                        "text": c.get("text"),
                        "likes": c.get("like_count"),
                    }
                    for c in comments[:10]
                    if isinstance(c, dict)
                ],
            }
        )

    result = {
        "source_url": url,
        "parser": parser,
        "posts_found": len(posts),
        "credits_used": client.ledger.total_credits,
        "posts": [
            {
                "url": p.get("url"),
                "views": p.get("view_count"),
                "likes": p.get("like_count"),
                "caption": (p.get("caption") or "")[:240],
            }
            for p in posts[:12]
        ],
        "detailed_posts": detailed,
    }
    if out_json is not None:
        _atomic_write_text(Path(out_json), json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return result


def run_youtube_vault(
    client: ContextDevClient,
    *,
    url: str,
    ask: str | None = None,
    out_md: str | Path | None = None,
) -> dict[str, Any]:
    """Scrape a YouTube video's metadata + timestamped transcript (1 cr) or Q&A highlights (2 cr)."""
    clean_url = validate_public_url(url)
    host = (urllib.parse.urlsplit(clean_url).hostname or "").lower()
    if host not in {"youtube.com", "youtu.be"} and not host.endswith(".youtube.com"):
        raise ContextDevError(f"Expected a youtube.com or youtu.be URL, got host: {host!r}")

    formats: dict[str, Any] = {"markdown": True}
    body: dict[str, Any] = {"url": clean_url, "formats": formats}
    if ask:
        formats["highlights"] = True
        body["highlightsParams"] = {"query": ask}

    resp = client.request_json(
        "POST",
        "/web/scrape",
        json_body=body,
        note="youtube transcript" + (" +highlights" if ask else ""),
    )
    md_obj = resp.get("markdown") or {}
    if not md_obj.get("success"):
        raise ContextDevError(f"YouTube scrape failed: {md_obj.get('message') or 'no markdown'}")
    markdown = str(md_obj.get("data") or "")
    hl_obj = resp.get("highlights") or {}
    highlights = hl_obj.get("data") if hl_obj.get("success") else None

    parts = [markdown.strip()]
    if highlights:
        parts.append("\n---\n\n## Focused Highlights\n")
        if isinstance(highlights, list):
            for item in highlights:
                parts.append(f"- {item}")
        else:
            parts.append(str(highlights))
    combined_md = "\n".join(parts) + "\n"

    if out_md is not None:
        _atomic_write_text(Path(out_md), combined_md)

    return {
        "url": clean_url,
        "transcript_chars": len(markdown),
        "highlights_returned": bool(highlights),
        "credits_used": client.ledger.total_credits,
        "markdown": combined_md,
        "highlights": highlights,
    }


def run_weekly_radar(
    client: ContextDevClient,
    *,
    queries: list[str],
    state_file: str | Path,
    out_md: str | Path,
    freshness: str | None = None,
) -> dict[str, Any]:
    """Run search queries, diff against local state.json, and emit ONLY [NEW] URLs."""
    # Deduplicate queries while preserving order so headings never collide
    seen_q: set[str] = set()
    clean_queries: list[str] = []
    for q in queries:
        stripped = q.strip()
        if stripped and stripped not in seen_q:
            seen_q.add(stripped)
            clean_queries.append(stripped)
    if not clean_queries:
        raise ContextDevError("Provide at least one search query.")
    if freshness is not None and freshness not in ALLOWED_FRESHNESS:
        allowed = ", ".join(sorted(ALLOWED_FRESHNESS))
        raise ContextDevError(f"Invalid --freshness {freshness!r}; expected one of: {allowed}")

    state_path = Path(state_file)
    dest = Path(out_md)
    if state_path.resolve() == dest.resolve():
        raise ContextDevError("--state-file and --out-md must point to different file paths.")
    seen: dict[str, str] = {}
    if state_path.is_file():
        loaded = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("seen_urls"), dict):
            seen = {str(k): str(v) for k, v in loaded["seen_urls"].items()}

    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_by_query: dict[str, list[dict[str, str]]] = {}
    total_results = 0
    total_new = 0

    for query in clean_queries:
        payload: dict[str, Any] = {"query": query}
        if freshness:
            payload["freshness"] = freshness
        resp = client.request_json("POST", "/web/search", json_body=payload, note="radar search")
        items = resp.get("results") or []
        fresh: list[dict[str, str]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            item_url = str(item.get("url") or "").strip()
            if not item_url:
                continue
            total_results += 1
            if item_url not in seen:
                seen[item_url] = now_iso
                total_new += 1
                fresh.append(
                    {
                        "url": item_url,
                        "title": str(item.get("title") or item_url),
                        "description": str(item.get("description") or ""),
                    }
                )
        new_by_query[query] = fresh

    lines = [
        f"# Weekly Topic Radar Digest ({now_iso})",
        "",
        f"- **Queries run:** {len(clean_queries)} | **Results checked:** {total_results} | **`[NEW]` URLs:** {total_new} | **Credits used:** `{client.ledger.total_credits}`",
        "",
    ]
    for q, fresh in new_by_query.items():
        lines.append(f"## Query: `{q}` ({len(fresh)} new)")
        if not fresh:
            lines.append("- *No new URLs since last run.*")
        else:
            for item in fresh:
                desc = item["description"].replace("\n", " ").strip()[:200]
                lines.append(f"- **[NEW]** [{item['title']}]({item['url']}) — {desc}")
        lines.append("")

    # Write digest atomically FIRST so a failed write never suppresses URLs in state.json
    dest = Path(out_md)
    _atomic_write_text(dest, "\n".join(lines))

    _atomic_write_text(
        state_path,
        json.dumps({"updated_at": now_iso, "seen_urls": seen}, indent=2) + "\n",
    )

    return {
        "queries_run": len(clean_queries),
        "total_results": total_results,
        "new_urls": total_new,
        "credits_used": client.ledger.total_credits,
        "state_file": str(state_path),
        "digest_file": str(dest),
    }
