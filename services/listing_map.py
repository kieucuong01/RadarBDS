"""Compact grouped read model for listing map surfaces."""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass, replace
import threading
import time
from weakref import WeakValueDictionary

from config.listing_map import LISTING_MAP_RESOLVER_VERSION
from config.property_types import PROPERTY_TYPE_LABELS, normalize_property_types
from db.connection import get_conn
from db.guland_publishers import publisher_sort_rank_sql
from db.public_dataset_versions import (
    DATASET_LISTINGS,
    DATASET_SIGNALS,
    get_dataset_versions,
)
from services.listing_feed import (
    build_listing_read_model_filters,
    listing_read_model_enabled,
)
from services.market_data import (
    DEFAULT_VISIBLE_SOURCES,
    LATEST_SHADOW_VALUATION_CTE,
    _days_ago,
    _signal_listing_data_sql,
    build_deal_sql,
    build_listing_filters,
    listing_activity_at_sql,
    listing_card_activity,
    normalize_sources_for_tier,
    redact_for_tier,
    resolve_image_url,
    signal_read_model_enabled,
)
from services.signal_quality import (
    DEFAULT_SIGNAL_MOS_MIN_PCT,
    LATEST_VALUATION_CTE,
    effective_signal_mos_min,
)


MAP_CACHE_TTL_SECONDS = 60
MAP_CACHE_MAX_ENTRIES = 128
_ALLOWED_LOCATION_RELATIONS = frozenset({"", "on", "at", "near", "alley"})
_cache: OrderedDict[tuple, tuple[float, dict]] = OrderedDict()
_cache_lock = threading.Lock()
_cache_load_locks: WeakValueDictionary[tuple, threading.Lock] = (
    WeakValueDictionary()
)


@dataclass(frozen=True)
class MapFilters:
    city: str = ""
    wards: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    prop_types: tuple[str, ...] = ()
    only_drops: bool = False
    mos_min: float = DEFAULT_SIGNAL_MOS_MIN_PCT
    area_min: float = 0
    area_max: float = 0
    price_min: float = 0
    price_max: float = 0
    area_ranges: tuple[tuple[float, float], ...] = ()
    price_ranges: tuple[tuple[float, float], ...] = ()
    keyword: str = ""
    date_range: str = "1m"
    complete_only: bool = False
    include_guland_high_activity: bool = False
    bbox: tuple[float, ...] | None = None


def _viewport_sql(bbox, alias):
    if bbox is None:
        return '', []
    if not bbox:
        return 'FALSE', []
    west, south, east, north = bbox
    return f'{alias}.lat BETWEEN ? AND ? AND {alias}.lng BETWEEN ? AND ?', [south,north,west,east]


def clear_listing_map_cache() -> None:
    with _cache_lock:
        _cache.clear()
        _cache_load_locks.clear()


def _row_value(row, key, default=None):
    if row is None:
        return default
    try:
        value = row[key]
    except (KeyError, IndexError, TypeError):
        try:
            value = row.get(key, default)
        except AttributeError:
            return default
    return default if value is None else value


def _optional_float(row, key) -> float | None:
    value = _row_value(row, key)
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _normalized_filters(filters: MapFilters, tier: str) -> MapFilters:
    sources = tuple(normalize_sources_for_tier(filters.sources, tier))
    return replace(
        filters,
        wards=tuple(dict.fromkeys(filters.wards)),
        sources=sources,
        prop_types=tuple(normalize_property_types(filters.prop_types)),
        only_drops=False if tier == "guest" else bool(filters.only_drops),
        mos_min=effective_signal_mos_min(
            tier,
            filters.mos_min,
            was_explicit=True,
        ),
        area_ranges=tuple(tuple(item) for item in filters.area_ranges),
        price_ranges=tuple(tuple(item) for item in filters.price_ranges),
        include_guland_high_activity=bool(
            tier == "admin" and filters.include_guland_high_activity
        ),
    )


def _read_model_dataset_version(conn, mode: str) -> tuple[str, int] | None:
    if mode == "signals" and signal_read_model_enabled():
        dataset = DATASET_SIGNALS
    elif mode == "all":
        dataset = DATASET_LISTINGS
    else:
        return None

    versions = get_dataset_versions(conn, (dataset,))
    version = int(versions.get(dataset, 0) or 0)
    if mode == "all" and not listing_read_model_enabled(version):
        return None
    if version <= 0:
        return None
    return dataset, version


def _listing_map_query_context(conn, mode: str) -> tuple[str, bool]:
    read_model = _read_model_dataset_version(conn, mode)
    if read_model is not None:
        dataset, version = read_model
        row = conn.execute(
            """
            SELECT GREATEST(
                COALESCE((
                    SELECT MAX(updated_at)
                    FROM listing_map_locations
                ), 'epoch'),
                COALESCE((
                    SELECT MAX(updated_at)
                    FROM listing_map_group_overrides
                ), 'epoch'),
                COALESCE((
                    SELECT MAX(updated_at)
                    FROM listing_map_listing_overrides
                ), 'epoch')
            )::text AS data_version
            """
        ).fetchone()
        map_version = str(_row_value(row, "data_version", "epoch"))
        return f"{dataset}:{version}:map:{map_version}", True

    row = conn.execute(
        """
        SELECT GREATEST(
            COALESCE((
                SELECT MAX(GREATEST(
                    COALESCE(NULLIF(updated_at, '')::timestamptz, 'epoch'),
                    COALESCE(NULLIF(review_hidden_at, '')::timestamptz, 'epoch')
                ))
                FROM listings
            ), 'epoch'),
            COALESCE((
                SELECT MAX(NULLIF(computed_at, '')::timestamptz)
                FROM valuation_results
            ), 'epoch'),
            COALESCE((
                SELECT MAX(NULLIF(computed_at, '')::timestamptz)
                FROM valuation_shadow_results
            ), 'epoch'),
            COALESCE((
                SELECT MAX(updated_at)
                FROM listing_map_locations
            ), 'epoch'),
            COALESCE((
                SELECT MAX(updated_at)
                FROM listing_map_group_overrides
            ), 'epoch'),
            COALESCE((
                SELECT MAX(updated_at)
                FROM listing_map_listing_overrides
            ), 'epoch'),
            COALESCE((
                SELECT MAX(GREATEST(
                    COALESCE(last_classified_at, 'epoch'),
                    COALESCE(last_seen_at, 'epoch')
                ))
                FROM source_publishers
            ), 'epoch')
        )::text AS data_version
        """
    ).fetchone()
    return str(_row_value(row, "data_version", "epoch")), False


def get_listing_map_data_version(conn, mode: str = "all") -> str:
    """Return the cross-process invalidation fingerprint for a map mode."""
    return _listing_map_query_context(conn, mode)[0]


def _cache_get(key: tuple) -> dict | None:
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if expires_at <= now:
            _cache.pop(key, None)
            return None
        _cache.move_to_end(key)
        return deepcopy(payload)


def _cache_put(key: tuple, payload: dict) -> dict:
    with _cache_lock:
        _cache[key] = (
            time.monotonic() + MAP_CACHE_TTL_SECONDS,
            deepcopy(payload),
        )
        _cache.move_to_end(key)
        while len(_cache) > MAP_CACHE_MAX_ENTRIES:
            _cache.popitem(last=False)
    return deepcopy(payload)


def _cache_load_lock(key: tuple) -> threading.Lock:
    with _cache_lock:
        lock = _cache_load_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _cache_load_locks[key] = lock
        return lock


def _read_model_filtered_sql(
    mode: str, filters: MapFilters
) -> tuple[str, list]:
    if mode == "signals":
        from services.signal_read_model import build_signal_read_model_filters

        where_sql, params = build_signal_read_model_filters(
            sources=filters.sources,
            wards=filters.wards,
            prop_types=filters.prop_types,
            only_drops=filters.only_drops,
            mos_min=filters.mos_min,
            area_min=filters.area_min,
            area_max=filters.area_max,
            price_min=filters.price_min,
            price_max=filters.price_max,
            area_ranges=filters.area_ranges,
            price_ranges=filters.price_ranges,
            keyword=filters.keyword,
            date_range=filters.date_range,
            allow_high_activity=filters.include_guland_high_activity,
        )
        signal_sql = "TRUE"
    else:
        where_sql, params = build_listing_read_model_filters(
            sources=filters.sources,
            wards=filters.wards,
            prop_types=filters.prop_types,
            only_drops=filters.only_drops,
            area_min=filters.area_min,
            area_max=filters.area_max,
            price_min=filters.price_min,
            price_max=filters.price_max,
            area_ranges=filters.area_ranges,
            price_ranges=filters.price_ranges,
            keyword=filters.keyword,
            date_range=filters.date_range,
            complete_only=filters.complete_only,
            allow_high_activity=filters.include_guland_high_activity,
        )
        signal_sql = "rm.listing_is_signal"
    return (
        f"""
        SELECT rm.listing_id AS id,
               rm.title,
               rm.price_ty,
               rm.area_m2,
               rm.frontage_m,
               rm.depth_m,
               rm.tho_cu_m2,
               rm.tho_cu_ratio,
               rm.fair_ppm2,
               rm.listing_price_per_m2 AS price_per_m2,
               rm.property_type,
               rm.ward,
               rm.road_name,
               rm.posted_at,
               rm.crawled_at,
               rm.first_seen_at,
               rm.price_updated_at,
               {listing_activity_at_sql('rm')} AS activity_at,
               rm.source,
               rm.publisher_rank,
               rm.mos_pct,
               rm.primary_image_id,
               {signal_sql} AS is_signal
        FROM signal_card_read_model rm
        WHERE {where_sql}
        """,
        params,
    )


def _filtered_sql(
    mode: str,
    filters: MapFilters,
    *,
    use_read_model: bool,
) -> tuple[str, list]:
    if use_read_model:
        return _read_model_filtered_sql(mode, filters)

    where_sql, params = build_listing_filters(
        sources=list(filters.sources),
        wards=list(filters.wards),
        prop_types=list(filters.prop_types),
        only_drops=filters.only_drops,
        prefix="l.",
        area_min=filters.area_min,
        area_max=filters.area_max,
        price_min=filters.price_min,
        price_max=filters.price_max,
        area_ranges=filters.area_ranges,
        price_ranges=filters.price_ranges,
        keyword=filters.keyword,
        date_range=filters.date_range,
        require_complete=filters.complete_only if mode == "all" else False,
        require_trusted_publisher=mode == "signals",
        include_guland_high_activity=filters.include_guland_high_activity,
    )
    deal = build_deal_sql(filters.mos_min)
    mode_condition = ""
    if mode == "signals":
        mode_condition = (
            f" AND ({deal.condition})"
            f" AND {_signal_listing_data_sql('l')}"
        )
    return (
        f"""
        SELECT l.id,
               l.title,
               l.price_ty,
               l.area_m2,
               l.frontage_m,
               l.depth_m,
               l.tho_cu_m2,
               l.tho_cu_ratio,
               ({deal.fair_expr}) AS fair_ppm2,
               l.price_per_m2,
               l.property_type,
               l.ward,
               l.road_name,
               l.posted_at,
               l.crawled_at,
               l.first_seen_at,
               l.price_updated_at,
               {listing_activity_at_sql('l')} AS activity_at,
               l.source,
               {publisher_sort_rank_sql('l')} AS publisher_rank,
               ({deal.mos_expr}) AS mos_pct,
               CASE WHEN ({deal.condition}) THEN 1 ELSE 0 END AS is_signal
        FROM listings l
        LEFT JOIN latest_valuation v ON v.listing_id = l.id
        LEFT JOIN latest_shadow_valuation sv ON sv.listing_id = l.id
        WHERE {where_sql}{mode_condition}
        """,
        params,
    )


def _base_cte(filtered_sql: str, *, use_read_model: bool) -> str:
    effective_map_sql = """
        effective_map_locations AS MATERIALIZED (
            SELECT f.*,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                         OR derived_map.listing_id IS NOT NULL
                       THEN f.id
                       ELSE NULL
                   END AS listing_id,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN 'exact:' || f.id::TEXT
                       ELSE derived_map.location_key
                   END AS location_key,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN listing_override.lat
                       WHEN group_override.location_key IS NOT NULL
                       THEN group_override.lat
                       ELSE derived_map.lat
                   END AS lat,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN listing_override.lng
                       WHEN group_override.location_key IS NOT NULL
                       THEN group_override.lng
                       ELSE derived_map.lng
                   END AS lng,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN 'exact'
                       ELSE derived_map.location_precision
                   END AS location_precision,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN 'Vị trí chính xác do admin xác minh'
                       ELSE derived_map.location_label
                   END AS location_label,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN 0.0
                       ELSE derived_map.accuracy_radius_m
                   END AS accuracy_radius_m,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN 'on'
                       ELSE COALESCE(derived_map.relation, '')
                   END AS relation,
                   CASE
                       WHEN listing_override.listing_id IS NOT NULL
                       THEN 'listing'
                       WHEN group_override.location_key IS NOT NULL
                       THEN 'group'
                       ELSE NULL
                   END AS manual_override_kind
            FROM filtered f
            LEFT JOIN listing_map_locations derived_map
              ON derived_map.listing_id = f.id
            LEFT JOIN listing_map_listing_overrides listing_override
              ON listing_override.listing_id = f.id
             AND listing_override.active = TRUE
            LEFT JOIN listing_map_group_overrides group_override
              ON group_override.location_key = derived_map.location_key
             AND group_override.active = TRUE
             AND derived_map.location_precision IN ('road', 'landmark', 'ward')
        )
    """
    if use_read_model:
        return f"""
            WITH filtered AS MATERIALIZED (
                {filtered_sql}
            ),
            {effective_map_sql}
        """
    return f"""
        WITH {LATEST_VALUATION_CTE},
             {LATEST_SHADOW_VALUATION_CTE},
             filtered AS MATERIALIZED (
                 {filtered_sql}
             ),
             {effective_map_sql}
    """


def _primary_image_join(*, use_read_model: bool) -> str:
    if use_read_model:
        return (
            "LEFT JOIN listing_images primary_img "
            "ON primary_img.id = f.primary_image_id"
        )
    return """
        LEFT JOIN LATERAL (
            SELECT li.local_path, li.img_url
            FROM listing_images li
            WHERE li.listing_id = f.id
            ORDER BY li.img_order, li.id
            LIMIT 1
        ) primary_img ON TRUE
    """


def map_favorite_counts(*, user_id, mode, tier, filters):
    filters = _normalized_filters(filters, tier)
    with get_conn() as conn:
        _, use_read_model = _listing_map_query_context(conn, mode)
        filtered, params = _filtered_sql(mode, filters, use_read_model=use_read_model)
        saved = f"""SELECT visible.* FROM ({filtered}) visible
                    JOIN user_favorite_listings fav ON fav.listing_id = visible.id
                    WHERE fav.user_id = ?"""
        spatial, bbox_params = _viewport_sql(filters.bbox, "ml")
        rows = conn.execute(
            _base_cte(saved, use_read_model=use_read_model)
            + " SELECT location_key, COUNT(*) AS n FROM effective_map_locations ml"
            + " WHERE location_key IS NOT NULL"
            + (f" AND {spatial}" if spatial else "")
            + " GROUP BY location_key",
            [*params, user_id, *bbox_params],
        ).fetchall()
    return {row["location_key"]: int(row["n"]) for row in rows}


def load_listing_map_summary(
    *,
    mode: str,
    tier: str,
    filters: MapFilters,
) -> dict:
    if mode not in {"signals", "all"}:
        raise ValueError("invalid map mode")
    filters = _normalized_filters(filters, tier)
    spatial_sql, spatial_params = _viewport_sql(filters.bbox, 'ml')

    with get_conn() as conn:
        data_version, use_read_model = _listing_map_query_context(conn, mode)
    filtered_sql, params = _filtered_sql(
        mode,
        filters,
        use_read_model=use_read_model,
    )
    cache_key = (
        "summary",
        tier,
        mode,
        filters,
        LISTING_MAP_RESOLVER_VERSION,
        data_version,
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    with _cache_load_lock(cache_key):
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        with get_conn() as conn:
            rows = conn.execute(
                _base_cte(filtered_sql, use_read_model=use_read_model)
                + f"""
                SELECT ml.location_key,
                       ml.lat,
                       ml.lng,
                       ml.location_precision,
                       ml.location_label,
                       ml.accuracy_radius_m,
                       ''::TEXT AS relation,
                       MAX(ml.manual_override_kind) AS manual_override_kind,
                       COUNT(*)::INTEGER AS listing_count,
                       MAX(ml.mos_pct) AS best_mos,
                       CASE
                           WHEN ml.location_precision IN ('exact', 'road')
                            AND COUNT(*) = 1
                           THEN MAX(ml.price_ty)
                           ELSE NULL
                       END AS label_price_ty,
                       CASE
                           WHEN ml.location_precision IN ('exact', 'road')
                            AND COUNT(*) = 1
                           THEN MAX(ml.area_m2)
                           ELSE NULL
                       END AS label_area_m2,
                       CASE
                           WHEN ml.location_precision IN ('exact', 'road')
                            AND COUNT(*) = 1
                           THEN COALESCE(
                               MAX(ml.price_per_m2),
                               MAX(ml.price_ty) * 1000.0
                                   / NULLIF(MAX(ml.area_m2), 0)
                           )
                           ELSE NULL
                       END AS label_price_per_m2,
                       SUM(COUNT(*)) OVER()::INTEGER AS total_count,
                       COALESCE(
                           SUM(COUNT(ml.listing_id)) OVER(),
                           0
                       )::INTEGER AS mapped_count,
                       COALESCE(
                           SUM(COUNT(*)) FILTER (
                               WHERE ml.location_precision = 'exact'
                           ) OVER(),
                           0
                       )::INTEGER AS exact_count,
                       COALESCE(
                           SUM(COUNT(*)) FILTER (
                               WHERE ml.location_precision = 'road'
                           ) OVER(),
                           0
                       )::INTEGER AS road_count,
                       COALESCE(
                           SUM(COUNT(*)) FILTER (
                               WHERE ml.location_precision = 'landmark'
                           ) OVER(),
                           0
                       )::INTEGER AS landmark_count,
                       0::INTEGER AS nearby_count,
                       COALESCE(
                           SUM(COUNT(*)) FILTER (
                               WHERE ml.location_precision = 'ward'
                           ) OVER(),
                           0
                       )::INTEGER AS ward_count
                FROM effective_map_locations ml
                {'WHERE ' + spatial_sql if spatial_sql else ''}
                GROUP BY ml.location_key,
                         ml.lat,
                         ml.lng,
                         ml.location_precision,
                         ml.location_label,
                         ml.accuracy_radius_m
                ORDER BY CASE ml.location_precision
                             WHEN 'exact' THEN 0
                             WHEN 'road' THEN 1
                             WHEN 'landmark' THEN 2
                             WHEN 'ward' THEN 3
                             ELSE 4
                         END,
                         COUNT(*) DESC,
                         ml.location_key
                {'LIMIT 1001' if filters.bbox is not None else ''}
                """,
                params + spatial_params,
            ).fetchall()


        first = rows[0] if rows else None
        total = int(_row_value(first, "total_count", 0) or 0)
        mapped = int(_row_value(first, "mapped_count", 0) or 0)
        locations = []
        for row in (rows[:1000] if filters.bbox is not None else rows):
            location_key = _row_value(row, "location_key")
            if not location_key:
                continue
            raw_radius = _row_value(row, "accuracy_radius_m")
            try:
                accuracy_radius_m = (
                    max(float(raw_radius), 0.0)
                    if raw_radius is not None
                    else None
                )
            except (TypeError, ValueError):
                accuracy_radius_m = None
            relation = str(
                _row_value(row, "relation", "") or ""
            ).strip().lower()
            if relation not in _ALLOWED_LOCATION_RELATIONS:
                relation = ""
            listing_count = int(
                _row_value(row, "listing_count", 0) or 0
            )
            location = {
                "location_key": str(location_key),
                "lat": float(_row_value(row, "lat", 0)),
                "lng": float(_row_value(row, "lng", 0)),
                "precision": str(
                    _row_value(row, "location_precision", "")
                ),
                "label": str(_row_value(row, "location_label", "")),
                "accuracy_radius_m": accuracy_radius_m,
                "relation": relation,
                "listing_count": listing_count,
                "best_mos": round(
                    float(_row_value(row, "best_mos", 0) or 0),
                    1,
                ),
            }
            if (
                location["precision"] in {"exact", "road"}
                and listing_count == 1
            ):
                price_ty = _optional_float(row, "label_price_ty")
                area_m2 = _optional_float(row, "label_area_m2")
                price_per_m2 = _optional_float(row, "label_price_per_m2")
                if (
                    price_per_m2 is None
                    and price_ty is not None
                    and area_m2 is not None
                ):
                    price_per_m2 = price_ty * 1000 / area_m2
                if price_ty is not None:
                    location["price_ty"] = round(price_ty, 3)
                if area_m2 is not None:
                    location["area_m2"] = round(area_m2, 2)
                if price_per_m2 is not None:
                    location["price_per_m2"] = round(price_per_m2, 2)
            manual_override = str(
                _row_value(row, "manual_override_kind", "") or ""
            )
            if tier == "admin" and manual_override in {"listing", "group"}:
                location["manual_override"] = manual_override
            locations.append(location)
        payload = {
            "mode": mode,
            "resolver_version": LISTING_MAP_RESOLVER_VERSION,
            "data_version": data_version,
            "summary": {
                "total": total,
                "mapped": mapped,
                "unmapped_count": total - mapped,
                "exact_count": int(
                    _row_value(first, "exact_count", 0) or 0
                ),
                "road_count": int(
                    _row_value(first, "road_count", 0) or 0
                ),
                "landmark_count": int(
                    _row_value(first, "landmark_count", 0) or 0
                ),
                "nearby_count": 0,
                "ward_count": int(
                    _row_value(first, "ward_count", 0) or 0
                ),
            },
            "locations": locations,
        }
        if filters.bbox is not None:
            payload.update(viewport=True, truncated=len(rows)>1000)
        return _cache_put(cache_key, payload)


def load_listing_map_items(
    *,
    mode: str,
    tier: str,
    filters: MapFilters,
    location_key: str,
    page: int,
    limit: int,
) -> dict:
    if mode not in {"signals", "all"}:
        raise ValueError("invalid map mode")
    filters = _normalized_filters(filters, tier)
    spatial_sql, spatial_params = _viewport_sql(filters.bbox, 'f')
    if not location_key and filters.bbox is None:
        raise ValueError('location key or viewport required')
    conditions = (["f.location_key = ?"] if location_key else ["f.location_key IS NOT NULL"])
    condition_params = [location_key] if location_key else []
    if spatial_sql:
        conditions.append(spatial_sql)
        condition_params.extend(spatial_params)
    page = max(int(page), 1)
    limit = min(max(int(limit), 1), 50)
    offset = (page - 1) * limit

    with get_conn() as conn:
        data_version, use_read_model = _listing_map_query_context(conn, mode)
    filtered_sql, params = _filtered_sql(
        mode,
        filters,
        use_read_model=use_read_model,
    )
    cache_key = (
        "items",
        tier,
        mode,
        filters,
        LISTING_MAP_RESOLVER_VERSION,
        data_version,
        location_key,
        page,
        limit,
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    with _cache_load_lock(cache_key):
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        with get_conn() as conn:
            rows = conn.execute(
                _base_cte(filtered_sql, use_read_model=use_read_model)
                + f"""
                SELECT COUNT(*) OVER()::INTEGER AS total_count,
                       f.id,
                       f.title,
                       f.price_ty,
                       f.area_m2,
                       f.frontage_m,
                       f.depth_m,
                       f.tho_cu_m2,
                       f.tho_cu_ratio,
                       f.fair_ppm2,
                       f.property_type,
                       f.ward,
                       f.road_name,
                       f.posted_at,
                       f.crawled_at,
                       f.first_seen_at,
                       f.price_updated_at,
                       f.activity_at,
                       f.source,
                       f.publisher_rank,
                       f.mos_pct,
                       f.is_signal,
                       f.manual_override_kind,
                       primary_img.local_path AS primary_local_path,
                       primary_img.img_url AS primary_img_url
                FROM effective_map_locations f
                {_primary_image_join(use_read_model=use_read_model)}
                WHERE {' AND '.join(conditions)}
                ORDER BY f.publisher_rank ASC, f.activity_at DESC, f.id DESC
                LIMIT ? OFFSET ?
                """,
                params + condition_params + [limit, offset],
            ).fetchall()


        total = (
            int(_row_value(rows[0], "total_count", 0) or 0)
            if rows
            else 0
        )
        items = []
        for row in rows:
            prop_type = str(
                _row_value(row, "property_type", "") or ""
            )
            activity_at, card_date_reason = listing_card_activity(row)
            item = {
                "id": int(_row_value(row, "id", 0)),
                "title": str(_row_value(row, "title", "") or ""),
                "price_ty": _row_value(row, "price_ty"),
                "area_m2": _row_value(row, "area_m2"),
                "frontage_m": _row_value(row, "frontage_m"),
                "depth_m": _row_value(row, "depth_m"),
                "tho_cu_m2": _row_value(row, "tho_cu_m2"),
                "tho_cu_ratio": _row_value(row, "tho_cu_ratio"),
                "fair_ppm2": _row_value(row, "fair_ppm2"),
                "prop_type": prop_type,
                "prop_type_label": PROPERTY_TYPE_LABELS.get(
                    prop_type, prop_type
                ),
                "ward": str(_row_value(row, "ward", "") or ""),
                "road_name": str(
                    _row_value(row, "road_name", "") or ""
                ),
                "source": str(_row_value(row, "source", "") or ""),
                "mos_pct": round(
                    float(_row_value(row, "mos_pct", 0) or 0),
                    1,
                ),
                "is_signal": bool(_row_value(row, "is_signal", 0)),
                "days_ago": _days_ago(activity_at),
                "card_date_reason": card_date_reason,
                "thumbnail": resolve_image_url(
                    _row_value(row, "primary_local_path"),
                    _row_value(row, "primary_img_url"),
                    prefer_thumb=True,
                ) or "",
            }
            manual_override = str(
                _row_value(row, "manual_override_kind", "") or ""
            )
            if tier == "admin" and manual_override in {"listing", "group"}:
                item["manual_override"] = manual_override
            items.append(redact_for_tier(item, tier))
        payload = {
            "mode": mode,
            "location_key": location_key,
            "items": items,
            "total": total,
            "page": page,
            "limit": limit,
            "pages": (total + limit - 1) // limit if limit else 1,
            "has_more": page * limit < total,
            "data_version": data_version,
        }
        return _cache_put(cache_key, payload)
