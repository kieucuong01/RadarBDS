# Product And Data Rules

Use this when a task touches user-facing deal quality, dedup/history, valuation, admin training, or API payload shape.

## Signal Semantics

- `valuation_results.is_signal=1` means model-cheap/MOS candidate. It is not automatically an investable deal.
- User/VIP/main surfaces use the latest valuation plus `services.signal_quality.actionable_signal_sql()`.
- `SIGNAL_MOS_THRESHOLD=0.10` is the internal valuation-candidate boundary; it is not the default public Săn Deal threshold.
- The default user-facing signal minimum is `DEFAULT_SIGNAL_MOS_MIN_PCT=15.0` across feed, badge/counts, dashboard, signals Maps, default alerts, and public reports.
- Guest and Free are fixed at MOS 15 even when a request supplies `mos_min`; VIP and Admin default to 15 and may explicitly select 10 to inspect eligible 10-14.9% candidates.
- Keep `actionable_signal_sql()` candidate-oriented. Apply the user-facing MOS floor at the consumer/request boundary so no valuation reprocess is required.
- Admin QC can show suppressed rows so humans can review parser/source quality.
- `low_segment_confidence` alone should not suppress user-facing signals. Keep it in `source_quality_flags` and show a warning badge.
- Fatal quality flags that can suppress promotion include parser price mistakes, down-payment-as-price, too-low absolute price, large-lot model risk, area/dimension conflict, source category conflict, multi-lot listing, test artifact, human bad-extraction labels, and deterministic Guland price/source errors.

## Source Policy

- Facebook is primary for crawl order, valuation baseline, VIP push, and default admin review.
- Guland is secondary. It may supplement sparse valuation segments only when strict quality gates pass, and it should not promote itself directly unless stronger gates are satisfied.
- BatDongSan is legacy/disabled. Keep old cleanup/import helpers only when needed for historical data cleanup; do not schedule it in daily crawl.
- Guest/Free/VIP may select Facebook or Guland. Publisher activity classes and portfolio size are informational/ranking signals, not automatic exclusions. An explicit admin `hide_high_activity` override remains a hide instruction.
- Admin sees the same safe default and may explicitly reveal high/tool-like publishers with `hide_guland_reposts=0`, or set audited per-publisher overrides in Data Quality.
- Publisher activity affects feed/map visibility, ordering, and the separate Guland promotion gate. It is not a listing quality flag, valuation feature, or dedup identity.
- As explicitly approved on 2026-10-15, Guland promotion has no publisher-count, role, identity-confidence, or minimum-observation-history gate. Only actual repeated unchanged repost evidence on the particular listing (three distinct observed bump dates after the last real price edit), or explicit admin hide, excludes it under source policy. Audited `allow_manual` remains an exception. Quality, MOS, inactivity and other existing listing gates still apply; eligibility does not verify ownership or availability.
- Unknown Guland publishers remain eligible absent per-listing repost evidence or admin hide. Aggregate bumps across different ads do not condemn a whole publisher. Daily observations cannot order a same-day bump and price edit, so that day is conservatively ignored after a price edit. Coarse relative ages have uncertainty windows: daily re-parsing of unchanged week/month labels is not proof of a source-date jump. Historical bump flags must be reconciled from raw revisions before the policy rollout. Previously followed source-removal/reappearance notifications remain available. Facebook selection and eligibility are unchanged.
- `low_manual` describes low observed activity, not verified manual posting or ownership. A forward source-date change is an unchanged-repost indicator only with a known unchanged price and no material edit to the available title. Missing price, backward date corrections, and price/title edits do not establish unchanged reposting; this does not verify the edit itself. Historical bump evidence remains heuristic and may need admin review.
- `signal_card_read_model.publisher_signal_eligible` stores promotion separately from `publisher_visible_public`; all-listings and valuation samples must not use the stricter promotion boolean.
- On Săn Deal `newest` and Tất cả tin rao `date` sorts, chronological activity is primary; publisher rank only breaks equal-time ties. Compare timestamps as instants, not text. A genuine `price_updated_at` takes precedence for every source; otherwise Guland uses first-seen time and Facebook uses post time. A recrawl without a price change must not promote a listing.
- Historical `guland_cluster_flood` is retired as a hard gate and is warning-only if it remains in old valuation rows.

## Dedup And Lot History

- Same URL/source_id is the same listing; track price changes with `price_history`.
- Facebook repost matching is allowed only with strict guards for property type, thổ cư, ward/location, area, dimensions, and phone.
- Facebook same-price reposts may support same-lot history if the lot signature is reliable.
- Legacy BatDongSan dedup uses source-ID identity. Confirmed Guland lot groups retain the individual source IDs and price observations of their ads.
- Guland Tin rao groups distinct source IDs when every pair in the group agrees on ward, property type, transaction type and near-identical area and shares two gallery images or an exact source pin with compatible dimensions or matching partial residential area. A reviewed merge override can confirm other groups. Automatic groups use the most recent posting day and prefer the lowest asking price among ads posted that day. Admin price history plots and links each grouped ad with its asking price.
- Cards, history summaries and price-drop filters use the nearest distinct reliable price in the confirmed lot group. Publication stores the current price, reference price, date, kind and percentage in `listing_price_comparisons`, and reconciles `price_dropped` and `price_drop_pct` in the same transaction as the read model and dataset versions. A reference is valid only while its current price matches the listing. `price_first_ty` retains the original baseline. Equal-price reposts do not replace the comparison point. A rebound is not a current price drop. Same-day confirmed Guland ads may supply the comparison point.
- Manual merges validate all group members, serialize with daily dedup, replace superseded merge decisions and publish the entire family transactionally. Every member points directly to one representative. A split detaches the selected member and retains a representative for the remaining group. Historical cycle repair keeps one deterministic root and preserves audit evidence.
- `price_dropped=1` means a reliable drop. Suspicious drops over 40% should be treated as `suspicious_bait`, not a normal price-drop signal.
- When auditing lot-history regressions, verify both pair-level conflicts and group-level spread. A clean local audit should reach `pair_issue_counts={}` and `group_spread_flags=0`.
- Data Quality duplicate review should show only ambiguous pairs. High-confidence Facebook pairs with matching ward, property type, area, and dimensions are auto-accepted by the pipeline and should not burden human review.

## Extractor Measurement Rules

- Normalize asking price, total area, frontage/depth, road width/type, and
  residential area from one deterministic text pass. Final `tho_cu_m2` is
  evaluated against the final canonical `area_m2`.
- Explicit total area wins over rectangular multiplication. A labeled primary
  dimension (`diện tích`, `DT`) may supply a missing area even when a later
  `thực tế` dimension differs; unlabeled irregular sides do not manufacture an
  area.
- Geometry mismatch is severe only above 40% for regular lots and above 60%
  for skewed, rear-widening, or multi-side lots.
- Per-unit prices such as `5,87 triệu/m²`, loans, deposits, down-payments, and
  discount amounts are not total asking prices. A vague lower bound such as
  `>1 tỷ` must not overwrite a more precise structured source price.
- `measurement_provenance` records `source_structured`, `declared_text`,
  `source_text`, `derived_dimensions`, `derived_area_frontage`,
  `derived_standard_lot`, `admin_override`, or `unknown` per measurement.
- Persist `road_width_m` and its provenance during both insert and update.
- Repeated title/description text and road labels such as `quốc lộ 13` must
  not manufacture a multi-lot offer. Confirmed multi-lot posts stay intact and
  fail closed; never synthesize child listings.
- The read-only extraction audit reports strong text evidence even when stored
  values are null, including frontage, depth, road width/type, and thổ cư.

## Extractor Ward Rules

- `default_area` is city/profile context, not a ward fallback.
- If a Facebook Bến Cát profile has no clear ward, keep `area="Bến Cát"`, `ward=None`; never default it to Tân An.
- If no city/ward/location is clear, keep `area="Unknown"`, `ward=None` so valuation does not learn from a guessed segment.
- Post-merger administrative ward names are context, not valuation truth. Keep valuation segments as the old/canonical ward or sub-ward until a deliberate product/schema change says otherwise.
- `config/location_aliases.py` owns post-merger alias evidence. It returns `new_ward` for administrative context and `ward` only when old-area evidence is strong enough.
- Strong old-area evidence wins over new ward text: explicit old ward, `cũ` phrase, and khu phố aliases. Examples:
  - `KP.Phú Mỹ P.Bình Dương TP HCM` -> `Phú Mỹ`.
  - `KP Hòa Phú 2, P.Bình Dương TP HCM` -> `Hòa Phú`.
  - `KP Phú Tân 1, P.Bình Dương` -> `Phú Tân`.
  - `KP Phú Bưng`, `KP Phú Trung`, `KP Chánh Long` under `P.Bình Dương` -> `Phú Chánh`.
  - `KP2 Tân Định cũ nay thuộc phường Hòa Lợi TPHCM` -> `Tân Định`.
- Broad new ward alone must not create a valuation segment. `P.Bình Dương TP HCM`, `Chánh Hiệp TPHCM`, or `phường Hòa Lợi TPHCM` without stronger old-area evidence should keep `ward=None`.
- Weak road/landmark rules may fill a ward only when no stronger old ward exists. Current rule: `DX071`/`DX072` + `phường Chánh Hiệp TPHCM` -> `Định Hòa`; explicit old ward text such as `Tương Bình Hiệp` must override it.
- Bến Cát patterns from review:
  - `khu L`, `DL12`, `NL5`, `DH3A` -> Mỹ Phước 3.
  - `ĐH` / `Đại học Việt Đức` -> Thới Hòa.
  - `Chà Vi` -> parent Mỹ Phước.
- `Long Nguyên` is outside the current focus area and should normalize to `area="Other"`, `ward=None`.
- When adding a new broker location pattern, add a resolver rule, add a regression test in `tests/test_feature_extractor.py`, then run the read-only audit script before any DB reprocess.

## Valuation Rules

Listing-detail/modal “lô tương tự” are asking-price comparisons, not confirmed
transactions or model training samples. Keep the same normalized ward, sale/type
and 75–130% area range; use genuine post/price activity within three months,
exclude inactive/hidden/duplicate and unreliable measurement records. Rank known
road and residential-land fit before area/time, without promotional title scores.
Only the same known road group, the same presence/absence of residential land,
and residential ratios within 20 percentage points form the close subset used
for summary statistics. Other eligible rows are labeled supplemental; missing
road/thổ cư evidence must not imply a close match. `listings.area` is a ward/cache
field, not proof of parent-city/province identity.

- Facebook is the primary valuation baseline.
- If a canonical segment has fewer than 35 Facebook samples, strict-pass Guland rows may supplement training with weight `0.4`.
- Strict Guland baseline rows must have no source/valuation quality flags, no old-post/extreme/bait/cluster/human-bad flags, valid ward/area/price, and known `road_tier` for `dat_vuon` or lots >= 1000 m2.
- Regression valuation caps `road_tier=3` at max 80% of the same-listing tier-2 counterfactual before downstream adjustments.
- `road_tier=0` is still encoded as tier 3.
- Proximity boosts in `config/proximity.py` affect `signal_score` only; they do not change fair value/MOS.

## Legal Trust

- `candidate_signal`: cheap by model only.
- `has_legal_doc`: reserved for detected sổ hồng/sổ đỏ document-image evidence.
- OCR/parsing certificate text is disabled for now.
- `has_so` defaults to true. Only explicit no-sổ wording such as "vi bằng", "giấy tay", "chưa có sổ", or "đang làm sổ" should flip it false.
- `has_legal_doc_image` is not active in current signal/UI logic.

## Admin AI Training

Route: `/admin/control-room`, tab "AI Training".

Endpoint: `GET /admin/api/ai-training/items` with `limit`, `offset`, `ward`, `city`, `mos_min`, and `sort`.

AI Training is valuation-only. Admin labels should only express whether the model-cheap listing is `cheap_real`, `fair`, `overpriced`, `fake_price`, or `cannot_price`. Data extraction, source quality, recheck, and legal review belong to Data Quality/pipeline work, not this screen.

Data Quality endpoint: `GET /admin/api/data-quality/items` with `queue=recheck|source_qc|legal_qc`.

Data Quality queues:

- `recheck`: hidden/bad-data rows that need recheck after fixes.
- `source_qc`: model-cheap listings suppressed from user/VIP promotion due to source or valuation quality flags.
- `legal_qc`: signal rows missing detected legal-doc image or with human wrong-data notes.
- `publisher_qc`: aggregate Guland publisher cadence, classification, confidence, and audited allow/hide overrides. It never exposes publisher HMAC keys, phone numbers, member IDs, or profile URLs.

Anti-bias rules:

- Claude/AI verdicts go to `ai_deal_review` only.
- `ai_training_feedback` is human ground truth only.
- Do not let Claude flip `review_hidden`; only admin action should do that.
- Valuation learns only from human labels.
- `reprocess_valuation()` excludes `review_hidden` rows from training, but may valuate hidden latest `bad_data` rows for recheck visibility.

Admin frontend files:

- `templates/admin_control_room.html`: markup, `#trainingGrid`, `#trnSentinel`, filters.
- `static/js/admin.js`: `loadTrainingItems`, `trainingCard`, `saveTraining`, infinite scroll.
- `static/css/admin.css`: training grid, list view, sidebar/card styles.

When changing admin CSS/JS/templates, bump the admin asset cache version in the template.

## API Payload Rules

- `/api/dashboard` is lightweight summary only. No full signal list, no descriptions, no image arrays.
- `/api/signals` is paginated card data. Default limit is 30. It should return a thumbnail `primary_img` when available.
- `/api/listing/<id>` is full modal/detail data, including description and full image list.
- `/api/history/<id>` returns price history, same-lot history, and comps for the modal.
- Non-admin APIs must not expose original listing URLs or phone numbers.
- `/api/market-indicators` is VIP gated.
- Filtering UX is signals-first: update `/api/signals` immediately, then refresh `/api/dashboard` in the background.
- `mos_min` and `only_drops` controls are outside `#filterForm`; query assembly must append them explicitly.

## Images And Cleanup

- Cards must use thumbnails from `data/images/thumbs/`.
- Modal/detail may use original images.
- `download_images()` creates thumbnails for new downloads.
- Backfill thumbnails with `python scripts/generate_thumbnails.py --signals 300` or full backfill without `--signals`.
- `radar.py db-cleanup` is dry-run by default.
- Applied cleanup deletes listings missing/zero `price_ty` or `area_m2`, plus their source raw rows, because they cannot be valued.
- Keep human feedback/audit rows unless an explicit retention policy says otherwise.
- Runtime synthetic rows such as `Tin test` / `.test` URLs should be hidden as `review_hidden_reason='test_artifact'` only when explicitly requested; do not delete them by default.
