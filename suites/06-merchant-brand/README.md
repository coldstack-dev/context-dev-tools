# Suite 6: Merchant, Commerce & Brand-Tech Workflows

> Five developer-ready commerce, fintech, recruiting, and design-token CLI tools powered by Context.dev's Brand, Logo Link, Product Scrape, People Search, and Styleguide APIs.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 26 | `ctx-tools tx-clean` | `/v1/brand/retrieve` (`by_transaction`) | **`10` cr** | Messy bank/card descriptor regexes in expense trackers and fintech UIs |
| 27 | `ctx-tools logo-embed` | `logos.context.dev` + optional `/v1/brand/search` (`1` cr) / `by_ticker` (`10` cr) | **`0` cr** *(embed)* | Downloading, cropping, and rehosting company logos by hand |
| 28 | `ctx-tools product-track` | `/v1/web/scrape` (`formats.product: true`) | **`2` cr** | Brittle per-store CSS selectors for SKU, price, currency, and stock checks |
| 29 | `ctx-tools people-find` | `/v1/people/search` (`fast` or `ultra`, `0` cr on empty page) | **`10` cr** (`fast`) | Paid recruiting/prospecting seats for role + location + experience queries |
| 30 | `ctx-tools styleguide-kit` | `/v1/web/styleguide` (`light` or `dark` colorScheme) | **`10` cr** | Hand-inspecting DevTools to build starter `tokens.css` variables |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-06-receipts.json`](../../receipts/suite-06-receipts.json).)*

### 26. Clean a raw bank/card transaction descriptor into merchant metadata (`10` credits)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools tx-clean \
  --descriptor "SPOTIFY USA" \
  --country us \
  --out-json ./out/merchant.json
```

### 27. Generate `0`-credit Logo Link HTML & Google Sheets embeds (no API key needed!)
```bash
# 0 credits, no API key required
ctx-tools logo-embed --domain context.dev --public-client-id brandLL_demo

# Optional Brand autocomplete (1 cr Free/Dev, 0 cr Pro+)
ctx-tools logo-embed --search "str"

# Optional stock ticker embed + full Brand metadata lookup (10 cr)
ctx-tools logo-embed --ticker AAPL --exchange NASDAQ --resolve-ticker
```

### 28. Extract normalized SKU, price, currency & availability from a product page (`2` credits)
```bash
ctx-tools product-track \
  --url "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html" \
  --out-json ./out/product.json
```

### 29. Search professionals by role, country & minimum experience (`10` credits `fast`; `0` cr if empty)
```bash
ctx-tools people-find \
  --query "VPs of sales at solar companies in California" \
  --country US \
  --min-years 5 \
  --out-csv ./out/people.csv
```

### 30. Extract website design tokens directly into `tokens.css` and a coding-agent `DESIGN.md` (`10` credits)
```bash
ctx-tools styleguide-kit \
  --domain stripe.com \
  --color-scheme light \
  --out-css ./out/tokens.css \
  --out-design-md ./out/DESIGN.md \
  --out-json ./out/styleguide.json
```
