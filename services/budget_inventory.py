"""Three fixed, guest-only budget views. No URL-controlled SQL or cached private data."""
from datetime import datetime
from decimal import Decimal
from math import ceil
from statistics import median
from urllib.parse import urlencode

from db.connection import get_conn
from services.buyer_intent_seo import OWNER_SLUG
from services.data_price_seo import SCOPES, TZ
from services.image_assets import normalize_image_url, resolve_image_url
from services.listing_feed import build_listing_read_model_filters, listing_read_model_enabled
from services.market_data import build_listing_filters, listing_activity_at_sql
from services.public_cache import get_durable_dataset_versions
from services.signal_read_model import build_signal_read_model_filters

TOTAL = "nha-dat-thu-dau-mot-duoi-3-ty-phuong-nao-nhieu-lua-chon"
UNIT = "dat-nen-thu-dau-mot-duoi-20-trieu-m2-con-o-phuong-nao"
PAGES = {
    TOTAL: ("thu-dau-mot", "dưới 3 tỷ", "tdm_3"),
    UNIT: ("thu-dau-mot", "dưới 20 triệu/m²", "tdm_20"),
    OWNER_SLUG: ("ben-cat", "dưới 2 tỷ", "bc_2"),
}
TYPES = {"dat_nen": "Đất nền", "nha_dat": "Nhà đất"}
LIMIT = 2500
PAGE_SIZE = 8
MIN_SAMPLE = 15


def _read(slug):
    scope = SCOPES[PAGES[slug][0]]
    filters = dict(wards=list(scope["wards"]), date_range="1m",
                   prop_types=list(TYPES) if slug == TOTAL else ["dat_nen"])
    versions = get_durable_dataset_versions(("listings", "signals"))
    projected = listing_read_model_enabled(versions.get("listings", 0)) and versions.get("signals", 0) > 0
    live, params = build_listing_filters(prefix="l.", require_complete=True, **filters)
    fields = "NULL AS signal, FALSE AS dropped, NULL AS local_path"
    joins = ""
    first = []
    if projected:
        public, values = build_listing_read_model_filters(complete_only=True, **filters)
        signal, first = build_signal_read_model_filters(**filters)
        fields = f"({signal}) AS signal, rm.price_dropped AS dropped, li.local_path"
        joins = """JOIN signal_card_read_model rm ON rm.listing_id=l.id
                   AND rm.ward=l.ward AND rm.source=l.source AND rm.property_type=l.property_type
                   AND rm.price_ty=l.price_ty AND rm.area_m2=l.area_m2
                   LEFT JOIN listing_images li ON li.id=rm.primary_image_id AND li.listing_id=l.id"""
        live += f" AND ({public}) AND NOT rm.suspicious_bait"
        params = [*params, *values]
    threshold = {
        TOTAL: "l.price_ty < 3", OWNER_SLUG: "l.price_ty < 2",
        UNIT: "l.price_ty::numeric * 1000 < 20 * l.area_m2::numeric",
    }[slug]
    with get_conn() as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '2500ms'")
        rows = conn.execute(f"""
            SELECT l.id, l.ward, l.property_type, l.area_m2, l.price_ty,
                   {listing_activity_at_sql('l')} AS activity, {fields}
            FROM listings l {joins}
            WHERE {live} AND l.is_active=1 AND l.tx_type='ban'
              AND l.duplicate_of_id IS NULL AND COALESCE(l.suspicious_bait,0)=0
              AND l.price_ty < 'Infinity'::float AND l.area_m2 < 'Infinity'::float
              AND {threshold}
            ORDER BY activity DESC NULLS LAST, l.id DESC LIMIT ?
        """, [*first, *params, LIMIT + 1]).fetchall()
    if len(rows) > LIMIT:
        raise ValueError("budget inventory exceeded safe size")
    return [dict(row) for row in rows], projected


def number(value):
    return format(Decimal(str(value)).normalize(), "f").replace(".", ",")


def unit(row):
    return Decimal(str(row["price_ty"])) * 1000 / Decimal(str(row["area_m2"]))


def unit_label(value):
    # A price just under the cap must never appear to be exactly at it.
    if value < 20 and round(value, 2) == 20:
        return "< 20"
    return number(round(value, 2))


def summarize(rows, projected):
    return dict(count=len(rows), signals=sum(bool(r["signal"]) for r in rows) if projected else None,
                middle=unit_label(median(unit(r) for r in rows)) if len(rows) >= MIN_SAMPLE else None)


def inventory(slug, args):
    scope_key, caption, code = PAGES[slug]
    scope = SCOPES[scope_key]
    kind = "nha_dat" if slug == TOTAL and args.get("kind") == "nha_dat" else "dat_nen"
    ward = args.get("ward") if args.get("ward") in scope["wards"] else ""
    mode = args.get("view") if args.get("view") in ("signals", "drops") else "all"
    base = dict(code=code, city=scope["name"], caption=caption, kind=kind, ward=ward,
                kinds=TYPES if slug == TOTAL else {"dat_nen": TYPES["dat_nen"]},
                scope_key=scope_key, label=TYPES[kind], available=False)
    try:
        rows, projected = _read(slug)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("Budget view %s unavailable (%s)", code, type(exc).__name__)
        return base
    if not projected:
        mode = "all"
    group = [r for r in rows if r["property_type"] == kind]
    wards = []
    for name in scope["wards"]:
        subset = [r for r in group if r["ward"] == name]
        if subset:
            wards.append(dict(name=name, **summarize(subset, projected)))
    wards.sort(key=lambda w: (-w["count"], w["name"]))
    selected = [r for r in group if not ward or r["ward"] == ward]
    shown = [r for r in selected if mode == "all" or r["signal" if mode == "signals" else "dropped"]]
    pages = max(1, ceil(len(shown) / PAGE_SIZE))
    index = str(args.get("p", "1"))
    page = min(max(1, int(index)), pages) if index.isascii() and index.isdigit() and len(index) <= 4 else 1
    cards = []
    for row in shown[(page-1)*PAGE_SIZE:page*PAGE_SIZE]:
        path = normalize_image_url(row["local_path"])
        image = resolve_image_url(path, prefer_thumb=True) if path.startswith("/data/images/") else ""
        cards.append(dict(id=row["id"], ward=row["ward"], price=number(row["price_ty"]),
                          area=number(row["area_m2"]), ppm=unit_label(unit(row)), image=image,
                          dropped=row["dropped"], signal=row["signal"]))
    def href(**changes):
        filters = dict(kind=kind, ward=ward, view=mode)
        filters.update(changes)
        if filters["kind"] == "dat_nen":
            del filters["kind"]
        if filters["view"] == "all":
            del filters["view"]
        query = urlencode({k: v for k, v in filters.items() if v and v != 1})
        return "/tin-tuc/" + slug + ("?" + query if query else "") + "#ngan-sach"
    base.update(available=True, projected=projected, wards=wards, mode=mode,
                summary=summarize(group, projected), current=summarize(selected, projected),
                drops=sum(bool(r["dropped"]) for r in selected), shown=len(shown),
                page=page, pages=pages, cards=cards, href=href,
                as_of=datetime.now(TZ).strftime("%H:%M ngày %d/%m/%Y"))
    return base
