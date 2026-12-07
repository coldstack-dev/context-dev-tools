# Suite 5: Local Business & Hospitality Intelligence

> Five practical local-market, review-auditing, and travel-inventory CLI tools powered by Context.dev's pre-built Google Maps, Yelp, Tripadvisor, contact-extraction, and Avis/Budget parsers.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 21 | `ctx-tools maps-reviews` | `/v1/web/scrape` (`google-maps-reviews`, up to 1,000 reviews) | **`1` cr** | Scrolling Google Maps reviews manually or paying per-page review scrapers |
| 22 | `ctx-tools local-leads` | `/v1/web/scrape` (`google-maps` + optional `emails` / `phone-numbers`) | **`1`+ cr** | Expensive local-business lead databases for city/category prospecting |
| 23 | `ctx-tools hospitality-radar` | `/v1/web/scrape` (`yelp-reviews` + `tripadvisor-reviews`) | **`1`-`2` cr** | Separate reputation dashboards for restaurants, hotels, and venues |
| 24 | `ctx-tools yelp-rank` | `/v1/web/scrape` (`yelp-search`, top 20 organic listings) | **`1` cr** | Local SEO rank trackers for multi-location service businesses |
| 25 | `ctx-tools rental-cars` | `/v1/web/scrape` (`car-rental-locations` + `car-rental-availability`) | **`1`-`2` cr** | Manual Avis/Budget branch-code lookups and rate checks |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-05-receipts.json`](../../receipts/suite-05-receipts.json).)*

### 21. Audit up to 1,000 Google Maps reviews (`1` credit)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools maps-reviews \
  --url "https://maps.google.com/?cid=16537904221077587530" \
  --sort newest \
  --limit 50 \
  --max-rating 2 \
  --out-md ./out/maps-reviews.md
```

### 22. Pull local Google Maps businesses + enrich website emails (`1` cr search + `1` cr per enriched site)
```bash
ctx-tools local-leads \
  --query "coffee in San Francisco" \
  --enrich-contacts 2 \
  --out-csv ./out/local-leads.csv
```

### 23. Compare Yelp & Tripadvisor reviews and owner response counts (`2` credits)
```bash
ctx-tools hospitality-radar \
  --yelp-url "https://www.yelp.com/biz/gary-danko-san-francisco" \
  --tripadvisor-url "https://www.tripadvisor.com/Hotel_Review-g60763-d93450-Reviews-Hyatt_Grand_Central_New_York-New_York_City_New_York.html" \
  --out-md ./out/hospitality-radar.md
```

### 24. Export top 20 organic Yelp local rankings to CSV & Markdown (`1` credit)
```bash
ctx-tools yelp-rank \
  --desc "coffee" \
  --location "San Francisco, CA" \
  --out-csv ./out/yelp-rank.csv \
  --out-md ./out/yelp-rank.md
```

### 25. Look up Avis/Budget branch codes (`1` credit) and optional vehicle availability (`+1` credit)
```bash
# Branch codes, addresses, coordinates, phones & hours (1 cr)
ctx-tools rental-cars --brand avis --keyword "Frankfurt"

# Live pay-now vs pay-later vehicle availability (+1 cr; depends on upstream Avis/Budget availability)
ctx-tools rental-cars \
  --brand avis \
  --pickup-code LAX \
  --pickup-date 2026-12-15 \
  --return-date 2026-12-18 \
  --country US
```
