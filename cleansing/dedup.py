"""Detect reposts of the same property and reliable repost price drops."""

import hashlib
import json
import logging
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Iterable, Optional, Sequence

from cleansing.extraction_integrity import declared_total_area, parse_area_number

logger = logging.getLogger(__name__)

SCORE_THRESHOLD = 6

_PRICE_PAT = re.compile(
    r"\d[\d.,]*\s*(?:tỷ|ty|t|triệu|tr|m)",
    re.IGNORECASE | re.UNICODE,
)
_PHONE_PAT = re.compile(r"(?:0|\+84)\d{8,10}")
_ROAD_TOKEN_PAT = re.compile(
    r"\b(?:dx|dj|dh|dl|ql|tl|ni|nj|dk|nk|nl|nh|db|d|n)\s*0*(\d{1,4}\s*[a-d]?)(?=$|[^\w]|_)",
    re.IGNORECASE,
)
_NUMBERED_ROAD_PAT = re.compile(
    r"\b(?:duong|mat\s*tien|mt|goc|hem|duong\s+so)\s*0*(\d{1,4}\s*[a-d]?)(?=$|[^\w]|_)",
    re.IGNORECASE,
)
_ROAD_MEASUREMENT_TAIL = re.compile(r"(?:[.,]\d|\s*(?:m(?:[²2v]|et)?|mat\s+tien)\b)")
_STANDALONE_NUMBERED_ROAD_PAT = re.compile(
    r"\b(\d{2,4}\s*[a-d])(?=$|[^\w]|_)",
    re.IGNORECASE,
)
_TDC_PHU_CHANH_SUBDIVISION_PAT = re.compile(
    r"\b(?:tdc|tai\s*dinh\s*cu)\s+phu\s+chanh\s*([a-d])\b",
    re.IGNORECASE,
)
_BLOCK_TOKEN_PAT = re.compile(
    r"\b(?:k|l|g|h|ne)\s*0*(\d{1,3})\b",
    re.IGNORECASE,
)
_LOCATION_WORD_PAT = re.compile(
    r"\b(?:tuong|hiep|dinh|chanh|hoa|loi|cuong|my|phu|cat|ben|thoi|tay|dong)\b",
    re.IGNORECASE,
)
_NAMED_LOCATION_PAT = re.compile(
    r"\b(?:le\s+chi\s+dan|nguyen\s+thai\s+binh|phan\s+dang\s+luu|"
    r"huynh\s+thi\s+hieu|ben\s+the|so\s+ga|cho\s+nho|cho\s+phu\s+my)\b",
    re.IGNORECASE,
)
_APPROXIMATE_AREA_PAT = re.compile(
    r"\b(?:gan|khoang|tam)\s+([\d.,]+)\s*(?:m[²2]|mv|met vuong)\b",
)


@lru_cache(maxsize=8192)
def _strip_noise(text: str) -> str:
    text = _PRICE_PAT.sub(" ", text)
    text = _PHONE_PAT.sub(" ", text)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip().lower()


@lru_cache(maxsize=8192)
def _ascii_fold(text: str) -> str:
    text = (text or "").translate(str.maketrans({
        "đ": "d",
        "Đ": "D",
        "Ð": "D",
        "ð": "d",
    }))
    folded = "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )
    return folded.replace("đ", "d").replace("Đ", "D").lower()


def _text_similarity(t1: Optional[str], t2: Optional[str], *, minimum: float = 0.0) -> float:
    if not t1 or not t2:
        return 0.0
    s1 = _strip_noise(t1)
    s2 = _strip_noise(t2)
    if not s1 or not s2:
        return 0.0
    matcher = SequenceMatcher(None, s1[:500], s2[:500])
    # Both quick ratios are upper bounds. Skip exact work only below the caller's cutoff.
    if minimum and (matcher.real_quick_ratio() < minimum or matcher.quick_ratio() < minimum):
        return 0.0
    return matcher.ratio()


def _combined_text(listing: dict) -> str:
    return f"{listing.get('title') or ''} {listing.get('description') or ''} {listing.get('road_name') or ''}"


def _normalize_road_token(raw: str, number: str | None = None) -> str | None:
    raw = re.sub(r"\s+", "", (raw or "").lower())
    if number is not None:
        prefix_match = re.match(r"[a-z]+", raw)
        if not prefix_match:
            return None
        number_match = re.fullmatch(r"0*(\d{1,4})([a-d]?)", re.sub(r"\s+", "", number.lower()))
        if not number_match:
            return None
        suffix = number_match.group(2)
        return f"{prefix_match.group(0)}{int(number_match.group(1))}{suffix}"
    if re.fullmatch(r"\d{1,4}", raw):
        return f"d{int(raw)}"
    if re.fullmatch(r"\d{1,4}[a-d]", raw):
        return raw
    return None


@lru_cache(maxsize=8192)
def _road_tokens(text: Optional[str]) -> frozenset[str]:
    if not text:
        return frozenset()
    text = _ascii_fold(text)
    tokens = set()
    for m in re.finditer(r"\bquoc\s*lo\s*0*(\d{1,4})\b", text, re.IGNORECASE):
        tokens.add(f"ql{int(m.group(1))}")
    for m in _NUMBERED_ROAD_PAT.finditer(text):
        if _ROAD_MEASUREMENT_TAIL.match(text, m.end()):
            continue
        token = _normalize_road_token(m.group(1))
        if token:
            tokens.add(token)
    for m in _STANDALONE_NUMBERED_ROAD_PAT.finditer(text):
        token = _normalize_road_token(m.group(1))
        if token:
            tokens.add(token)
    for m in _ROAD_TOKEN_PAT.finditer(text):
        token = _normalize_road_token(m.group(0), m.group(1))
        if token:
            tokens.add(token)
    return frozenset(tokens)


@lru_cache(maxsize=8192)
def _tdc_phu_chanh_subdivision_tokens(text: Optional[str]) -> frozenset[str]:
    if not text:
        return frozenset()
    text = _ascii_fold(text)
    return frozenset(
        f"tdcphuchanh{match.group(1).lower()}"
        for match in _TDC_PHU_CHANH_SUBDIVISION_PAT.finditer(text)
    )


def _road_token_conflict(text1: Optional[str], text2: Optional[str]) -> bool:
    roads1 = _road_tokens(text1)
    roads2 = _road_tokens(text2)
    return bool(roads1 and roads2 and not roads1.intersection(roads2))


@lru_cache(maxsize=8192)
def _block_tokens(text: Optional[str]) -> frozenset[str]:
    if not text:
        return frozenset()
    tokens = set()
    for m in _BLOCK_TOKEN_PAT.finditer(text.lower()):
        raw = re.sub(r"\s+", "", m.group(0).lower())
        prefix = re.match(r"[a-z]+", raw).group(0)
        tokens.add(f"{prefix}{int(m.group(1))}")
    return frozenset(tokens)


def _block_token_conflict(text1: str, text2: str) -> bool:
    blocks1 = _block_tokens(text1)
    blocks2 = _block_tokens(text2)
    return bool(blocks1 and blocks2 and not blocks1 & blocks2)


@lru_cache(maxsize=8192)
def _location_words(text: Optional[str]) -> frozenset[str]:
    if not text:
        return frozenset()
    text = _ascii_fold(_strip_noise(text))
    return frozenset(m.group(0).lower() for m in _LOCATION_WORD_PAT.finditer(text))


@lru_cache(maxsize=8192)
def _named_location_tokens(text: Optional[str]) -> frozenset[str]:
    if not text:
        return frozenset()
    text = _ascii_fold(_strip_noise(text))
    return frozenset(re.sub(r"\s+", " ", m.group(0).lower()) for m in _NAMED_LOCATION_PAT.finditer(text))


@lru_cache(maxsize=8192)
def _property_text_signals(text: str) -> tuple[bool, bool]:
    text = _ascii_fold(text)
    house = bool(re.search(
        r"(^|\n)\s*[^\w\s]*\s*nha\b|"
        r"\bnha\s*(?:tret|lau|cap|moi)\b|"
        r"\btret\s*lau\b|\bgac\s*lung\b|"
        r"\b\d+\s*pn\b|\b\d+\s*wc\b|"
        r"\bphong\s*(?:ngu|khach|tho)\b|"
        r"\bbep\b|\bmay\s*lanh\b|\bsan\s*o\s*to\b|\bsan\s*oto\b",
        text,
        re.IGNORECASE,
    ))
    land = bool(re.search(
        r"\blo\s+dat\b|\bdat\s+(?:tan|phu|hiep|dinh|chanh|tdm|thu)\b|"
        r"\bdat\s+(?:sach|trong|nen|tho\s*cu)\b|\bxem\s+dat\b",
        text,
        re.IGNORECASE,
    ))
    return house, land


def _property_text_conflict(l1: dict, l2: dict) -> bool:
    h1, d1 = _property_text_signals(_combined_text(l1))
    h2, d2 = _property_text_signals(_combined_text(l2))
    return bool((h1 and d2 and not h2) or (h2 and d1 and not h1))


def _tho_cu_m2(listing: dict) -> Optional[float]:
    field_value = listing.get("tho_cu_m2")
    if field_value not in (None, ""):
        try:
            parsed = float(str(field_value).replace(",", "."))
        except (TypeError, ValueError):
            parsed = None
        if parsed and parsed > 0:
            return parsed

    text = _ascii_fold(_combined_text(listing))
    area = listing.get("area_m2")
    if area and re.search(r"\b(?:tho\s*cu|tc)\s*full\b|\bfull\s*(?:tho\s*cu|tc)\b", text):
        return float(area)

    patterns = [
        r"\b(?:tho\s*cu|tho\s*san|tc)\s*([\d]+(?:[.,]\d+)?)\s*m?",
        r"([\d]+(?:[.,]\d+)?)\s*m(?:2)?\s*(?:tho\s*cu|tc)\b",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if not m:
            continue
        try:
            value = float(m.group(1).replace(",", "."))
        except ValueError:
            continue
        if 5 <= value <= 10000:
            return value
    return None


def _numeric(value) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    return number


def _area_conflict(l1: dict, l2: dict) -> bool:
    a1 = _numeric(l1.get("area_m2"))
    a2 = _numeric(l2.get("area_m2"))
    if a1 is None or a2 is None:
        return False
    return abs(a1 - a2) / max(a1, a2) > 0.15


def _close_dimension(a: Optional[float], b: Optional[float], *, abs_tol: float, rel_tol: float = 0.03) -> bool:
    a = _numeric(a)
    b = _numeric(b)
    if a is None or b is None:
        return False
    return abs(a - b) <= max(abs_tol, max(a, b) * rel_tol)


def _dimension_conflict(l1: dict, l2: dict) -> bool:
    f1 = _numeric(l1.get("frontage_m"))
    f2 = _numeric(l2.get("frontage_m"))
    d1 = _numeric(l1.get("depth_m"))
    d2 = _numeric(l2.get("depth_m"))
    if None in (f1, f2, d1, d2):
        return False

    same_orientation = (
        _close_dimension(f1, f2, abs_tol=0.35)
        and _close_dimension(d1, d2, abs_tol=1.0)
    )
    swapped_orientation = (
        _close_dimension(f1, d2, abs_tol=0.35)
        and _close_dimension(d1, f2, abs_tol=1.0)
    )
    return not (same_orientation or swapped_orientation)


def _lot_attribute_conflict(l1: dict, l2: dict) -> bool:
    if _area_conflict(l1, l2) or _dimension_conflict(l1, l2):
        return True

    tc1 = _tho_cu_m2(l1)
    tc2 = _tho_cu_m2(l2)
    if tc1 is not None and tc2 is not None:
        if abs(tc1 - tc2) > max(5.0, max(tc1, tc2) * 0.05):
            return True

    text1 = _combined_text(l1)
    text2 = _combined_text(l2)
    if _road_token_conflict(text1, text2) or _block_token_conflict(text1, text2):
        return True

    roads1 = _road_tokens(text1)
    roads2 = _road_tokens(text2)
    subdivisions1 = _tdc_phu_chanh_subdivision_tokens(text1)
    subdivisions2 = _tdc_phu_chanh_subdivision_tokens(text2)
    if subdivisions1 and subdivisions2 and not subdivisions1.intersection(subdivisions2):
        return True
    named1 = _named_location_tokens(text1)
    named2 = _named_location_tokens(text2)
    if named1 and named2 and not named1.intersection(named2) and not roads1.intersection(roads2):
        return True

    return False


def _same_tho_cu(l1: dict, l2: dict) -> bool:
    tc1 = _tho_cu_m2(l1)
    tc2 = _tho_cu_m2(l2)
    return bool(tc1 is not None and tc2 is not None and _near(tc1, tc2, 0.01))


def _same_source_id(l1: dict, l2: dict) -> bool:
    if l1.get("source") != l2.get("source"):
        return False
    sid1 = (l1.get("source_id") or "").strip()
    sid2 = (l2.get("source_id") or "").strip()
    return bool(sid1 and sid2 and sid1 == sid2)


def _same_required_segment(l1: dict, l2: dict) -> bool:
    pt1, pt2 = l1.get("property_type"), l2.get("property_type")
    w1 = (l1.get("ward") or "").strip()
    w2 = (l2.get("ward") or "").strip()
    same_or_compatible_type = pt1 == pt2
    return bool(
        pt1 and pt2 and same_or_compatible_type
        and w1 and w2 and w1 == w2
        and not _property_text_conflict(l1, l2)
    )


def _near(a: Optional[float], b: Optional[float], tol: float) -> bool:
    if a is None or b is None or a <= 0 or b <= 0:
        return False
    return abs(a - b) / max(a, b) <= tol


def _same_ward(l1: dict, l2: dict) -> bool:
    w1 = (l1.get("ward") or l1.get("area") or "").lower().strip()
    w2 = (l2.get("ward") or l2.get("area") or "").lower().strip()
    if not w1 or not w2:
        return True
    return w1 == w2


def _same_source(l1: dict, l2: dict, source: str) -> bool:
    return (l1.get("source") or "").lower() == source and (l2.get("source") or "").lower() == source


def _facebook_pair(l1: dict, l2: dict) -> bool:
    return _same_source(l1, l2, "facebook")


def _phone_value(listing: dict) -> str:
    phone = re.sub(r"\D", "", listing.get("contact_phone") or "")
    if len(phone) >= 9:
        return phone
    match = re.search(
        r"(?<!\d)(0[3-9](?:[\s.\-]*\d){8})(?!\d)",
        _combined_text(listing),
    )
    return re.sub(r"\D", "", match.group(1)) if match else ""


def _same_phone(l1: dict, l2: dict) -> bool:
    p1 = _phone_value(l1)
    p2 = _phone_value(l2)
    return bool(len(p1) >= 9 and len(p2) >= 9 and p1[-9:] == p2[-9:])


def _house_price_change_lacks_identity(l1: dict, l2: dict) -> bool:
    return bool(
        l1.get("property_type") == "nha_dat"
        and l2.get("property_type") == "nha_dat"
        and not _same_price_for_dedup(l1.get("price_ty"), l2.get("price_ty"))
        and not _same_phone(l1, l2)
        and _text_similarity(_combined_text(l1), _combined_text(l2), minimum=0.72) < 0.72
    )


def _different_days(l1: dict, l2: dict) -> bool:
    d1 = (l1.get("posted_at") or l1.get("crawled_at") or "")[:10]
    d2 = (l2.get("posted_at") or l2.get("crawled_at") or "")[:10]
    if not d1 or not d2:
        return True
    return d1 != d2


def _location_signal(l1: dict, l2: dict) -> bool:
    text1 = _combined_text(l1)
    text2 = _combined_text(l2)
    if _road_token_conflict(text1, text2):
        return False

    roads1 = _road_tokens(text1)
    roads2 = _road_tokens(text2)
    named1 = _named_location_tokens(text1)
    named2 = _named_location_tokens(text2)
    location1 = roads1 | named1
    location2 = roads2 | named2
    if location1 or location2:
        if not location1.intersection(location2):
            return False
        blocks1 = _block_tokens(text1)
        blocks2 = _block_tokens(text2)
        if blocks1 and blocks2:
            return bool(blocks1.intersection(blocks2))
        return True

    words1 = _location_words(text1)
    words2 = _location_words(text2)
    shared_words = words1.intersection(words2)
    if len(shared_words) >= 3:
        return True

    desc1 = l1.get("description") or text1
    desc2 = l2.get("description") or text2
    return (
        _text_similarity(text1, text2, minimum=0.80) >= 0.80
        or _text_similarity(desc1, desc2, minimum=0.80) >= 0.80
    )


def _same_price_house_with_rounded_area(l1: dict, l2: dict) -> bool:
    """Match a rounded area only when the two ads independently identify the location."""
    if l1.get("property_type") != "nha_dat" or not _near(l1.get("price_ty"), l2.get("price_ty"), 0.0):
        return False

    area1 = _numeric(l1.get("area_m2"))
    area2 = _numeric(l2.get("area_m2"))
    if area1 is None or area2 is None or area1 == area2:
        return False
    exact_area, rounded_area = sorted((area1, area2))
    if rounded_area < 500 or rounded_area % 50 or not _near(exact_area, rounded_area, 0.05):
        return False
    if not _same_phone(l1, l2) or not _same_tho_cu(l1, l2):
        return False

    text1, text2 = _combined_text(l1), _combined_text(l2)
    if not _road_tokens(text1) & _road_tokens(text2):
        return False
    if not _named_location_tokens(text1) & _named_location_tokens(text2):
        return False
    exact_text, rounded_text = (text1, text2) if area1 < area2 else (text2, text1)
    if declared_total_area(exact_text) != exact_area or declared_total_area(rounded_text) is not None:
        return False
    return any(
        parse_area_number(match.group(1)) == rounded_area
        for match in _APPROXIMATE_AREA_PAT.finditer(_ascii_fold(rounded_text))
    )


def _has_reliable_lot_signature(l1: dict, l2: dict, *, allow_facebook_same_price: bool = False) -> bool:
    """Strong evidence that reposts are the same lot, not just the same broker template."""
    if _same_source_id(l1, l2):
        return True

    if not _facebook_pair(l1, l2):
        return False

    if not _same_required_segment(l1, l2):
        return False

    if _lot_attribute_conflict(l1, l2):
        return False

    if _house_price_change_lacks_identity(l1, l2):
        return False

    if _strong_numeric_lot_signature(l1, l2):
        return True

    if allow_facebook_same_price and _same_price_house_with_rounded_area(l1, l2):
        return True

    area_match = _near(l1.get("area_m2"), l2.get("area_m2"), 0.01)
    if _same_phone(l1, l2) and area_match and _same_tho_cu(l1, l2):
        return True

    has_location = _location_signal(l1, l2)
    if not has_location:
        return False

    front_depth_match = (
        _near(l1.get("frontage_m"), l2.get("frontage_m"), 0.0)
        and _near(l1.get("depth_m"), l2.get("depth_m"), 0.0)
    )
    if front_depth_match:
        return True

    text_sim = _text_similarity(_combined_text(l1), _combined_text(l2), minimum=0.70)

    if (
        area_match
        and _near(l1.get("frontage_m"), l2.get("frontage_m"), 0.0)
        and _same_tho_cu(l1, l2)
        and text_sim >= 0.80
    ):
        return True

    if _same_phone(l1, l2) and (area_match or text_sim >= 0.70):
        return True

    if area_match:
        if text_sim >= 0.88:
            return True
        if allow_facebook_same_price and _same_source(l1, l2, "facebook"):
            return True

    if has_location and text_sim >= 0.88:
        return True

    return (
        allow_facebook_same_price
        and area_match
        and _same_source(l1, l2, "facebook")
        and has_location
    )


def _drop_pct(older: dict, newer: dict) -> Optional[float]:
    """Calculate price drop % from older (higher) to newer (lower) listing."""
    older_price = older.get("price_ty") or 0
    newer_price = newer.get("price_ty") or 0
    if older_price > 0 and newer_price > 0:
        if newer_price < older_price * 0.99:
            return round((older_price - newer_price) / older_price * 100, 2)
        return None

    older_ppm2 = older.get("price_per_m2") or 0
    newer_ppm2 = newer.get("price_per_m2") or 0
    if older_ppm2 > 0 and newer_ppm2 > 0 and newer_ppm2 < older_ppm2 * 0.99:
        return round((older_ppm2 - newer_ppm2) / older_ppm2 * 100, 2)

    return None


def _is_suspicious_bait(older: dict, newer: dict) -> bool:
    drop_pct = _drop_pct(older, newer)
    return bool(drop_pct is not None and drop_pct > 40.0)


def _is_reliable_price_drop(older: dict, newer: dict) -> bool:
    older_time = older.get("posted_at") or older.get("crawled_at") or ""
    newer_time = newer.get("posted_at") or newer.get("crawled_at") or ""
    drop_pct = _drop_pct(older, newer)

    return bool(
        drop_pct is not None
        and drop_pct <= 40.0
        and newer_time >= older_time
        and _has_reliable_lot_signature(older, newer)
    )


def _is_same_lot_repost(l1: dict, l2: dict) -> bool:
    if not _facebook_pair(l1, l2):
        return False

    same_price = _same_price_for_dedup(l1.get("price_ty"), l2.get("price_ty"))
    allow_facebook_same_price = same_price
    return _has_reliable_lot_signature(
        l1, l2, allow_facebook_same_price=allow_facebook_same_price
    )


def _same_price_for_dedup(a: Optional[float], b: Optional[float]) -> bool:
    if a is None or b is None or a <= 0 or b <= 0:
        return False
    return abs(float(a) - float(b)) / max(float(a), float(b)) <= 0.005


def _same_price_level(l1: dict, l2: dict, tol: float = 0.10) -> bool:
    p1 = _numeric(l1.get("price_ty"))
    p2 = _numeric(l2.get("price_ty"))
    if p1 is not None and p2 is not None and abs(p1 - p2) / max(p1, p2) <= tol:
        return True

    ppm1 = _numeric(l1.get("price_per_m2"))
    ppm2 = _numeric(l2.get("price_per_m2"))
    return bool(ppm1 is not None and ppm2 is not None and abs(ppm1 - ppm2) / max(ppm1, ppm2) <= tol)


def _strong_numeric_lot_signature(l1: dict, l2: dict) -> bool:
    text1 = _combined_text(l1)
    text2 = _combined_text(l2)
    blocks1 = _block_tokens(text1)
    blocks2 = _block_tokens(text2)
    a1 = _numeric(l1.get("area_m2"))
    a2 = _numeric(l2.get("area_m2"))
    area_match = bool(a1 is not None and a2 is not None and abs(a1 - a2) / max(a1, a2) <= 0.02)
    front_depth_match = (
        _near(l1.get("frontage_m"), l2.get("frontage_m"), 0.0)
        and _near(l1.get("depth_m"), l2.get("depth_m"), 0.0)
    )
    same_tc = _same_tho_cu(l1, l2)
    same_price = _same_price_level(l1, l2)
    road_match = bool(_road_tokens(text1).intersection(_road_tokens(text2)))
    named_location_match = bool(
        _named_location_tokens(text1).intersection(_named_location_tokens(text2))
    )
    block_match = bool(blocks1.intersection(blocks2))
    has_specific_location_match = road_match or named_location_match or block_match
    small_facebook_land_without_location = (
        (l1.get("source") or "").lower() == "facebook"
        and (l2.get("source") or "").lower() == "facebook"
        and (l1.get("property_type") or "") == "dat_nen"
        and (l2.get("property_type") or "") == "dat_nen"
        and max(a1 or 0, a2 or 0) < 500
        and not has_specific_location_match
    )
    medium_land_same_road = (
        (l1.get("source") or "").lower() == "facebook"
        and (l2.get("source") or "").lower() == "facebook"
        and (l1.get("property_type") or "") == "dat_nen"
        and (l2.get("property_type") or "") == "dat_nen"
        and max(a1 or 0, a2 or 0) >= 500
        and area_match
        and road_match
        and _near(l1.get("frontage_m"), l2.get("frontage_m"), 0.0)
        and _near(l1.get("depth_m"), l2.get("depth_m"), 1.0)
        and same_tc
        and same_price
    )

    if (
        front_depth_match
        and (area_match or same_tc)
        and same_price
        and not small_facebook_land_without_location
    ):
        return True
    if medium_land_same_road:
        return True
    if area_match and same_tc and same_price and max(a1 or 0, a2 or 0) >= 600:
        return True
    return False


def _candidate_keys(listing: dict) -> set[tuple]:
    ward = (listing.get("ward") or "").strip()
    prop_type = listing.get("property_type") or ""
    base = (ward, prop_type)
    keys = set()

    source = listing.get("source") or ""
    source_id = (listing.get("source_id") or "").strip()
    if source and source_id:
        # source_id is the source-level identity; classification can change between crawls.
        keys.add(("source_id", source, source_id))
        keys.add(base + ("source_id", source, source_id))
    content_hash = (listing.get("content_hash") or "").strip()
    if source and content_hash:
        keys.add(base + ("content_hash", source, content_hash))

    if source.lower() != "facebook":
        return keys

    text = _combined_text(listing)
    for token in _road_tokens(text):
        keys.add(base + ("road", token))

    area = listing.get("area_m2")
    if area and area > 0:
        keys.add(base + ("area", round(float(area), 1)))
        if ward and prop_type == "dat_nen" and float(area) >= 300:
            keys.add(("facebook_land_area", ward, int(round(float(area) / 10.0))))
        phone = _phone_value(listing)
        if phone and float(area) >= 300:
            area_bucket = int(round(float(area) / 10.0))
            keys.add(base + ("phone_large_area", phone[-9:], area_bucket))
            if ward and prop_type == "dat_nen":
                keys.add((ward, "dat_land", "phone_large_area", phone[-9:], area_bucket))

    frontage = listing.get("frontage_m")
    depth = listing.get("depth_m")
    if frontage and depth and frontage > 0 and depth > 0:
        keys.add(base + ("dims", round(float(frontage), 2), round(float(depth), 2)))

    stripped = _strip_noise(text)
    if len(stripped) >= 40:
        keys.add(base + ("text", " ".join(stripped.split()[:12])))

    return keys


def _repost_score(l1: dict, l2: dict) -> int:
    if not _different_days(l1, l2):
        return 0

    pt1, pt2 = l1.get("property_type"), l2.get("property_type")
    if pt1 and pt2 and pt1 != pt2:
        return 0

    if not _same_ward(l1, l2):
        return 0

    if _property_text_conflict(l1, l2) or _lot_attribute_conflict(l1, l2):
        return 0

    front_match = _near(l1.get("frontage_m"), l2.get("frontage_m"), 0.0)
    depth_match = _near(l1.get("depth_m"), l2.get("depth_m"), 0.0)
    area_match = _near(l1.get("area_m2"), l2.get("area_m2"), 0.0)

    score = 0
    if front_match:
        score += 4
    if depth_match:
        score += 3
    if area_match:
        score += 2

    if not _location_signal(l1, l2):
        return 0

    minimum = 0.30 if front_match and depth_match else 0.70 if area_match else 0.85
    sim = _text_similarity(l1.get("description"), l2.get("description"), minimum=minimum)
    if sim >= 0.85:
        score += 6
    elif sim >= 0.70:
        score += 4
    elif sim >= 0.50:
        score += 2
    elif sim >= 0.30:
        score += 1

    if front_match and depth_match:
        return score if sim >= 0.30 else 0
    if area_match:
        return score if sim >= 0.70 else 0
    if sim >= 0.85:
        return score
    return 0


def _is_duplicate(l1: dict, l2: dict) -> bool:
    if _same_source_id(l1, l2):
        return True
    if not _facebook_pair(l1, l2):
        return False
    if _house_price_change_lacks_identity(l1, l2):
        return False
    if _same_price_for_dedup(l1.get("price_ty"), l2.get("price_ty")) and not _same_source(l1, l2, "facebook"):
        return False
    if _is_same_lot_repost(l1, l2):
        return True
    return _repost_score(l1, l2) >= SCORE_THRESHOLD


def _canonical_compatible_duplicate(candidate: dict, canonical: dict) -> bool:
    """Keep transitive repost clusters from hiding rows that do not match canonical."""
    if _is_duplicate(candidate, canonical):
        return True
    return bool(
        _is_reliable_price_drop(candidate, canonical)
        or _is_reliable_price_drop(canonical, candidate)
    )


def _listing_date_key(row: dict) -> str:
    return row.get("posted_at") or row.get("crawled_at") or ""


def _ambiguous_group_members(indices: Iterable[int], listings: Sequence[dict]) -> set[int]:
    """Find Facebook listings that directly match two incompatible listings."""
    members = [idx for idx in indices if (listings[idx].get("source") or "").lower() == "facebook"]
    if len(members) < 3:
        return set()

    conflicts: dict[int, set[int]] = {}
    for left, right in combinations(members, 2):
        first, second = listings[left], listings[right]
        if _same_source_id(first, second):
            continue
        first_type = first.get("property_type")
        second_type = second.get("property_type")
        if (
            (first_type and second_type and first_type != second_type)
            or not _same_ward(first, second)
            or _property_text_conflict(first, second)
            or _lot_attribute_conflict(first, second)
        ):
            conflicts.setdefault(left, set()).add(right)
            conflicts.setdefault(right, set()).add(left)

    ambiguous = set()
    for idx in members:
        compatible = set()
        blocked = conflicts.get(idx, set())
        for neighbor, incompatible in conflicts.items():
            if neighbor == idx or neighbor in blocked:
                continue
            if not _canonical_compatible_duplicate(listings[neighbor], listings[idx]):
                continue
            if incompatible & compatible:
                ambiguous.add(idx)
                break
            compatible.add(neighbor)
    return ambiguous


def _split_canonical_compatible_groups(
    group_indices: Iterable[int],
    listings: Sequence[dict],
    *,
    preferred_canonical: int | None = None,
    ambiguous: set[int] | None = None,
) -> list[list[int]]:
    """Split a repost group before any listing can hide conflicting alternatives."""
    remaining = set(group_indices)
    if ambiguous is None:
        ambiguous = _ambiguous_group_members(remaining, listings)
    compatible_groups: list[list[int]] = []
    while remaining:
        canonical_idx = (
            preferred_canonical
            if preferred_canonical in remaining
            else max(remaining, key=lambda i: _listing_date_key(listings[i]))
        )
        canonical = listings[canonical_idx]
        compatible_indices = [canonical_idx]

        for idx in sorted(remaining):
            if idx == canonical_idx:
                continue
            if idx in ambiguous or canonical_idx in ambiguous:
                compatible = _same_source_id(listings[idx], canonical)
            else:
                compatible = _canonical_compatible_duplicate(listings[idx], canonical)
            if compatible:
                compatible_indices.append(idx)

        for idx in compatible_indices:
            remaining.discard(idx)

        if len(compatible_indices) >= 2:
            compatible_groups.append(compatible_indices)

    return compatible_groups


def _reconciled_duplicate_targets(rows: Sequence[dict]) -> dict[int, int]:
    """Return the current duplicate targets after rechecking one stale cluster."""
    if len(rows) < 2:
        return {}

    targets: dict[int, int] = {}
    canonical_indices = [
        idx for idx, row in enumerate(rows)
        if row.get("duplicate_of_id") is None
    ]
    canonical_idx = (
        canonical_indices[0]
        if len(canonical_indices) == 1
        else max(range(len(rows)), key=lambda i: _listing_date_key(rows[i]))
    )
    indices = range(len(rows))
    ambiguous = _ambiguous_group_members(indices, rows)
    if ambiguous:
        groups = _split_canonical_compatible_groups(
            indices, rows, preferred_canonical=canonical_idx, ambiguous=ambiguous,
        )
        return {
            int(rows[idx]["id"]): int(rows[group[0]]["id"])
            for group in groups
            for idx in group[1:]
        }

    canonical = rows[canonical_idx]
    canonical_id = int(canonical["id"])
    location_groups: dict[tuple[tuple[str, ...], tuple[str, ...]], list[int]] = {}
    for idx, row in enumerate(rows):
        text = _combined_text(row)
        location_key = (
            tuple(sorted(_road_tokens(text))),
            tuple(sorted(_tdc_phu_chanh_subdivision_tokens(text))),
        )
        if any(location_key):
            location_groups.setdefault(location_key, []).append(idx)

    if len(location_groups) >= 2:
        for group_indices in location_groups.values():
            group_canonical_idx = (
                canonical_idx
                if canonical_idx in group_indices
                else max(group_indices, key=lambda i: _listing_date_key(rows[i]))
            )
            group_canonical = rows[group_canonical_idx]
            group_canonical_id = int(group_canonical["id"])
            for idx in group_indices:
                if idx == group_canonical_idx:
                    continue
                if _canonical_compatible_duplicate(rows[idx], group_canonical):
                    targets[int(rows[idx]["id"])] = group_canonical_id
        return targets

    for idx, row in enumerate(rows):
        if idx == canonical_idx:
            continue
        if _canonical_compatible_duplicate(row, canonical):
            targets[int(row["id"])] = canonical_id
    return targets


def _has_value(value) -> bool:
    return value not in (None, "", 0, 0.0)


def _row_date(row: dict):
    value = (row.get("posted_at") or row.get("crawled_at") or "")[:10]
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _nearest_field_value(rows: list[dict], target_idx: int, field: str):
    target_dt = _row_date(rows[target_idx])
    candidates = []
    for idx, row in enumerate(rows):
        if idx == target_idx or not _has_value(row.get(field)):
            continue
        row_dt = _row_date(row)
        if target_dt and row_dt:
            distance = abs((target_dt - row_dt).days)
        else:
            distance = abs(target_idx - idx)
        newer_bias = -(row_dt.timestamp() if row_dt else 0)
        candidates.append((distance, newer_bias, idx, row.get(field)))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][3]


def _inherit_missing_group_values(rows: list[dict]) -> list[dict]:
    hydrated = [dict(row) for row in rows]
    for idx, row in enumerate(hydrated):
        if not _has_value(row.get("area_m2")):
            inherited_area = _nearest_field_value(hydrated, idx, "area_m2")
            if _has_value(inherited_area):
                row["area_m2"] = inherited_area

        if not _has_value(row.get("price_per_m2")) and _has_value(row.get("price_ty")) and _has_value(row.get("area_m2")):
            row["price_per_m2"] = round(float(row["price_ty"]) * 1000 / float(row["area_m2"]), 2)

    return hydrated


def _reconcile_price_first_from_history(conn: Any) -> None:
    """Recover first asking price from the earliest same-URL history snapshot."""
    conn.execute("""
        WITH first_history AS (
            SELECT DISTINCT ON (listing_id)
                   ph.listing_id,
                   ph.price_ty AS first_price
            FROM price_history ph
            JOIN listings l ON l.id = ph.listing_id
            WHERE ph.price_ty IS NOT NULL
              AND ph.price_ty > 0
              AND COALESCE(l.extraction_quality_flags, '') NOT ILIKE '%ambiguous_price_text%'
            ORDER BY ph.listing_id, ph.recorded_at ASC, ph.id ASC
        )
        UPDATE listings l
        SET price_first_ty = fh.first_price
        FROM first_history fh
        WHERE l.id = fh.listing_id
          AND COALESCE(l.probably_sold,0) = 0
          AND fh.first_price IS NOT NULL
          AND fh.first_price > 0
          AND (
                l.price_first_ty IS NULL
             OR ABS(l.price_first_ty - fh.first_price) > 0.000001
          )
    """)
    conn.execute("""
        UPDATE listings
        SET price_dropped = CASE
                WHEN price_first_ty IS NOT NULL
                 AND price_ty IS NOT NULL
                 AND price_ty < price_first_ty * 0.99
                 AND price_ty >= price_first_ty * 0.60
                THEN 1 ELSE 0 END,
            price_drop_pct = CASE
                WHEN price_first_ty IS NOT NULL
                 AND price_ty IS NOT NULL
                 AND price_ty < price_first_ty * 0.99
                 AND price_ty >= price_first_ty * 0.60
                THEN ROUND(((price_first_ty - price_ty) / price_first_ty * 100)::numeric, 2)
                ELSE NULL END,
            suspicious_bait = CASE
                WHEN price_first_ty IS NOT NULL
                 AND price_ty IS NOT NULL
                 AND price_ty < price_first_ty * 0.60
                THEN 1 ELSE 0 END
        WHERE probably_sold = 0
    """)


def _write_duplicate_targets(conn: Any, targets: dict[int, int]) -> None:
    conn.execute(
        """
        WITH desired AS (
            SELECT l.id, t.target_id
            FROM listings l
            LEFT JOIN unnest(?::bigint[], ?::bigint[]) AS t(listing_id, target_id)
              ON t.listing_id = l.id
        )
        UPDATE listings l
        SET possibly_duplicate = CASE WHEN d.target_id IS NULL THEN 0 ELSE 1 END,
            duplicate_of_id = d.target_id
        FROM desired d
        WHERE l.id = d.id
          AND (l.possibly_duplicate, l.duplicate_of_id) IS DISTINCT FROM
              (CASE WHEN d.target_id IS NULL THEN 0 ELSE 1 END, d.target_id)
        """,
        (list(targets), list(targets.values())),
    )


@lru_cache(maxsize=1)
def _match_cache_version() -> str:
    source = Path(__file__)
    return hashlib.sha256(
        source.read_bytes() + source.with_name("extraction_integrity.py").read_bytes() + sys.version.encode()
    ).hexdigest()


def _read_match_cache(path: Path) -> tuple[dict, list]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload["version"] == _match_cache_version():
            signatures, matches = payload["signatures"], payload["matches"]
            if isinstance(signatures, dict) and isinstance(matches, list) and all(
                isinstance(edge, list) and len(edge) == 2 and all(type(value) is int for value in edge)
                for edge in matches
            ):
                return signatures, matches
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("Ignoring unreadable dedup match cache")
    return {}, []


def _write_match_cache(path: Path, signatures: dict, matches: list) -> None:
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            json.dump(
                {"version": _match_cache_version(), "signatures": signatures, "matches": matches},
                output,
                separators=(",", ":"),
            )
        temporary.replace(path)
    except OSError:
        logger.warning("Could not save dedup match cache; a later run can rebuild it")
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove temporary dedup match cache")


def _duplicate_components(listings: list[dict], cache_path: Path | None) -> list[list[int]]:
    """Reuse pair decisions for unchanged rows, then rebuild connected groups."""
    parent = list(range(len(listings)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left, right):
        left, right = find(left), find(right)
        if left != right:
            parent[left] = right

    changed = set(range(len(listings)))
    signatures = {}
    matches = []
    if cache_path is not None:
        old_signatures, old_matches = _read_match_cache(cache_path)
        indices_by_id = {}
        timestamp_ranks = defaultdict(int)
        for index, listing in enumerate(listings):
            listing_id = listing["id"]
            indices_by_id[listing_id] = index
            timestamp = listing.get("crawled_at")
            # The similarity ratio can depend on pair order for equal crawl timestamps.
            rank = timestamp_ranks[timestamp]
            timestamp_ranks[timestamp] += 1
            encoded = json.dumps((rank, listing), ensure_ascii=False, default=str, separators=(",", ":"))
            signature = hashlib.blake2b(encoded.encode("utf-8"), digest_size=20).hexdigest()
            signatures[str(listing_id)] = signature
            if old_signatures.get(str(listing_id)) == signature:
                changed.discard(index)

        for left_id, right_id in old_matches:
            left, right = indices_by_id.get(left_id), indices_by_id.get(right_id)
            if left is not None and right is not None and left not in changed and right not in changed:
                union(left, right)
                matches.append((left_id, right_id))

    if changed:
        keys_by_row = [_candidate_keys(listing) for listing in listings]
        affected_keys = set()
        for index in changed:
            affected_keys.update(keys_by_row[index])
        buckets = defaultdict(list)
        for index, keys in enumerate(keys_by_row):
            for key in keys & affected_keys:
                buckets[key].append(index)

        for index in sorted(changed):
            neighbors = set()
            for key in keys_by_row[index]:
                neighbors.update(buckets[key])
            for neighbor in sorted(neighbors):
                if neighbor == index or (neighbor < index and neighbor in changed):
                    continue
                left, right = sorted((index, neighbor))
                if _is_duplicate(listings[left], listings[right]):
                    union(left, right)
                    if cache_path is not None:
                        matches.append((listings[left]["id"], listings[right]["id"]))

    if cache_path is not None:
        if changed or len(signatures) != len(old_signatures):
            _write_match_cache(cache_path, signatures, matches)
        logger.info("Dedup candidates: %s/%s rows rechecked", len(changed), len(listings))

    groups = defaultdict(list)
    for index in range(len(listings)):
        groups[find(index)].append(index)
    return [group for group in groups.values() if len(group) >= 2]


def flag_duplicates_in_db(conn: Any, *, match_cache: Path | None = None) -> dict:
    """Flag duplicate reposts and reliable repost price drops."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('radar-dedup-groups'))")
    tracked_fields = "id, duplicate_of_id, possibly_duplicate, price_dropped, price_drop_pct, price_first_ty, suspicious_bait, area_m2, price_per_m2"
    previous_rows = {row["id"]: tuple(row) for row in conn.execute(f"SELECT {tracked_fields} FROM listings").fetchall()}
    existing_cols = {
        r["column_name"]
        for r in conn.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema='public' AND table_name='listings'
            """
        ).fetchall()
    }
    if "suspicious_bait" not in existing_cols:
        conn.execute("ALTER TABLE listings ADD COLUMN suspicious_bait INTEGER DEFAULT 0")

    _reconcile_price_first_from_history(conn)

    conn.execute("""
        UPDATE listings
        SET price_dropped = 0,
            price_drop_pct = NULL,
            price_first_ty = price_ty,
            suspicious_bait = 0
        WHERE duplicate_of_id IS NOT NULL
          AND (price_dropped = 1 OR suspicious_bait = 1)
          AND source <> 'guland'
    """)

    try:
        has_road_name = bool(conn.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='listings'
              AND column_name='road_name'
            """
        ).fetchone())
    except Exception:
        has_road_name = False
    road_name_select = "road_name" if has_road_name else "NULL AS road_name"

    rows = conn.execute(f"""
        SELECT id, source, source_id, url, title, area, ward,
               property_type, area_m2, price_ty, price_per_m2, crawled_at, posted_at,
               frontage_m, depth_m, tho_cu_m2, {road_name_select}, contact_phone,
               has_so, description, content_hash
        FROM listings
        WHERE probably_sold = 0
        ORDER BY crawled_at ASC
    """).fetchall()

    listings = [dict(r) for r in rows]
    n = len(listings)
    dup_groups = _duplicate_components(listings, match_cache)
    targets: dict[int, int] = {}
    price_drops_detected = 0
    inherited_fields = 0
    final_dup_groups = 0

    for group_indices in dup_groups:
        for compatible_indices in _split_canonical_compatible_groups(group_indices, listings):
            canonical_idx = max(compatible_indices, key=lambda i: _listing_date_key(listings[i]))
            canonical = listings[canonical_idx]

            final_dup_groups += 1
            hydrated_rows = _inherit_missing_group_values([listings[i] for i in compatible_indices])
            for idx, hydrated in zip(compatible_indices, hydrated_rows):
                original = listings[idx]
                updates = {}
                for field in ("area_m2", "price_per_m2"):
                    if not _has_value(original.get(field)) and _has_value(hydrated.get(field)):
                        updates[field] = hydrated[field]
                        original[field] = hydrated[field]
                if updates:
                    conn.execute(
                        """
                        UPDATE listings SET
                            area_m2 = CASE WHEN area_m2 IS NULL OR area_m2 = 0 THEN ? ELSE area_m2 END,
                            price_per_m2 = CASE WHEN price_per_m2 IS NULL OR price_per_m2 = 0 THEN ? ELSE price_per_m2 END
                        WHERE id = ?
                        """,
                        (
                            updates.get("area_m2"),
                            updates.get("price_per_m2"),
                            original["id"],
                        ),
                    )
                    inherited_fields += len(updates)

            canonical_id = canonical["id"]
            canonical_price = canonical.get("price_ty")

            # Find the oldest compatible listing to determine original price.
            oldest_idx = min(
                compatible_indices,
                key=lambda i: _listing_date_key(listings[i]),
            )
            oldest = listings[oldest_idx]
            oldest_price = oldest.get("price_ty")

            for idx in compatible_indices:
                if idx == canonical_idx:
                    continue

                targets[listings[idx]["id"]] = canonical_id

            # Check price drop: compare oldest vs canonical (newest)
            if _is_suspicious_bait(oldest, canonical) and _has_reliable_lot_signature(oldest, canonical):
                conn.execute("""
                    UPDATE listings SET
                        price_dropped   = 0,
                        price_drop_pct  = NULL,
                        price_first_ty  = ?,
                        suspicious_bait = 1
                    WHERE id = ?
                """, (oldest_price, canonical_id))
                logger.info(
                    f"Suspicious bait via repost: listing_id={canonical_id} "
                    f"oldest_price={oldest_price} canonical_price={canonical_price}"
                )
            elif _is_reliable_price_drop(oldest, canonical):
                drop_pct = _drop_pct(oldest, canonical)
                conn.execute("""
                    UPDATE listings SET
                        price_dropped  = 1,
                        price_drop_pct = ?,
                        price_first_ty = ?,
                        suspicious_bait = 0
                    WHERE id = ?
                """, (drop_pct, oldest_price, canonical_id))
                price_drops_detected += 1
                logger.info(
                    f"Price drop via repost: listing_id={canonical_id} "
                    f"{oldest_price}->{canonical_price}ty (-{drop_pct}%)"
                )

    from services.guland_lot_prices import build_guland_duplicate_targets

    previous_guland_groups = {
        row["id"]: row["duplicate_of_id"]
        for row in conn.execute("""
            SELECT child.id, child.duplicate_of_id FROM listings child
            JOIN listings parent ON parent.id=child.duplicate_of_id
            WHERE child.source='guland' AND parent.source='guland'
              AND child.source_id IS DISTINCT FROM parent.source_id
        """).fetchall()
    }
    guland_targets = build_guland_duplicate_targets(
        conn, excluded_ids=set(targets) | set(targets.values()),
    )
    targets.update(guland_targets)
    _write_duplicate_targets(conn, targets)
    _apply_dedup_overrides(conn)
    guland_changed_ids = set()
    for row in conn.execute("""
        SELECT id, duplicate_of_id FROM listings WHERE id=ANY(?)
    """, (list(previous_guland_groups.keys() | guland_targets.keys()),)).fetchall():
        old_parent = previous_guland_groups.get(row["id"])
        if old_parent != row["duplicate_of_id"]:
            guland_changed_ids.update((row["id"], old_parent, row["duplicate_of_id"]))
    flagged = len(targets)
    changed_ids = set()
    for row in conn.execute(f"SELECT {tracked_fields} FROM listings").fetchall():
        previous = previous_rows.get(row["id"])
        if previous != tuple(row):
            changed_ids.update((row["id"], row["duplicate_of_id"]))
            if previous:
                changed_ids.add(previous[1])

    stats = {
        "total": n,
        "dup_groups": final_dup_groups,
        "flagged": flagged,
        "unique_lots": n - flagged,
        "price_drops": price_drops_detected,
        "inherited_fields": inherited_fields,
        "guland_changed_ids": sorted(guland_changed_ids - {None}),
        "changed_ids": sorted(changed_ids - {None}),
    }
    logger.info(
        f"Dedup: {n} listings -> {len(dup_groups)} groups -> "
        f"{flagged} flagged -> {n - flagged} unique lots -> "
        f"{price_drops_detected} price drops detected -> "
        f"{inherited_fields} missing fields inherited"
    )
    return stats


def _resolve_duplicate_targets(parent_by_id: dict[int, int]) -> dict[int, int]:
    resolved: dict[int, int] = {}
    for listing_id in parent_by_id:
        path = []
        positions = {}
        target_id = listing_id
        while target_id in parent_by_id and target_id not in resolved:
            if target_id in positions:
                target_id = min(path[positions[target_id]:])
                break
            positions[target_id] = len(path)
            path.append(target_id)
            target_id = parent_by_id[target_id]
        root = resolved.get(target_id, target_id)
        resolved.update((member, root) for member in path)
    return {member: root for member, root in resolved.items() if member != root}


def _flatten_duplicate_chains(conn: Any) -> set[int]:
    rows = conn.execute(
        "SELECT id, duplicate_of_id FROM listings WHERE duplicate_of_id IS NOT NULL"
    ).fetchall()
    changed_ids: set[int] = set()
    parent_by_id = {
        int(row["id"]): int(row["duplicate_of_id"])
        for row in rows
        if row["duplicate_of_id"] is not None
    }
    resolved = _resolve_duplicate_targets(parent_by_id)
    for listing_id in parent_by_id:
        target_id = resolved.get(listing_id)
        if target_id == parent_by_id[listing_id]:
            continue
        conn.execute(
            "UPDATE listings SET duplicate_of_id=?, possibly_duplicate=? WHERE id=?",
            (target_id, int(target_id is not None), listing_id),
        )
        changed_ids.add(listing_id)
    return changed_ids


def reconcile_existing_facebook_duplicate_clusters(
    conn: Any,
    *,
    apply: bool = False,
    max_clusters: int | None = None,
    cluster_ids: Iterable[int] | None = None,
) -> dict:
    """Split stale Facebook clusters without creating any new cross-cluster merges."""
    flattened_ids = _flatten_duplicate_chains(conn) if apply else set()

    try:
        has_road_name = bool(conn.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='listings'
              AND column_name='road_name'
            """
        ).fetchone())
    except Exception:
        has_road_name = False
    road_name_select = "l.road_name" if has_road_name else "NULL AS road_name"

    params: tuple[int, ...] = ()
    root_filter_sql = ""
    if cluster_ids is not None:
        unique_cluster_ids = tuple(sorted({int(value) for value in cluster_ids if value}))
        if not unique_cluster_ids:
            return {
                "clusters_scanned": 0,
                "clusters_changed": 0,
                "rows_split": 0,
                "rows_reassigned": 0,
                "rows_merged": 0,
                "changed_ids": sorted(flattened_ids),
            }
        root_filter_sql = f"AND duplicate_of_id IN ({','.join('?' for _ in unique_cluster_ids)})"
        params = unique_cluster_ids

    limit_sql = ""
    if max_clusters is not None:
        limit_sql = "LIMIT ?"
        params += (max(1, int(max_clusters)),)

    rows = conn.execute(f"""
        WITH duplicate_roots AS (
            SELECT DISTINCT duplicate_of_id AS id
            FROM listings
            WHERE source='facebook'
              AND duplicate_of_id IS NOT NULL
              AND COALESCE(probably_sold,0)=0
              {root_filter_sql}
            ORDER BY duplicate_of_id
            {limit_sql}
        )
        SELECT l.id, l.source, l.source_id, l.url, l.title, l.area, l.ward,
               l.property_type, l.area_m2, l.price_ty, l.price_per_m2,
               l.crawled_at, l.posted_at, l.frontage_m, l.depth_m, l.tho_cu_m2,
               {road_name_select}, l.contact_phone, l.has_so, l.description,
               l.content_hash, l.possibly_duplicate, l.duplicate_of_id,
               roots.id AS cluster_id
        FROM listings l
        JOIN duplicate_roots roots
          ON roots.id=COALESCE(l.duplicate_of_id, l.id)
        WHERE l.source='facebook'
          AND COALESCE(l.probably_sold,0)=0
        ORDER BY roots.id, l.crawled_at ASC, l.id ASC
    """, params).fetchall()

    from collections import defaultdict

    clusters: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        clusters[int(row["cluster_id"])].append(dict(row))

    changed_ids: set[int] = set(flattened_ids)
    clusters_changed = 0
    rows_split = 0
    rows_reassigned = 0
    rows_merged = 0
    for cluster_rows in clusters.values():
        targets = _reconciled_duplicate_targets(cluster_rows)
        changed_cluster = False
        for row in cluster_rows:
            listing_id = int(row["id"])
            current_target = (
                int(row["duplicate_of_id"])
                if row["duplicate_of_id"] is not None
                else None
            )
            target = targets.get(listing_id)
            expected_duplicate = 1 if target is not None else 0
            if current_target == target and int(bool(row["possibly_duplicate"])) == expected_duplicate:
                continue

            changed_cluster = True
            changed_ids.add(listing_id)
            if current_target is not None:
                changed_ids.add(current_target)
            if target is not None:
                changed_ids.add(target)
            if current_target is not None and target is None:
                rows_split += 1
            elif current_target is not None and target != current_target:
                rows_reassigned += 1
            elif current_target is None and target is not None:
                rows_merged += 1

            if apply:
                conn.execute(
                    """
                    UPDATE listings
                    SET possibly_duplicate=?, duplicate_of_id=?
                    WHERE id=?
                    """,
                    (expected_duplicate, target, listing_id),
                )
        if changed_cluster:
            clusters_changed += 1

    if apply:
        _apply_dedup_overrides(conn)

    return {
        "clusters_scanned": len(clusters),
        "clusters_changed": clusters_changed,
        "rows_split": rows_split,
        "rows_reassigned": rows_reassigned,
        "rows_merged": rows_merged,
        "changed_ids": sorted(changed_ids),
    }


def _apply_dedup_overrides(conn: Any) -> None:
    try:
        rows = conn.execute("""
            SELECT action, listing_id, target_listing_id
            FROM dedup_overrides
            WHERE active = 1
            ORDER BY updated_at ASC, id ASC
        """).fetchall()
    except Exception:
        return
    for r in rows:
        action = (r["action"] or "").strip().lower()
        lid = r["listing_id"]
        tid = r["target_listing_id"]
        if not lid or not tid or lid == tid:
            continue
        if action == "merge":
            conn.execute(
                "UPDATE listings SET possibly_duplicate=1, duplicate_of_id=? WHERE id=?",
                (tid, lid),
            )
        elif action == "split":
            conn.execute(
                "UPDATE listings SET possibly_duplicate=0, duplicate_of_id=NULL WHERE id=?",
                (lid,),
            )
    _flatten_duplicate_chains(conn)


def get_dedup_stats(conn: Any) -> dict:
    total = conn.execute(
        "SELECT COUNT(*) FROM listings WHERE probably_sold=0"
    ).fetchone()[0]
    flagged = conn.execute(
        "SELECT COUNT(*) FROM listings WHERE probably_sold=0 AND possibly_duplicate=1"
    ).fetchone()[0]
    cross = conn.execute("""
        SELECT COUNT(*) FROM listings l
        WHERE l.possibly_duplicate=1 AND l.probably_sold=0
          AND EXISTS (
              SELECT 1 FROM listings c
              WHERE c.id = l.duplicate_of_id AND c.source != l.source
          )
    """).fetchone()[0]
    return {
        "total_listings": total,
        "flagged": flagged,
        "cross_source": cross,
        "same_source": flagged - cross,
        "unique_lots": total - flagged,
    }
