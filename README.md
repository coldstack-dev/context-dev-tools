# `context-dev-tools`

**Plain-English, zero-dependency CLI tools for [Context.dev](https://context.dev/) - built to show how far `1,000` free monthly credits actually go.**

Context.dev bundles **28 pre-built social/review parsers** (Reddit, TikTok, Instagram, G2, App Store, Google Play, Google Maps, Yelp, Tripadvisor), **YouTube transcripts**, **PDF/Office OCR**, **100,000-URL async batches**, **hosted change monitors**, **Brand & merchant-descriptor lookups**, **Company/News/Answers research**, and **keyless `0`-credit shortcuts** behind one API key.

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

# Read any web page as clean Markdown (0 credits, no API key)
ctx-tools quick-read read https://docs.context.dev/quickstart

# Search the web straight from your terminal (0 credits, no API key)
ctx-tools quick-read search "context.dev web scrape" --num 5
```

When you are ready for crawls, pre-built social/review parsers, OCR, batches, Brand lookups, Answers, and hosted monitors, grab a free API key (`1,000` renewing credits/month at [context.dev/signup](https://www.context.dev/signup)):

```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools balance   # Check your remaining balance (0 credits)
```

---

## Live-Verified Credit Scorecard (Suites 1-6: 30 Working Tools Today)

Every single tool below was live-verified on `2026-12-07` against Context.dev (`api.context.dev` for keyed endpoints, `r.context.dev` / `s.context.dev` for keyless `quick-read`, and local `0`-credit URL generation for `logo-embed` plus live `/v1/brand/search` and `by_ticker` calls). Running **all 30 tool demos end-to-end** cost **`102` credits total** (`100` synchronous request credits + `2` settled async batch credits; scheduled/baseline monitor runs bill separately at `1`-`2` credits per run asynchronously) - roughly **10.2% of the `1,000` free monthly signup credits**.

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

### Suite 3: Automated Zero-Server Radars & Watchdogs ([Guide](suites/03-automated-radars/README.md) · [Receipts](receipts/suite-03-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 11 | `ctx-tools pricing-watch` | Semantic Managed Page (`1` cr/run) or Extract (`10` cr/run) pricing watchdog | **`0` cr** sync *(`1` cr/run async)* | `201 Created` (`684 ms`) + clean delete |
| 12 | `ctx-tools sitemap-watch` | Managed Sitemap Monitor catching new/removed URLs by path pattern | **`0` cr** sync *(`1` cr/run async)* | `201 Created` (`547 ms`) + clean delete |
| 13 | `ctx-tools search-watch` | Managed Search Monitor alerting only on newly discovered web coverage | **`0` cr** sync *(`2` cr/run async)* | `201 Created` (`688 ms`) + clean delete |
| 14 | `ctx-tools careers-watch` | Auto-discover a company's careers URL via Brand API and monitor hiring signals | **`10` cr** sync *(`1` cr/run async)* | Discovered `stripe.com/careers` (`96 ms`) + monitor |
| 15 | `ctx-tools tos-watch` | Semantic Managed Page Monitor tuned for Terms-of-Service & Privacy Policy diffs | **`0` cr** sync *(`1` cr/run async)* | `201 Created` (`471 ms`) + clean delete |

### Suite 4: Indie Founder & GTM Launch Kit ([Guide](suites/04-indie-founders/README.md) · [Receipts](receipts/suite-04-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 16 | `ctx-tools g2-pain` | Pull latest 25 1-star & 2-star G2 reviews for any SaaS product | **`1` cr** | `25` low-star reviews in `1.64 s` |
| 17 | `ctx-tools app-gaps` | Pull App Store (`<=500`) & Google Play (`<=200`) reviews and filter `<=2`-star gaps | **`2` cr** | `700` total reviews (`298` low-star) in `899 ms` |
| 18 | `ctx-tools competitor-matrix` | Company Search + News Search exported to CSV & Markdown landscape | **`3` cr** | `10` companies + `10` articles in `1.99 s` |
| 19 | `ctx-tools email-onboard` | Resolve a work email into company logo, color palette, headcount & EIC industry | **`10` cr** | Resolved Context (`4` colors, `2` logos) in `160 ms` |
| 20 | `ctx-tools answers-dossier` | Citation-locked research JSON via `/v1/web/answers` (`fast` or `ultra`) | **`10` cr** | Sourced JSON (`partial: false`) in `9.66 s` |

### Suite 5: Local Business & Hospitality Intelligence ([Guide](suites/05-local-business/README.md) · [Receipts](receipts/suite-05-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 21 | `ctx-tools maps-reviews` | Pull up to 1,000 Google Maps reviews sorted newest/oldest/relevant/highest/lowest | **`1` cr** | `20` reviews (`3` low-star) in `829 ms` |
| 22 | `ctx-tools local-leads` | Pull Google Maps businesses (`1` cr) + optional website `emails`/`phone-numbers` enrichment | **`2` cr** | `177` businesses + `1` enriched site in `361 ms` |
| 23 | `ctx-tools hospitality-radar` | Pull Yelp & Tripadvisor reviews, owner response counts & low-star pain | **`2` cr** | `20` Yelp + `21` Tripadvisor (`21` owner replies) in `2.50 s` |
| 24 | `ctx-tools yelp-rank` | Pull top 20 organic Yelp local rankings for any category & city into CSV/Markdown | **`1` cr** | `20` ranked businesses in `1.19 s` |
| 25 | `ctx-tools rental-cars` | Look up Avis/Budget branch codes (`1` cr) & optional vehicle availability (`+1` cr) | **`1` cr** | `9` Avis Frankfurt branches in `1.04 s` |

### Suite 6: Merchant, Commerce & Brand-Tech Workflows ([Guide](suites/06-merchant-brand/README.md) · [Receipts](receipts/suite-06-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 26 | `ctx-tools tx-clean` | Resolve ugly bank/card descriptors into clean merchants via Brand `by_transaction` | **`10` cr** | Resolved `SPOTIFY USA` -> Spotify (`spotify.com`) in `1.17 s` |
| 27 | `ctx-tools logo-embed` | Generate `0`-cr Logo Link embeds + optional `/v1/brand/search` (`1` cr) & `by_ticker` (`10` cr) | **`0` cr** *(embed)* · **`11` cr** *(search+ticker)* | `0` cr embed + `10` search hits + `AAPL` -> `apple.com` |
| 28 | `ctx-tools product-track` | Extract normalized product title, SKU, price, currency & availability | **`2` cr** | `is_product_page: true` (`A Light in the Attic`) in `314 ms` |
| 29 | `ctx-tools people-find` | Search professionals by role, country & experience (`0` cr on empty page) | **`10` cr** | `10` matched profiles (aggregate count only in receipt) in `540 ms` |
| 30 | `ctx-tools styleguide-kit` | Extract website colors, typography & spacing via `/v1/web/styleguide` -> `tokens.css` | **`10` cr** | `25`-line `tokens.css` extracted from `stripe.com` in `144 ms` |

> **Global Flags (Pass Before Subcommand):** Place `--delay`, `--key-file`, or `--receipt` **before** the subcommand, e.g.:
> ```bash
> ctx-tools --delay 0.5 --receipt ./my-receipt.json g2-pain --slug notion
> ```
> Receipts record exact `X-Credits-Used`, latency, and `request_id` without ever writing your API key. Note that async batch jobs report `0` on submit/poll HTTP headers and settle credits under `credits.net` once `status == "completed"`.

---

## Full 10-Suite Roadmap (50 Tools Planned)

| Suite | Focus | Status |
|---|---|---|
| **Suite 1** | Dev & Engineering Power Tools (`quick-read`, `docs-mirror`, `changelog-watch`, `parse-doc`, `batch-scrape`) | **LIVE TODAY** |
| **Suite 2** | Social Media & VoC Mining (`reddit-mine`, `tiktok-spy`, `instagram-radar`, `youtube-vault`, `weekly-radar`) | **LIVE TODAY** |
| **Suite 3** | Automated Zero-Server Radars (`pricing-watch`, `sitemap-watch`, `search-watch`, `careers-watch`, `tos-watch`) | **LIVE TODAY** |
| **Suite 4** | Indie Founder & GTM Launch Kit (`g2-pain`, `app-gaps`, `competitor-matrix`, `email-onboard`, `answers-dossier`) | **LIVE TODAY** |
| **Suite 5** | Local Business & Hospitality (`maps-reviews`, `local-leads`, `hospitality-radar`, `yelp-rank`, `rental-cars`) | **LIVE TODAY** |
| **Suite 6** | Merchant, Commerce & Brand-Tech (`tx-clean`, `logo-embed`, `product-track`, `people-find`, `styleguide-kit`) | **LIVE TODAY** |
| **Suite 7** | Designers & Visual QA (light-vs-dark styleguide diff, client brand kit, interactive browser-action screenshots, visual asset audit) | Planned |
| **Suite 8** | Researchers, Analysts & Privacy (Scholar + numbered PDF citations, entity news briefings, public-web book distiller, scanned archive OCR, ZDR + Access Policies) | Planned |
| **Suite 9** | Coding Agents & MCP (keyless MCP setup, Highlights token-saver, authenticated Browser Profiles, local Markdown sync, fallback ladder) | Planned |
| **Suite 10** | Solo Creators & Newsletter Writers (weekly newsletter research engine, podcast guest prep, audience question bank, sponsor cards, tutorial fact-checker) | Planned |

---

## Limitations

- **Server-side egress checks:** `validate_public_url` validates `http`/`https` syntax and rejects embedded credentials locally; private-IP/SSRF egress filtering is enforced server-side by Context.dev.
- **Public data only:** Social and review parsers read public pages without login and depend on upstream platform availability and Context.dev rate/plan limits.
- **ZDR & Browser Profiles entitlements:** `--zdr` fails closed if Context.dev does not return `X-Context-ZDR: true` (requires organization ZDR entitlement). News Search does not support ZDR (`competitor-matrix --zdr` requires `--news-limit 0`).
- **Async billing visibility:** `--receipt` captures synchronous `X-Credits-Used` headers; async batches settle under `credits.net` and monitor runs bill per scheduled/baseline run.

---

## Development & Offline Verification

All unit tests run completely offline against local mock HTTP servers (`0` network calls, `0` credits):

```bash
python3 -m unittest discover -s tests -v
```

## License

Apache-2.0 - see [LICENSE](LICENSE). Built independently by [ColdStack-dev](https://github.com/ColdStack-dev).
