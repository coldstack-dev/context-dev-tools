# Suite 7: Designers, Frontend & Visual QA

> Five design-system, branding, screenshot, and asset-auditing CLI tools powered by Context.dev's Styleguide, Brand, Screenshot, Images, and Links endpoints.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 31 | `ctx-tools theme-diff` | `/v1/web/styleguide` (`light` + `dark`) | **`20` cr** | Hand-checking light vs. dark mode design token parity |
| 32 | `ctx-tools brand-kit` | `/v1/brand/retrieve` (`by_domain`) | **`10` cr** *(or `0` cr on `context.dev`)* | Manually pulling logos, hex codes, and drafting client email headers |
| 33 | `ctx-tools ui-snap` | `/v1/web/scrape` (`formats.screenshot`, optional `actions`) | **`1` cr** *(`2` cr w/ actions)* | Spinning up headless Playwright/Puppeteer containers for quick UI snapshots |
| 34 | `ctx-tools asset-audit` | `/v1/web/scrape` (`formats.images` + optional `enrich`) | **`1` cr** | Crawling pages manually to find missing `alt` tags and image inventories |
| 35 | `ctx-tools link-audit` | `/v1/web/scrape` (prebuilt `links` parser) | **`1` cr** | Ad-hoc DOM scripts to separate internal vs. external and unlabeled links |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-07-receipts.json`](../../receipts/suite-07-receipts.json).)*

### 31. Compare light-mode vs. dark-mode design tokens (`20` credits)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools theme-diff \
  --domain github.com \
  --out-md ./out/theme-diff.md \
  --out-json ./out/theme-diff.json
```

### 32. Generate a client brand brief and starter HTML email header (`10` credits standard)
```bash
ctx-tools brand-kit \
  --domain context.dev \
  --out-md ./out/brand-kit.md \
  --out-html ./out/email-header.html
```

### 33. Capture a viewport, full-page, or single-element PNG/JPEG/WebP screenshot (`1` credit)
```bash
# Viewport PNG (1 cr)
ctx-tools ui-snap \
  --url https://docs.context.dev/quickstart \
  --out ./out/quickstart.png

# Full-page WebP (1 cr)
ctx-tools ui-snap \
  --url https://docs.context.dev/quickstart \
  --full-page \
  --format webp \
  --out ./out/quickstart-full.webp
```

### 34. Audit every page image and flag missing `alt` text (`1` credit)
```bash
ctx-tools asset-audit \
  --url https://context.dev \
  --out-csv ./out/assets.csv \
  --out-json ./out/assets.json
```

### 35. Categorize internal vs. external page links and unlabeled anchors (`1` credit)
```bash
ctx-tools link-audit \
  --url https://context.dev \
  --out-csv ./out/links.csv \
  --out-md ./out/links.md
```
