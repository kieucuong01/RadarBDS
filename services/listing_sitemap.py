"""Bounded canonical discovery for current guest-visible Facebook listings only."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from db.connection import get_conn
from services.market_data import build_listing_filters

MAX_LISTINGS = 1000
RECENT_ID_SPAN = 8192
TZ = ZoneInfo('Asia/Ho_Chi_Minh')


def listing_lastmod(first_seen_at, price_updated_at, *, today=None):
    """Latest known creation/price-content date, never routine crawl/reprocess time."""
    today = today or datetime.now(TZ).date()
    dates = []
    for value in (first_seen_at, price_updated_at):
        if not value:
            continue
        try:
            parsed = datetime.fromisoformat(str(value))
            if parsed.tzinfo is not None:
                parsed = parsed.astimezone(TZ)
            day = parsed.date()
        except (TypeError, ValueError):
            continue
        if date(2000, 1, 1) <= day <= today:
            dates.append(day)
    return max(dates).isoformat() if dates else ''


def listing_sitemap_entries():
    """Reuse guest filters, narrow active/canonical/finite rows, bounded PK scan.

    This is a recent discovery slice, not an exhaustive inventory or index proof.
    Errors propagate so the route returns503 rather than a fake empty success.
    """
    where, params = build_listing_filters(sources=['facebook'], prefix='l.',
                                          require_complete=True)
    with get_conn() as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        conn.execute("SELECT set_config('statement_timeout', ?, true), set_config('jit', 'off', true)", ('1500ms',))
        # Give PostgreSQL an explicit recent PK range, even if its estimates
        # favor scanning all eligible rows and sorting before applying LIMIT.
        newest = conn.execute('SELECT COALESCE(MAX(id), 0) AS newest FROM listings').fetchone()['newest']
        boundary = max(0, newest - RECENT_ID_SPAN)

        def read_range(condition, limit):
            return conn.execute(f'''
                SELECT l.id, l.first_seen_at, l.price_updated_at
                FROM listings l
                WHERE {where}
                  AND l.is_active = 1 AND l.duplicate_of_id IS NULL
                  AND l.id > 0 AND {condition}
                  AND l.price_ty < 'Infinity'::float8
                  AND l.area_m2 < 'Infinity'::float8
                ORDER BY l.id DESC LIMIT ?
            ''', [*params, boundary, limit]).fetchall()

        rows = read_range('l.id > ?', MAX_LISTINGS)
        if boundary and len(rows) < MAX_LISTINGS:
            rows.extend(read_range('l.id <= ?', MAX_LISTINGS - len(rows)))
    return [dict(path=f"/listing/{row['id']}",
                 lastmod=listing_lastmod(row['first_seen_at'], row['price_updated_at']))
            for row in rows]
