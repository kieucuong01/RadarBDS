"""Read-only asking-price references for Guland ads that may share a lot."""

from itertools import combinations
from math import isfinite

from cleansing.dedup import _close_dimension, _lot_attribute_conflict, _near, _tho_cu_m2
from db.listings import canonical_image_asset_key


_LISTING_FIELDS = """
    l.id, l.title, l.description, l.ward, l.property_type, l.tx_type,
    l.source_id, l.road_name, l.area_m2, l.frontage_m, l.depth_m, l.tho_cu_m2,
    l.price_ty, p.lat, p.lng,
    COALESCE(l.price_updated_at::text, NULLIF(l.first_seen_at, ''), l.crawled_at) AS observed_at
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


def load_related_guland_prices(conn, listing_id: int) -> list[dict]:
    """Return possible repost prices for this history panel only."""
    anchor = conn.execute(f"""
        SELECT {_LISTING_FIELDS}
        FROM listings l {_SOURCE_PIN}
        WHERE l.id=? AND {_ELIGIBLE}
    """, (listing_id,)).fetchone()
    if not anchor:
        return []
    anchor = dict(anchor)
    area = float(anchor["area_m2"])
    if not isfinite(area):
        return []
    anchor_keys = _photo_keys(
        r["img_url"] for r in conn.execute("""
            SELECT img_url FROM listing_images WHERE listing_id=?
              AND COALESCE(img_type, '') <> 'so_hong'
            ORDER BY img_order, id LIMIT 18
        """, (listing_id,)).fetchall()
    )
    anchor_pin = _pin(anchor)
    if anchor_pin is None and len(anchor_keys) < 2:
        return []

    rows = conn.execute(f"""
        SELECT {_LISTING_FIELDS}, photos.urls AS matching_images
        FROM listings l {_SOURCE_PIN}
        LEFT JOIN LATERAL (
            SELECT array_agg(DISTINCT split_part(split_part(trim(i.img_url), '?', 1), '#', 1)) AS urls
            FROM listing_images i
            WHERE i.listing_id=l.id AND COALESCE(i.img_type, '') <> 'so_hong'
              AND lower(split_part(split_part(trim(i.img_url), '?', 1), '#', 1))=ANY(?)
        ) photos ON TRUE
        WHERE {_ELIGIBLE} AND l.id<>? AND l.source_id<>?
          AND l.ward=? AND l.property_type=? AND l.tx_type IS NOT DISTINCT FROM ?
          AND l.area_m2 BETWEEN ? AND ? AND l.price_ty>0
          AND ((p.lat=? AND p.lng=?) OR cardinality(photos.urls)>=2)
        ORDER BY observed_at DESC NULLS LAST, l.id DESC
        LIMIT 41
    """, (
        [key.lower() for key in anchor_keys], listing_id, anchor["source_id"],
        anchor["ward"], anchor["property_type"], anchor["tx_type"], area * 0.99, area / 0.99,
        anchor["lat"], anchor["lng"],
    )).fetchall()
    if len(rows) > 40:
        return []

    matches = []
    for row in map(dict, rows):
        if _conflicts(anchor, row) or not isfinite(row["price_ty"]):
            continue
        same_photos = len(anchor_keys & _photo_keys(row["matching_images"] or ())) >= 2
        same_point = anchor_pin is not None and anchor_pin == _pin(row)
        if same_photos or (
            same_point and (_same_shape(anchor, row) or _same_partial_residential_area(anchor, row))
        ):
            matches.append(row)
    if any(_conflicts(first, second) for first, second in combinations(matches, 2)):
        return []
    return [
        {"id": row["id"], "date": str(row["observed_at"] or "")[:10], "price_ty": row["price_ty"]}
        for row in matches[:6]
    ]
