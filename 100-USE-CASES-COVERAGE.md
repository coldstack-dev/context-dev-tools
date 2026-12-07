# Coverage Map: Context.dev's Official "100 Context.dev Use Cases"

How `ColdStack-dev/context-dev-tools` (`v1.0.0`, 50 live-verified CLI tools across 10 suites) maps 1-to-1 to Context.dev's published **100 use cases**.

- **Directly runnable today via `ctx-tools`:** **86 / 100**
- **Queued for post-`v1.0.0` extensions:** **14 / 100**

| # | Official Context.dev Use Case | Status | Runnable `ctx-tools` Command |
|---:|---|---|---|
| 1 | Run 10,000 scrapes in one batch | Live | `ctx-tools batch-scrape` |
| 2 | Pull every email address off a list of sites | Live | `ctx-tools local-leads --enrich-contacts` |
| 3 | Get the phone numbers on thousands of business sites | Live | `ctx-tools local-leads --include-phones` |
| 4 | Take full-page screenshots of 1,000 sites | Live | `ctx-tools ui-snap --full-page` |
| 5 | Check SEO titles across thousands of pages | Planned | Extends `batch-scrape` |
| 6 | Turn any URL into clean markdown for an LLM | Live | `ctx-tools quick-read read` / `fallback-read` |
| 7 | Pull price and stock from every page of a store | Live | `ctx-tools product-track` |
| 8 | Pull a table off any page with a JSON schema | Live | `ctx-tools page-extract` |
| 9 | Scrape a logged-in dashboard with a saved profile | Live | `ctx-tools profile-reader` |
| 10 | Let an agent click through a page before scraping | Live | `ctx-tools ui-snap --actions-file` |
| 11 | Scrape pages past cookie banners and popups | Live | `ctx-tools ui-snap` / `policy-guard scrape` |
| 12 | Read PDFs with page numbers kept | Live | `ctx-tools parse-doc` |
| 13 | Download every image on a site, without duplicates | Live | `ctx-tools asset-audit --dedupe-visual` |
| 14 | Sort a site's images into products, logos and people | Live | `ctx-tools asset-audit --enrich classification` |
| 15 | List every link on a page | Live | `ctx-tools link-audit` |
| 16 | Scrape sensitive pages with zero data retention | Live | `ctx-tools policy-guard scrape --zdr` |
| 17 | Get the transcript of a YouTube video | Live | `ctx-tools youtube-vault` |
| 18 | Compare competitor landing pages with screenshots | Live | `ctx-tools ui-snap` |
| 19 | Build a price tracker for any product | Live | `ctx-tools product-track` |
| 20 | Let your agent read any link a user pastes | Live | `ctx-tools fallback-read` / `quick-read read` |
| 21 | Summarize every link shared in a chat | Live | `ctx-tools highlights-save` |
| 22 | Save articles as clean text in a read-later app | Live | `ctx-tools quick-read read --format text` |
| 23 | Turn invoices and contracts into structured fields | Live | `ctx-tools parse-doc` + `page-extract` |
| 24 | Crawl a whole docs site into an LLM-ready knowledge base | Live | `ctx-tools docs-mirror` / `kb-sync` |
| 25 | Build a RAG index from a competitor's help center | Live | `ctx-tools docs-mirror` / `kb-sync` |
| 26 | Give a support bot your live docs | Live | `ctx-tools kb-sync` |
| 27 | Move a blog into markdown for a migration | Live | `ctx-tools docs-mirror` |
| 28 | Find the broken pages on a site | Planned | Link status verifier |
| 29 | Map every URL on a site in seconds | Live | `ctx-tools docs-mirror` / `kb-sync` |
| 30 | Find a site's pricing page without guessing the URL | Live | `ctx-tools careers-watch --discover-only` / `pricing-watch` |
| 31 | Pull every Google Maps business for a search in a city | Live | `ctx-tools local-leads` |
| 32 | Find local businesses that don't have a website | Live | `ctx-tools local-leads` (filter blank `website` rows) |
| 33 | Read the newest Google reviews for every location | Live | `ctx-tools maps-reviews --sort newest` |
| 34 | Read Yelp reviews for every restaurant on a block | Live | `ctx-tools yelp-rank` + `hospitality-radar` |
| 35 | Pull Tripadvisor reviews for every hotel in a city | Live | `ctx-tools hospitality-radar --tripadvisor-url` |
| 36 | Pull a competitor's G2 reviews | Live | `ctx-tools g2-pain` |
| 37 | Track your Play Store rating country by country | Live | `ctx-tools app-gaps --google-play-url` |
| 38 | Pull an app's data-safety details from the Play Store | Planned | Prebuilt `google-play` app metadata CLI |
| 39 | Read the latest App Store reviews after a release | Live | `ctx-tools app-gaps --app-store-url` |
| 40 | Get a creator's Instagram followers and latest posts | Live | `ctx-tools instagram-radar --profile` |
| 41 | Get the likes and comments on an Instagram reel | Live | `ctx-tools instagram-radar --deep-posts` |
| 42 | Find the top posts for a hashtag | Live | `ctx-tools instagram-radar --tag` / `tiktok-spy --tag` |
| 43 | Pull a TikTok creator's stats | Live | `ctx-tools tiktok-spy --profile` |
| 44 | Get the latest videos from a TikTok profile | Live | `ctx-tools tiktok-spy --profile` |
| 45 | Read the top comments on a TikTok | Live | `ctx-tools tiktok-spy --top-comments-for` |
| 46 | Read a whole Reddit thread as markdown | Live | `ctx-tools reddit-mine --deep-posts` |
| 47 | Search Reddit for what people say about your product | Live | `ctx-tools reddit-mine --query` |
| 48 | Check a subreddit's top posts every day | Live | `ctx-tools newsletter-engine` / `reddit-mine` |
| 49 | Compare car rental prices at an airport | Live | `ctx-tools rental-cars` |
| 50 | Find the decision maker at every target account | Live | `ctx-tools people-find` |
| 51 | Find someone's public profile from name and company | Planned | `/v1/people/enrich` CLI |
| 52 | Add role and company to every new signup | Planned | `/v1/people/enrich` + `email-onboard` |
| 53 | Build a list of founders in a niche | Live | `ctx-tools people-find` |
| 54 | Find podcast guests with the right background | Live | `ctx-tools people-find` + `guest-prep` |
| 55 | Check a candidate's public work before an interview | Live | `ctx-tools guest-prep` / `quick-read search` |
| 56 | Turn conference speaker pages into a lead list | Planned | Speaker-page schema + People Enrich |
| 57 | Turn a list of domains into a clean company table | Live | `ctx-tools competitor-matrix` / `brand-kit` |
| 58 | Find companies that look like your best customers | Live | `ctx-tools competitor-matrix` |
| 59 | Build a list of every Shopify store in a category | Planned | Shopify store discovery pipeline |
| 60 | Find companies hiring for a specific role | Live | `ctx-tools careers-watch` / `weekly-radar` |
| 61 | Track funding rounds by sector and stage | Live | `ctx-tools competitor-matrix` / `newsletter-engine` |
| 62 | Look up a public company from its ticker or ISIN | Live | `ctx-tools logo-embed --ticker --resolve-ticker` + `entity-news --isin` |
| 63 | Qualify inbound leads from their email domain | Live | `ctx-tools email-onboard` |
| 64 | Fill in a signup form from a work email | Live | `ctx-tools email-onboard` |
| 65 | Score accounts by recent news and hiring | Live | `ctx-tools entity-news` + `careers-watch` |
| 66 | Find agencies that work with brands like yours | Live | `ctx-tools competitor-matrix` |
| 67 | Find a company's social profiles from its website | Live | `ctx-tools brand-kit` |
| 68 | Match a messy merchant name to the real company | Live | `ctx-tools tx-clean` |
| 69 | Give your agent web search with highlights | Live | `ctx-tools framework-distill` / `highlights-save` |
| 70 | Find every company that mentions a keyword on its site | Live | `ctx-tools quick-read search` / `weekly-radar` |
| 71 | Fact-check a claim against current sources | Live | `ctx-tools tutorial-check` / `answers-dossier` |
| 72 | Find research papers on a topic | Live | `ctx-tools scholar-brief` |
| 73 | Search docs for the latest version of a library | Live | `ctx-tools quick-read search --site` / `highlights-save` |
| 74 | Ground an LLM answer in pages from this week | Live | `ctx-tools weekly-radar --freshness last_week` |
| 75 | Find public datasets on a topic | Live | `ctx-tools scholar-brief` / `quick-read search` |
| 76 | Add web search to a Slack bot | Planned | Slack webhook starter |
| 77 | See which companies cite you in AI answers | Planned | Citation tracker over `/v1/web/answers` |
| 78 | Get research answers as typed JSON with citations | Live | `ctx-tools answers-dossier --format-file` |
| 79 | Compare pricing across five competitors in one call | Live | `ctx-tools answers-dossier` |
| 80 | Build a research agent that cites its sources | Live | `ctx-tools answers-dossier` + `scholar-brief` |
| 81 | Open a cold email with a real fact from their site | Planned | Highlights + Brand cold-opener |
| 82 | See what changed in the news about a company today | Live | `ctx-tools entity-news` |
| 83 | Monitor news about your company every hour | Live | `ctx-tools search-watch` + `entity-news` |
| 84 | Get a webhook when a competitor changes its prices | Live | `ctx-tools pricing-watch --webhook-url` |
| 85 | Watch a careers page for new roles | Live | `ctx-tools careers-watch` |
| 86 | Get an alert when a product is back in stock | Live | `ctx-tools pricing-watch` + `product-track` |
| 87 | Watch a government page for new filings | Live | `ctx-tools changelog-watch` / `sitemap-watch` |
| 88 | Track changes to a terms of service page | Live | `ctx-tools tos-watch` |
| 89 | Post a competitor's changelog updates to Slack | Live | `ctx-tools changelog-watch --webhook-url` |
| 90 | Know when a competitor ships a new feature page | Live | `ctx-tools sitemap-watch` |
| 91 | Give Claude Code web access through MCP | Live | `ctx-tools mcp-config --client claude-code` |
| 92 | Add browsing to an n8n workflow | Planned | n8n HTTP node JSON export |
| 93 | Keep an agent on approved domains only | Live | `ctx-tools policy-guard` |
| 94 | Tag requests by customer and bill each one | Planned | Usage-by-tag aggregator over `/v1/org/logs` |
| 95 | Pull any company's logo, colors and fonts from its domain | Live | `ctx-tools brand-kit` + `styleguide-kit` |
| 96 | Pull a site's whole design system as tokens | Live | `ctx-tools styleguide-kit --out-css --out-design-md` |
| 97 | Show the right logo next to every bank transaction | Live | `ctx-tools tx-clean` + `logo-embed` |
| 98 | Brand each customer's dashboard on first login | Live | `ctx-tools email-onboard` + `styleguide-kit` |
| 99 | Make a branded pitch deck for every prospect | Planned | Branded prospect deck generator |
| 100 | Mock up an on-brand ad for a prospect | Planned | On-brand prospect ad mockup generator |
