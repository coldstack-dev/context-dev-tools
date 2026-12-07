# Suite 2: Social Media & Voice-of-the-Customer Mining

> Mine real human phrasing, customer pain, viral hooks, and timestamped transcripts from Reddit, TikTok, Instagram, YouTube, and the live web — **zero logins, zero Selenium, `1` credit per parser call!**

## Tools Included

| # | Command | Context.dev Parsers / Endpoints | Typical Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 6 | `ctx-tools reddit-mine` | `reddit-search`, `reddit-subreddit`, `reddit-post` (up to 1,000 comments!) | **`~2`–`6` cr/topic** | Reddit API OAuth hurdles & manual thread reading |
| 7 | `ctx-tools tiktok-spy` | `tiktok-feed` + `tiktok-comments` | **`~2`–`4` cr/tag** | Expensive social-listening SaaS & broken scrapers |
| 8 | `ctx-tools instagram-radar` | `instagram-feed`, `instagram-profile`, `instagram-post` | **`~2`–`4` cr/tag** | Logged-in browser automation & manual reel research |
| 9 | `ctx-tools youtube-vault` | `/v1/web/scrape` YouTube Markdown + `highlights` | **`1` cr** (`2` cr w/ `--ask`) | Downloading captions manually & stuffing 40-min transcripts into chat |
| 10 | `ctx-tools weekly-radar` | `/v1/web/search` (`freshness`) + idempotent `state.json` diff | **`1` cr/query** (`~24` cr/mo) | `$99+/mo` competitor/topic monitoring dashboards |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-02-receipts.json`](../../receipts/suite-02-receipts.json).)*

### 6. Mine Reddit posts + deep nested comment trees (`1` cr search + `1` cr per thread)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools reddit-mine \
  --subreddit ClaudeCode \
  --query "autocompact" \
  --limit 25 \
  --deep-posts 3 \
  --comment-limit 100 \
  --out-md ./out/reddit-pain.md
```

### 7. Spy on TikTok hashtag/profile engagement, paid sponsorships & top comments
```bash
ctx-tools tiktok-spy --tag aiwriting --top-comments-for 2 --out-json ./out/tiktok.json
```

### 8. Track Instagram hashtags/profiles & pull real audience comments
```bash
ctx-tools instagram-radar --tag solofounder --deep-posts 1 --out-json ./out/instagram.json
```

### 9. Pull a YouTube timestamped transcript (`1` cr) or ask a focused question (`2` cr)
```bash
# Full timestamped transcript
ctx-tools youtube-vault "https://www.youtube.com/watch?v=3y2PE1t5yFg" --out-md ./out/video.md

# Focused Highlights included (works on stdout or --out-md!)
ctx-tools youtube-vault "https://www.youtube.com/watch?v=3y2PE1t5yFg" \
  --ask "How should you keep CLAUDE.md tidy?"
```

### 10. Run an automated weekly `[NEW]`-only search radar (`24` credits/month for 6 queries/week)
```bash
ctx-tools weekly-radar \
  --query "context.dev API" \
  --query "MCP server tools" \
  --freshness last_week \
  --state-file ./radar-state.json \
  --out-md ./out/monday-digest.md
```
Run it every Monday via cron or `systemd` — the Markdown digest is written atomically before `state.json` updates so ONLY brand-new **`[NEW]`** links appear in each digest and failed writes never drop URLs.
