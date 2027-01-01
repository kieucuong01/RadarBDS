"""
Data normalization helpers — không phụ thuộc database.
Tách ra từ pipeline.py để main.py có thể import mà không cần PostgreSQL.
"""
import hashlib
import json
import logging
import re
import unicodedata
from typing import List, Dict, Optional

from config.settings import WATCH_AREAS, ALERT_KEYWORDS
from config.area_profiles import detect_subward_from_street, infer_standard_lot
from config.location_aliases import resolve_post_merger_location
from cleansing.extraction_integrity import (
    declared_total_area,
    normalize_structured_area,
    reconcile_measurements,
)
from cleansing.feature_extractor import (
    _NAMED_ROADS,
    classify_property_type, extract_tho_cu, extract_road_tier,
    extract_legal, extract_phone, extract_road_type, parse_facebook_post,
    extract_url_hint, has_ambiguous_masked_price, has_discount_amount, discount_amount_matches,
    extract_explicit_land_total,
    is_multi_lot_listing,
)  # extract_legal đã có sẵn — dùng cho has_so detection

logger = logging.getLogger(__name__)


def _ascii_fold(text: str) -> str:
    folded = "".join(
        c for c in unicodedata.normalize("NFD", text or "")
        if unicodedata.category(c) != "Mn"
    ).lower()
    return folded.replace("đ", "d")

_CAP_TRO_RE = re.compile(
    r'cặp\s*trọ|hai\s*dãy\s*trọ|2\s*dãy\s*trọ|cặp\s*nhà\s*trọ|cặp\s*dãy', re.IGNORECASE
)
# Nếu text nói "cặp trọ" nhưng giá < ngưỡng này → seller đang quote giá 1 dãy (150m²)
_NHA_TRO_CAP_PRICE_THRESHOLD = 2.5  # tỷ

_ROAD_PREFIX_PAT = re.compile(
    r"\b(?:dx|dj|dh|dl|db|dc|ql|tl|ni|nj|dk|nk|nl|nh|d|n)\s*[-–]?\s*0*(\d{1,4})\b",
    re.IGNORECASE,
)
_PROVINCIAL_ROAD_PAT = re.compile(r"\bdt\s*[-–]?\s*0*(\d{1,4})([a-d]?)\b", re.IGNORECASE)
_NUMBERED_ROAD_PAT = re.compile(
    r"\b(?:duong|mat\s*tien|mt|goc|hem|hẻm|duong\s+so|đường|đường\s+số)\s*"
    r"0*(\d{1,4}\s*[a-d])\b",
    re.IGNORECASE,
)
_ROAD_NUMBER_ONLY_PAT = re.compile(
    r"\b(?:duong|mat\s*tien|mt|mtkd)\s*(?:so\s*)0*(\d{1,4})\b",
    re.IGNORECASE,
)
_HEM_NAMED_ROAD_PAT = re.compile(
    r"\b(?:1/\s*)?hem\s*0*(\d{1,4})\s+([a-z][a-z \t]{3,60})(?=$|[,;()\.\n\r\-–—])",
    re.IGNORECASE,
)
_HEM_BARE_NAMED_ROAD_PAT = re.compile(
    r"\b(?:1/\s*)?hem\s+([a-z][a-z \t]{3,60})(?=$|[,;()\.\n\r\-–—])",
    re.IGNORECASE,
)
_NAMED_ROAD_PAT = re.compile(
    r"\b(?:(?:mat\s*tien|mtkd|mt|nhanh|1/\s*duong)\s+(?:duong\s+)?|duong\s+)"
    r"([a-z][a-z \t]{3,60})(?=$|[_,;()\.\n\r\-–—])",
    re.IGNORECASE,
)


def extract_road_name(text: str) -> str | None:
    """Return a compact road code/name for dedup/debug, e.g. D12, DX89, 110B."""
    folded = _ascii_fold(text or "")
    # Explicit frontage beats a highway mentioned only as surrounding access.
    for anchor in re.finditer(r"\b(?:mat\s*tien|mt)\s+(?:duong\s+)?", folded):
        if _has_road_proximity_prefix(folded, anchor.start()):
            continue
        code = (_PROVINCIAL_ROAD_PAT.match(folded, anchor.end())
                or _ROAD_PREFIX_PAT.match(folded, anchor.end()))
        if code:
            prefix = re.match(r"[a-z]+", code.group(0), re.IGNORECASE).group(0).upper()
            suffix = code.group(2).upper() if code.re is _PROVINCIAL_ROAD_PAT else ""
            return f"{prefix}{int(code.group(1))}{suffix}"
    # Broker spelling "đường Dx.92" still names a DX street. Require a
    # road label and an integer code; keep nearby roads/decimal near misses out.
    for m in re.finditer(
        r"\b(?:duong|mat\s*tien|mt|nhanh)\s+(?:duong\s+)?"
        r"dx[ \t]*\.[ \t]*0*(\d{2,3})(?!\w|[.,]\d)", folded,
    ):
        if not _has_road_proximity_prefix(folded, m.start()):
            return f"DX{int(m.group(1))}"
    # Letter-bearing local codes require a road label, not a lot/block label.
    for m in re.finditer(
        r"\b(?:duong|mat\s*tien|mt|nhanh)\s+(?:duong\s+)?"
        r"((?:na)\s*0*\d{1,4}|(?:dh|d)\s*0*\d{1,4}[a-d])\b",
        folded,
    ):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        code = re.fullmatch(r"([a-z]+)\s*(\d+)([a-d]?)", m.group(1))
        return f"{code.group(1).upper()}{int(code.group(2))}{code.group(3).upper()}"

    # An Tây uses padded local street codes, including bare sale-address copy.
    # Keep the code intact; measurements and nearby access are not street names.
    for m in re.finditer(
        r"\ban\s+tay\s+(0\d{2})(?!\w|[.,]\d|\s*(?:m|km)(?:2|²)?\b)",
        folded,
    ):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        return f"An Tay {m.group(1)}"

    # Reviewed named streets carry numeric suffixes (and padded local codes).
    # Require a road label, not a locality/lot/measurement or nearby route.
    for m in re.finditer(
        r"\b(?:duong|mat\s*tien|mt|nhanh)\s+(?:duong\s+)?"
        r"(?:(?:nhua|be\s+tong)\s+)?"
        r"(hung\s+vuong|phu\s+an|vinh\s+tan|khanh\s+binh)\s+(\d{1,4}[a-d]?)"
        r"(?!\w|[.,]\d|\s*(?:m|km)(?:2|²)?\b)",
        folded,
    ):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        name = " ".join(m.group(1).split()).title()
        return f"{name} {m.group(2).upper()}"

    # These local streets combine a locality/code with a numeric suffix.
    # Require a road label: bare localities, lot labels, and measurements
    # must not manufacture a named street or override nearby-road guards.
    for m in re.finditer(
        r"\b(?:duong|mat\s*tien|mt|nhanh)\s+(?:duong\s+)?"
        r"(?:(lai\s+thieu|binh\s+nham)\s+|(bc)\s*)0*(\d{1,4})"
        r"(?!\w|[.,]\d|\s*(?:m|km)(?:2|²)?\b)",
        folded,
    ):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        if m.group(1):
            locality = " ".join(m.group(1).split()).title()
            return f"{locality} {int(m.group(3))}"
        return f"BC{int(m.group(3))}"

    for road_folded, label in (("lo lu", "Lo Lu"),):
        m = re.search(rf"(?<![a-z0-9]){re.escape(road_folded)}(?![a-z0-9])", folded)
        if m and not _has_road_proximity_prefix(folded, m.start()):
            before = folded[max(0, m.start() - 32):m.start()]
            if re.search(r"(?:mat\s*tien|mt|duong)\s+$", before):
                return label
    for m in re.finditer(r"\bquoc\s*lo\s*0*(\d{1,4})\b", folded, re.IGNORECASE):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        return f"QL{int(m.group(1))}"
    for m in _NUMBERED_ROAD_PAT.finditer(folded):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        return re.sub(r"\s+", "", m.group(1)).upper()
    for m in _ROAD_NUMBER_ONLY_PAT.finditer(folded):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        return f"Duong So {int(m.group(1))}"
    for m in _PROVINCIAL_ROAD_PAT.finditer(folded):
        # DT is also diện tích: require an explicit road/access label.
        before = folded[max(0, m.start() - 32):m.start()]
        if not re.search(r"\b(?:mat\s*tien|mt|duong|nhanh)\s*$", before):
            continue
        if not _has_road_proximity_prefix(folded, m.start()):
            return f"DT{int(m.group(1))}{m.group(2).upper()}"
    for m in _ROAD_PREFIX_PAT.finditer(folded):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        raw = re.sub(r"\s+", "", m.group(0).lower())
        prefix_match = re.match(r"[a-z]+", raw)
        if not prefix_match:
            continue
        # NH also abbreviates a bank: a loan cue plus currency is not a road.
        # Keep bare/explicit NH street codes and later genuine candidates.
        if (prefix_match.group(0) == "nh"
                and re.search(r"\b(?:ho\s+tro|vay)\s*$",
                              folded[max(0, m.start() - 24):m.start()])
                and re.match(r"\s*(?:ty|trieu)\b", folded[m.end():])):
            continue
        # DC may also identify a lot/block: accept it only with a road label.
        if prefix_match.group(0) == "dc" and not re.search(
            r"\b(?:mat\s*tien|mt|duong|nhanh)\s*$",
            folded[max(0, m.start() - 32):m.start()],
        ):
            continue
        return f"{prefix_match.group(0).upper()}{int(m.group(1))}"
    for m in _HEM_NAMED_ROAD_PAT.finditer(folded):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        name = _clean_named_road(m.group(2))
        if name:
            return f"Hem {int(m.group(1))} {name}"
    for m in _HEM_BARE_NAMED_ROAD_PAT.finditer(folded):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        name = _clean_named_road(m.group(1))
        if name:
            return name
    # ASCII folding conflates Dương/dưỡng/đường and nhanh/nhánh. Mask
    # non-road collocations only for generic names; keep offsets/proximity
    # and explicit names such as "đường Bình Dương" intact.
    named_text = folded
    for phrase in re.finditer(
        r"\b(?:(?:binh|nghi|den)\s+duong|ban\s+nhanh(?=\s+(?:lo\s+dat|nhanh)\b))\b",
        folded,
    ):
        if re.search(r"\b(?:duong|hem|nhanh|mat\s*tien|mt|mtkd)\s+$", folded[:phrase.start()]):
            continue
        if phrase.group().startswith("binh") and re.match(r"\s+(?:nhua|be\s+tong|rong|thong)\b", folded[phrase.end():]):
            continue  # Nguyễn Bình + đường nhựa is a street followed by surface text.
        named_text = named_text[:phrase.start()] + " " * len(phrase.group()) + named_text[phrase.end():]
    for m in _NAMED_ROAD_PAT.finditer(named_text):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        # An unnamed surfaced access road branching from a named main road
        # does not inherit that main road's name. Numbered local branch names
        # were handled above and remain useful actual street identities.
        if (re.match(r"nhanh\s+", folded[m.start():m.start(1)]) and re.search(
            r"\bduong\s+(?:nhua|be\s*tong)\s*"
            r"(?:\d+(?:[.,]\d+)?\s*m\b\s*)?"
            r"(?:thong(?:\s+thoang)?\s*)?,?\s*$",
            folded[max(0, m.start() - 80):m.start()],
        )):
            continue
        name = _clean_named_road(m.group(1))
        if name:
            before = folded[max(0, m.start() - 12):m.start()]
            label = folded[m.start():m.start(1)]
            if (re.search(r"\b(?:2|hai)\s*$", before) and "duong" not in label.split()
                    and any(_ascii_fold(ward) == _ascii_fold(name) for ward in _WARD_KEYWORDS)):
                continue  # "2 mặt tiền <ward>" does not name either street.
            return name
    # "Đường Nguyễn Du vào 50m" names the access reference, not frontage.
    # Only recover a known complete name with a unit-bearing distance; later
    # explicit street candidates above retain priority over this fallback.
    for m in re.finditer(
        r"\bduong\s+([a-z][a-z \t]{3,60}?)\s+vao\s+"
        r"\d+(?:[.,]\d+)?\s*m(?![\w²])", folded,
    ):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        name = " ".join(m.group(1).split())
        if any(name == _ascii_fold(road) for road in _NAMED_ROADS):
            return name.title()
    # Broker shorthand 1/<known street> identifies a branch, not frontage.
    # Keep fractions/dates, nearby references and unknown name extensions out;
    # explicit road candidates above retain their established priority.
    for m in re.finditer(r"(?<![\w/])1/[ \t]*", folded):
        if _has_road_proximity_prefix(folded, m.start()):
            continue
        for road in _NAMED_ROADS:
            name = _ascii_fold(road)
            if re.match(
                re.escape(name) + r"(?=$|[,;().\n\r–—-]|[ \t]+(?:duong|hem|gia|dt|dien\s+tich|phuong)\b)",
                folded[m.end():].rstrip(),
            ):
                return name.title()
    return None


def _has_road_proximity_prefix(folded: str, start: int) -> bool:
    context = folded[max(0, start - 34):start]
    # Explicitly locating the offered property on a branch of a highway is
    # not direct frontage on that highway. Keep bare/numbered local branch
    # labels and later independent frontage candidates unchanged.
    if re.match(r"(?:duong\s+)?(?:dh|dt)\s*[-–]?\s*\d", folded[start:]) and re.search(
        r"\b(?:lo\s+dat|nha|nam\s+tren)\s+nhanh\s+(?:duong\s+)?$",
        folded[max(0, start - 80):start],
    ):
        return True
    # A route code connected to a described access road is not its name.
    # Keep named local branches (e.g. Phu An 012) and independent frontage.
    if re.match(r"[a-z]{1,2}\s*[-–]?\s*\d", folded[start:]) and re.search(
        r"\bduong\s+(?:dat|nhua|be\s*tong)\s*"
        r"(?:\d+(?:[.,]\d+)?\s*m\b\s*)?,?\s*"
        r"(?:thong|nhanh)\s+(?:duong\s+)?$",
        folded[max(0, start - 80):start],
    ):
        return True
    # Broker distance lists can put the distance AFTER the road: QL13: 400m.
    if re.match(
        r"(?:quoc\s*lo\s*\d+|[a-z]+\s*\d+)\s*:\s*\d+(?:[.,]\d+)?\s*(?:km|m)\b",
        folded[start:],
    ):
        return True
    if re.search(r"\bket\s+noi\b[^,.;\n]{0,30}\bvoi\s+(?:duong\s+)?$", context):
        return True
    if re.search(
r"\b(?:cach|gan|sat|ke|canh|doi\s*dien|thong\s*ra|noi\s*ra|thong\s*tu|xuong|ra)\s+(?:duong\s+)?$",
        context,
        re.IGNORECASE,
    ):
        return True
    clause = re.split(r"[\.,;\n\r]", folded[max(0, start - 80):start])[-1]
    # "Cần ra gấp dãy trọ" is a sale CTA, not access "ra DX27".
    # Remove only this complete property-sale collocation; genuine nearby/
    # connecting-route cues elsewhere in the clause must still reject it.
    clause = re.sub(
        r"\b(?:can\s+)?ra\s+gap(?=\s+(?:day\s+tro|nha|dat|lo)\b)", "", clause,
    )
    return bool(re.search(
        r"\b(?:cach|gan|sat|ke|canh|doi\s*dien|thong\s*ra|noi\s*ra|thong\s*tu|xuong|ra)\b",
        clause,
        re.IGNORECASE,
    ))


def _clean_named_road(value: str) -> str | None:
    name = re.sub(r"\s+", " ", value or "").strip()
    # Only split a known street followed by a known locality. Do not truncate
    # unknown street names or extensions just because they contain place words.
    for road in sorted(_NAMED_ROADS, key=len, reverse=True):
        prefix = _ascii_fold(road)
        if name.startswith(prefix + " "):
            suffix = name[len(prefix):].strip()
            suffix = re.sub(r"^(?:phuong|p)\s+", "", suffix)
            if any(re.match(re.escape(_ascii_fold(ward)) + r"\b", suffix) for ward in _WARD_KEYWORDS):
                name = prefix
                break
    for stop in (
        " gia ", " dt ", " dien tich ", " tho cu ", " tp ",
        " ben cat", " thu dau mot", " duong ", " hem ", " gan ", " cach ",
        " khu ", " kdc ", " ngay ",
        " thong ra ", " thong toi ", " noi ra ", " thong tu ",
    ):
        idx = f" {name} ".find(stop)
        if stop == " duong " and (idx == 0 or name == "binh duong"):
            continue  # Dương can be part of an explicitly labeled street name.
        if idx >= 0:
            name = name[:idx].strip()
    if name != "binh duong":
        name = re.sub(r"\b(?:p|tp|tphcm|bd|binh duong)$", "", name).strip()
    if not name:
        return None
    # A car model describes access, not a street; do not reject longer names
    # merely sharing those two words or stop scanning later real candidates.
    if re.match(r"^kia\s+morning(?:$|\s+(?:vao|di|ra)\b)", name):
        return None
    folded = _ascii_fold(name)
    # Complete shop/market and advertising collocations are not streets.
    # Match their candidate prefix, not the individual name-like words.
    if re.match(
        r"^(?:bach\s+hoa\s+xanh(?:$|\s+cho\b)|cuc\s+thoang\s+mat\b)",
        folded,
    ):
        return None
    # Descriptions/CTAs are not street names. ASCII folding also turns nhanh
    # into the branch-road prefix nhánh; reject the complete collocations, not
    # their individual words, so real branch names and later candidates survive.
    if re.match(
        r"^(?:tay\s+con\s+kip|thi\s+con|gon\s+co\s+bot|sap\s+len\s+nhua|"
        r"rach\s+phu\s+hop\s+lam|xe\s+tai\s+vao\s+tan\s+noi|moi\s+con\s+a)\b",
        folded,
    ):
        return None
    if re.search(
        r'\b(?:sieu\s+pham|cuc\s+(?:re|dep)|gia\s+re|tuyet\s+dep|mat\s+me|'
        r'thong\s+thoang|rong\s+rai|can\s+ban|moi\s+kip|bot\s+loc)\b',
        folded,
    ):
        return None
    if re.match(r'^(?:theo|truoc)\b', folded):
        return None
    # Ba-gac access and small-retail claims describe the road, not its name.
    if re.match(
        r"^(?:toi\s+dat|dat\s+xe|xe\s+(?:ba|3)\s+gac|ba\s*gac|"
        r"kd\s+nho\s+le|kinh\s+doanh|buon\s+ban)\b", folded,
    ):
        return None
    if re.match(r"^dx\s+(?:nhua|be\s*tong|thong|rong|duong|tai)\b", folded):
        return None
    # A truncated material typo can end a title before the width in the body.
    # Reject the exact descriptor, not longer unrelated street-name candidates.
    if re.fullmatch(r"(?:be\s+tog|bettong|petong)", name):
        return None
    # Material/access descriptions are not names; keep Dat Cuoc/Dat Moi intact.
    if re.match(r"^(?:duong\s+)?(?:nhua|be\s*tong|dat\s+thong|o to|oto|xe hoi|"
                r"xe\s+(?:oto|o\s+to)|thong|rong|lon|nho|so)\b", name):
        return None
    if len(name.split()) < 2 and not re.search(r"\d", name):
        return None
    return " ".join(part.capitalize() if not part.isdigit() else part for part in name.split())


def _infer_nha_tro_area(title: str, description: str, price_ty: Optional[float]) -> float:
    """Suy luận diện tích cho nhà trọ khi thiếu area_m2.
    - "cặp trọ" / "2 dãy" → 300m² (trừ khi giá thấp → seller quote 1 dãy → 150m²)
    - Default → 150m² (1 dãy chuẩn)
    """
    text = f"{title} {description}"
    if _CAP_TRO_RE.search(text):
        if price_ty and price_ty < _NHA_TRO_CAP_PRICE_THRESHOLD:
            return 150.0  # "cặp trọ" nhưng giá chỉ bằng 1 dãy → đang quote giá 1 dãy
        return 300.0
    return 150.0

HOT_SIGNALS = [
    "cắt lỗ", "ngộp", "bán gấp", "bán nhanh", "kẹt tiền",
    "cần tiền gấp", "giảm giá mạnh", "giảm sốc", "bán lỗ",
]


def compute_content_hash(ward: Optional[str], property_type: Optional[str],
                         price_ty: Optional[float], area_m2: Optional[float],
                         title: Optional[str]) -> Optional[str]:
    """Hash định danh 1 lô (chống repost cùng nội dung khác URL).
    Trả None nếu thiếu trường tối thiểu (ward + price + area)."""
    if not ward or not price_ty or not area_m2:
        return None
    norm_title = re.sub(r"\s+", " ", (title or "").lower().strip())[:80]
    key = f"{ward}|{property_type or ''}|{round(float(price_ty),2)}|{round(float(area_m2),1)}|{norm_title}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


_ROAD_TYPE_MAP = {
    "nhua":  "duong_nhua",
    "dat":   "duong_dat",
}

def _norm_road_type(v: str) -> str:
    """Chuẩn hóa road_type về canonical form cho pipeline định giá."""
    return _ROAD_TYPE_MAP.get(v or "unknown", v or "unknown")


# Logic giá trị: chuẩn hóa tx_type để không split segment — "Bán"/"bán"/"ban" là 1 thị trường
def _norm_tx_type(v) -> str:
    s = (str(v or "")).strip().lower()
    if s in ("ban", "bán", "sell", "for-sale"):   return "ban"
    if s in ("thue", "thuê", "rent", "for-rent"): return "thue"
    return "ban"


def _float_or_none(value) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _declared_area_from_dimension_suffix(text: str) -> Optional[float]:
    """Read a land total immediately following labeled dimensions.

    Brokers also separate totals with 👉, a slash or a semicolon. Bare ``m`` means
    m² only after the semicolon and at a clause boundary; other separators
    still require square-meter units, preserving linear-measure near misses.
    """
    folded = _ascii_fold(text)
    for match in re.finditer(
        r"\b(?:dt|dien\s+tich)\s*[:=\-]?\s*"
        r"(\d+(?:[,.]\d+)?)\s*m?\s*[x×*]\s*"
        r"(\d+(?:[,.]\d+)?)\s*m?\s*(?P<separator>[,:;/\-–—👉])\s*"
        r"(?P<area>\d+(?:[,.]\d+)?)\s*"
        r"(?P<unit>m[²2]|mv|met\s+vuong|m(?=\s*(?:[;,.]|$)))\b"
        r"(?!\s*(?:[x×*]\s*\d|tho\b|tc\b|odt\b|san\b|su\s*dung\b|xay\s*dung\b))",
        folded,
    ):
        if match.group("unit") == "m" and match.group("separator") != ";":
            continue
        frontage = float(match.group(1).replace(',', '.'))
        depth = float(match.group(2).replace(',', '.'))
        if 2 <= frontage <= 50 and 5 <= depth <= 500:
            area = declared_total_area(f"DT {match.group('area')}m2")
            if area is not None and area > 5:
                return area
    return None


def _infer_depth_from_area_frontage(area_m2, frontage_m) -> Optional[float]:
    area = _float_or_none(area_m2)
    frontage = _float_or_none(frontage_m)
    if area is None or frontage is None or frontage <= 0:
        return None
    depth = area / frontage
    if 2 <= frontage <= 50 and 5 <= depth <= 500:
        return round(depth, 1)
    return None


def match_area(raw_text: str) -> Optional[str]:
    if not raw_text:
        return None
    text = raw_text.lower()
    for area in WATCH_AREAS:
        if any(kw in text for kw in area["keywords"]):
            return area["name"]
    return None


# Địa danh ngoài khu vực quan tâm (không thuộc TDM, Bến Cát) — nếu xuất hiện trong text, ward = None.
_OUTSIDE_KEYWORDS = [
    # Bàu Bàng
    "bàu bàng", "bau-bang",
    "lai hưng", "lai-hung",
    "tân hưng", "tan-hung",
    # Dầu Tiếng
    "dầu tiếng", "dau-tieng",
    # Bàu Bàng/ngoài focus sau sáp nhập, hay bị rơi nhầm vào Bến Cát/Tân An
    "long nguyên", "long-nguyen", "long nguyen",
]

# Danh sách ward phổ biến tại Thủ Dầu Một để parse từ title/url
# Đầy đủ: Chánh Mỹ, Chánh Nghĩa, Hiệp An, Hiệp Thành, Phú Cường, Phú Hòa,
# Phú Lợi, Phú Mỹ, Phú Tân, Phú Thọ, Tân An (gộp Phú An sau sáp nhập), Tương Bình Hiệp, Định Hòa
_WARD_KEYWORDS = {
    # Thủ Dầu Một
    "Tân An":           ["tân an", "tan-an", "tanan", "phú an mới", "phu-an-moi", "phu an moi"],
    "Hiệp An":          ["hiệp an", "hiep-an"],
    "Hiệp Thành":       [
        "hiệp thành", "hiep-thanh",
        "hiệp thành 1", "hiep-thanh-1", "hiep thanh 1",
        "hiệp thành 2", "hiep-thanh-2", "hiep thanh 2",
        "hiệp thành 3", "hiep-thanh-3", "hiep thanh 3",
        "kdc hiệp thành 1", "kdc hiep thanh 1",
        "kdc hiệp thành 2", "kdc hiep thanh 2",
        "kdc hiệp thành 3", "kdc hiep thanh 3",
        "kdc k8", "k8 hiệp thành", "k8 hiep thanh",
    ],
    "Phú Hòa":          ["phú hòa", "phu-hoa"],
    "Hòa Phú":          ["hòa phú", "hoà phú", "hoa-phu", "hoaphu"],
    "Phú Lợi":          ["phú lợi", "phu-loi"],
    "Phú Mỹ":           ["phú mỹ", "phu-my"],
    "Phú Cường":        ["phú cường", "phu-cuong"],
    "Phú Tân":          ["phú tân", "phu-tan"],
    "Phú Chánh":        ["phú chánh", "phu-chanh", "phuchanh"],
    "Phú Thọ":          ["phú thọ", "phu-tho"],
    "Chánh Mỹ":         ["chánh mỹ", "chanh-my"],
    "Chánh Nghĩa":      ["chánh nghĩa", "chanh-nghia"],
    "Định Hòa":         ["định hòa", "dinh-hoa"],
    "Tương Bình Hiệp":  ["tương bình hiệp", "tuong-binh-hiep"],
    
    # Bến Cát — Mỹ Phước sub-wards (specific trước generic để match đúng)
    "Mỹ Phước 1":      ["mỹ phước 1", "my-phuoc-1", "myphuoc1", "mp1"],
    "Mỹ Phước 2":      ["mỹ phước 2", "my-phuoc-2", "myphuoc2", "mp2"],
    "Mỹ Phước 3":      ["mỹ phước 3", "my-phuoc-3", "myphuoc3", "mp3"],
    "Mỹ Phước 4":      ["mỹ phước 4", "my-phuoc-4", "myphuoc4", "mp4"],
    "Mỹ Phước":        ["mỹ phước", "my-phuoc", "myphuoc"],
    # Bến Cát — các phường khác
    "An Điền":          ["an điền", "an-dien", "andien"],
    "An Tây":           ["an tây", "an-tay", "antay"],
    "Chánh Phú Hòa":    ["chánh phú hòa", "chánh phú hoà", "chanh-phu-hoa"],
    "Hòa Lợi":          ["hòa lợi", "hoà lợi", "hoa-loi", "hoaloi"],
    "Tân Định":         ["tân định", "tan-dinh", "tandinh"],
    "Thới Hòa":         ["thới hòa", "thới hoà", "thoi-hoa", "thoihoa"],
    "Phú An":           ["phú an", "phu-an", "phuan"],

    # Thuận An — legacy wards used by public city filters
    "An Phú":            ["an phú", "an phu", "an-phu", "anphu"],
    "An Thạnh":          ["an thạnh", "an thanh", "an-thanh", "anthanh"],
    "Bình Chuẩn":        ["bình chuẩn", "binh chuan", "binh-chuan", "binhchuan"],
    "Bình Hòa":          ["bình hòa", "bình hoà", "binh hoa", "binh-hoa", "binhhoa"],
    "Bình Nhâm":         ["bình nhâm", "binh nham", "binh-nham", "binhnham"],
    "Hưng Định":         ["hưng định", "hung dinh", "hung-dinh", "hungdinh"],
    "Lái Thiêu":         ["lái thiêu", "lai thieu", "lai-thieu", "laithieu"],
    "Thuận Giao":        ["thuận giao", "thuan giao", "thuan-giao", "thuangiao"],
    "Vĩnh Phú":          ["vĩnh phú", "vinh phu", "vinh-phu", "vinhphu"],
    "An Sơn":            ["an sơn", "an son", "an-son", "anson"],

    # Dĩ An — legacy wards used by public city filters
    "An Bình":           ["an bình", "an binh", "an-binh", "anbinh"],
    "Bình An":           ["bình an", "binh an", "binh-an", "binhan"],
    "Bình Thắng":        ["bình thắng", "binh thang", "binh-thang", "binhthang"],
    "Dĩ An":             ["dĩ an", "di an", "di-an", "dian"],
    "Đông Hòa":          ["đông hòa", "đông hoà", "dong hoa", "dong-hoa", "donghoa"],
    "Tân Bình":          ["tân bình", "tan binh", "tan-binh", "tanbinh"],
    "Tân Đông Hiệp":     ["tân đông hiệp", "tan dong hiep", "tan-dong-hiep", "tandonghiep"],

    # Tân Uyên — legacy wards used by public city filters
    "Hội Nghĩa":         ["hội nghĩa", "hoi nghia", "hoi-nghia", "hoinghia"],
    "Khánh Bình":        ["khánh bình", "khanh binh", "khanh-binh", "khanhbinh"],
    "Phú Chánh":         ["phú chánh", "phu chanh", "phu-chanh", "phuchanh"],
    "Tân Hiệp":          ["tân hiệp", "tan hiep", "tan-hiep", "tanhiep"],
    "Tân Phước Khánh":   ["tân phước khánh", "tan phuoc khanh", "tan-phuoc-khanh", "tanphuockhanh"],
    "Tân Vĩnh Hiệp":     ["tân vĩnh hiệp", "tan vinh hiep", "tan-vinh-hiep", "tanvinhhiep"],
    "Thạnh Hội":         ["thạnh hội", "thanh hoi", "thanh-hoi", "thanhhoi"],
    "Thạnh Phước":       ["thạnh phước", "thanh phuoc", "thanh-phuoc", "thanhphuoc"],
    "Thái Hòa":          ["thái hòa", "thái hoà", "thai hoa", "thai-hoa", "thaihoa"],
    "Uyên Hưng":         ["uyên hưng", "uyen hung", "uyen-hung", "uyenhung"],
    "Vĩnh Tân":          ["vĩnh tân", "vinh tan", "vinh-tan", "vinhtan"],
    "Bạch Đằng":         ["bạch đằng", "bach dang", "bach-dang", "bachdang"],
}

_CITY_WARDS = {
    "Thủ Dầu Một": [
        "Tân An", "Hiệp An", "Hiệp Thành 1", "Hiệp Thành 2", "Hiệp Thành 3",
        "Hiệp Thành", "Phú Hòa", "Hòa Phú", "Phú Lợi", "Phú Mỹ",
        "Phú Cường", "Phú Tân", "Phú Chánh", "Phú Thọ", "Chánh Mỹ", "Chánh Nghĩa",
        "Định Hòa", "Tương Bình Hiệp"
    ],
    "Bến Cát": [
        "An Điền", "An Tây", "Chánh Phú Hòa", "Hòa Lợi",
        "Mỹ Phước", "Mỹ Phước 1", "Mỹ Phước 2", "Mỹ Phước 3", "Mỹ Phước 4",
        "Tân Định", "Thới Hòa", "Phú An"
    ],
    "Thuận An": [
        "An Phú", "An Thạnh", "Bình Chuẩn", "Bình Hòa", "Bình Nhâm",
        "Hưng Định", "Lái Thiêu", "Thuận Giao", "Vĩnh Phú", "An Sơn"
    ],
    "Dĩ An": [
        "An Bình", "Bình An", "Bình Thắng", "Dĩ An", "Đông Hòa",
        "Tân Bình", "Tân Đông Hiệp"
    ],
    "Tân Uyên": [
        "Hội Nghĩa", "Khánh Bình", "Phú Chánh", "Tân Hiệp",
        "Tân Phước Khánh", "Tân Vĩnh Hiệp", "Thạnh Hội", "Thạnh Phước",
        "Thái Hòa", "Uyên Hưng", "Vĩnh Tân", "Bạch Đằng"
    ]
}


def _is_intended_city(intended_city: Optional[str], city_name: str) -> bool:
    return _ascii_fold(intended_city or "") == _ascii_fold(city_name)


def _has_ben_cat_context(text: str, intended_city: Optional[str]) -> bool:
    folded = _ascii_fold(text)
    return _is_intended_city(intended_city, "Bến Cát") or "ben cat" in folded


def _has_explicit_ward_marker(ward: Optional[str], *texts: str) -> bool:
    if not ward:
        return False
    folded = _ascii_fold(" ".join(t for t in texts if t))
    ward_folded = _ascii_fold(ward)
    if not folded or not ward_folded:
        return False
    return bool(
        re.search(rf"\b(?:p|phuong|kp|khu\s+pho)\s*{re.escape(ward_folded)}\b", folded)
        or re.search(rf"\b{re.escape(ward_folded)}\b\s*(?:tp\s*)?(?:hcm|ho\s+chi\s+minh)\b", folded)
    )


def _ward_keyword_items(intended_city: Optional[str] = None):
    items = []
    allowed_wards = _CITY_WARDS.get(intended_city) if intended_city else None
    for ward, keywords in _WARD_KEYWORDS.items():
        if allowed_wards and ward not in allowed_wards:
            continue
        for keyword in keywords:
            items.append((ward, str(keyword).lower()))

    return sorted(
        items,
        key=lambda item: len(_ascii_fold(item[1])),
        reverse=True,
    )


def _keyword_match_start(text: str, keyword: str) -> Optional[int]:
    keyword = (keyword or "").strip().lower()
    if not keyword:
        return None
    if " " in keyword:
        m = re.search(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", text)
        return m.start() if m else None
    idx = text.find(keyword)
    return idx if idx >= 0 else None


def _keyword_in_text(text: str, keyword: str) -> bool:
    return _keyword_match_start(text, keyword) is not None


_HIEP_THANH_LANDMARK_PATTERNS = [
    r"\bkdc\s+hiep\s+thanh\s*[123]\b",
    r"\bhiep\s+thanh\s*[123]\b",
    r"\bkdc\s*k\s*8\b",
    r"\bk\s*8\s+hiep\s+thanh\b",
]


def _strip_hiep_thanh_landmark_phrases(folded_text: str) -> str:
    text = folded_text or ""
    for pattern in _HIEP_THANH_LANDMARK_PATTERNS:
        text = re.sub(pattern, " ", text)
    return text


def _match_hiep_thanh_landmark_ward(text: str) -> Optional[str]:
    folded = _ascii_fold(text or "")
    if any(re.search(pattern, folded) for pattern in _HIEP_THANH_LANDMARK_PATTERNS):
        return "Hiệp Thành"
    return None


def _match_ben_cat_landmark_ward(text: str) -> Optional[str]:
    folded = _ascii_fold(text)

    # Review wrong_ward: khu L / DL / NL / DH... là lưới Mỹ Phước 3.
    if (
        re.search(r"\bkhu\s*l\b", folded)
        or re.search(r"\b[dn][ghijklf]\d{1,2}[a-z]?\b", folded)
    ):
        return "Mỹ Phước 3"

    # Review wrong_ward: ĐH/Đại học Việt Đức nằm ở Thới Hòa.
    if re.search(r"\b(?:dai\s*hoc|dh|truong)\s+viet\s+duc\b", folded):
        return "Thới Hòa"

    # Chà Vi là landmark trong khu Mỹ Phước; giữ ở parent ward khi thiếu MP1/2/3/4.
    if re.search(r"\b(?:ben\s+)?cha\s+vi\b", folded):
        return "Mỹ Phước"

    return None


def match_area_helper(text: str) -> Optional[str]:
    text = str(text).lower()
    # Chặn địa danh ngoài khu vực trước
    if any(kw in text for kw in _OUTSIDE_KEYWORDS):
        return None
    # Ưu tiên các ward cụ thể trong _WARD_KEYWORDS
    for ward_name, keyword in _ward_keyword_items():
        if _keyword_in_text(text, keyword):
            return ward_name

    return None


def parse_post_date(date_raw: str, crawled_at: str) -> str:
    from datetime import datetime, timedelta
    import re
    
    if not date_raw:
        return crawled_at[:10] if crawled_at else datetime.now().strftime("%Y-%m-%d")
        
    date_str = str(date_raw).lower().split('\n')[0].strip()
    
    try:
        base_dt = datetime.fromisoformat(crawled_at) if crawled_at else datetime.now()
    except:
        base_dt = datetime.now()
        
    # If it's already an ISO timestamp from batdongsan
    m_iso = re.search(r'(\d{4}-\d{2}-\d{2})', date_str)
    if m_iso:
        return m_iso.group(1)
        
    # Relative dates
    if "hôm nay" in date_str or "vừa xong" in date_str:
        return base_dt.strftime("%Y-%m-%d")
    if "hôm qua" in date_str:
        return (base_dt - timedelta(days=1)).strftime("%Y-%m-%d")
        
    m = re.search(r'(\d+)\s*(phút|giờ|ngày|tuần|tháng|năm)', date_str)
    if m:
        val = int(m.group(1))
        unit = m.group(2)
        if unit == 'phút' or unit == 'giờ':
            pass # Same day
        elif unit == 'ngày':
            base_dt -= timedelta(days=val)
        elif unit == 'tuần':
            base_dt -= timedelta(weeks=val)
        elif unit == 'tháng':
            base_dt -= timedelta(days=val*30)
        elif unit == 'năm':
            base_dt -= timedelta(days=val*365)
        return base_dt.strftime("%Y-%m-%d")
        
    return base_dt.strftime("%Y-%m-%d")


def match_ward(*texts: str, intended_city: Optional[str] = None) -> Optional[str]:
    """Phát hiện ward từ nhiều nguồn text (title, desc, address, url).

    Check từng source RIÊNG theo thứ tự ưu tiên (title → desc → address → url)
    để tránh keyword collision khi address chứa ward khác với title.
    VD: title='P. Hiệp An' + address='P. Phú An, TP.HCM (Mới)' — nếu gộp blob
    thì 'Phú An' (mapped → Tân An do sáp nhập) fire trước 'Hiệp An'. Tách ra thì
    title match Hiệp An trước → đúng.

    Blacklist (Bến Cát, Bàu Bàng...) vẫn check trên TOÀN BỘ blob — 1 mention
    địa danh ngoài TDM đủ để loại tin.
    """
    blob = " ".join(t for t in texts if t).lower()
    if not blob:
        return None
    # Chặn tin từ huyện khác (Bàu Bàng, Tân Uyên, Dầu Tiếng, ...)
    if any(kw in blob for kw in _OUTSIDE_KEYWORDS):
        return None
    ward_keywords = _ward_keyword_items(intended_city)
    # Check từng source riêng, ưu tiên title > desc > address > url
    for text in texts:
        if not text:
            continue
        text_lower = text.lower()
        # Loại bỏ các tên đường dễ gây nhầm lẫn trước khi match
        text_lower = re.sub(r'mỹ phước\s*[-–]?\s*tân vạn', '', text_lower)
        text_lower = text_lower.replace('mp-tv', '').replace('mptv', '')

        if _has_ben_cat_context(blob, intended_city):
            landmark_ward = _match_ben_cat_landmark_ward(text_lower)
            if landmark_ward:
                return landmark_ward

        text_ascii = _ascii_fold(text_lower)
        text_without_hiep_thanh_landmarks = _strip_hiep_thanh_landmark_phrases(text_ascii)

        best_match = None
        for ward, keyword in ward_keywords:
            folded_keyword = _ascii_fold(keyword)
            start = _keyword_match_start(text_without_hiep_thanh_landmarks, folded_keyword)
            if start is None:
                continue
            rank = (start, -len(folded_keyword))
            if best_match is None or rank < best_match[0]:
                best_match = (rank, ward)
        if best_match:
            return best_match[1]

        landmark_ward = _match_hiep_thanh_landmark_ward(text_lower)
        if landmark_ward:
            return landmark_ward
    return None

def extract_keywords(title: str, description: str) -> List[str]:
    text = (title + " " + description).lower()
    return [kw for kw in ALERT_KEYWORDS if kw in text]


def is_hot(title: str, description: str) -> bool:
    text = (title + " " + description).lower()
    return any(s in text for s in HOT_SIGNALS)


def safe_json(d: dict) -> str:
    try:
        return json.dumps(d, ensure_ascii=False)
    except Exception:
        return json.dumps({k: str(v) for k, v in d.items()}, ensure_ascii=False)


def normalize_record(raw: Dict) -> Optional[Dict]:
    """
    Chuẩn hóa một record thô → dict sẵn sàng lưu SQLite.
    Không cần kết nối DB.
    """
    try:
        title       = (raw.get("title") or "").strip()
        description = (raw.get("description") or "").strip()
        url         = (raw.get("url") or "").strip()

        if not url or not title:
            return None

        intended_city = raw.get("default_area")

        # Khu vực (area dùng cho segment analytics). default_area là city/profile,
        # không phải ward; không fallback về Tân An khi chưa bắt được ward rõ.
        area_name = (raw.get("area_name") or raw.get("area") or
                     match_area(raw.get("raw_area_text", "")))
        if not area_name and intended_city in _CITY_WARDS:
            area_name = intended_city

        # Override logic cho Guland/BDS để tránh nhập nhằng Phú An
        source_name = raw.get("source", "")
        raw_ward = (raw.get("ward") or "").lower()
        url_lower = url.lower()
        raw_addr = (raw.get("address") or "").lower()
        
        ward_from_text = None
        
        if source_name != "facebook":
            if "thu-dau-mot" in url_lower or "thủ dầu một" in raw_addr:
                intended_city = "Thủ Dầu Một"
            elif "ben-cat" in url_lower or "bến cát" in raw_addr:
                intended_city = "Bến Cát"

        post_merger_location = resolve_post_merger_location(
            raw.get("title", ""), raw.get("description", ""),
            raw.get("address", ""), url,
            intended_city=intended_city,
        )
        if post_merger_location.has_strong_old_ward:
            ward_from_text = post_merger_location.ward

        if source_name != "facebook":
            # Text rao ghi rõ ward phải thắng raw/cache ward từ nguồn.
            # VD raw_url/raw_ward còn "Phú An" cũ, nhưng title/desc nói "Hiệp An".
            if not ward_from_text:
                content_ward = match_ward(
                    raw.get("title", ""), raw.get("description", ""),
                    intended_city=intended_city,
                )
                if post_merger_location.blocks_broad_ward_match(content_ward):
                    content_ward = None
                if content_ward and content_ward != "Tân An":
                    ward_from_text = content_ward

            # Tin từ web chuyên trang có phân mục rõ ràng
            if not ward_from_text and (
                "phu-an" in url_lower or "phú an" in raw_ward or "phú an" in raw_addr
            ):
                if intended_city == "Thủ Dầu Một":
                    ward_from_text = "Tân An" # Phú An TDM cũ -> nay là Tân An
                elif intended_city == "Bến Cát":
                    ward_from_text = "Phú An" # Phú An Bến Cát
        
        if not ward_from_text:
            ward_from_text = match_ward(
                raw.get("title", ""), raw.get("description", ""),
                raw.get("address", ""), url,
                intended_city=intended_city
            )
            if post_merger_location.blocks_broad_ward_match(ward_from_text):
                ward_from_text = None

        if not ward_from_text:
            unscoped_ward = match_ward(
                raw.get("title", ""), raw.get("description", ""),
                raw.get("address", ""), url,
            )
            blocked_unscoped = post_merger_location.blocks_broad_ward_match(unscoped_ward)
            if blocked_unscoped and _ascii_fold(unscoped_ward or "") != "phu an":
                blocked_unscoped = not _has_explicit_ward_marker(
                    unscoped_ward,
                    raw.get("title", ""), raw.get("description", ""),
                    raw.get("address", ""), url,
                )
            if blocked_unscoped:
                unscoped_ward = None
            if unscoped_ward:
                ward_from_text = unscoped_ward

        if not ward_from_text and post_merger_location.has_weak_old_ward:
            ward_from_text = post_merger_location.ward
        
        if ward_from_text:
            ward_final = ward_from_text
            # Nếu đã tìm được Ward chính xác, ta đồng bộ area_name theo Ward để analytics chuẩn
            area_name = ward_from_text
        else:
            # Không match được ward. Kiểm tra xem có phải vì blacklist không.
            _blob = f"{raw.get('title','')} {raw.get('description','')} {raw.get('address','')} {url}".lower()
            if any(kw in _blob for kw in _OUTSIDE_KEYWORDS):
                ward_final = None              # tin huyện khác — KHÔNG fallback area_name
                area_name  = "Other"           # Phân loại ra ngoài TDM
            else:
                # Không có signal địa danh nào → trust cached ward từ source, cuối cùng là area_name
                cached_ward = (raw.get("ward") or "").strip()
                if cached_ward:
                    ward_final = cached_ward
                    area_name = cached_ward
                else:
                    ward_final = None
                    if not area_name and intended_city in _CITY_WARDS:
                        area_name = intended_city
                    if not area_name:
                        area_name = "Unknown"

        # Giá — hỗ trợ cả price_ty (SQLite) và price_total (legacy)
        price_ty     = raw.get("price_ty") or raw.get("price_total")
        area_m2      = normalize_structured_area(raw.get("area_m2"))
        price_per_m2 = raw.get("price_per_m2")

        # Parse visible text once, then reconcile structured and parsed measurements
        # through the shared deterministic policy. Source dimensions are kept separate
        # from display-only dimensions inferred later in this function.
        _parse_text = "\n".join(part for part in [title, description] if part)
        _fb_parsed = parse_facebook_post(_parse_text) or {}
        _declared_area_candidates = [
            declared_total_area(part) or _declared_area_from_dimension_suffix(part)
            for part in (title, description)
            if part
        ]
        _declared_area = extract_explicit_land_total(_parse_text) or next(
            (candidate for candidate in _declared_area_candidates if candidate),
            None,
        )
        _parse_text_folded = _ascii_fold(_parse_text)
        _has_labeled_dimensions = bool(re.search(
            r"\b(?:dien\s+tich|dt|kich\s+thuoc|kt)\s*[:=\-]?\s*"
            r"\d+(?:[,.]\d+)?\s*m?\s*[x×*]\s*"
            r"\d+(?:[,.]\d+)?\s*m?\b",
            _parse_text_folded,
            re.IGNORECASE,
        ))
        _has_ambiguous_masked_price = source_name == "facebook" and has_ambiguous_masked_price(_parse_text)
        _has_discount_only_price = (
            source_name == "facebook" and not _fb_parsed.get("price_total")
            and not _fb_parsed.get("price_per_m2") and has_discount_amount(_parse_text)
        )
        if source_name == "facebook" and discount_amount_matches(_parse_text, _float_or_none(price_ty)):
            # A known discount is never a valid cached asking price, even within the 15% tolerance.
            price_ty = _fb_parsed.get("price_total")
            price_per_m2 = None
        structured_frontage = _float_or_none(raw.get("frontage_m"))
        structured_depth = _float_or_none(raw.get("depth_m"))
        text_frontage = _float_or_none(_fb_parsed.get("frontage_m"))
        text_depth = _float_or_none(_fb_parsed.get("depth_m"))
        parsed_frontage = structured_frontage if structured_frontage is not None else text_frontage
        parsed_depth = structured_depth if structured_depth is not None else text_depth
        parsed_frontage_num = _float_or_none(parsed_frontage)
        parsed_depth_num = _float_or_none(parsed_depth)
        dimension_area = None
        if (
            parsed_frontage_num is not None
            and parsed_depth_num is not None
            and 2 <= parsed_frontage_num <= 50
            and 5 <= parsed_depth_num <= 500
        ):
            dimension_area = round(parsed_frontage_num * parsed_depth_num, 1)
        integrity = reconcile_measurements(
            text=_parse_text,
            structured_price_ty=price_ty,
            structured_area_m2=area_m2,
            source_price_per_m2=price_per_m2 or _fb_parsed.get("price_per_m2"),
            parsed_price_ty=_fb_parsed.get("price_total"),
            parsed_area_m2=_declared_area or dimension_area or _fb_parsed.get("area_m2"),
            parsed_tho_cu_m2=_fb_parsed.get("tho_cu_m2"),
            frontage_m=parsed_frontage,
            depth_m=parsed_depth,
            parsed_area_is_declared_total=bool(
                _declared_area
                or (
                    area_m2 is None
                    and dimension_area is not None
                    and _has_labeled_dimensions
                )
            ),
            ambiguous_price=_has_ambiguous_masked_price or _has_discount_only_price,
            multi_lot=is_multi_lot_listing(title, description),
            parsed_area_is_labeled_dimension=_has_labeled_dimensions,
        )
        price_ty = integrity.price_ty
        area_m2 = integrity.area_m2
        price_per_m2 = integrity.price_per_m2
        extraction_quality_flags = ",".join(integrity.flags)
        if _has_discount_only_price:
            extraction_quality_flags = ",".join(filter(None, [extraction_quality_flags, "ambiguous_price_text"]))

        # Sanity check
        if price_per_m2 and (price_per_m2 < 0.1 or price_per_m2 > 500_000):
            price_per_m2 = None
        if price_ty and (price_ty < 0.001 or price_ty > 10_000):
            price_ty = None

        hot = is_hot(title, description)

        # Phân loại tài sản + road tier
        road_text_extra = " ".join(filter(None, [
            str(raw.get("address") or ""),
            str(raw.get("road_type_raw") or ""),
            str(raw.get("road_name") or ""),
        ]))
        full_text   = title + ' ' + description
        road_text   = " ".join(filter(None, [description, road_text_extra]))
        tho_cu_info = extract_tho_cu(full_text, area_m2)
        raw_label   = str(raw.get("property_type", ""))
        url_hint    = extract_url_hint(url)
        prop_type   = classify_property_type(
            title       = title,
            description = description,
            area_m2     = area_m2,
            tho_cu_m2   = tho_cu_info.get('tho_cu_m2'),
            raw_source_label = raw_label,
            price_per_m2 = price_per_m2,
            url_hint    = url_hint,
        )
        road_tier = extract_road_tier(title, description)
        if not road_tier:
            road_tier = extract_road_tier(title, road_text)

        # Nha_tro: fill area_m2 mặc định khi thiếu (sau classify để biết prop_type)
        if prop_type == 'nha_tro' and not area_m2:
            area_m2 = _infer_nha_tro_area(title, description, price_ty)
            if price_ty and not price_per_m2:
                price_per_m2 = round((price_ty * 1_000) / area_m2, 3)

        # Street name → upgrade sub-ward + fill road_width_m (config-driven)
        # Scope detection to ward_final's profile via parent_filter — tránh
        # pattern HT3 nhặt nhầm trong tin Mỹ Phước, hoặc ngược lại.
        full_text_for_street = " ".join(filter(None, [title, description, road_text_extra]))
        _st_sw, _st_width, _st_tier = detect_subward_from_street(
            full_text_for_street,
            parent_filter=ward_final,
        )
        # KDC Hiệp Thành 1/2/3 and KDC K8 are landmarks inside old Hiệp Thành.
        # Keep `ward` as the old canonical ward; only Mỹ Phước sub-zones remain
        # valuation segments here.
        if _st_sw and ward_final == "Mỹ Phước":
            ward_final = _st_sw
            area_name = _st_sw
        if not road_tier and _st_tier is not None:
            road_tier = _st_tier
        road_name = extract_road_name(full_text_for_street)
        # A source address can name the nearby main road, not the lot's
        # unnamed access road. Do not promote it against explicit proximity
        # in the listing; a direct named-road claim in the listing still wins.
        if road_name and raw_addr and extract_road_name(full_text) is None:
            folded_content = _ascii_fold(full_text)
            mentions = list(re.finditer(
                r"(?<![a-z0-9])" + re.escape(_ascii_fold(road_name)) + r"(?![a-z0-9])",
                folded_content,
            ))
            if mentions and all(_has_road_proximity_prefix(folded_content, m.start()) for m in mentions):
                road_name = None

        # Pháp lý: default = có sổ. Flip về 0 chỉ khi text rõ ràng nói "vi bằng / giấy tay / chưa sổ"
        # (extract_legal regex: chưa có sổ|chưa sổ|không có sổ|không sổ|vi bằng|giấy tay|đang làm sổ)
        _legal = extract_legal(full_text)
        has_so_final = 0 if _legal.get("no_so") else 1

        # Re-extract phone nếu raw không có (Guland detail page có thể miss)
        contact_phone = (raw.get("contact_phone") or "").strip() or extract_phone(full_text) or ""

        # Lot inference cho khu vực quy hoạch bàn cờ (Mỹ Phước)
        _raw_front = parsed_frontage
        _raw_depth = parsed_depth
        structured_road_width = _float_or_none(raw.get("road_width_m"))
        text_road_width = _float_or_none(_fb_parsed.get("road_width_m"))
        street_road_width = _float_or_none(_st_width)
        road_width_m = (
            structured_road_width
            if structured_road_width is not None
            else text_road_width
            if text_road_width is not None
            else street_road_width
        )
        measurement_provenance = {}
        if area_m2 is not None:
            if "structured_area_was_dimension_conflict" in integrity.repairs:
                measurement_provenance["area_m2"] = "derived_dimensions"
            elif _declared_area is not None:
                measurement_provenance["area_m2"] = "declared_text"
            elif _float_or_none(raw.get("area_m2")) is not None:
                measurement_provenance["area_m2"] = "source_structured"
            elif dimension_area is not None:
                measurement_provenance["area_m2"] = "derived_dimensions"
            else:
                measurement_provenance["area_m2"] = "unknown"
        if _raw_front is not None:
            measurement_provenance["frontage_m"] = (
                "source_structured" if structured_frontage is not None else "source_text"
            )
        if _raw_depth is not None:
            measurement_provenance["depth_m"] = (
                "source_structured" if structured_depth is not None else "source_text"
            )
        if _raw_front and not _raw_depth:
            _raw_depth = _infer_depth_from_area_frontage(area_m2, _raw_front)
            if _raw_depth is not None:
                measurement_provenance["depth_m"] = "derived_area_frontage"
        _inf_front, _inf_depth = (None, None)
        if not _raw_front and not _raw_depth:
            _inf_front, _inf_depth = infer_standard_lot(area_m2, ward_final)
            if _inf_front is not None:
                measurement_provenance["frontage_m"] = "derived_standard_lot"
            if _inf_depth is not None:
                measurement_provenance["depth_m"] = "derived_standard_lot"
        if tho_cu_info.get("tho_cu_m2") is not None:
            measurement_provenance["tho_cu_m2"] = "source_text"
        if road_width_m is not None:
            measurement_provenance["road_width_m"] = (
                "source_structured" if structured_road_width is not None else "source_text"
            )

        return {
            "source":        raw.get("source", "unknown"),
            "source_id":     str(raw.get("external_id") or raw.get("source_id") or ""),
            "url":           url,
            "title":         title[:500],
            "description":   description[:4000],
            "area":          area_name,
            "ward":          ward_final,
            "raw_area_text": (raw.get("raw_area_text") or area_name or "")[:200],
            "price_ty":      price_ty,
            "price_per_m2":  price_per_m2,
            "area_m2":       area_m2,
            "property_type": prop_type,
            "tx_type":       _norm_tx_type(raw.get("tx_type") or raw.get("transaction_type")),
            "frontage_m":    _raw_front or _inf_front,
            "depth_m":       _raw_depth or _inf_depth,
            "measurement_provenance": measurement_provenance,
            "road_name":     road_name,
            "road_width_m":  road_width_m,
            "road_type":     _norm_road_type(raw.get("road_type") or
                             extract_road_type(" ".join(filter(None, [
                                 title, description, road_text_extra
                             ])))),
            "road_tier":     road_tier,
            "tho_cu_m2":     tho_cu_info.get("tho_cu_m2"),
            "tho_cu_ratio":  tho_cu_info.get("tho_cu_ratio"),
            "has_so":        has_so_final,
            "is_hot":        int(hot),
            "contact_phone": (contact_phone[:50] or None),
            "seller_name":   (raw.get("seller_name") or "")[:200] or None,
            "_publisher_contact_checked": bool(
                raw.get("_publisher_contact_checked")
            ),
            "post_date":     parse_post_date(raw.get("date_raw", ""), raw.get("crawled_at", "")),
            "img_urls":      raw.get("imgs") or raw.get("img_urls") or [],
            "raw_json":      raw,
            "extraction_quality_flags": extraction_quality_flags,
            "_integrity_repairs": integrity.repairs,
            "_clear_stale_measurements": bool(_has_ambiguous_masked_price or _has_discount_only_price),
        }
    except Exception as e:
        logger.error(f"Normalize error: {e} | url={raw.get('url', '')}")
        return None
