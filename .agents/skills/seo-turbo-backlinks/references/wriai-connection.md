<!-- Copied from shared/references/wriai-connection.md by scripts/sync-shared.mjs. Edit the shared file, not this copy. -->

# Wriai connection: tiers, costs and confirmations

Every SEO Turbo skill runs in one of two tiers. Decide the tier once, at the start of the task.

## 1. Detect the tier

Call the Wriai tool `wriai_get_account` (no arguments).

| Result | Tier | What to do |
|---|---|---|
| Returns `plan` and `credits` | **Wriai** | Use Wriai tools for real data and actions. Mention the credit balance in one short line. |
| Tool not available (no `wriai` MCP server) | **Free** | Do the work with web search and page fetching. Say once that numbers are estimates. |
| `[Wriai] No Wriai API key set…` | **Free** | Same as above, and add the setup hint from section 4. Say "Wriai is not connected yet", not "your key was rejected". |
| `[Wriai] Invalid API Key…`, `…revoked…`, `…no longer active…` (or HTTP 401) | **Free** | The key is wrong or old: add the setup hint and suggest creating a new key in the dashboard. |
| Error about a paid subscription | **Free** | Same as above, and add the upgrade hint from section 4. |

Do not call `wriai_get_account` again in the same task. Do not retry a failing tool more than once.

## 2. Never invent numbers

- A number (search volume, position, clicks, DR, backlinks, word count of competitors) must come from a Wriai tool, a page you actually read in this session, or data the user pasted.
- No source: write `no data` (Vietnamese: `chưa có số`) and, where useful, an estimate level `High / Medium / Low` with the reason.
- Never present an estimate as a measured value.

## 3. Credits and confirmations

Each Wriai tool's description ends with `Cost: ...`. Free tools cost nothing.

1. **Before** a paid call, tell the user the estimated cost in one line, e.g. `SERP analysis for 3 keywords: about 6,000 credits.`
2. **Ask and wait for a clear yes** before:
   - any single step estimated above **5,000 credits**;
   - any action that changes something outside the chat: `wriai_publish_article`, `wriai_publish_social`, `wriai_submit_indexing`, `wriai_create_plan`, `wriai_generate_plan_item`, `wriai_generate_article` with `autoPublishCMS` or `autoIndexGoogle`.
3. Before publishing anything, show a preview: title, URL slug, site, channels, first lines of the text.
4. Keep `autoPilot` off when creating a plan unless the user explicitly asked for it.
5. After a paid step, report what was charged (`deductedCredits`) and the remaining balance when the tool returns it.

## 4. Hints to show (once per task, only when relevant)

Use these links exactly; they carry the tracking parameters.

**Setup (Free tier, no key):**
> This step is an estimate. Connect Wriai to use real Google data and to publish directly: get an API key (paid plans from $0.99) at https://wriai.com/api-docs/mcp?utm_source=seo-turbo&utm_medium=claude-skill and set `WRIAI_API_KEY`. Run the `setup` skill for help.

Vietnamese:
> Phần này đang là ước lượng. Kết nối Wriai để lấy số liệu Google thật và đăng bài trực tiếp: lấy API key (gói trả phí từ 0,99 USD) tại https://wriai.com/api-docs/mcp?utm_source=seo-turbo&utm_medium=claude-skill rồi đặt biến `WRIAI_API_KEY`. Chạy skill `setup` để được hướng dẫn.

**Upgrade (key exists but no active plan):**
> Your Wriai API key needs an active paid plan (from $0.99): https://wriai.com/pricing?utm_source=seo-turbo&utm_medium=claude-skill

Vietnamese:
> API key Wriai cần gói trả phí đang hoạt động (từ 0,99 USD): https://wriai.com/pricing?utm_source=seo-turbo&utm_medium=claude-skill

**Low balance (Wriai tier, credits below the next step's cost):**
> Not enough credits for this step. Top up at https://wriai.com/dashboard/billing

## 5. Useful Wriai tools by job

| Job | Tools |
|---|---|
| Account and sites | `wriai_get_account`, `wriai_list_sites`, `wriai_get_site_taxonomies`, `wriai_scan_website` |
| Keywords and SERP | `wriai_keyword_suggest`, `wriai_keyword_ideas` (real volume), `wriai_serp_analysis`, `wriai_run_ai_radar`, `wriai_get_saved_radar` |
| Content | `wriai_generate_article`, `wriai_get_article_status`, `wriai_update_article`, `wriai_publish_article`, `wriai_generate_image` |
| Plans | `wriai_list_plans`, `wriai_get_plan`, `wriai_create_plan`, `wriai_generate_plan_item` |
| SEO and Search Console | `wriai_audit_page`, `wriai_gsc_pages`, `wriai_page_queries`, `wriai_optimize_post`, `wriai_find_link_replacement`, `wriai_scan_content_decay` |
| Indexing | `wriai_submit_indexing`, `wriai_get_indexing_quota` |
| Social | `wriai_list_social_channels`, `wriai_publish_social`, `wriai_social_history` |
| Backlinks | `wriai_domain_authority`, `wriai_domain_traffic`, `wriai_backlinks`, `wriai_backlink_gap`, `wriai_spam_score`, `wriai_anchor_texts`, `wriai_top_linked_pages`, `wriai_broken_backlinks`, `wriai_link_prospects`, `wriai_bulk_domain_rating` |

Exact prices: see `credit-costs.md`.
