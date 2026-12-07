# Suite 8: Researchers, Analysts & Privacy Workflows

> Five research, entity-news, schema-extraction, anti-piracy distillation, and domain-governance CLI tools powered by Context.dev's Scholar, News, JSON Scrape, Highlights, Access Policies, and Zero Data Retention features.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 36 | `ctx-tools scholar-brief` | `/v1/scholar/search` (arXiv & Europe PMC full text) | **`1` cr / 10 papers** | Manual arXiv/PubMed tab trawling without direct full-text links |
| 37 | `ctx-tools entity-news` | `/v1/news/search` (`entity`: domain, ticker, name, ISIN) | **`1` cr / 10 articles** | Paid financial news feeds with noisy syndicated duplicates |
| 38 | `ctx-tools page-extract` | `/v1/web/scrape` (`formats.json` + strict JSON Schema) | **`5` cr** (`1` + `4`) | Writing brittle per-site parsers when you need a typed JSON object |
| 39 | `ctx-tools framework-distill` | `/v1/web/search` + `/v1/web/scrape` (`formats.highlights`) | **`1` + `2`/page** | Pasting entire articles into prompts (includes hard anti-piracy domain blocklist) |
| 40 | `ctx-tools policy-guard` | Local allowlist/blocklist + `/v1/access-policies` + `--zdr` | **`0` cr** *(dry-run)* / **`1` cr** *(scrape)* | Unguarded agent scrapes without domain fences or ZDR header verification |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-08-receipts.json`](../../receipts/suite-08-receipts.json).)*

### 36. Search arXiv & Europe PMC academic papers with direct full-text links (`1` credit / 10 papers)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools scholar-brief \
  --query "retrieval augmented generation evaluation" \
  --limit 10 \
  --out-md ./out/scholar.md
```

### 37. Pull deduplicated company news by domain, ticker, name, or ISIN (`1` credit / 10 articles)
```bash
ctx-tools entity-news \
  --domain stripe.com \
  --limit 10 \
  --out-md ./out/stripe-news.md
```

### 38. Extract strict JSON Schema facts from any webpage (`5` credits)
```bash
cat > ./schema.json <<'EOF'
{
  "type": "object",
  "properties": {
    "service_name": {"type": "string"},
    "free_monthly_credits": {"type": ["integer", "null"]}
  },
  "required": ["service_name", "free_monthly_credits"]
}
EOF

ctx-tools page-extract \
  --url https://docs.context.dev/account/credits \
  --schema-file ./schema.json \
  --instructions "Extract exact facts stated on the page." \
  --out-json ./out/extracted.json
```

### 39. Search & distill clean public-web articles via Highlights with hard piracy blocking (`3` credits for 1 page)
```bash
ctx-tools framework-distill \
  --topic "Context.dev web scrape highlights documentation" \
  --question "How does Context.dev Highlights work and what limits apply?" \
  --max-pages 1 \
  --out-md ./out/distilled.md
```

### 40. Preview an Access Policy (`0` cr, no API key) or run a domain-allowlisted scrape (`1` cr)
```bash
# 0 credits, no API key needed
ctx-tools policy-guard create-policy \
  --name "Docs Only" \
  --allow-domain docs.context.dev \
  --allow-domain "*.gov" \
  --dry-run

# Local allowlist + optional --zdr & server-side --policy-id pol_... (1 cr)
ctx-tools policy-guard scrape \
  --url https://docs.context.dev/quickstart \
  --allow-domain docs.context.dev \
  --out-md ./out/quickstart.md
```
