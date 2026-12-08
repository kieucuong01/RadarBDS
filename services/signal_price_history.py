"""Price evidence for one page of Săn Deal cards."""

from datetime import date
from math import isfinite

from cleansing.dedup import _has_reliable_lot_signature
from db.listings import _same_price_snapshot


_LOT_FIELDS = (
    "source", "source_id", "title", "description", "road_name", "ward",
    "property_type", "area_m2", "frontage_m", "depth_m", "tho_cu_m2",
    "contact_phone", "price_ty", "posted_at",
)
_LOT_COLUMNS = ", ".join(_LOT_FIELDS)


def _day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _comparison(kind, before, now, observed_day):
    before = float(before)
    now = float(now)
    pct = (now - before) / before * 100
    if not isfinite(pct) or pct < -40:
        return {"kind": "uncertain"}
    return {
        "kind": kind, "previous_price_ty": before,
        "change_pct": round(pct, 2), "date": observed_day.isoformat(),
    }


def _price_evidence(anchor, snapshots, reposts):
    current = anchor["price_ty"]
    if not current or current <= 0 or not isfinite(current):
        return None
    # Changing the unit price can create a snapshot with the same total.
    # A snapshot records an observation, never a separate post.
    observed_day = None
    if snapshots and not _same_price_snapshot(snapshots[0]["price_ty"], current):
        return None
    for snapshot in snapshots:
        price = snapshot["price_ty"]
        day = _day(snapshot["recorded_at"])
        if not day or not price or price <= 0 or not isfinite(price):
            return None
        if not _same_price_snapshot(price, current):
            return _comparison("same_post", price, current, observed_day)
        observed_day = day

    posted = _day(anchor["posted_at"])
    grouped_guland = anchor["source"] == "guland"
    latest_repost = None
    same_price_repost = False
    for older in reposts:
        prior_day = _day(older["posted_at"])
        if not posted or not prior_day or prior_day > posted or (prior_day == posted and not grouped_guland):
            continue
        if latest_repost and prior_day < latest_repost[0]:
            break
        previous = older["price_ty"]
        if not previous or previous <= 0 or not isfinite(previous):
            continue
        equal = _same_price_snapshot(current, previous)
        if grouped_guland or _has_reliable_lot_signature(anchor, older, allow_facebook_same_price=equal):
            if equal:
                same_price_repost = True
                continue
            if latest_repost and not _same_price_snapshot(latest_repost[1], previous):
                return {"kind": "uncertain"}
            latest_repost = (prior_day, previous)
    if latest_repost:
        return _comparison("same_lot" if grouped_guland else "repost", latest_repost[1], current, posted)
    if same_price_repost:
        return _comparison("same_lot" if grouped_guland else "repost", current, current, posted)
    if len(snapshots) > 1:
        return {"kind": "same_price"}
    return None


def _compute_card_price_history(conn, cards, tier):
    prices = {
        row["id"]: row["price_ty"] for row in cards
        if row["source"] == "facebook" or tier == "admin"
    }
    if not prices:
        return {}
    # Limit history work to the returned page. Keep identifiers, broker data
    # and text used for lot matching strictly inside the service.
    rows = conn.execute(f"""
        SELECT l.id, {", ".join("l." + name for name in _LOT_FIELDS)},
               snap.items AS snapshots, repost.items AS reposts
        FROM listings l
        LEFT JOIN LATERAL (
            SELECT json_agg(s ORDER BY s.recorded_at DESC, s.id DESC) AS items
            FROM (
                SELECT id, recorded_at, price_ty FROM (
                    SELECT id, recorded_at, price_ty,
                           LAG(price_ty) OVER (ORDER BY recorded_at, id) AS previous_price
                    FROM price_history WHERE listing_id=l.id
                ) changes
                WHERE previous_price IS NULL OR price_ty IS NULL
                   OR ABS(price_ty - previous_price) >= 0.000001
                ORDER BY recorded_at DESC, id DESC LIMIT 8
            ) s
        ) snap ON TRUE
        LEFT JOIN LATERAL (
            SELECT json_agg(p ORDER BY p.posted_at DESC, p.id DESC) AS items
            FROM (
                SELECT id, {_LOT_COLUMNS} FROM listings old
                WHERE (old.duplicate_of_id = COALESCE(l.duplicate_of_id,l.id)
                    OR old.id=COALESCE(l.duplicate_of_id,l.id))
                  AND old.id<>l.id AND l.source IN ('facebook', 'guland')
                  AND old.source = l.source AND old.source_id <> l.source_id
                  AND old.source_id <> '' AND l.source_id <> ''
                  AND ((l.source='guland' AND LEFT(old.posted_at, 10) <= LEFT(l.posted_at, 10))
                    OR (l.source='facebook' AND old.posted_at < l.posted_at
                      AND (old.price_updated_at IS NULL OR
                        CAST(old.price_updated_at AT TIME ZONE 'Asia/Ho_Chi_Minh' AS date)::text < LEFT(l.posted_at, 10))))
                  AND COALESCE(old.review_hidden, 0) = 0 AND COALESCE(old.is_blacklisted, 0) = 0
                  AND COALESCE(old.probably_sold, 0) = 0 AND COALESCE(old.suspicious_bait, 0) = 0
                  AND COALESCE(old.extraction_quality_flags, '') !~ 'ambiguous_price_text|multi_lot_listing'
                ORDER BY CASE WHEN ABS(old.price_ty - l.price_ty) < 0.000001 THEN 1 ELSE 0 END,
                         old.posted_at DESC, old.id DESC LIMIT 8
            ) p
        ) repost ON TRUE
        WHERE l.id = ANY(?) AND (l.source = 'facebook' OR ?)
          AND COALESCE(l.review_hidden, 0) = 0 AND COALESCE(l.is_blacklisted, 0) = 0
          AND COALESCE(l.suspicious_bait, 0) = 0
          AND COALESCE(l.extraction_quality_flags, '') !~ 'ambiguous_price_text|multi_lot_listing'
    """, (list(prices), tier == "admin")).fetchall()
    evidence = {}
    for row in rows:
        if _same_price_snapshot(prices[row["id"]], row["price_ty"]):
            evidence[row["id"]] = _price_evidence(row, row["snapshots"] or [], row["reposts"] or [])
    return evidence


def load_card_price_history(conn, cards, tier):
    prices = {row["id"]: row["price_ty"] for row in cards if row["source"] == "facebook" or tier == "admin"}
    if not prices:
        return {}
    rows = conn.execute("""
        SELECT l.id,l.price_ty,l.source,l.suspicious_bait,l.review_hidden,l.is_blacklisted,
               pc.current_price_ty,pc.previous_price_ty,pc.change_pct,pc.kind,pc.comparison_date
        FROM listings l LEFT JOIN listing_price_comparisons pc ON pc.listing_id=l.id
        WHERE l.id=ANY(?)
    """, (list(prices),)).fetchall()
    evidence = {}
    missing = []
    for row in rows:
        if not _same_price_snapshot(prices[row["id"]], row["price_ty"]):
            continue
        if row["suspicious_bait"] or row["review_hidden"] or row["is_blacklisted"]:
            evidence[row["id"]] = None
        elif row["kind"] and _same_price_snapshot(row["current_price_ty"], row["price_ty"]):
            kind = row["kind"]
            value = {"kind": kind} if kind != "unknown" else None
            if value is not None and row["previous_price_ty"] is not None:
                value.update(previous_price_ty=row["previous_price_ty"], change_pct=row["change_pct"], date=row["comparison_date"])
            evidence[row["id"]] = value
        else:
            missing.append(row)
    evidence.update(_compute_card_price_history(conn, missing, tier))
    return evidence


def reconcile_lot_price_drops(conn, listing_ids=None):
    """Publish the same nearest-price comparison used by cards and charts."""
    scope = "WHERE id=ANY(?)" if listing_ids is not None else ""
    params = (list(listing_ids),) if listing_ids is not None else ()
    rows = conn.execute(f"""
        SELECT id,source,price_ty,price_dropped,price_drop_pct,suspicious_bait
        FROM listings {scope} ORDER BY id
    """, params).fetchall()
    changes = []
    for offset in range(0, len(rows), 200):
        batch = rows[offset:offset + 200]
        evidence = _compute_card_price_history(conn, batch, "admin")
        conn.execute("""
            INSERT INTO listing_price_comparisons
                (listing_id,current_price_ty,previous_price_ty,change_pct,kind,comparison_date)
            SELECT * FROM unnest(?::integer[],?::double precision[],?::double precision[],
                                ?::double precision[],?::text[],?::text[])
            ON CONFLICT (listing_id) DO UPDATE SET
                current_price_ty=EXCLUDED.current_price_ty,previous_price_ty=EXCLUDED.previous_price_ty,
                change_pct=EXCLUDED.change_pct,kind=EXCLUDED.kind,comparison_date=EXCLUDED.comparison_date
            WHERE (listing_price_comparisons.current_price_ty,listing_price_comparisons.previous_price_ty,
                   listing_price_comparisons.change_pct,listing_price_comparisons.kind,listing_price_comparisons.comparison_date)
              IS DISTINCT FROM (EXCLUDED.current_price_ty,EXCLUDED.previous_price_ty,
                   EXCLUDED.change_pct,EXCLUDED.kind,EXCLUDED.comparison_date)
        """, (
            [row["id"] for row in batch], [row["price_ty"] for row in batch],
            [(evidence.get(row["id"]) or {}).get("previous_price_ty") for row in batch],
            [(evidence.get(row["id"]) or {}).get("change_pct") for row in batch],
            [(evidence.get(row["id"]) or {}).get("kind", "unknown") for row in batch],
            [(evidence.get(row["id"]) or {}).get("date") for row in batch],
        ))
        for row in batch:
            summary = evidence.get(row["id"]) or {}
            change = summary.get("change_pct")
            dropped = change is not None and -40 <= change < -1 and not row["suspicious_bait"]
            pct = -change if dropped else None
            if (bool(row["price_dropped"]), row["price_drop_pct"]) != (dropped, pct):
                changes.append((row["id"], int(dropped), pct, row["price_ty"]))
    if changes:
        conn.execute("""
            UPDATE listings l SET price_dropped=c.dropped, price_drop_pct=c.pct
            FROM unnest(?::bigint[], ?::integer[], ?::numeric[], ?::double precision[]) AS c(id,dropped,pct,price)
            WHERE l.id=c.id AND l.price_ty IS NOT DISTINCT FROM c.price
              AND (c.dropped=0 OR COALESCE(l.suspicious_bait,0)=0)
        """, tuple([row[index] for row in changes] for index in range(4)))
    return [row[0] for row in changes]
