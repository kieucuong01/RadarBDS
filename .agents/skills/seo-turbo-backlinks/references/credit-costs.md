<!-- Copied from shared/references/credit-costs.md by scripts/sync-shared.mjs. Edit the shared file, not this copy. -->

# Wriai MCP tools and credit costs

Generated from https://api.wriai.com/v1/mcp/catalog on 2026-12-01 by scripts/sync-costs.mjs. Do not edit by hand.

1,000 credits = about $0.01. Tools marked read-only only read data; the others change something (publish, submit, create).

## Account

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_get_account` | Free | yes | Returns the plan and credit balance of the Wriai account behind the API key. Call it before expensive work to check the balance. |

## Sites

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_list_sites` | Free | yes | Lists the websites connected to the account with their ID, domain, CMS platform, language, connection status and article count. Most other tools take one of these site IDs. |
| `wriai_get_site_taxonomies` | Free | yes | Reads the live CMS categories and authors of a website, so an article can be published into the right category. |
| `wriai_scan_website` | 1,500 credits | yes | Crawls a website and returns its niche, main topics and keywords, brand entity, tone of voice and E-E-A-T signals. Works for any domain, including competitors. |

## Research

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_keyword_suggest` | 500 credits | yes | Returns real-time Google Autocomplete suggestions for a seed keyword. |
| `wriai_keyword_ideas` | 2,000 credits | yes | Returns keyword ideas from Google Ads Keyword Planner for up to 10 seed keywords, with average monthly searches, competition and bid range. |
| `wriai_serp_analysis` | 2,000 credits | yes | Analyzes the live Google Top 10 for a keyword: competitor headings, People Also Ask questions and average content length. |
| `wriai_run_ai_radar` | 1,500 credits | yes | Runs a new AI Radar scan for a domain: market niche, core keywords and a list of content opportunities (search intent, low-hanging, content gap, trends) with difficulty, estimated volume, a suggested title and the best writing mode. |
| `wriai_get_saved_radar` | Free | yes | Reads the saved AI Radar opportunities of a website (Dashboard > AI Analysis) without running a new scan. Filter by category and status (open = not written, not planned, not dismissed), paginated. |

## Content

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_generate_article` | 1 credit / character + 5,000 / image (+500 CMS publish, +500 indexing) | **no** | Queues the Wriai pipeline to write a long-form SEO article (SERP research, H2-H4 structure, FAQ schema, AI images). Returns an article ID; poll it with wriai_get_article_status. With siteId, the article can also be auto-published to that site's CMS and submitted to Google Indexing. |
| `wriai_get_article_status` | Free | yes | Returns generation progress (0 - 100%) of an article and, once finished, its title, meta description, content (Markdown and HTML), published URL and per-channel publishing results (CMS, Google/Bing indexing, social posts). |
| `wriai_update_article` | Free | **no** | Edits an unpublished article before publishing: title, slug, meta description, focus keyword, content (Markdown, or contentHtml), featured image or CMS category. Published articles cannot be edited here. |
| `wriai_publish_article` | 500 credits (+500 with Google Indexing) | **no** | Publishes a finished article to its website's CMS (WordPress, Shopify, Ghost, Custom API...). Optionally sets the category, submits the URL to Google Indexing and adds internal links. Returns the live post URL. |
| `wriai_generate_image` | 5,000 credits (premium 10,000) | **no** | Generates a standalone AI image and returns its CDN URL. |

## Plans

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_list_plans` | Free | yes | Lists content plans with their strategy, schedule, Auto-Pilot state and progress (total, written and published articles). Filter by siteId. |
| `wriai_get_plan` | Free | yes | Returns one content plan with every scheduled item (day, keyword, title, mode, status, linked article). Use the item IDs with wriai_generate_plan_item. |
| `wriai_create_plan` | 3,000 credits | **no** | Builds an AI content plan (topic cluster, news, comparisons or balanced) of up to 90 days around a pillar keyword for a website. Auto-Pilot is off unless you turn it on, so nothing is written or published by itself. Requires a paid plan. |
| `wriai_generate_plan_item` | Same as an article: 1 credit / character + images | **no** | Starts writing the article for one item of a content plan, using the plan's word count and image settings. Returns the article ID to poll with wriai_get_article_status. |

## Seo

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_audit_page` | 500 credits | yes | Audits one URL for on-page SEO: title, meta description, headings, images and alt text, links, canonical, schema and more. Optionally adds a mobile PageSpeed/Core Web Vitals report. |
| `wriai_gsc_pages` | Free | yes | Reads Google Search Console data (last 28 days) for the pages of a website: clicks, impressions, average position, top query and striking-distance queries (position 4-20). Needs Search Console connected in Wriai. |
| `wriai_page_queries` | Free | yes | Returns the Google search queries a single URL ranks for (Search Console, last 28 days) and checks whether its focus keyword matches what people really search. |
| `wriai_optimize_post` | 1 credit / generated character (usually 400 - 900) | yes | Suggests a better SEO title, meta description, focus keyword and content fixes for an existing post, based on its Search Console queries. Returns suggestions only; it does not change the site. |
| `wriai_find_link_replacement` | 500 credits, only when a replacement is found | yes | Finds a working page to replace a broken outbound link: searches Google for what the link promised, lets AI pick the best match (the moved page first, then an authoritative source) and checks that it loads. |
| `wriai_scan_content_decay` | Free | yes | Finds articles of a website that are losing Google clicks or impressions (critical or moderate decay) so they can be refreshed. Needs Search Console connected. |

## Indexing

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_submit_indexing` | 500 credits / URL | **no** | Submits up to 100 URLs of one of your websites to the Google Indexing API through your service accounts. Credits for URLs that fail are refunded. |
| `wriai_get_indexing_quota` | Free | yes | Lists your Google Indexing service accounts with today's used and remaining quota and the websites each one covers. |

## Social

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_list_social_channels` | Free | yes | Lists the social channels connected in Wriai (Facebook Pages, Threads, LinkedIn, Bluesky, Mastodon, Telegram, Discord, Tumblr, Dev.to, Google Business...) with their ID, platform, name and status. |
| `wriai_publish_social` | 500 credits / channel posted | **no** | Posts to one or more connected social channels at once, with optional per-platform text, image, link and a first comment with the link. Failed channels are not charged. |
| `wriai_social_history` | Free | yes | Returns the history of social posts, newest first: channel, status (POSTED / FAILED), content, live post URL and error. Filter by channel, platform, status or article. |

## Backlinks

| Tool | Cost | Read-only | What it does |
|---|---|---|---|
| `wriai_domain_authority` | Free (daily limit) | yes | Returns a domain's authority: domain rating, referring domains and total backlinks. |
| `wriai_domain_traffic` | Free (daily limit) | yes | Estimates a domain's worldwide traffic and popularity rank. |
| `wriai_backlinks` | 10 credits / row returned | yes | Lists the backlinks pointing to a domain or URL with the linking page, anchor text, dofollow flag and the linking domain's rating. |
| `wriai_backlink_gap` | 2,000 / site analysed + 10 / row | yes | Finds the referring domains that link to up to 3 competitors but not to your domain: ready-made outreach targets. |
| `wriai_spam_score` | 3,000 credits | yes | Rates a domain's spam risk (0 - 100 and a risk level) from its backlink profile. |
| `wriai_anchor_texts` | 2,000 credits | yes | Returns the anchor text distribution of a domain's backlinks (branded, exact match, generic, URL...). |
| `wriai_top_linked_pages` | 2,000 credits | yes | Lists the pages of a domain that attract the most backlinks. |
| `wriai_broken_backlinks` | 3,000 credits | yes | Finds pages of a domain that have backlinks but no longer load (404, 410, 5xx), so the lost link value can be recovered with a redirect. |
| `wriai_link_prospects` | 3,000 credits | yes | Finds websites that accept guest posts, resource links or link insertions for a keyword or niche. |
| `wriai_bulk_domain_rating` | 10 credits / domain found | yes | Returns the domain rating of up to 500 domains at once. |
