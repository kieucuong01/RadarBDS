# Tin rao / Săn Deal implementation plan

> Execute sequentially with superpowers:executing-plans. User approved tasks 1–4 in chat on 2026-12-08.

**Goal:** Correct discount/asking-price confusion, expose grid sorting, make active filters removable, and give useful empty/error/retry states.
**Architecture:** Reuse the deterministic extractor, existing listing sort API, shared filter state and feed cancellation/dedup guards. No new dependency or LLM step.
**Tech stack:** Python / Flask / PostgreSQL, vanilla JS/CSS, pytest and Node tests.
**Spec:** Approved priority table in the current chat (tasks 1–4 only).

## Constraints and review focus
- Preserve guest/Free/VIP redaction and tier-specific controls.
- Preserve one immediate signal fetch, deferred counts, abort/newest-response-wins and page-one reset.
- Distinguish discount amounts from asking-price cues such as “giảm còn”, including accents, decimals and compact amounts.
- Preserve loaded cards on page-two errors; retries must request that page once.
- Clear individual/all filters through existing canonical controls and scope persistence.
- Avoid including pre-existing edits. Native worktree creation failed during app update; isolated git worktree uses latest origin/main instead.

## Task 1 — prices
- [ ] Add failing extractor and normalizer regressions for listing 92330, discount-only structured prices and explicit reduced asking prices.
- [ ] Fix shared price sanitization and stale structured discount handling; inspect existing integrity flags before adding any gate.
- [ ] Run extractor/integrity/quality tests; audit affected existing rows read-only before targeted repair and normal publish.

## Task 2 — sorting
- [ ] Add shared labeled sort select to Tin rao toolbar using existing sort_by/sort_dir.
- [ ] Synchronize grid select/table headers and reset pagination once; verify Node runtime and rendered template.

## Task 3 — filters
- [ ] Add compact active-filter summaries on both feeds and mobile; removable area, price, area, property type, time and keyword criteria.
- [ ] Reuse existing control updates, persistence and applyFilters; emphasize area/budget/property type in sidebar order.
- [ ] Verify clearing one/all criteria, default time range, tier controls and responsive layout.

## Task 4 — empty/error/retry
- [ ] Show helpful empty states with clear keyword/edit filters actions; distinguish network errors.
- [ ] Add retry actions for initial/next pages, retain existing cards, suppress observer retry loops.
- [ ] Verify error/retry, rapid filter changes and no duplicate cards with Node tests and browser checks.

## Release
- [ ] Targeted Python/Node suites, public render/assets checks, syntax/diff checks, focused fresh review.
- [ ] Commit scoped changes, verify exact-SHA CI, then publish only after required gates pass.
- [ ] Record local/CI/production/browser evidence and remaining limits separately.
