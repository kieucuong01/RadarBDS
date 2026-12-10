# Comparable quality implementation plan

> **For agentic workers:** Use superpowers:executing-plans; implement inline and request one final independent review.

**Goal:** Make the listing-detail and modal comparisons useful for checking asking prices without mixing weak matches into a market-price conclusion.

**Architecture:** Keep the shared `load_listing_comparison()` API and existing carousel. Tighten candidate eligibility, order by concrete property attributes, and mark close versus supplemental matches. Use the close subset only for the asking-price summary. No model retraining or stored-listing mutation is needed.

**Tech stack:** Flask, PostgreSQL, vanilla JavaScript, pytest and Node.

**Spec:** User-approved priority 5: nâng chất lượng “lô tương tự”, following the Tin rao/Săn Deal 80/20 work in this chat.

## Decisions and limits

- Keep same transaction/type, normalized ward, and area range 75–130%. `listings.area` is a ward/cache field, not an authoritative parent-region key; do not gate on it or claim cross-province same-name disambiguation.
- Only use listings with activity within three months, using the existing price-change/post/first-seen activity rules; a recrawl alone does not refresh a listing.
- Exclude inactive, hidden, duplicate and unreliable price/area records, including latest valuation extraction warnings. A thin valuation segment alone remains eligible; model price judgments do not determine asking-price eligibility.
- Rank same known road group and comparable known residential-land ratio first, then area similarity and genuine activity time. Do not rank on promotional title overlap or imply a probability of matching.
- A close comparison requires the same known road group, both with or both without residential land, and residential-land ratio within 20 percentage points. Missing information or a different group makes a supplemental reference, shown with its existing difference note.
- Summary statistics use only close comparisons; explain when there are fewer than five or none, and retain the listing-price versus confirmed-transaction distinction.
- Preserve guest/free/VIP redaction, the admin source boundary, compact cards, 40-candidate/18-result bounds, and both detail surfaces.

## Task 1 — candidate quality and ordering

- [x] Add regressions for legacy-area compatibility, freshness, inactive/bad extraction, road/land fit, title irrelevance and deterministic ordering; observe failures.
- [x] Update `services/listing_comparables.py`; reuse activity helpers and add minimal comparison evidence metadata.
- [x] Verify SQL against PostgreSQL through `tests/test_lot_history.py`, including null/unknown data and source privacy.

## Task 2 — explain the comparison

- [x] Update `services/comparison_evidence.py` and `static/js/main/signal_card.js` to label close/supplemental rows and summarize only close rows.
- [x] Add summary and renderer regression checks, including HTML escaping and small/empty samples; bump shared card assets on both detail surfaces.
- [x] Run focused Python and complete Node checks; inspect desktop/mobile rendering, then independent review.

## Release

- [ ] Commit/push, require exact-SHA Quality gates, integrate and deploy per the user's persistent release authorization.
- [ ] Verify live comparisons and cache/privacy checks; preserve unrelated local and VPS edits.

## Evidence

Baseline: four comparable service tests passed. Public `/api/history/92330` returned nine comparisons including August 2026 observations and different road groups in a single median. The current implementation applies the same ward/type and area range but no age/parent-area gate and uses promotional-title overlap in ranking.

Ruling: implement the conservative existing-service path rather than a new recommendation model or larger carousel redesign. The user's request authorizes priority 5; routine thresholds above are implementation decisions and are stated here for review.

Review ruling: remove the proposed parent-area gate after independent review identified `listings.area` is normalized to a ward and may contain an older city cache value. Preserve normalized ward matching; reliable cross-province disambiguation requires a separate canonical geography contract and is deferred.

