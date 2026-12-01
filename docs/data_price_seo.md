# Proprietary asking-price SEO — registered ward slices

## Authority and boundary

Owner authority: active portfolio profile `projects/rb-data-seo/CONTRACT.md`.
The foundation added `/gia-dat/phu-loi` plus its named parent
`/gia-dat/thu-dau-mot`; registry v2 adds `/gia-dat/hiep-thanh`,
`/gia-dat/phu-my` and `/gia-dat/tan-an`. Registry v3 adds `/gia-dat/phu-hoa`,
`/gia-dat/dinh-hoa` and `/gia-dat/phu-tan`. Registry v4 adds `/gia-dat/hiep-an`,
`/gia-dat/tuong-binh-hiep` and `/gia-dat/chanh-nghia`. Registry v5 adds
`/gia-dat/chanh-my`. Registry v6 adds `/gia-dat/phu-cuong`.
Registry v7 adds `/gia-dat/my-phuoc` and its named parent `/gia-dat/ben-cat`:
Registry v8 adds the exact `/gia-dat/an-dien` locality under Bến Cát:
Registry v9 adds the exact `/gia-dat/phu-an` data locality under Bến Cát:
Registry v10 adds the exact `/gia-dat/tan-dinh` data locality under Bến Cát:
Registry v11 adds the exact `/gia-dat/hoa-loi` data locality under Bến Cát:
seventeen candidate localities plus two named parents, not 20
ward pages or 12 buyer intents. Each still requires
>=15 valid monthly samples. The existing
indexed directory/article owners are unchanged. Parent pages do not count as
an additional candidate ward. Listing SEO and the closed-month warehouse
report remain separate batches; listing price backlinks are implemented as
described below, along with the bounded guest-only listing discovery sitemap.

## Deterministic daily engine

After the crawl, the existing data-SEO owner runs as `radar`, with the existing
protected runtime environment already loaded:

```bash
cd /opt/radar-bds/current
/opt/radar-bds/.venv/bin/python scripts/refresh_data_price_seo.py
```

No new scheduler, model or service is required. It performs a bounded
repeatable-read READ ONLY query, verifies the transaction state, then rolls
back. It never initializes schema, updates listings/valuation, refreshes core
read models or publishes social content. `--output-dir` supports isolated QA.
A failed query cannot replace the previous latest pointer. Concurrent refresh
is rejected by a nonblocking filesystem lock.

Runtime root: `reports/data-seo/` (ignored by Git, not a web route).
- `<date>-<content-id>.json`: immutable, mode 0600, aggregate facts only.
- `latest.json`: atomic replaceable pointer, binds packet filename and SHA256.
- `private/<same-id>.json`: mode 0600 under mode 0700 directory; canonical
  cohort listing IDs, normalized eligible price/area/observation inputs and their
  hash, generation time and source commit; never returned by any public endpoint.
  Unneeded seller/contact/title fields are excluded even from this provenance.

Snapshot `source_commit` is the exact checkout SHA used to generate it.
New packets explicitly declare `scope_registry_version=11`. Frozen v1 packets
(without that member) retain exactly their original two-scope registry; frozen
v2 retains its original five scopes; v3 retains its original eight; v4 retains
its original eleven; v5 retains its original twelve; v6 retains its original thirteen;
v7 retains its original fifteen; v8 retains its original sixteen; v9 retains its original seventeen; v10 retains its original eighteen. All retain their bytes, hashes and fact
bindings. Unknown versions and missing/extra scopes fail closed.
The daily engine can read v1/v2/v3/v4/v5/v6/v7/v8/v9/v10 history while generating v11; a new route returns
503/noindex until a packet containing that registered scope exists. No old
packet is rewritten or expanded with invented history. The parent and ward
pages link only to eligible scopes present in the validated packet.
The SHA256 is over canonical UTF-8 JSON excluding the `sha256` member, not a
hash of pretty-printed JSON. The snapshot ID is a separate content-derived
identifier. Receipts must retain both exact values.

## Mỹ Phước and Bến Cát geographic boundary

Mỹ Phước is a grouped data locality, not an administrative ward: exactly
Mỹ Phước and Mỹ Phước 1/2/3/4, following `MY_PHUOC_PROFILE`. The named Bến Cát
parent uses exactly the existing guest `CITY_MAP['BẾN CÁT']` ward whitelist.
Broad/new Bến Cát labels are not silently included as old-area evidence.
An Điền matches only normalized `An Điền`, not the broader/new `Long Nguyên`
or generic `Bến Cát` labels. Its directory link retains the existing
`/binh-duong/phuong-an-dien` owner; its dashboard CTA selects BẾN CÁT and
the exact An Điền ward. It does not borrow the TDM-only monthly report.
One listing ID counts once within each scope; a parent and child are not
independent extra ward targets. No new dedup or geographic normalization is added.
Phú An uses only the existing normalized `Phú An` locality, not a union with
Tân An or Hiệp An from the broader post-merger label. Read-only source checks
for the initial cohort found explicit Phú An mentions and no conflicting
Tân An/Thủ Dầu Một text. This is a data-locality boundary, not proof of current
administrative geography. Its CTA selects exactly Phú An in BẾN CÁT and its
directory owner remains `/binh-duong/phuong-phu-an`.
Tân Định matches only the existing normalized `Tân Định` data locality,
not Tân An, Tân Uyên or a generic Bến Cát label. Read-only source checks
confirmed explicit Tân Định mentions for its initial qualified cohort; this is
not proof of current administrative boundaries. Its directory owner remains
`/binh-duong/phuong-tan-dinh` and CTA selects exactly Tân Định in BẾN CÁT.
Hòa Lợi matches only the existing normalized `Hòa Lợi` data locality,
not Hòa Phú, Phú Hòa or a generic Bến Cát label. Read-only source checks
confirmed explicit Hòa Lợi/Hoà Lợi mentions for its initial qualified cohort;
this is not proof of current administrative boundaries. Its directory owner
remains `/binh-duong/phuong-hoa-loi` and CTA selects exactly Hòa Lợi in BẾN CÁT.
The dashboard link supplies every grouped ward through its existing repeated
`ward` filter, and selects BẾN CÁT rather than the TDM default. New parent pages
do not link the existing TDM-only closed-month master as a Bến Cát report.

## Population and temporal limits

Only land for sale, Facebook/Guland, whitelisted normalized wards. Drop
current known duplicates/possible duplicates, hidden/blacklisted, outlier/bait,
inactive source, probably-sold, fatal extraction/latest-valuation flags,
nonfinite/nonpositive/inconsistent price-area records. No cross-source lot
heuristics are introduced. Price consistency tolerance is 1% with 0.001
million VND/m² rounding allowance, disclosed in the machine contract.

One qualifying listing ID counts once after CURRENT known-duplicate exclusions;
this is not a promise of physically unique lots across sources. A last-seen
observation must be in the current Vietnam month and not in the future. No
fallback from missing last-seen to ingestion/post dates. Current known prices
on these records form a **snapshot of MTD-observed listings**, not a full panel
of every price observed during the month or an entire market census.

`price_ty` is billion VND; `price_per_m2` is million VND/m². Each mean, median,
minimum and maximum has its own n, unit, scope, source basis, window,
contract version and canonical display. Below 15 samples suppress all local
prices and histogram; an eligible named parent is linked, never relabeled as
local. Active count is independently computed as `is_active=1` within that
qualified monthly cohort; it is not the number of public cards or sales.

Six-month history uses ONLY frozen real snapshots, with the actual endpoint
for every point. Missing/insufficient history stays null, not zero. Same-day
MTD comparison requires both n>=15 and the exact same elapsed day in the prior
month. `price_history` events are intentionally not read as an observation
panel. Historical monthly coverage will accumulate from this first snapshot;
this release does not claim to reconstruct the five absent past months.

## Public rendering and privacy

SSR reads the shared packet, no request-time warehouse statistics query.
Snapshot failures return 503/noindex; only validated eligible pages enter the
existing sitemap, lastmod is the real data date. Pages deliberately remain
private/no-store and do not opt into guest HTML CDN caching.

Fresh cards call the existing `load_signals` dispatcher with guest tier,
Facebook-only source, registered wards, land type, 1-month window, MOS sort,
limit=5 and include_total=False. A second allowlist discards non-Facebook
records and projects ONLY public listing ID, ward, area and asking price.
No internal Guland ID, title, image, description, phone or raw URL is output.
The compact shared feed does not expose transaction type and may mix rentals.
A bounded primary-key lookup of at most five candidates requires current
`tx_type='ban'`, land type and Facebook source before rendering. Missing or
rental types are discarded; the page may honestly show fewer than five cards.
A cards error is labeled unavailable, not an empty-market assertion.

## Cross-channel fact handoff (read-side contract)

This section extends the actual handoff contract in
`docs/social/news-workflow.md`. Before a new group/video draft uses these
price facts, it MUST include:

```json
{"price_fact_binding":{"snapshot_id":"exact packet id","snapshot_sha256":"exact 64-hex hash","facts":["complete, unmodified fact objects selected from the packet"]}}
```

The `facts` member is an array of actual objects, not the explanatory string
shown above. Load the bound frozen file, not a newly queried DB/latest pointer,
assert the exact snapshot ID, and call:

```python
from services.data_price_seo import validate_claims
assert snapshot['snapshot_id'] == binding['snapshot_id']
validate_claims(snapshot, binding['snapshot_sha256'], binding['facts'])
```

The helper rejects mismatched hashes and changed numbers, units, n, periods,
displays, source basis, fact IDs or contract version; suppressed prices cannot
be bound. Copy uses the stored display, unit, n and period. A later live card
is NOT a frozen monthly fact. Fact validation never replaces source/rights,
review stamps, image QA, approval, dedupe, platform or live-post verification.
No group/video/post was published by this engine. Existing queue adapters are
not yet wired to enforce the new binding automatically; do not describe this
read-side contract as end-to-end social publishing enforcement.

## Gates and release/rollback

Run new tests plus `test_public_seo`, `test_public_cache_headers`,
`test_listing_feed`, `test_source_policy` and `test_signal_read_model` against
an isolated TEST database, never the production URL. Verify real read-only
cohort/provenance, SSR DOM and narrow mobile/desktop screenshots. Full Quality
gates CI on the exact pushed SHA must pass before production activation.

Commit explicit source paths from the isolated radar worktree. Recheck live
HEAD, remote and dirty-file fingerprints, no active crawler/reprocess; scoped
source backup, non-force push, source fast-forward only, restart only
`radar-bds.service`. Preserve unrelated dirty files exactly. Re-run the engine
on the deployed SHA, verify canonical/robots/sitemap/rendered packet hash and
public-card source/privacy. Rollback only this release's explicit source paths
from the scoped backup/verified previous commit; never reset the dirty tree.
Leave immutable packets intact, restore only a prior latest pointer if needed.

## New-month retention (read-side only)

When the latest monthly cohort has fewer than 15 samples, `page_snapshots()`
may retain that same scope's eligible packet actually captured on the previous
calendar month's final day. It checks the real generation date, first/last
period dates and existing contract/hash. It never promotes a partial month,
an older month, a small prior cohort, or a parent's price into a ward price.
If there are multiple endpoint captures, the latest eligible capture wins
deterministically per scope. Missing endpoint evidence keeps the existing
small-sample/parent/noindex behavior. Corrupt selected inputs fail closed.

SSR explicitly separates the latest new-month n/period from retained facts;
title, metric n, active count, histogram, history, source counts and primary
snapshot/hash remain bound to the unchanged retained packet. Sitemap `lastmod`
stays that packet's real date, not the new month's date. The response also
exposes `X-Radar-Price-Current-Snapshot` for the latest cohort. Public cards
still use the fresh guest feed. As soon as the latest scope reaches n>=15,
current facts take precedence without rewriting either frozen packet.

The existing owner must run the daily refresh on the month's actual last day
to accumulate that endpoint. This is not a reconstruction of missed months,
a new scheduler, or the separate covered-warehouse monthly report publisher.
No future endpoint exists before it is actually captured.

Before extending to further scopes: extend tests and registry deliberately;
retain the 20 manifest candidates and 12 intent copy/filter specs. Historical
packets are frozen. Future registry/contract migrations must not silently
invalidate or rewrite old snapshots. Google Inspection receipts belong in
the owner manifest; HTTP/sitemap success is not index proof.


## Maintained buyer intent on the existing Bến Cát owner (25 November 2026)

`/tin-tuc/dat-nen-ben-cat-duoi-2-ty-khu-nao-con-nhieu-tin` keeps its exact
canonical and dated September analysis; no competing URL or redirect is added.
A clearly separated SSR section at `#tin-dat-duoi-2-ty` uses the existing guest
Tin rao dispatcher, Facebook only, the registered Bến Cát whitelist, land type,
one-month filter and at most 30 newest candidates. It does not claim to scan
all matches. A bounded READ ONLY primary-key lookup rechecks current sale/type,
source, locality, state, finite positive area and **strict price <2 billion**;
exactly 2 billion is excluded even though the shared candidate filter is <=2.
Only ID, ward, area and asking price reach the template, at most 20 cards.

The section is one maintained intent, not another ward price page. Its displayed
card count is not a warehouse total or unique-lot count. At least three current
safe cards are required for the owner's intent-eligibility receipt, not for a
price statistic; no price summary is computed. If the feed/version/DB fails,
count is null and the page says unavailable. The useful dated original analysis
remains available at its existing canonical; it is never relabeled as current.
The September analysis used <=2 billion and is explicitly separated from the
new strict <2 result population. Editorial metadata/sitemap lastmod advance
only to the actual feature update date, not every request. The result page is
private/no-store even for an authenticated visitor and always uses guest data.
`services/buyer_intent_seo.py` owns this maintained metadata override; the static
historical `SEO_ARTICLES` object and its statistics are not mutated.

## Listing-to-price links (28 November 2026)

After the existing detail loader has authorized and redacted a listing, land
sale details offer a crawlable link to an actual eligible `/gia-dat` page.
`listing_price_link()` reuses the validated, rollover-aware `sitemap_entries()`
selection. Exact scope is preferred, then the existing Mỹ Phước group, then a
registered named parent. Group/parent link text names the actual scope and
explicitly says it is not the listing ward's own price. Unknown geography,
non-land or unproven sale type, unavailable/corrupt snapshots and insufficient
parent samples omit the link. No price figure or private source field is copied
into the link; no request-time warehouse query is added. Existing normalized
listing metadata, canonical URLs and all access/redaction guards remain intact.
Backlinks alone do not assert Google indexing.

## Bounded listing discovery sitemap (1 December 2026)

`/sitemap-listings.xml` is advertised separately in `robots.txt`; the existing
`/sitemap.xml` and all its owner URLs remain unchanged. It lists at most1000
newest qualifying listing IDs, not the whole warehouse. It reuses the existing
guest listing SQL filters with Facebook explicitly selected, then narrows to
active records without a canonical duplicate parent and with finite positive
price/area. Guland, legacy sources, hidden/blacklisted/sold/inactive and possible
duplicates cannot enter. Only generated numeric canonical paths and known dates
are projected, never seller/title/contact/raw-source fields.

The read-only query has a1500ms local timeout and PK order/LIMIT, with no total
count or request-time valuation CTE. `lastmod` is the latest valid known creation
or price-content update date in Vietnam time, not routine last-seen/reprocess
time; missing/invalid/future dates are omitted. Responses stay private/no-store
for every tier and ignore caller source/tier/limit parameters. A DB failure
returns503 with Retry-After, never a false successful empty sitemap. Sitemap
discovery is not Google index proof; broader inventory/pagination is a separate
future scope, not silently claimed by this bounded release.
