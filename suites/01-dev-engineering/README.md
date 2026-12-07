# Suite 1: Dev & Engineering Power Tools

> Five plain-English, zero-dependency CLI tools built on Context.dev — starting at **`0` credits (keyless)**!

## Tools Included

| # | Command | Context.dev Endpoints | Typical Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 1 | `ctx-tools quick-read` | `r.context.dev` / `s.context.dev` | **`0` cr** *(keyless)* | Slow `curl \| html2text` pipelines & brittle scrapers |
| 2 | `ctx-tools docs-mirror` | `GET /v1/web/urls` + `POST /v1/web/crawl` | **`1` + `1`/page** | Copy-pasting stale library docs into IDE chats |
| 3 | `ctx-tools changelog-watch` | `POST /v1/monitors` + HMAC-SHA256 verifier | **`1` cr/run** *(0 cr failed/skipped)* | Hosting headless Chrome + cron servers for pricing/API diffs |
| 4 | `ctx-tools parse-doc` | `POST /v1/parse` (`+ocr`, JSON `pdf` page range, `zdr`) | **`1` cr** (`+1`/OCR page) | Fragile local PDF/OCR/Office glue scripts |
| 5 | `ctx-tools batch-scrape` | `POST /v1/batch/submit` + polling + atomic NDJSON export | **`1` cr/page** *(refunds failed pages)* | Managing worker queues for 100–100,000 URL scrapes |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples; supply your own local files such as `./report.pdf` or `./urls.txt`. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-01-receipts.json`](../../receipts/suite-01-receipts.json).)*

### 1. Read any page or search the web with ZERO API key (`0` credits)
```bash
ctx-tools quick-read read https://docs.context.dev/quickstart
ctx-tools quick-read search "context.dev web scrape" --num 5
```

### 2. Mirror any docs site into clean local Markdown + SHA-256 manifest
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools docs-mirror https://docs.context.dev/introduction \
  --out-dir ./out/docs \
  --max-pages 10 \
  --max-depth 2
```

### 3. Watch a changelog or pricing page with zero servers + verify HMAC webhooks
```bash
# Preview the monitor payload without spending credits
ctx-tools changelog-watch create \
  --url https://docs.context.dev/changelog \
  --instructions "Report new API releases and breaking changes only." \
  --dry-run

# Create the live monitor (runs daily; 1 credit/run, 0 credits on failed/skipped runs)
ctx-tools changelog-watch create \
  --url https://docs.context.dev/changelog \
  --instructions "Report new API releases and breaking changes only." \
  --webhook-url https://your-app.example.com/webhooks/context

# Verify an incoming X-Context-Signature header (exits 0 if valid, 1 if invalid)
# Reads signing secret from CONTEXT_WEBHOOK_SECRET env (or --secret-file) so it never appears in process args
export CONTEXT_WEBHOOK_SECRET="whsec_your_signing_secret"
ctx-tools changelog-watch verify-webhook \
  --body-file ./event.json \
  --signature "t=1760000000,v1=..."
```

### 4. Parse messy local PDFs, DOCX, XLSX, PPTX, or scanned images (+OCR & page numbers)
```bash
ctx-tools parse-doc ./report.pdf --ocr --start-page 1 --end-page 5 --out ./report.md
```
Every page starts with `<!-- page N -->` so your notes and RAG scripts keep exact page citations.

### 5. Submit an async URL batch (up to 100,000 URLs) and export clean NDJSON
```bash
# Create ./urls.txt with one http(s) URL per line, then run:
ctx-tools batch-scrape \
  --urls-file ./urls.txt \
  --idempotency-key my-scrape-2026-12-07 \
  --out ./out/results.ndjson
```
`--out` is written atomically only when the batch finishes with `status == "completed"` so failed or timed-out runs never overwrite an earlier export.
