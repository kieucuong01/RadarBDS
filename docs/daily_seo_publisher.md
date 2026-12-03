# Daily SEO Publisher — Radar BDS (`/tin-tuc`)

This is the canonical repo runbook for the daily `@rb Daily SEO Publish + Social Post` Hermes cron and for Codex/AI agents asked to publish Radar BDS SEO content.

For the reusable VPS handoff and starter prompt, read
[`hermes_daily_seo_handoff.md`](hermes_daily_seo_handoff.md) and
[`hermes_daily_seo_prompt.txt`](hermes_daily_seo_prompt.txt). Verify release
readiness first: the 2026-10-15 hot-topic integration was local-only when handed off.

## TL;DR for Codex / AI agents

Editorial quality gate: read [`news_editorial_quality.md`](news_editorial_quality.md).
Use content-strategy → copywriting → copy-editing → seo-audit; publish a substantive
original explainer with concrete examples, comparison tables and useful attributed
visuals. A short paraphrase of a source article does not meet the daily target.

1. Read `../AGENTS.md`, `docs/README.md`, this file, then `docs/radar_bds_90_day_seo_roadmap.md`.
2. Run the context helper first; do not load raw DB dumps into the prompt:
   ```bash
   sudo -u radar /opt/radar-bds/.venv/bin/python \
     /opt/radar-bds/current/scripts/radar_daily_seo_context.py --days 14 --limit 8
   ```
3. Publish **1 SEO/AIO/AI-SEO article per day** on `/tin-tuc/<slug>` when there is no production blocker.
4. Draft **1 social post** from the same data atom for Facebook/Zalo/group handoff.
5. Use real production DB numbers only; no invented counts, prices, legal certainty, testimonials, or guaranteed profit.
6. Verify production URL, rendered content, sitemap, and logs before reporting done.
7. Create a social queue item with `scripts/radar_social_queue.py`; Page auto-post is currently enabled through `@rb Daily Social Auto Post` / `scripts/radar_social_auto_post.py`.
8. Commit + push repo changes, including reviewed article artwork under `static/images/seo/`; do not commit runtime data such as DB dumps, crawler images, logs, reports, or backups.

## Current automation

| Item | Value |
|---|---|
| Hermes job | `@rb Daily SEO Publish + Social Post` |
| Job ID | `d4d23485acd7` |
| Schedule | `10 18 * * *` |
| Delivery | Origin Telegram chat |
| Mode | LLM-driven cron, not `no_agent` |
| Skills | `radar-bds-seo`, `portfolio-project-ops` |
| Toolsets | `terminal`, `file`, `web`, `browser` |
| Repo helper | `scripts/radar_daily_seo_context.py` |
| Main content config | `config/seo_articles.py` |
| Article route | `/tin-tuc/<slug>` |
| Legacy route | `/kien-thuc/*` — do not publish new content here |

Daily SEO content needs judgment/writing, so it is **not** script-only like monthly reports. The token-light part is the repo helper script: it emits compact article inventory + ward data pulse so the cron/agent does not need raw table dumps.

## Funnel goal

```text
SEO/AIO query
  -> /tin-tuc/<slug> article
  -> filtered dashboard or related /bao-cao report
  -> user reviews signal cards
  -> contact / lead CTA
```

Do not make Telegram/VIP/watchlist the default SEO funnel. The primary CTA is to the dashboard signal feed, preferably filtered by ward/property type/MOS.

## URL taxonomy

### Sourced hot-topic articles (2026-10-15)

Strategy: [Hot-topic content strategy](radar_bds_hot_topics_content_strategy.md).
Original news explainers live in `config/seo_hot_topic_articles.py`, merged into
`SEO_ARTICLES`; their URL remains `/tin-tuc/<slug>`. They appear in
`/tin-tuc/chu-de-nong`, not in the Radar data archive.

Each entry uses the existing article fields plus:

```python
"news": {
    "status": "published",  # draft remains private and outside sitemap
    "event_key": "stable-specific-event-and-date",
    "topic": "ha-tang",  # or quy-hoach, thi-truong, du-an
    "social_topic_key": "topic-key-from-reviewed-news-queue",
    "event_status": "Exactly what the dated source establishes",
    "sources": [{"url": "https://...", "publisher": "...",
                 "published_at": "YYYY-MM-DD", "title": "..."}],
    "known_unknowns": ["What the evidence does not establish"],
    "media": [{"kind": "facebook", "url": "https://www.facebook.com/...",
               "verified": True}],  # kind=video for a verified short permalink
}
```

Use one article for one event/reader intent, with all supporting source URLs.
The discovery hub suppresses matching metadata-only press cards and retains a
separate source link. Source publication dates remain distinct from article dates.
Invalid/missing sources and draft news are not public. Media must have a verified
public permalink; do not infer publication from a rendered file.

For new events, edit the article first and verify URL/canonical/sitemap/source
and media rendering before preparing a social queue. For already posted events,
reconcile source URLs and verified media without reposting. The news workflow
resolves a matching published article by the lead source URL, so an older generic
Radar guide cannot displace the event's own article. The daily context JSON
inventory includes section, event key and source URLs for duplicate checks.

Keep current daily cadence. These articles occupy existing editorial slots;
this addition creates no cron or extra Page posting quota.

| Content type | Path |
|---|---|
| Daily SEO/AIO/AI-SEO article, news, evergreen guide, comparison, buying guide | `/tin-tuc/<slug>` |
| Monthly/ward market reports | `/bao-cao/<slug>` |
| Legacy knowledge articles | `/kien-thuc/<slug>` |

Rules:

- New daily content goes to `/tin-tuc/<slug>`.
- Do not publish new content to `/kien-thuc`.
- Do not put formal monthly report pages under `/tin-tuc`; use `/bao-cao` after the month closes.

## Repo files

| Purpose | File |
|---|---|
| Token-light daily context | `scripts/radar_daily_seo_context.py` |
| Article definitions | `config/seo_articles.py` |
| Public routes | `routes/public.py` |
| Route implementation / sitemap | `app.py` |
| Article template | `templates/seo_article.html` |
| Header/nav | `templates/partials/seo_header.html` |
| SEO styles | `static/css/seo.css` |
| Verification script | `scripts/verify_live_seo_article.ps1` |
| Tests | `tests/test_public_seo.py`, `tests/test_public_content_hubs.py` |
| Social queue/auto-post | `scripts/radar_social_queue.py`, `scripts/browser_use_page_post.py`, `scripts/radar_social_auto_post.py`, `docs/social-care-workflow.md` |

## Daily decision order

Use `docs/radar_bds_90_day_seo_roadmap.md` as the strategy source of truth. Daily topic selection is not just “which ward has signals today”; it must build topical authority over time.

Each daily run should do the smallest high-impact action:

1. Check production health and state drift: sitemap, latest articles, repo status.
2. Run `scripts/radar_daily_seo_context.py` for compact current data. Use the roadmap section “Quy trình chọn và viết bài theo cụm” to shortlist buyer questions for the active cluster, check existing coverage and record the evidence for the selected article.
3. Score candidate actions with the publish gate from the roadmap and precontext shortlist:
   - 25 long-tail/search intent rõ,
   - 25 Radar proprietary data advantage,
   - 20 funnel linkage to dashboard/report/location/tool,
   - 15 no cannibalization/same-intent duplicate,
   - 15 social reuse/Page/group potential.
4. Anh Cường rule: publish **1 new `/tin-tuc/<slug>` article every day** when there is no real production/data blocker; refresh-only is not success for this cron.
5. Publish only if final score is **≥75/100** and no same-intent duplicate exists. If the first topic is <75, improve the topic with stronger data/funnel/angle or pick the next candidate until it clears the gate.
6. If no precontext candidate clears the gate, create another candidate from the 90-day roadmap and score it; only report BLOCKED when production/data verification truly prevents publishing.
7. Draft one social post from the same data atom and create a queue file with `scripts/radar_social_queue.py`. For data/status posts, the status must explicitly say `Vào radarbds.vn → lọc phường <ward>` and include a ward-filtered `radarbds.vn` link before/near the article URL.
8. If explicitly approved, use `scripts/browser_use_page_post.py`; otherwise hand off queue path + draft.
9. Verify live and commit/push.

Use the roadmap's “Nhịp chạy của Hermes” for weekly research and post-publication reviews alongside the existing daily publishing slot.

If there is a production blocker, fix/report the blocker first. Otherwise default expectation is `acted=1` daily.

## Article quality bar

Every daily article should include:

- Answer-first intro, ideally 40–60 words.
- Real production DB data with source/freshness note.
- Price paired with property type: `đất nền` vs `nhà đất`.
- Summary cards.
- At least one useful data table.
- A simple chart/visual if enough data exists.
- FAQ schema.
- Internal links to dashboard/report/location pages.
- Safety caveat: Radar is initial data filtering, not legal/valuation/profit guarantee.

Tone:

- Plain Vietnamese for ordinary buyers/sellers.
- Use “giá trung vị” where report/data standards require it; explain simply when needed.
- Avoid jargon-heavy wording; explain “dấu hiệu đáng chú ý”, “giá rao”, “nguồn và ngày cập nhật”.
- Avoid aggressive sales claims like “deal ngon”. Use “tin đáng kiểm tra”, “cần thẩm định”.

## Article config requirements

`config/seo_articles.py` contains `SEO_ARTICLES` dict entries. New daily article entries must have:

```python
"slug-here": {
    "variant": "knowledge",
    "path": "/tin-tuc/slug-here",
    "title": "... | Radar BDS",
    "description": "...",
    "keywords": "...",
    "breadcrumb_label": "...",
    "hero_badge": "Tin tức BĐS Bình Dương",
    "hero_title": "...",
    "hero_text": "...",
    "scope_label": "Thủ Dầu Một · <phường/chủ đề>",
    "hero_checks": [...],
    "primary_cta": "Mở dashboard ...",
    "primary_href": "/?tab=signals&ward=...",
    "secondary_cta": "Xem báo cáo liên quan",
    "secondary_href": "/bao-cao/....",
    "map_label": "Tin tức / ...",
    "hero_metric": {...},
    "property_card": {...},
    "local_links_title": "Đọc tiếp",
    "local_links": [...],
    "faq": [{"q": "...", "a": "..."}],
    "article": {
        "published_at": "YYYY-MM-DD",
        "modified_at": "YYYY-MM-DD",
        "intro": ["...", "..."],
        "summary_cards": [...],
        "data_tables": [...],
        "charts": [...],
        "sections": [...],
        "checklist": [...],
    },
    "final_cta": {...},
}
```

Important pitfalls:

- Hyphenated slug keys must be quoted.
- Do not use raw `repr()` output blindly if it creates field names/templates that do not match.
- `seo_article.html` silently skips missing optional fields; HTTP 200 alone is not enough.
- Article URLs in sitemap come from `SEO_ARTICLES[*]["path"]`.

## Safe publish procedure

Use the setgid-safe pattern; files under `/opt/radar-bds/current` are owned by `radar`.

```bash
cd /opt/radar-bds/current

# 1) Context
sudo -u radar /opt/radar-bds/.venv/bin/python \
  scripts/radar_daily_seo_context.py --days 14 --limit 8

# 2) Edit config/seo_articles.py with the new /tin-tuc entry.
# Prefer a small Python update script copied/chowned into the repo when inserting dict blocks.

# 3) Syntax + tests
sudo -u radar python3 -m py_compile app.py routes/public.py config/seo_articles.py
sudo -u radar /opt/radar-bds/.venv/bin/python -m pytest \
  tests/test_public_content_hubs.py tests/test_public_seo.py -q

# 4) Restart
sudo systemctl restart radar-bds

# 5) Live verify
curl -fsS https://radarbds.vn/tin-tuc/<slug> >/dev/null
curl -fsS https://radarbds.vn/sitemap.xml | grep '/tin-tuc/<slug>'
sudo journalctl -u radar-bds --since '2 min ago' --no-pager | grep -E 'Traceback|jinja2|NameError|500' || true

# 6) Commit/push
git add app.py routes/public.py config/seo_articles.py templates/ static/ docs/ scripts/
git commit -m "publish daily SEO article <short-topic>"
git push
```

Use `git add <specific files>` instead of broad `git add .` when runtime files are dirty.

## Production verification checklist

After publish or patch:

- `/tin-tuc` returns 200.
- New `/tin-tuc/<slug>` returns 200.
- Canonical link matches the live URL.
- Rendered page contains the H1, answer-first intro, table/chart, FAQ, internal links, CTA.
- Dashboard CTA has relevant filters (`tab=signals`, ward/property type/MOS when applicable).
- `sitemap.xml` includes the new URL and has no obvious non-200 report/article URLs.
- Browser console has 0 JS errors on the new article.
- `journalctl -u radar-bds` has no new Traceback/Jinja2/NameError errors.
- Commit and push completed.

## Social post output

Use `docs/social-care-workflow.md` for the optimized queue-first social workflow. Every daily run should include one handoff-ready social draft and, when possible, a queue JSON file:

```text
Hook:
Data point:
Short interpretation:
CTA:
URL:
Hashtags:
```

For @rb, anh has approved auto-post while the user base is small. The daily SEO run should create the queue/social draft; the separate no-agent cron posts the latest queue/article through browser-use and dedupes by `slug:article_date`. Switch back to review/queue mode if anh asks to pause.

## Reporting shape back to anh Cường

```text
Mode: shipped / refreshed / blocked
SEO URL:
Primary intent:
Data used:
Dashboard/filter URL:
Social draft:
Verification:
Commit:
Next candidate:
```

Keep it concise. Always include the production URL when shipped.
