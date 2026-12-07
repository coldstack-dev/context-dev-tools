# `context-dev-tools`

**Plain-English, zero-dependency CLI tools for [Context.dev](https://context.dev/) — built to show how far `1,000` free monthly credits actually go.**

Context.dev bundles **28 pre-built social/review parsers** (Reddit, TikTok, Instagram, G2, App Store, Google Maps, Yelp, Tripadvisor), **YouTube transcripts**, **PDF/Office OCR**, **100,000-URL async batches**, **hosted change monitors**, **Brand & merchant-descriptor lookups**, and **keyless `0`-credit shortcuts** behind one API key.

This Apache-2.0 repo turns those capabilities into clean, pure-Python stdlib CLI tools (`0` external runtime dependencies) with **real, live-measured `X-Credits-Used` receipts** on every tool.

---

## Try It in 10 Seconds (`0` Credits, No API Key Required)

```bash
# Install locally (Python 3.10+, zero runtime dependencies)
git clone https://github.com/ColdStack-dev/context-dev-tools.git
cd context-dev-tools
pip install -e .

# Verify installation
ctx-tools --version

# Read any web page as clean Markdown — 0 credits, no API key!
ctx-tools quick-read read https://docs.context.dev/quickstart

# Search the web straight from your terminal — 0 credits, no API key!
ctx-tools quick-read search "context.dev web scrape" --num 5
```

When you are ready for crawls, pre-built social parsers, OCR, batches, and hosted monitors, grab a free API key (`1,000` renewing credits/month at [context.dev/signup](https://www.context.dev/signup)):

```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools balance   # Check your remaining balance (0 credits)
```

---

## Live-Verified Credit Scorecard (Suites 1 & 2 — 10 Working Tools Today)

Every tool below was live-tested against `api.context.dev` on `2026-12-07`. Across all 10 live smoke runs: **`14` synchronous request credits + `2` settled async batch credits = `16` credits** (note: `changelog-watch create` returns `0` credits synchronously while its initial baseline monitor run is billed separately at `1` credit asynchronously).

### Suite 1: Dev & Engineering Power Tools ([Guide](suites/01-dev-engineering/README.md) · [Receipts](receipts/suite-01-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 1 | `ctx-tools quick-read` | Keyless `r.context.dev` Markdown reader & `s.context.dev` search | **`0` cr** | `282 ms` read · `1,068 ms` search |
| 2 | `ctx-tools docs-mirror` | Map + crawl docs into local Markdown + SHA-256 `MANIFEST.json` | **`3` cr** | `9` URLs mapped, `2` full docs saved (`36 KB`) |
| 3 | `ctx-tools changelog-watch` | Create/list/delete Managed Page Monitors + verify HMAC-SHA256 webhooks | **`0` cr** sync *(`1` cr/run async)* | `201 Created`, live list, and live delete recorded |
| 4 | `ctx-tools parse-doc` | Upload local PDF/DOCX/XLSX/image bytes to `/v1/parse` (+OCR, page ranges, ZDR) | **`1` cr** *(`+1`/OCR page)* | Real 1-page PDF parsed with `<!-- page 1 -->` |
| 5 | `ctx-tools batch-scrape` | Submit async URL lists (up to 100k URLs), poll, atomically export NDJSON | **`2` cr** *(settled `credits.net`)* | `status: completed`, `2/2` records saved |

### Suite 2: Social Media & Voice-of-the-Customer Mining ([Guide](suites/02-social-mining/README.md) · [Receipts](receipts/suite-02-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 6 | `ctx-tools reddit-mine` | Search Reddit/subreddits + pull nested comment trees (up to 1,000 comments/post) | **`2` cr** | `10` posts + deep comment tree in `671 ms` |
| 7 | `ctx-tools tiktok-spy` | Pull TikTok hashtag/profile feeds, flag `paid_partnership` sponsors & mine comments | **`2` cr** | `30` videos + top comment thread |
| 8 | `ctx-tools instagram-radar` | Pull Instagram hashtag/profile posts & inspect deep Reel/post comments | **`2` cr** | `12` posts + top comment thread in `2.35 s` |
| 9 | `ctx-tools youtube-vault` | Scrape YouTube timestamped transcripts (`1` cr) or focused `--ask` highlights (`2` cr) | **`2` cr** | `7,872`-char transcript + highlights in `906 ms` |
| 10 | `ctx-tools weekly-radar` | Run search queries, diff against `state.json`, emit ONLY **`[NEW]`** URLs | **`2` cr** | `20` new URLs written to Markdown digest |

> **Global Flags (Pass Before Subcommand):** Place `--delay`, `--key-file`, or `--receipt` **before** the subcommand, e.g.:
> ```bash
> ctx-tools --delay 0.5 --receipt ./my-receipt.json reddit-mine --subreddit rust --query async
> ```
> Receipts record exact `X-Credits-Used`, latency, and `request_id` without ever writing your API key. Note that async batch jobs report `0` on submit/poll HTTP headers and settle credits under `credits.net` once `status == "completed"`.

---

## Full 10-Suite Roadmap (50 Tools Planned)

| Suite | Focus | Status |
|---|---|---|
| **Suite 1** | Dev & Engineering Power Tools (`quick-read`, `docs-mirror`, `changelog-watch`, `parse-doc`, `batch-scrape`) | **LIVE TODAY** |
| **Suite 2** | Social Media & VoC Mining (`reddit-mine`, `tiktok-spy`, `instagram-radar`, `youtube-vault`, `weekly-radar`) | **LIVE TODAY** |
| **Suite 3** | Automated Zero-Server Radars (pricing watchdog, sitemap launch detector, search monitor, careers watcher, ToS diff) | Shipping next |
| **Suite 4** | Indie Founder & GTM Launch Kit (G2 1–2★ weakness miner, App Store/Play 500-review gap finder, competitor matrix, work-email onboarding, sourced `/v1/web/answers` dossier) | Shipping next |
| **Suite 5** | Local Business & Hospitality (Google Maps 1,000-review auditor, local contact extractor, Yelp/Tripadvisor radar, franchise scorecard, Avis/Budget price tracker) | Planned |
| **Suite 6** | Merchant & Brand-Tech Workflows (bank descriptor cleaner, Logo Link embeds, product variant tracker, People enrich, BYO-Credits OAuth starter) | Planned |
| **Suite 7** | Designers & Frontend (`styleguide` `tokens.css` extractor, light-vs-dark comparator, client brand kit, interactive browser-action screenshots, visual asset audit) | Planned |
| **Suite 8** | Researchers, Analysts & Privacy (Scholar + numbered PDF citations, entity news briefings, public-web book distiller, scanned archive OCR, ZDR + Access Policies) | Planned |
| **Suite 9** | Coding Agents & MCP (keyless MCP setup, Highlights token-saver, authenticated Browser Profiles, local Markdown sync, fallback ladder) | Planned |
| **Suite 10** | Solo Creators & Newsletter Writers (weekly newsletter research engine, podcast guest prep, audience question bank, sponsor cards, tutorial fact-checker) | Planned |

---

## Limitations

- **Server-side egress checks:** `validate_public_url` validates `http`/`https` syntax and rejects embedded credentials locally; private-IP/SSRF egress filtering is enforced server-side by Context.dev.
- **Public data only:** Social and review parsers read public pages without login and depend on upstream platform availability and Context.dev rate/plan limits.
- **ZDR & Browser Profiles entitlements:** `--zdr` fails closed if Context.dev does not return `X-Context-ZDR: true` (requires organization ZDR entitlement).
- **Async billing visibility:** `--receipt` captures synchronous `X-Credits-Used` headers; async batches settle under `credits.net` and monitor runs bill per scheduled/baseline run.

---

## Development & Offline Verification

All unit tests run completely offline against local mock HTTP servers (`0` network calls, `0` credits):

```bash
python3 -m unittest discover -s tests -v
```

## License

Apache-2.0 — see [LICENSE](LICENSE). Built independently by [ColdStack-dev](https://github.com/ColdStack-dev).
