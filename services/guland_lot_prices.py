"""Guland lot groups and asking prices from their individual ads."""

from collections import defaultdict
from math import isfinite

from cleansing.dedup import _close_dimension, _listing_date_key, _lot_attribute_conflict, _near, _tho_cu_m2
from db.guland_publishers import publisher_visibility_sql
from db.listings import canonical_image_asset_key


_LISTING_FIELDS = """
    l.id, l.title, l.description, l.ward, l.property_type, l.tx_type,
    l.source_id, l.road_name, l.area_m2, l.frontage_m, l.depth_m, l.tho_cu_m2,
    l.price_ty, l.posted_at, l.crawled_at, p.lat, p.lng
"""
_SOURCE_PIN = """
    LEFT JOIN listing_map_locations p ON p.listing_id=l.id
      AND p.source='guland' AND p.location_precision='exact'
      AND p.resolution_status='resolved'
"""
_ELIGIBLE = """
    l.source='guland' AND l.area_m2>0 AND NULLIF(l.source_id, '') IS NOT NULL
    AND NULLIF(l.ward, '') IS NOT NULL AND NULLIF(l.property_type, '') IS NOT NULL
    AND COALESCE(l.is_blacklisted, 0)=0 AND COALESCE(l.review_hidden, 0)=0
    AND COALESCE(l.extraction_quality_flags, '') NOT ILIKE '%ambiguous_price_text%'
    AND COALESCE(l.extraction_quality_flags, '') NOT ILIKE '%multi_lot_listing%'
"""


def _photo_keys(urls):
    return {
        key for url in urls
        if (key := canonical_image_asset_key(url)).startswith(("http://", "https://"))
    }


def _pin(row):
    if row["lat"] is not None and row["lng"] is not None:
        return row["lat"], row["lng"]
    return None


def _conflicts(first, second):
    first_pin, second_pin = _pin(first), _pin(second)
    return (
        bool(first_pin and second_pin and first_pin != second_pin)
        or _lot_attribute_conflict(first, second)
    )


def _same_shape(first, second):
    return (
        _close_dimension(first["frontage_m"], second["frontage_m"], abs_tol=0.25)
        and _close_dimension(first["depth_m"], second["depth_m"], abs_tol=0.75)
    )


def _same_partial_residential_area(first, second):
    first_residential = _tho_cu_m2(first)
    second_residential = _tho_cu_m2(second)
    if first_residential is None or second_residential is None:
        return False
    # Full residential area would repeat the total-area check.
    return (
        first["area_m2"] - first_residential >= 5
        and second["area_m2"] - second_residential >= 5
        and _near(first_residential, second_residential, 0.01)
    )


def guland_representative_key(row):
    listing_date = _listing_date_key(row)
    has_post_date = bool(row["posted_at"])
    # A fetch date is not evidence that two ads were posted on the same day.
    price_priority = -row["price_ty"] if has_post_date else 0
    return listing_date[:10], has_post_date, price_priority, listing_date, row["id"]


def build_guland_duplicate_targets(conn, *, excluded_ids=()) -> dict[int, int]:
    """Require direct matching evidence between every pair in a group."""
    rows = conn.execute(f"""
        SELECT {_LISTING_FIELDS}, photos.urls
        FROM listings l {_SOURCE_PIN}
        LEFT JOIN LATERAL (
            SELECT array_agg(img_url) AS urls FROM (
                SELECT img_url FROM listing_images i WHERE i.listing_id=l.id
                  AND COALESCE(i.img_type, '') <> 'so_hong'
                ORDER BY img_order, id LIMIT 18
            ) gallery
        ) photos ON TRUE
        WHERE {_ELIGIBLE} AND l.price_ty>0 AND l.probably_sold=0
          AND COALESCE(l.source_status, 'unknown') <> 'inactive'
          AND {publisher_visibility_sql('l')}
        ORDER BY l.area_m2, l.id
    """).fetchall()
    reviewed = conn.execute("""
        SELECT listing_id, target_listing_id FROM dedup_overrides WHERE active=1
    """).fetchall()
    excluded = set(excluded_ids)
    for row in reviewed:
        excluded.update((row["listing_id"], row["target_listing_id"]))

    listings = {}
    photo_keys = {}
    pins = defaultdict(list)
    photos = defaultdict(list)
    matches = defaultdict(set)
    for row in map(dict, rows):
        if not isfinite(row["area_m2"]) or not isfinite(row["price_ty"]):
            continue
        listing_id = row["id"]
        listings[listing_id] = row
        segment = (row["ward"], row["property_type"], row["tx_type"])
        if pin := _pin(row):
            pins[segment, pin].append(listing_id)
        keys = _photo_keys(row["urls"] or ())
        if len(keys) >= 2:
            for key in keys:
                photos[segment, key].append(listing_id)
            photo_keys[listing_id] = {(segment, key) for key in keys}

    checked = set()
    for bucket in (*pins.values(), *(ids for ids in photos.values() if 2 <= len(ids) <= 40)):
        for index, first_id in enumerate(bucket):
            first = listings[first_id]
            for next_index in range(index + 1, len(bucket)):
                second_id = bucket[next_index]
                second = listings[second_id]
                if first["area_m2"] < second["area_m2"] * 0.99:
                    break
                pair = (first_id, second_id)
                if pair in checked or first["source_id"] == second["source_id"]:
                    continue
                checked.add(pair)
                same_point = _pin(first) is not None and _pin(first) == _pin(second)
                shared = photo_keys.get(first_id, set()) & photo_keys.get(second_id, set())
                same_gallery = sum(len(photos[key]) <= 40 for key in shared) >= 2
                if (same_gallery or (same_point and (
                    _same_shape(first, second) or _same_partial_residential_area(first, second)
                ))) and not _conflicts(first, second):
                    matches[first_id].add(second_id)
                    matches[second_id].add(first_id)

    targets = {}
    seen = set()
    for listing_id in matches:
        if listing_id in seen:
            continue
        group = {listing_id}
        pending = [listing_id]
        while pending:
            for neighbor in matches[pending.pop()] - group:
                group.add(neighbor)
                pending.append(neighbor)
        seen.update(group)
        if not group.isdisjoint(excluded) or any(len(matches[i]) != len(group) - 1 for i in group):
            continue
        parent = max(group, key=lambda i: guland_representative_key(listings[i]))
        targets.update((i, parent) for i in group if i != parent)
    return targets


def load_related_guland_prices(conn, listing_id: int, cluster_ids: set[int]) -> list[dict]:
    """Return persisted same-lot members with a separate asking price per ad."""
    rows = conn.execute("""
        SELECT sibling.id, sibling.price_ty,
               COALESCE(NULLIF(sibling.posted_at, ''), sibling.crawled_at) AS ad_date
        FROM listings sibling JOIN listings anchor ON anchor.id=?
        WHERE sibling.id=ANY(?) AND sibling.id<>anchor.id
          AND sibling.source='guland' AND anchor.source='guland'
          AND sibling.source_id IS DISTINCT FROM anchor.source_id
        ORDER BY ad_date DESC NULLS LAST, sibling.id DESC
    """, (listing_id, list(cluster_ids))).fetchall()
    return [
        {"id": row["id"], "date": (row["ad_date"] or "")[:10], "price_ty": row["price_ty"]}
        for row in rows
    ]
