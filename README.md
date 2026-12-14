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

## Live-Verified Credit Scorecard (All 10 Suites: 50 Working Tools Today)

Every single tool below was live-verified on `2026-12-07` against Context.dev (`api.context.dev` for keyed and keyless endpoints, `r.context.dev` / `s.context.dev` for keyless `quick-read` and `fallback-read`, and local `0`-credit previews for `logo-embed`, `policy-guard --dry-run`, `mcp-config`, and `profile-reader --dry-run` alongside live API calls). Running **all 50 tool demos end-to-end** cost **`146` credits total** (`144` synchronous request credits + `2` settled async batch credits; scheduled/baseline monitor runs bill separately at `1`-`2` credits per run asynchronously) - roughly **14.6% of the `1,000` free monthly signup credits**.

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

### Suite 7: Designers, Frontend & Visual QA ([Guide](suites/07-design-frontend/README.md) · [Receipts](receipts/suite-07-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 31 | `ctx-tools theme-diff` | Compare light vs. dark mode `/v1/web/styleguide` color tokens side-by-side | **`20` cr** | `github.com` light vs. dark diff (`3` tokens) in `11.64 s` |
| 32 | `ctx-tools brand-kit` | Generate client brand brief & HTML-escaped email header via Brand `by_domain` | **`0` cr** *(context.dev; `10` cr std)* | Resolved Context (`4` colors, `2` logos) in `111 ms` |
| 33 | `ctx-tools ui-snap` | Capture viewport, full-page, or element PNG/JPEG/WebP screenshots (+ optional actions) | **`1` cr** | `231,881`-byte valid PNG screenshot in `3.52 s` |
| 34 | `ctx-tools asset-audit` | Audit page image inventory, `alt`-text coverage, dimensions & classifications | **`1` cr** | `154` images audited (`126` missing alt) in `4.42 s` |
| 35 | `ctx-tools link-audit` | Categorize internal vs. external links & unlabeled anchors via `links` parser | **`1` cr** | `93` links (`85` internal, `8` external, `9` unlabeled) in `358 ms` |

### Suite 8: Researchers, Analysts & Privacy ([Guide](suites/08-research-privacy/README.md) · [Receipts](receipts/suite-08-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 36 | `ctx-tools scholar-brief` | Search arXiv & Europe PMC full-text papers with direct PDF/HTML links | **`1` cr** | `10` matching papers (`has_more: true`) in `725 ms` |
| 37 | `ctx-tools entity-news` | Track company news by domain, ticker, name, or ISIN with `story_id` dedupe | **`1` cr** | `10` unique `stripe.com` news articles in `234 ms` |
| 38 | `ctx-tools page-extract` | Extract page facts into a strict JSON Schema via `formats.json` | **`5` cr** | Extracted `{service_name, free_monthly_credits: 1000}` in `1.20 s` |
| 39 | `ctx-tools framework-distill` | Search & distill clean public articles via Highlights (hard anti-piracy blocklist) | **`3` cr** | `9` candidates, `1` page distilled (`0` blocked) in `1.41 s` |
| 40 | `ctx-tools policy-guard` | Domain allowlist/blocklist + `--zdr` scrape runner & Access Policy builder | **`0` cr** *(dry-run)* · **`1` cr** *(scrape)* | `0` cr policy preview + `13,557`-char allowlisted scrape in `247 ms` |

### Suite 9: Coding Agents, MCP & Zero-Bloat AI Workflows ([Guide](suites/09-coding-agents-mcp/README.md) · [Receipts](receipts/suite-09-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 41 | `ctx-tools mcp-config` | Generate keyless `mcp.context.dev` configs for 5 editors + live keyless verify | **`0` cr** | `5` editor configs + `13,557`-char keyless scrape in `196 ms` |
| 42 | `ctx-tools highlights-save` | Pull focused Highlights & measure character savings vs. full Markdown | **`2` cr** | `1,228` vs. `10,296` chars (**`88.1%` char savings**) in `264 ms` |
| 43 | `ctx-tools profile-reader` | List Browser Profiles (`0` cr) & preview/run authenticated portal scrapes | **`0` cr** *(list + dry-run)* | Live `GET /org/browser/profiles` (`260 ms`) + `0`-cr preview |
| 44 | `ctx-tools kb-sync` | Incrementally sync web docs into local Markdown + SHA-256 `SYNC_MANIFEST.json` | **`2` cr** | `220` URLs discovered, `1` page synced in `580 ms` |
| 45 | `ctx-tools fallback-read` | Self-healing ladder: `r.context.dev` (`0` cr) -> keyless scrape (`0` cr) -> keyed | **`0` cr** | Succeeded on Rung 1 (`13,963` chars) in `174 ms` |

### Suite 10: Solo Creators, Newsletter Writers & Indie Educators ([Guide](suites/10-solo-creators/README.md) · [Receipts](receipts/suite-10-receipts.json))

| # | Command | What It Does | Live Measured Cost | Verified Output |
|---:|---|---|---:|---|
| 46 | `ctx-tools newsletter-engine` | Combine News Search + Reddit weekly top (+ optional YouTube) into an outline | **`2` cr** | `5` news stories + `5` `r/LocalLLaMA` posts in `935 ms` |
| 47 | `ctx-tools guest-prep` | Build a 1-page podcast/YouTube guest dossier from web search + Brand/YouTube | **`1` cr** | `10` appearances + company context resolved in `952 ms` |
| 48 | `ctx-tools question-bank` | Mine real audience questions from Reddit (+ optional TikTok) into CSV/Markdown | **`1` cr** | `20` posts scanned -> `14` audience questions in `843 ms` |
| 49 | `ctx-tools sponsor-card` | Generate sponsor HTML card + zero-rehost Logo Link embed from domain | **`0` cr** *(context.dev; `10` cr std)* | Resolved Context (`#2563eb`) + Logo Link card in `99 ms` |
| 50 | `ctx-tools tutorial-check` | Retrieve Highlights evidence for tutorial claims against official docs | **`2` cr** | `1/1` claim returned docs evidence in `257 ms` |

> **Global Flags (Pass Before Subcommand):** Place `--delay`, `--key-file`, or `--receipt` **before** the subcommand, e.g.:
> ```bash
> ctx-tools --delay 0.5 --receipt ./my-receipt.json g2-pain --slug notion
> ```
> Receipts record exact `X-Credits-Used`, HTTP latency (summed across calls for multi-request tools, excluding local `--delay` pacing), and `request_id` without ever writing your API key. Note that async batch jobs report `0` on submit/poll HTTP headers and settle credits under `credits.net` once `status == "completed"`.

---

## Company Search & Lookalikes

Describe the companies you want in plain English and get back a clean list with domain, HQ, headcount, and funding. Uses `POST /v1/company/search`: `2` credits per page in `fast` mode, `10` in `ultra`, and `0` for a page with no matches.

```bash
# Find customers: US developer tools companies with 10 to 200 people
ctx-tools company-search --query "B2B developer tools startups in San Francisco" \
  --country US --employees-min 10 --employees-max 200 --out-csv ./leads.csv

# Recently funded: Series B or later, raised since 2025, 3 pages max
ctx-tools company-search --query "Solar startups in California" \
  --funding-stage series_b --funding-stage series_c --raised-since 2025-01-01 \
  --pages 3 --out-md ./solar.md

# Lookalikes: companies like a seed domain (the seed itself is left out)
ctx-tools company-lookalikes --domain linear.app --description "Issue tracking for software teams" --out-json ./like-linear.json

# No description handy? --auto-profile reads the seed homepage first (+1 credit)
ctx-tools company-lookalikes --domain stripe.com --auto-profile --country US
```

- **Pages:** `--pages` fetches more results with the API cursor. It is capped at `5` to protect your credits, and stops early when there are no more results.
- **Duplicates:** results are merged by domain, so the same company never shows up twice.
- **Funding filters:** `--funding-stage`, `--raised-since`, and `--min-funding-usd` are checked on your machine after each page comes back. You still pay for the page, and the output says how many companies they dropped.
- **Ultra mode:** `--mode ultra` checks every result against your whole query. It can take up to 20 seconds and costs `10` credits per page.
- **Outputs:** `--out-md` (table), `--out-json` (full result), `--out-csv` (spreadsheet ready). The JSON result always prints to stdout.

---

## Official 100 Context.dev Use Cases Coverage (`86 / 100` Live Today)

See **[`100-USE-CASES-COVERAGE.md`](100-USE-CASES-COVERAGE.md)** for the full 1-to-1 checklist mapping Context.dev's published **100 Context.dev Use Cases (`#1`-`#100`)** directly to runnable `ctx-tools` commands (`86` live today in `v1.0.0`, `14` queued for future extensions).

---

## 22 Free `0`-Credit Browser Tools (`context.dev/free-tools`)

Need a quick check without even opening a terminal or creating an API key? Context.dev also hosts **22 free browser tools** at **[context.dev/free-tools](https://www.context.dev/free-tools)** (`0` credits, zero signup):

- **Design & Agent Gems:** `design-md-generator` *(or generate `DESIGN.md` from CLI via `ctx-tools styleguide-kit --out-design-md ./DESIGN.md`)*, `ai-seo-geo-checker`, `llms-txt-generator`, `brand-font-finder`, `similar-companies`, `twitter-card-checker`.
- **Full 22-Tool Catalog:** `ad-maker`, `ai-seo-geo-checker`, `brand-font-finder`, `design-md-generator`, `dns-lookup`, `email-signature`, `image-extractor`, `llms-txt-generator`, `naics-sic-code-lookup`, `ratio-checker`, `robots-txt-tester`, `similar-companies`, `sitemap-builder`, `sitemap-checker`, `structured-data-extractor`, `twitter-card-checker`, `url-extractor`, `url-to-json`, `url-to-markdown`, `user-agent-generator`, `website-screenshot`, `website-to-text`.

---

## Complete 10-Suite Index (50 / 50 Tools Live Today)

| Suite | Focus | Status |
|---|---|---|
| **Suite 1** | Dev & Engineering Power Tools (`quick-read`, `docs-mirror`, `changelog-watch`, `parse-doc`, `batch-scrape`) | **LIVE TODAY** |
| **Suite 2** | Social Media & VoC Mining (`reddit-mine`, `tiktok-spy`, `instagram-radar`, `youtube-vault`, `weekly-radar`) | **LIVE TODAY** |
| **Suite 3** | Automated Zero-Server Radars (`pricing-watch`, `sitemap-watch`, `search-watch`, `careers-watch`, `tos-watch`) | **LIVE TODAY** |
| **Suite 4** | Indie Founder & GTM Launch Kit (`g2-pain`, `app-gaps`, `competitor-matrix`, `email-onboard`, `answers-dossier`) | **LIVE TODAY** |
| **Suite 5** | Local Business & Hospitality (`maps-reviews`, `local-leads`, `hospitality-radar`, `yelp-rank`, `rental-cars`) | **LIVE TODAY** |
| **Suite 6** | Merchant, Commerce & Brand-Tech (`tx-clean`, `logo-embed`, `product-track`, `people-find`, `styleguide-kit`) | **LIVE TODAY** |
| **Suite 7** | Designers, Frontend & Visual QA (`theme-diff`, `brand-kit`, `ui-snap`, `asset-audit`, `link-audit`) | **LIVE TODAY** |
| **Suite 8** | Researchers, Analysts & Privacy (`scholar-brief`, `entity-news`, `page-extract`, `framework-distill`, `policy-guard`) | **LIVE TODAY** |
| **Suite 9** | Coding Agents & MCP (`mcp-config`, `highlights-save`, `profile-reader`, `kb-sync`, `fallback-read`) | **LIVE TODAY** |
| **Suite 10** | Solo Creators & Newsletters (`newsletter-engine`, `guest-prep`, `question-bank`, `sponsor-card`, `tutorial-check`) | **LIVE TODAY** |

---

## Live Pricing Calculators & MCP Server Built with Context.dev

We also run [ColdData](https://data.coldstack.dev) (built by ColdStack-dev), which uses Context.dev to refresh public developer API pricing benchmarks and serves free interactive calculators, a read-only remote MCP server (`io.github.coldstack-dev/colddata` on the Official MCP Registry), and optional paid CSV/SQLite downloads:

- **Free Calculators:** [Email APIs](https://data.coldstack.dev/compare/email-apis) · [LLM APIs](https://data.coldstack.dev/compare/llm-apis) · [Scraping & Search APIs](https://data.coldstack.dev/compare/scraping-apis) · [Cloud Databases](https://data.coldstack.dev/compare/database-apis)
- **Open Preview & MCP Docs:** [Hugging Face preview dataset](https://huggingface.co/datasets/Coldstack/dev-api-pricing-2026) · [ColdStack-dev/colddata-mcp](https://github.com/ColdStack-dev/colddata-mcp)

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
