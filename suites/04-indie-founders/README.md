# Suite 4: Indie Founder & GTM Launch Kit

> Five practical market-intelligence and onboarding CLI tools for solo founders and small teams. Replace a `$500/mo` research stack using a small fraction of your `1,000` free monthly Context.dev credits.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 16 | `ctx-tools g2-pain` | `/v1/web/scrape` (`g2-reviews`, 1-star & 2-star filter) | **`1` cr** | Clicking through G2 pages by hand to find competitor weaknesses |
| 17 | `ctx-tools app-gaps` | `/v1/web/scrape` (`app-store-reviews` + `google-play-reviews`) | **`1`–`2` cr** | Paid app-store analytics suites (`500` iOS + `200` Android reviews!) |
| 18 | `ctx-tools competitor-matrix` | `/v1/company/search` + `/v1/news/search` | **`3` cr** (`fast`) | Hours of manual Crunchbase + news spreadsheet building |
| 19 | `ctx-tools email-onboard` | `/v1/brand/retrieve` (`by_email`) | **`10` cr** | Asking new B2B signups to upload their logo and fill out 8 fields |
| 20 | `ctx-tools answers-dossier` | `/v1/web/answers` (`fast` or `ultra`, `controls.sources`) | **`10` cr** (`fast`) | Uncited LLM summaries that invent pricing or company facts |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-04-receipts.json`](../../receipts/suite-04-receipts.json).)*

### 16. Mine 1-star & 2-star G2 competitor dislikes (`1` credit!)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools g2-pain --slug notion --out-md ./out/notion-g2-pain.md
```

### 17. Pull up to 500 iOS App Store + 200 Google Play reviews and isolate <=2-star gaps (`2` credits!)
```bash
ctx-tools app-gaps \
  --app-store-url "https://apps.apple.com/us/app/notion-notes-projects-docs/id1232780281" \
  --google-play-url "https://play.google.com/store/apps/details?id=notion.id" \
  --max-rating 2 \
  --out-md ./out/app-gaps.md
```

### 18. Build a competitor landscape CSV + recent news brief in one command (`3` credits!)
```bash
ctx-tools competitor-matrix \
  --query "AI web scraping API startups" \
  --mode fast \
  --news-limit 10 \
  --out-csv ./out/competitors.csv \
  --out-md ./out/landscape.md
```

### 19. Prefill SaaS signup onboarding from a work email (`10` credits per unique domain, cache locally!)
```bash
ctx-tools email-onboard --email support@context.dev --out-json ./out/context-brand.json
```

### 20. Generate a citation-locked JSON research dossier constrained to official domains (`10` credits `fast`)
```bash
ctx-tools answers-dossier \
  --task "List the Context.dev free plan monthly credits and concurrency limit." \
  --mode fast \
  --source docs.context.dev/account \
  --out-json ./out/dossier.json
```
