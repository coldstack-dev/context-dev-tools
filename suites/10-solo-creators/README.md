# Suite 10: Solo Creators, Newsletter Writers & Indie Educators

> Five practical research, interview-prep, audience-mining, sponsor-kit, and tutorial fact-checking CLI tools so solo writers, podcasters, and educators spend time creating instead of hunting through 40 browser tabs.

## Tools Included

| # | Command | Context.dev Endpoints | Credit Cost | What It Replaces |
|---:|---|---|---:|---|
| 46 | `ctx-tools newsletter-engine` | `/v1/news/search` + `reddit-subreddit` (+ optional YouTube) | **`2`-`3` cr** | Sunday-night manual link hunting across news sites and Reddit |
| 47 | `ctx-tools guest-prep` | `/v1/web/search` + optional Brand `by_domain` & YouTube Highlights | **`1`+ cr** | Hours of manual podcast/YouTube guest background research |
| 48 | `ctx-tools question-bank` | `reddit-subreddit` (+ optional `tiktok-feed`) question filter | **`1`-`2` cr** | Guessing content topics instead of answering exact audience questions |
| 49 | `ctx-tools sponsor-card` | `/v1/brand/retrieve` + `logos.context.dev` HTML/Markdown card | **`10` cr** *(or `0` cr on `context.dev`)* | Asking sponsors for logos and manually styling newsletter ad blocks |
| 50 | `ctx-tools tutorial-check` | `/v1/web/scrape` (`formats.highlights`) per claim | **`2` cr / claim** | Publishing outdated CLI flags or broken instructions in courses |

---

## Illustrative Copy-Paste Examples

*(These are standalone usage examples. For the exact live smoke-test commands and measured receipts, see [`receipts/suite-10-receipts.json`](../../receipts/suite-10-receipts.json).)*

### 46. Build a weekly newsletter outline from News + Reddit in one command (`2` credits)
```bash
export CONTEXT_DEV_API_KEY="your_free_key"
ctx-tools newsletter-engine \
  --topic "open source AI coding agents" \
  --subreddit LocalLLaMA \
  --news-limit 5 \
  --reddit-limit 5 \
  --out-md ./out/newsletter.md
```

### 47. Generate a 1-page podcast or YouTube guest prep dossier (`1`+ credits)
```bash
ctx-tools guest-prep \
  --guest "Simon Willison" \
  --company-domain context.dev \
  --out-md ./out/guest-prep.md
```

### 48. Mine real audience questions from Reddit into a CSV content bank (`1` credit)
```bash
ctx-tools question-bank \
  --subreddit learnprogramming \
  --limit 20 \
  --out-csv ./out/questions.csv \
  --out-md ./out/questions.md
```

### 49. Generate an HTML sponsor card + Logo Link embed from a sponsor's domain
```bash
ctx-tools sponsor-card \
  --domain context.dev \
  --public-client-id brandLL_demo \
  --out-html ./out/sponsor.html \
  --out-md ./out/sponsor.md
```

### 50. Fact-check tutorial claims against official docs before publishing (`2` credits / claim)
```bash
ctx-tools tutorial-check \
  --docs-url https://docs.context.dev/account/credits \
  --claim "Free plan includes 1,000 monthly renewing credits." \
  --out-md ./out/factcheck.md
```
