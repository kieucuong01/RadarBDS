# Maps performance rollout — 2026-11-01

## Document options on demand — 2026-12-02

Opening Maps loads its planning catalog and displays the active layer without
creating document options. In the **Ký hiệu đất** panel, opening **Chú giải và
hồ sơ gốc** creates options for the current historic province from that same
catalog. Reopening the inspector in the same province reuses its option nodes.
A province change updates the open inspector, or defers rebuilding until the
next opening. The selected layer and legend context are tracked independently
of the select element.

## Direct Maps entry and the planning catalog — 2026-12-02

On a direct `?map=1` entry into the signals or all-listings tab, the page head
starts the configured public catalog GET without credentials. The first Maps
instance adopts its response and abort controller, including when the request
is still in flight. A failed early request gets one normal fetch while the map
is open. Closing and reopening Maps follows the usual catalog loading path.
The ordinary dashboard, saved listings and local pilot keep their existing
on-demand behavior. The HTML uses the browser URL guard so guest HTML caches
can safely reuse the same markup across dashboard and Maps entry points.

## Pan, parcel drawing and listing visibility — 2026-11-27

Measured in the JavaScript runtime fixtures, with the same viewport and data on both revisions.

| Work per interaction | Before | After |
| --- | ---: | ---: |
| Viewport edge reads on a warm pan within one cell containing 500 visible parcels | 2,004 | 8 |
| Listing tooltip contents constructed when adding 1,000 pins before interaction | 1,000 | 0 |
| Planning control `aria-pressed` writes on a pan with the selection unchanged | 10 | 0 |

The renderer checks a 6 ms elapsed-time budget after each parcel, with a maximum
of 75 new polygons per batch. An individual polygon can take longer. Selected
planning layers are recalculated on configuration changes. A pan checks their
coverage and keeps overlapping layers and visible same-zoom listing labels.
Starting a new drag cancels pending listing and parcel viewport timers. While
listings are hidden, settling the viewport updates the share link without scheduling
a listing read. Showing listings reads the current viewport.

Regression coverage lives in `tests/planning_overlay_runtime.cjs`,
`tests/planning_parcels_runtime.cjs`, `tests/js/planning_parcel_cells.test.cjs`
and `tests/js/map_listing_visibility.test.cjs`. These counts measure browser
work on fixtures. Tile-server latency and physical-device frame rates require
separate measurements.

## Scope and boundaries

Maps has **not** passed a 1,000-concurrent-user public-edge test. The previous
listing/homepage capacity result does not cover parcel/GIS traffic or phone FPS.
No large load is sent to a third-party GIS during verification.

Baseline public Tân An viewport (106.614,11.020,106.620,11.025): 1,408 parcels,
15,602 vertices, 933,195 uncompressed bytes, 204,845 bytes over gzip. Two separate
requests took about 2 and 5 seconds. These are samples, not percentiles.

## Delivered application changes

* Fixed z17 public cells replace exact floating-point bbox requests. The old
  viewport route remains as rollback. Only visible cells are requested (max 36),
  two concurrent reads per browser, obsolete requests cancelled.
* An 8 MB / 32-cell browser LRU and incremental Canvas layers retain existing
  features. At most 75 features are added per animation frame, at most 4,000 in
  the current display; a dense/truncated view tells the user to zoom in.
* Shared on-disk SQLite WAL cache coordinates workers. Leases bound cold work to
  two snapshot cells plus two live cells, with no unbounded wait queue. Slow live
  requests cannot occupy the snapshot slots. Cell payloads are bounded to 32 MB / 2,048
  entries. Remote original geometry has its own 32 MB / 4,096-entry bound, retained up to
  15 minutes so a recently cached display can still resolve exact geometry.
* Snapshot and live supplementation are separate: snapshot never waits for GIS.
  Snapshot cells cache 24 hours; live cells five minutes. A 503 gets one delayed
  retry; repeated live failures cool down for 30 seconds and keep existing ranh.
* Display geometry is simplified with topology preserved (3e-6 degrees, roughly
  0.33 m at the equator). It is **not** used for edge measurements or selected-lot
  highlighting. Basic metadata appears first, then original geometry comes from
  the local snapshot/cache. Original reads never contact GIS. A missing original
  does not invent measurements. Closing/selecting another parcel cancels stale work.
* Only allowlisted basic attributes are published. No owner, contact, token, OCR
  image, or detailed planning result is added to a public cache.
* Anonymous successful cell and GIS image responses can cache in the browser.
  Cookie/Authorization/Set-Cookie/error/lookup/OCR responses remain no-store.
  No endpoint is added to `X-Radar-Public-Cache` or the listing Redis namespace.
* GIS can use one cached server composite rather than two direct images. This is
  gated by `RADAR_PLANNING_GATEWAY_FIRST=1`: code default is 0; production was
  enabled after Nginx installation on 2026-11-01. Do not funnel every user's cold image requests into
  the shared 3x4 Flask workers without that gate.

Tradeoff: a cold fixed grid can download more geometry than an exact viewport.
The benefit is sharing cells across people/pans and avoiding repeated work.
Do not claim the first cold view is always smaller or faster.

## Verification evidence

`scripts/benchmark_parcel_cells.py` runs against the local read-only snapshot,
never public GIS. A run of 1,000 warm cache reads at **16 threads** took about
0.64 s, median 6.5 ms, p95 30.6 ms. It is not HTTP or 1,000 simultaneous users.
The cold z17 grid in that run used 12 cells and 451 KB gzip in aggregate versus
201 KB for the old exact bbox. Cold per-cell simplification took about 1.67 s
total in a sequential benchmark; sharing/bounded loads are essential.

Browser pilot: Tân An snapshot cells returned in approximately 93–302 ms;
1,027 parcels remained visible despite live GIS failures. Clicking a parcel
fetched its exact original locally in 10.5 ms and made zero `/planning.json`
requests. Local listing DB/OSM source errors are separate and prevent treating
this run as complete end-to-end production performance proof.

## Origin cache installation (root, after deploying the application)

Review `scripts/install_maps_origin_cache.py` and the two `nginx-radar-maps-*`
files. The installer only changes the Maps cache include/zone and the gateway
flag, backs up exact existing files in a root-only directory, validates Nginx
before reload, and restores those files if installation fails.

```sh
cd /opt/radar-bds/current
sudo python3 scripts/install_maps_origin_cache.py --apply
```

This is a new exact-path, geometry-only cache zone, 128 MB, separate from listing
microcache. All cookies and Authorization bypass it. Upstream Cache-Control,
Vary, Set-Cookie and error responses remain authoritative. It does not touch the
Cloudflare rules. Do not claim edge caching from browser headers alone.

Before enabling a large public test, verify anonymous warm hits, cookie and
Authorization bypass, error non-caching, security headers, source failure and
recovery. Observe upstream request counts and CPU/memory/queues under 25, then
100, then 250 users; proceed to 1,000 only after those gates pass and the source
traffic is bounded. Test warm repeated regions AND distinct cold regions, pan,
zoom, cancellation, mobile rendering and p95 latency. Use mock sources or a
staging host for cold/failure tests. Never claim 1,000 RPS from 1,000 sessions.

## Rollback

Set `RADAR_PARCEL_CELLS_ENABLED=0` and restart the service to restore the original
viewport flow. Set `RADAR_PLANNING_GATEWAY_FIRST=0` and restart to retain direct
GIS image composition. Neither flag changes the immutable parcel snapshot.
For origin configuration rollback, restore the four files recorded by the root
installer, run `nginx -t`, reload Nginx and restart the app. Do not remove data or
unrelated VPS edits. Missing-province cadastral expansion remains paused.

## Public edge activation, 2026-11-01

The user completed the root install: Nginx validation/reload passed and the
service restarted active. Backup: `/var/backups/radar-bds/maps-cache-20261101-085534`.
Maps is inside the dashboard; `/maps` is not an application route.

Cloudflare rule `Radar Maps public geometry cache`
(`078d2d43fdc04c96948aea7c8ed573a8`) is active after the existing private bypass
and public-read rules. Its reviewable configuration is
`deployment/cloudflare/maps-public-geometry-cache.json`. It matches only the
named public geometry/metadata routes, GET/HEAD, no query, no Cookie and no
Authorization. Origin Cache-Control is authoritative; absent policy bypasses
cache. Lookup, original geometry, OCR, errors and private responses are excluded.
Metadata (catalog and parcel config) is public for 60 seconds for anonymous
requests only. Rollback/coverage changes may remain visible for up to 60 seconds.

The browser omits credentials on public cell, metadata, GIS composite and OSM
MVT fetches, so dashboard analytics/session cookies cannot accidentally bypass
the shared public cache. Original geometry and detailed lookups retain their
private request behavior. GIS composite blobs are aborted on layer removal and
their object URLs released after drawing. No external GIS credential is exposed.

Live checks confirmed snapshot and OSM Cloudflare HIT, Nginx GIS image HIT, and
cookie/Authorization private/no-store bypass. Invalid-release 404s remain
uncached. `X-Radar-Edge-Cache` is an origin Nginx header replayed by Cloudflare;
on a CF HIT its historical MISS value does not represent a new origin request.

An explicit final `Radar Maps private bypass` rule
(`2c64973a50804cd897a0ddfd7160d1f4`,
`deployment/cloudflare/maps-private-bypass.json`) covers both Maps API namespaces
when any Cookie, Authorization or query string is present. This is necessary:
excluding these requests from the positive rule alone does **not** prevent
Cloudflare's default PNG caching. A non-session cookie probe caught that default
behavior; the explicit bypass restores origin private/no-store behavior. Keep
this rule after the positive Maps rule. Existing listing rules are unchanged.

Bounded external probe: 75/75 snapshot responses were CF HIT, median 137 ms,
p95 1,690 ms including fresh TLS connections. A gzip k6 probe with 100 sessions,
two cells and one cached GIS image delivered 1,563 reads with 100% HTTP 200/HIT,
read p95 528 ms and p99 753 ms. These are warm delivery measurements, not a
full browser or cold-source capacity claim. A later four-resource run stopped
at 25 sessions due to a dashboard connection timeout on the Windows client.

`radar-maps-cache-capacity.yml` repeats the complete four-resource warm profile
from an independent Ubuntu runner, gated sequentially at 25/100/250/1,000 VUs.
Each 30-second stage must pass before increasing load. It uses gzip, two parallel
requests per session and 5–6 seconds think time, requires all keys prewarmed,
and aborts on cache/privacy/error violations. Results are retained even on
failure. It does not exercise cold regions, live GIS or detailed lookups, and
1,000 VUs does not mean 1,000 simultaneous requests or 1,000 RPS. Mobile render,
cold-source/failure scenarios and mixed real browsing require separate evidence.

Independent Ubuntu run
`https://github.com/kieucuong01/RadarBDS/actions/runs/41302228425` passed all four
stages on application commit `f18b9fb72afa9164ae6bbcf120a1d2b778d1af79`:

| VUs | Successful reads | CF HIT | Read p95 / p99 | Four-resource batch p95 |
| --- | ---: | ---: | ---: | ---: |
| 25 | 564 | 100% | 63 / 116 ms | 139 ms |
| 100 | 2,396 | 100% | 57 / 82 ms | 92 ms |
| 250 | 5,996 | 99.98% | 43 / 68 ms | 85 ms |
| 1,000 | 23,620 | 100% | 62 / 130 ms | 130 ms |

At 1,000 VUs connection warmup p95 was 984 ms, measured separately. The service
remained active; post-run host sample had 97% idle CPU and zero swap I/O. These
measurements do not establish mobile rendering speed, unique cold keys, sustained
1,000 RPS, or full interactive Maps capacity. The bypass follow-up changes no
anonymous warm key. To roll back edge changes, disable the two Maps-specific
rules, leaving the existing private/public listing rules intact.
# SDĐ 2030 bounded image loading — 2026-11-02

Follow-up: [Chrome mobile CPU/heap/request profile and measured limits](maps-mobile-profile-2026-11-02.md).

User reported browser lag when enabling provincial SDĐ2030. Source inspection
found this theme bypassed `RadarPlanningNativeTiles.createReference`, using
Leaflet's direct image loader while partition/general references shared a
four-job scheduler. `planning_overlay.js` now routes SDĐ2030 through that same
existing scheduler: async image decoding, four active loads across participating
layers, queued-job cancellation on unload/remove and stale-zoom cancellation.
No source resolution, province windows, opacity or cache policy changed.

Evidence: overlay runtime exercises all 63 province selectors and asserts each
selected SDĐ2030 provider uses the bounded loader. Native tile runtime verifies
four active images across layers, queued unload, stale zoom cancellation and late
completion suppression. Both runtimes and 11 landuse Python regressions passed.
Template asset version: `landuse-bounded-20261102`.

This removes an unbounded loading path, not a measured FPS guarantee. Rendered
browser/RUM and production were not checked in this change. Next measurement:
same phone/browser/viewport, cold and warm enable + rapid zoom/pan; record long
tasks, frame drops, image request peaks and total settle time. Remaining lag may
include image composition and annotation overlays; profile before changing them.

## Bình Dương 2030 clipping and viewport labels — 2026-11-03

[Investigation, implementation and repeatable comparison](binh-duong-2030-pan-investigation-2026-11-03.md).
Reference footprints now require a positive polygon intersection and are clipped
to each 256 px tile. Reference labels require intersection with the viewport;
their SVG viewBox/bounds are cropped to viewport plus 128 CSS px padding per side.
They rebuild on settled `moveend`, with opacity and remove/add cleanup preserved.
No additional image cache or decode change was made.

The same headless Chrome pan at zoom 14/16/18 remained about 16.8 ms p95 frame
interval with no interval over 50 ms. The baseline also did not reproduce the
reported lag; this proves removal of excess clipping/large offscreen overlays,
not a measured FPS gain or real-phone performance. Changes are local, not deployed.

## Parcel cache permissions incident — 2026-12-07

Cold snapshot and live cells returned 503 at the origin, independently of Cloudflare
and external GIS. The database belonged to runtime user `radar` (uid 105), but its
WAL/SHM files belonged to `deploy` (uid 1000), mode 0644. Restoring runtime group
write on those two temporary files changed the same Tân An cell from 503 to 200
(258 features). This is a different failure from GIS returning HTML
`Request Rejected` during the public guest handshake or parcel queries.

`planning_parcel_tiles.install` now creates a private 0700 child directory named
`parcel-cells-uid-<effective uid>` beneath the configured tile-cache directory.
All workers with that UID share its SQLite cache; deploy-account inspections
use another namespace and cannot recreate the runtime journals. Windows uses
`parcel-cells-runtime`. Existing shared cache files are disposable and are not
migrated; verified parcel snapshots are unchanged. Do not open or chmod a live
SQLite database as another user. Inspect immutable snapshot assets with read-only
connections; exercise the runtime cache through its HTTP routes.

Verification: 13 cache tests passed on native Linux in an isolated `/tmp` copy,
including private directory permissions, cross-UID isolation and snapshot/live
responses. This does not prove recovery of upstream-dependent HCM/BRVT parcels.

## Bounded live-cell outage recovery — 2026-12-07

The GIS returned HTML `Request Rejected` during guest/ward queries earlier in
the incident. Later production viewport samples returned 141 parcels in Quận 1
and 490 in Bà Rịa. This is an intermittent source dependency: it must not turn
previously visible parcels into a blank map when the five-minute live TTL ends.
A bounded ward-capture retry still failed; no complete HCM snapshot was activated.

Live cells keep their last successful nonempty payload for fallback for at most
seven days from its download timestamp (`cached_at`, Unix seconds). Normal live
freshness remains 300 seconds; original 32 MB/2048-cell bounds still evict entries
when necessary. This is a maximum fallback age, not guaranteed storage for every
cell or geographic coverage. Legacy rows derive their download time from their
recorded expiry minus 300 seconds, without a DB migration or changing release keys.

Source/busy failures may return that same release/cell with `source_stale:true`
and `X-Radar-Cell-Cache: STALE`. Empty, too-old, corrupt or uncached rows cannot
turn a source failure into a successful empty response. Storage/local processing
errors retain their controlled errors. A fallback never extends the original
expiry; a successful refresh replaces it normally.

Fallback responses are private/no-store, including anonymous requests. Nginx
and Cloudflare must respect that origin policy. The browser preserves snapshot
plus live geometry and displays the download date and GIS interruption notice
outside the closed search menu. Uncached failures are also visible there. The
notice clears after successful recovery or leaving the affected cells. This
never describes the download time as an official cadastral update date.

The independent full 331-area HCM capture path remains a separate draft until
the real source can supply complete validated data. Current Bình Dương snapshot
checks sampled all 91 historical wards successfully; those samples do not prove
every parcel's coverage or a physical-phone render.
