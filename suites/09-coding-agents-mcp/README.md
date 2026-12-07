# Suite 9: Coding Agents, MCP & Zero-Bloat AI Workflows

> Five practical CLI tools for Claude Code, Cursor, Codex, VS Code, Windsurf, and local agent builders. Start at `0` credits keyless with MCP & `r.context.dev`, then cut context bloat by 80%+ using Context.dev Highlights.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 41 | `ctx-tools mcp-config` | `https://mcp.context.dev/mcp` + keyless `/v1/web/scrape` verify | **`0` cr** | Hand-writing MCP JSON/TOML snippets for every coding editor |
| 42 | `ctx-tools highlights-save` | `/v1/web/scrape` (`formats.highlights` + optional Markdown diff) | **`2` cr** | Stuffing 10k-50k chars of raw webpage text into an agent prompt |
| 43 | `ctx-tools profile-reader` | `GET /v1/org/browser/profiles` (`0` cr) + `sharedParams.profile` | **`0` cr** *(list/dry-run)* | Brittle cookie scripts for authenticated staging apps and portals |
| 44 | `ctx-tools kb-sync` | `GET /v1/web/urls` (`1` cr) + incremental `/v1/web/scrape` (`1` cr/new page) | **`1` + `1`/new page** | Re-scraping unchanged docs every run instead of syncing a SHA-256 manifest |
| 45 | `ctx-tools fallback-read` | `r.context.dev` (`0` cr) -> keyless `/v1/web/scrape` (`0` cr) -> keyed (`1`-`2` cr) | **`0` cr** *(keyless)* | Fragile single-path fetchers that crash on rate limits or missing keys |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-09-receipts.json`](../../receipts/suite-09-receipts.json).)*

### 41. Generate keyless MCP configs for all 5 coding editors (`0` credits, no API key!)
```bash
ctx-tools mcp-config --client all --verify-keyless
```

### 42. Pull focused Highlights passages and measure exact context-window savings (`2` credits)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools highlights-save \
  --url https://docs.context.dev/account/credits \
  --query "How many free monthly credits does the Free plan include and how are failed requests billed?" \
  --max-chars 1500 \
  --out-md ./out/highlights.md
```

### 43. List Browser Profiles (`0` cr) or preview an authenticated portal scrape (`0` cr dry-run)
```bash
# List saved Browser Profiles (0 cr)
ctx-tools profile-reader list

# Preview authenticated scrape payload (0 cr, no API key needed)
ctx-tools profile-reader scrape \
  --url https://docs.context.dev/quickstart \
  --profile-id prof_demo1234 \
  --dry-run
```

### 44. Incrementally sync web docs to a local Markdown folder + SHA-256 manifest
```bash
ctx-tools kb-sync \
  --url https://docs.context.dev/quickstart \
  --out-dir ./kb \
  --max-new-pages 3
```

### 45. Self-healing fallback ladder starting at `0` credits keyless
```bash
# Tries r.context.dev (0 cr) -> keyless /v1/web/scrape (0 cr)
ctx-tools fallback-read \
  --url https://docs.context.dev/quickstart \
  --out-md ./out/quickstart.md

# Escalate to keyed scrape only if keyless rungs fail
ctx-tools fallback-read \
  --url https://docs.context.dev/quickstart \
  --allow-keyed \
  --out-md ./out/quickstart.md
```
