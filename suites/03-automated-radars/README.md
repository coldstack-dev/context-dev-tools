# Suite 3: Automated Zero-Server Radars & Watchdogs

> Five set-it-and-forget-it change monitors built on Context.dev Managed Monitors. Zero cron servers, zero headless browsers to babysit, signed HMAC webhooks, and `0` credits charged on failed or skipped runs.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 11 | `ctx-tools pricing-watch` | `POST /v1/monitors` (`page` or `extract`) | **`1` cr/run** (`page`) / `10` cr (`extract`) | Paying `$99+/mo` for competitor pricing trackers |
| 12 | `ctx-tools sitemap-watch` | `POST /v1/monitors` (`sitemap` + `include`/`exclude`) | **`1` cr/run** | Polling XML sitemaps to catch silent product launches |
| 13 | `ctx-tools search-watch` | `POST /v1/monitors` (`search`, `semantic` or `exact`) | **`2` cr/run** | Noisy Google Alerts & manual news monitoring |
| 14 | `ctx-tools careers-watch` | `POST /v1/brand/retrieve` + `POST /v1/monitors` (`page`) | **`10` cr** discovery + **`1` cr/run** | Manually checking competitor job boards for new product bets |
| 15 | `ctx-tools tos-watch` | `POST /v1/monitors` (`page`, semantic policy instructions) | **`1` cr/run** | Discovering quiet ToS, data-retention, or AI-training updates too late |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. Every monitor command supports `--dry-run` at `0` credits to inspect the exact JSON payload before creating anything. For exact live smoke-test commands and measured receipts, see [`receipts/suite-03-receipts.json`](../../receipts/suite-03-receipts.json).)*

### 11. Watch a competitor pricing page weekly (`4` credits/month!)
```bash
# Preview payload without spending credits or creating a monitor
ctx-tools pricing-watch --url https://www.context.dev/pricing --dry-run

# Create a live weekly semantic page monitor (1 cr/run = 4 cr/month)
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools pricing-watch \
  --url https://www.context.dev/pricing \
  --frequency-days 7 \
  --webhook-url https://your-app.example.com/webhooks/context
```

### 12. Detect new blog posts or landing pages via Sitemap Monitor (`1` credit/run)
```bash
ctx-tools sitemap-watch \
  --url https://docs.context.dev/sitemap.xml \
  --include "/blog/*" \
  --exclude "/blog/tag/*" \
  --frequency-days 1
```

### 13. Alert only on brand-new web coverage (`2` credits/run)
```bash
# Semantic mode (AI judge filters out opinion pieces and listicles)
ctx-tools search-watch \
  --query '"Acme Corp" -site:acme.com' \
  --instructions "Alert only on product launches, pricing changes, or funding news." \
  --confidence-threshold 0.8 \
  --frequency-days 3

# Exact mode (reports every newly discovered result)
ctx-tools search-watch --query '"context.dev" API' --exact --frequency-days 3
```

### 14. Auto-discover a company's careers page via Brand API and monitor hiring signals
```bash
ctx-tools careers-watch --domain stripe.com --frequency-days 7
```

### 15. Watch Terms of Service & Privacy Policy diffs (`4` credits/month weekly)
```bash
ctx-tools tos-watch --url https://www.context.dev/terms --frequency-days 7
```

> **Managing Monitors (`0` credits):** Use `ctx-tools changelog-watch list` and `ctx-tools changelog-watch delete --monitor-id <id>` (both `0` credits) to inspect or remove any monitor created by Suite 3.
