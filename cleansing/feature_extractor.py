"""
Feature Extractor — Python thuần, 0 token Claude
Học từ pattern thực tế của BatDongSan, Guland, Facebook

Pattern quan sát từ BatDongSan:
  Line 0: Title (chứa nhiều thông tin nhất)
  Line 1: Giá  → "12,5 tỷ" / "880 triệu" / "Thỏa thuận"
  Line 2: DT   → "1.826 m²"
  Line 3: Giá/m² → "6,85 tr/m²"
  Line 4: Địa chỉ
  Line 5+: Mô tả (ngang/sâu, thổ cư, pháp lý, lộ giới, loại đường...)

Pattern Facebook:
  Free-form text, cần regex aggressive hơn
"""

import re
import logging
import unicodedata
from typing import Optional, Dict, Any

from config.property_types import normalize_property_type
from cleansing.extraction_integrity import declared_total_area, parse_area_number

logger = logging.getLogger(__name__)


def _ascii_fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("Đ", "D").replace("đ", "d")
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    ).lower()


def _contains_folded_keyword(text_ascii: str, keyword: str) -> bool:
    """Match a folded keyword as full words, not as a prefix of another word."""
    folded = _ascii_fold(keyword).replace("đ", "d").replace("Đ", "d").strip()
    if not folded:
        return False
    parts = [re.escape(part) for part in folded.split()]
    if not parts:
        return False
    separator = r'[\s:;,.\/\-]+'
    pattern = r'(?<![a-z0-9])' + separator.join(parts) + r'(?![a-z0-9])'
    return bool(re.search(pattern, text_ascii, re.IGNORECASE))


_MASKED_PRICE_SUFFIX = r'(?=\s*(?:tr|trieu|lh|lien|alo|zalo)\b|[^a-z0-9]|$)'
_PRICE_LEFT_BOUNDARY = r'(?<![a-z0-9])'


def has_ambiguous_masked_price(text: str) -> bool:
    folded = _ascii_fold(text)
    return bool(
        re.search(rf'{_PRICE_LEFT_BOUNDARY}\d+\s*(?:t|ty|ti)\s*[x*]+\s*(?:tr|trieu)?{_MASKED_PRICE_SUFFIX}', folded, re.IGNORECASE)
        or re.search(rf'{_PRICE_LEFT_BOUNDARY}\d+\s*[,\.]\s*x\s*(?:ty|ti)\b', folded, re.IGNORECASE)
    )


_HISTORICAL_PRICE_AMOUNT = (
    r'\d+(?:[,.]\d+)?\s*(?:'
    r'(?:tỷ|ty|tỉ|ti)(?:\s*\d{1,3}(?:\s*(?:triệu|trieu|tr))?)?'
    r'|(?:triệu|trieu|tr))\b'
)

_DISCOUNT_AMOUNT_PATTERN = (
    r'\b(?:giảm|giam|hạ|ha|bớt|bot)\s*'
    r'(?:(?:giá|gia|ngay|gấp|gap|mạnh|manh|sâu|sau|thêm|them)\s*){0,3}'
    r'[:：\-]?\s*\d+(?:[,.]\d+)?\s*'
    r'(?:tỷ|ty|tỉ|ti|triệu|trieu|tr|t)'
    r'(?:[ \t]*\d{1,3}(?:[ \t]*(?:triệu|trieu|tr))?)?(?![ \t]*[\dx*])(?!\w)'
)


def _is_discount_amount_match(text, match) -> bool:
    prefix = _ascii_fold(text[max(0, match.start()-35):match.start()])
    tail = _ascii_fold(text[match.end():match.end()+45])
    if (_ascii_fold(match.group()).startswith('giam') and re.search(r'\bgia(?:\s+ban)?\s*$', prefix)
            and not re.search(r'\b(?:con|xuong)\s*\d', tail)):
        return False
    return not bool(re.match(r'\s*(?:con\s+(?:noi\s+chuyen|thuong\s+luong|tl)|tl\b|chot\b)', tail))


def has_discount_amount(text: str) -> bool:
    text = unicodedata.normalize('NFKC', text or '')
    return any(_is_discount_amount_match(text, match) for match in re.finditer(_DISCOUNT_AMOUNT_PATTERN, text, re.I))


def discount_amount_matches(text: str, price: Optional[float]) -> bool:
    if not price:
        return False
    text = unicodedata.normalize('NFKC', text or '')
    matches = list(re.finditer(_DISCOUNT_AMOUNT_PATTERN, text, re.IGNORECASE))
    for match in reversed(matches):
        if not _is_discount_amount_match(text, match):
            continue
        amount = extract_price(re.sub(r'^[^\d]+', '', match.group()))
        if amount is not None and abs(amount - float(price)) < 0.0001:
            # A later asking price must support replacing a near-equal cached value.
            return extract_price(text[match.end():]) is not None
    return False


_NON_ASKING_PRICE_PATTERNS = [
    rf'\b(?:giá|gia)\s+(?:cũ|cu)\s*[:：\-]?\s*{_HISTORICAL_PRICE_AMOUNT}',
    # Completed purchases and sold lots are not the current asking price.
    rf'\b(?:đã|da|vừa|vua)\s+mua\s+{_HISTORICAL_PRICE_AMOUNT}',
    rf'\bmua\s+{_HISTORICAL_PRICE_AMOUNT}'
    rf'(?=\s+(?:bán|ban)\s+{_HISTORICAL_PRICE_AMOUNT})',
    rf'\b(?:lô|lo|nền|nen|căn|can)\s+{_HISTORICAL_PRICE_AMOUNT}\s+'
    r'(?:(?:đã|da)\s+(?:bán|ban|bay\s+(?:màu|mau))|(?:bán|ban)\s+(?:rồi|roi))\b',
    # Compound discount amounts must be removed before compact-price priority.
    # Keep "giảm còn X tỷ Y" intact: that names the new asking price.
    r'\b(?:giảm|giam|hạ|ha|bớt|bot)\s*(?:giá|gia)?\s*[:：\-]?\s*'
    r'\d+\s*(?:tỷ|ty|tỉ|ti)\s*\d{1,3}(?:\s*(?:triệu|trieu|tr))?(?!\w)',
    # "Rẻ hơn thị trường 100 triệu" / "thấp hơn 1 tỷ" is a delta, not asking price.
    r'(?:rẻ\s*hơn|re\s*hon|thấp\s*hơn|thap\s*hon)\s*(?:thị\s*trường|thi\s*truong)?\s*[:：\-]?\s*[\d,.]+\s*(?:tỷ|ty|tỉ|triệu|tr|m|k)\b',
    # Down-payment / financing snippets are not total asking price.
    r'(?:đưa\s*trước|dua\s*truoc|trả\s*trước|tra\s*truoc|đặt\s*cọc|dat\s*coc|cọc|coc)\s*[:：\-]?\s*[\d,.]+\s*(?:tỷ|ty|tỉ|triệu|tr|m|k)\b',
    r'(?:thanh\s*toán|thanh\s*toan|đóng\s*trước|dong\s*truoc)'
    r'(?:\s+[^,.;\n]{0,24})?\s*[:：\-]?\s*[\d,.]+\s*'
    r'(?:tỷ|ty|tỉ|triệu|tr|m|k)\b(?:\s*nhận\s*nhà|\s*nhan\s*nha)?',
    r'(?:đóng|dong|thanh\s*toán|thanh\s*toan)\s*'
    r'[\d,.]+\s*%\s*\(\s*[\d,.]+\s*'
    r'(?:tỷ|ty|tỉ|triệu|tr|m|k)\s*\)'
    r'(?:\s*(?:là|la)\s*(?:nhận\s*nhà|nhan\s*nha))?',
    r'(?:vay|ngân\s*hàng|ngan\s*hang|nh)\s*(?:hỗ\s*trợ|ho\s*tro|được|duoc)?\s*[:：\-]?\s*[\d,.]+\s*(?:tỷ|ty|tỉ|triệu|tr|m|k)\b',
    r'(?:hỗ\s*trợ|ho\s*tro)\s*(?:vay|ngân\s*hàng|ngan\s*hang|nh)'
    r'\s*[:：\-]?\s*[\d,.]+\s*(?:tỷ|ty|tỉ|triệu|tr|m|k)\b',
    # Contact-only price lines such as "Giá LH 0967..." should not make nearby deltas valid.
    r'(?:giá|gia)\s*(?:lh|liên\s*hệ|lien\s*he|hotline|zalo)\s*[:：\-]?\s*(?:\+?84|0)?[\d\s.\-()]{8,}',
]


def _strip_non_asking_price_phrases(text: str) -> str:
    out = re.sub(_DISCOUNT_AMOUNT_PATTERN,
                 lambda match: ' ' if _is_discount_amount_match(text, match) else match.group(),
                 text or '', flags=re.I)
    for pattern in _NON_ASKING_PRICE_PATTERNS:
        pattern = pattern.replace("|nh)", r"|\bnh\b)")
        out = re.sub(pattern, " ", out, flags=re.IGNORECASE)
    return out


def _strip_folded_non_asking_price_phrases(text_ascii: str) -> str:
    out = text_ascii or ""
    return re.sub(
        r'\b(?:full\s+)?noi\s+that(?:\s+\w+){0,5}?\s+'
        r'(?:tri\s*gia\s*)?(?:hon\s*)?[\d,.]+\s*(?:ty|ti|trieu|tr)\b',
        ' ',
        out,
        flags=re.IGNORECASE,
    )


def _strip_unicode_non_asking_price_phrases(text: str) -> str:
    out = text or ""
    interior_value_pattern = (
        "\\b(?:full\\s+)?n\\u1ed9i\\s+th\\u1ea5t(?:\\s+\\w+){0,5}?\\s+"
        "(?:tr\\u1ecb\\s*gi\\u00e1\\s*)?(?:h\\u01a1n\\s*)?"
        "[\\d,.]+\\s*(?:t\\u1ef7|t\\u1ec9|tri\\u1ec7u|tr)\\b"
    )
    return re.sub(interior_value_pattern, " ", out, flags=re.IGNORECASE)


# ═══════════════════════════════════════════════════════════════════
# 1. GIÁ
# ═══════════════════════════════════════════════════════════════════

def extract_price(text: str) -> Optional[float]:
    """
    Trả về giá theo tỷ VND.
    Patterns thực tế:
      "12,5 tỷ" → 12.5
      "1.69 tỷ" → 1.69
      "880 triệu" → 0.88
      "1 tỷ 2" → 1.2
      "2 tỷ 550" → 2.55
      "2t45" → 2.45
      "1,69 tỷ" → 1.69
      "Thỏa thuận" / "Giá thỏa thuận" → None
    """
    t = unicodedata.normalize("NFKC", text or "").lower().strip()
    # Normalize "tỉ" (biến thể không chuẩn) → "tỷ" để pattern match thống nhất
    t = t.replace('tỉ', 'tỷ')
    discount_context = has_discount_amount(t)
    # "Giá bán giảm 3,95 tỷ chốt" names the new asking price, not a discount amount.
    t = re.sub(r'\b((?:giá|gia)(?:\s+(?:bán|ban))?\s+)(?:giảm|giam)(?=\s*\d)', r'\1', t)
    # Spaces around a decimal separator do not split one tỷ amount in two.
    t = re.sub(r'(?<![\d,.])(\d+)\s*([,.])\s*(\d+)(?=\s*(?:tỷ|ty|ti)\b)',
               r'\1\2\3', t)
    t = _strip_non_asking_price_phrases(t)
    t = _strip_unicode_non_asking_price_phrases(t)
    t_fold = _ascii_fold(t)
    t_fold = _strip_folded_non_asking_price_phrases(t_fold)

    if re.search(
        r'(?:\b(?:chi\s+)?(?:hon|tren)\s*|>)'
        r'\d+(?:[,.]\d+)?\s*(?:ty|ti)\b',
        t_fold,
    ):
        return None

    def _parse_ty_rest(ty_str: str, rest: str) -> float:
        """Helper: X tỷ + Y phần lẻ → tỷ (ví dụ 2 + '550' = 2.55, 2 + '8' = 2.8)."""
        ty = float(ty_str.replace(',', '.'))
        digits = str(rest).strip()
        return round(ty + int(digits) / (10 ** len(digits)), 4)

    not_area_after_rest = r'(?!\s*(?:m\s*vuong|m[²2]|met\s*vuong)\b)'

    # Explicit reduced prices win over an earlier exact old price.
    remaining_price_cue = r'\b(?:con|xuong|chi\s*con)' if discount_context else r'\bchi\s*con'
    amount_pattern = (r'(?P<amount>\d+(?:[,.]\d+)?[ \t]*(?:ty|ti)'
                      r'(?:[ \t]*\d{1,3})?(?:[ \t]*[x*]+)?(?:[ \t]*(?:trieu|tr))?)'
                      r'(?![ \t]*[\dx*])(?!\w)')
    reduced = list(re.finditer(
        rf'(?:\b(?:giam|ha|bot)\b.{{0,80}}?\b(?:con|xuong|chi\s*con)|{remaining_price_cue})\s*'
        + amount_pattern, t_fold, re.I,
    ))
    if reduced:
        match = reduced[-1]
        amount = match.group('amount')
        price = extract_price(amount)
        if price is not None and re.fullmatch(r'\d+[ \t]*(?:ty|ti)', amount):
            # Generated titles can stop at "còn 1ty" before a complete price in the body.
            for complete in re.finditer(r'\bgia(?:\s+(?:chinh\s+xac|ban))?\s*[:：]?\s*' + amount_pattern, t_fold[match.end():], re.I):
                clarified = extract_price(complete.group('amount'))
                if clarified is not None and int(clarified) == int(price) and clarified > price:
                    return clarified
        return price

    # If the post has both exact compact price and later fuzzy shorthand,
    # trust the exact value: "1ty350tr ... 1ty3xx" -> 1.35, not 1.3.
    m = re.search(
        rf'(?<![\d,.])(\d+)\s*(?:ty|ti)\s*(\d{{2,3}})'
        rf'(?:\s*(?:tr|trieu))?\b{not_area_after_rest}',
        t_fold,
        re.IGNORECASE,
    )
    if m:
        return _parse_ty_rest(m.group(1), m.group(2))

    # Masked shorthand: "3ty**" hides hundreds, but "3t5x" keeps hundreds clear.
    if re.search(rf'\d+\s*(?:t|ty|ti)\s*\d+\s*[x*]+\s*(?:tr|trieu)?{_MASKED_PRICE_SUFFIX}', t_fold, re.IGNORECASE):
        m = re.search(rf'\b(\d+)\s*(?:t|ty|ti)\s*(\d{{1,3}})\s*[x*]+\s*(?:tr|trieu)?{_MASKED_PRICE_SUFFIX}', t_fold, re.IGNORECASE)
        if m:
            ty = float(m.group(1).replace(',', '.'))
            rest = float(m.group(2))
            if rest >= 100:
                return round(ty + rest / 1000, 4)
            if rest >= 10:
                return round(ty + rest / 100, 4)
            return round(ty + rest / 10, 4)
        return None
    if has_ambiguous_masked_price(t_fold):
        return None

    # "12,x tỷ" / "12.x ty" is an intentional fuzzy price. Use midpoint
    # 12.5 for valuation while the original text remains visible in details.
    m = re.search(r'\b(\d+)\s*[,\.]\s*x\b\s*(?:ty|ti)\b', t_fold, re.IGNORECASE)
    if m:
        return None

    # Facebook shorthand with price context: "giá tốt 2.600" means 2.6 tỷ.
    # Keep context required so dimensions/areas such as "1.212 m2" are not parsed as price.
    m = re.search(
        r'\b(?:gia|giá|chi|chỉ|ban|bán)\b(?:\s+\w+){0,4}\s+(\d{1,2})[,.](\d{3})(?!\s*m)',
        t_fold,
        re.IGNORECASE,
    )
    if m:
        return round(float(m.group(1)) + float(m.group(2)) / 1000, 4)

    # Loại phrase mô tả mức GIẢM (price drop) khỏi text trước khi parse giá:
    # "hạ 4 tỷ" / "giảm 2 tỷ" / "bớt 500tr" — đó là mức giảm, KHÔNG phải giá.
    # (User: "Giá hạ 4 tỷ chứ k phải giá là 4 tỷ")
    t = re.sub(
        r'(?:hạ|bớt|giảm(?!\s*còn)|giảm\s+mạnh|giảm\s+sâu)\s*(?:giá\s*)?(?:\w+\s+){0,2}[:：\-]?\s*[\d,.]+\s*(?:tỷ|ty|triệu|tr|m|k)\b',
        ' ', t, flags=re.IGNORECASE
    )

    # Loại bỏ giá thỏa thuận
    if any(k in t for k in ['thỏa thuận', 'thương lượng', 'liên hệ', 'inbox', 'giá tốt']):
        # Vẫn thử extract nếu có số cụ thể đi kèm
        pass

    # Broker typo: "2t tỷ 7" means "2 tỷ 7" (2.7), not unknown.
    m = re.search(
        rf'(?<![\d,.])(\d+)\s*t\s*(?:ty|ti)\s*(\d{{1,3}})'
        rf'(?!\d){not_area_after_rest}',
        t_fold,
    )
    if m:
        return _parse_ty_rest(m.group(1), m.group(2))

    # Folded Vietnamese: "X ty Y" covers real Unicode "X tỷ Y" even when
    # legacy source literals below are mojibake.
    m = re.search(
        rf'(?<![\d,.])(\d+)\s*(?:ty|ti)\s*([\d]+)'
        rf'(?!\d){not_area_after_rest}',
        t_fold,
    )
    if m:
        return _parse_ty_rest(m.group(1), m.group(2))

    # Pattern unicode: "X tỷ Y" hoặc "XtỷY" (2 tỷ 550=2.55, 1 tỷ 2=1.2, 2tỷ8=2.8)
    m = re.search(
        r'(?<![\d,.])(\d+)\s*tỷ\s*([\d]+)'
        r'(?!\d)(?!\s*(?:m\s*(?:vuông|vuong)|m[²2]|mét\s*vuông|met\s*vuong)\b)',
        t,
    )
    if m:
        return _parse_ty_rest(m.group(1), m.group(2))

    # Pattern ASCII "ty" (môi giới FB hay dùng): 1ty8=1.8, 2ty550=2.55, 4ty5=4.5
    m = re.search(
        rf'(?<![\d,.])(\d+)\s*ty\s*(\d+)(?!\d){not_area_after_rest}',
        t,
    )
    if m:
        return _parse_ty_rest(m.group(1), m.group(2))

    # Folded Vietnamese: "X,Y ty" / "X.Y ty" / "X ty".
    m = re.search(r'([\d]+[,.]\d+)\s*(?:ty|ti)\b', t_fold)
    if m:
        return round(float(m.group(1).replace(',', '.')), 4)
    m = re.search(r'([\d]+)\s*(?:ty|ti)\b', t_fold)
    if m:
        return float(m.group(1))

    # Pattern compact single "t" as tỷ marker: 2t45=2.45, 2t450=2.45, 2t450tr=2.45.
    # Require digits immediately after "t" so normal words like "2 tầng" are ignored.
    m = re.search(r'(\d+)\s*t\s*(\d{1,3})(?:\s*(?:tr|triệu))?(?![\da-zà-ỹ])', t)
    if m:
        return _parse_ty_rest(m.group(1), m.group(2))

    # Pattern: "X,Y tỷ" hoặc "X.Y tỷ"
    m = re.search(r'([\d]+[,.]\d+)\s*tỷ', t)
    if m:
        return round(float(m.group(1).replace(',', '.')), 4)

    # Pattern: "X tỷ" (không có phần lẻ) — unicode
    m = re.search(r'([\d]+)\s*tỷ', t)
    if m:
        return float(m.group(1))

    # Pattern: "Xty" (không có phần lẻ) — ASCII
    m = re.search(r'(\d+)\s*ty\b', t)
    if m:
        return float(m.group(1))

    # Pattern: "XXX triệu" / compact "XXXtr" after non-asking clauses were removed.
    # "1.500 triệu" → 1.5 tỷ | "950TR" → 0.95 tỷ | "80tr" → None.
    m = re.search(
        r'([\d]+[,.]?[\d]*)\s*(?:trieu|tr)\b'
        r'(?!\s*(?:/|moi)\s*m(?:2|²|vuong)\b)',
        _ascii_fold(t),
    )
    if m:
        raw = m.group(1).replace(',', '').replace('.', '')
        try:
            val = float(raw)
            if val >= 100:
                return round(val / 1000, 4)
        except ValueError:
            pass

    return None


_DIM_NUM_RE = r'[\d]+[,.]?[\d]*'
_DIM_PAIR_RE = re.compile(
    rf'(?<![/\d])({_DIM_NUM_RE})\s*m?\s*[x×\*]\s*({_DIM_NUM_RE})\s*m?(?=\b|tc|tho\s*cu)(?!\d)',
    re.IGNORECASE,
)


# Vietnamese broker shorthand such as "5m40 x 18" means 5.40 x 18.
# Keep the separator whitespace in the lookahead so the compact value is
# normalized before the regular dimension-pair parser runs.
_COMPACT_DIM_VALUE_RE = re.compile(
    # Do not reinterpret "9m2 x 12.6m" as compact decimal "9.2".  In
    # listing copy that is a common m² typo for the frontage, handled below.
    r'(?<!\d)(\d{1,2})m(?![²2]\s*[x×Ã—\*])(\d{1,2})(?=\s*[x×Ã—\*])',
    re.IGNORECASE,
)


def _normalize_compact_dimension_text(text: str) -> str:
    return _COMPACT_DIM_VALUE_RE.sub(r'\1.\2', text or '')


def _parse_dim_value(raw: str) -> float:
    return float(str(raw).replace(',', '.'))


def _valid_lot_dimensions(frontage_m: float, depth_m: float) -> bool:
    return 2 <= frontage_m <= 50 and 5 <= depth_m <= 500


def _area_from_dimension_pair(match: re.Match) -> Optional[float]:
    frontage_m = _parse_dim_value(match.group(1))
    depth_m = _parse_dim_value(match.group(2))
    if _valid_lot_dimensions(frontage_m, depth_m):
        return round(frontage_m * depth_m, 1)
    return None


def _first_valid_dimension_pair(text: str) -> Optional[tuple[float, float]]:
    for match in _DIM_PAIR_RE.finditer(text):
        frontage_m = _parse_dim_value(match.group(1))
        depth_m = _parse_dim_value(match.group(2))
        if _valid_lot_dimensions(frontage_m, depth_m):
            return frontage_m, depth_m
    return None


def _first_valid_dimension_area(text: str) -> Optional[float]:
    pair = _first_valid_dimension_pair(text)
    if pair is None:
        return None
    frontage_m, depth_m = pair
    return round(frontage_m * depth_m, 1)


# ═══════════════════════════════════════════════════════════════════
# 2. DIỆN TÍCH TỔNG
# ═══════════════════════════════════════════════════════════════════

def extract_explicit_land_total(text: str) -> Optional[float]:
    """Read an explicit land total, including titled area and broker separators."""
    folded = _ascii_fold(text)
    for match in re.finditer(
        r"\b(?:(?<!be )(?<!be-)tong(?:\s+(?:dt|dien\s+tich))?|tdt)"
        r"(?:\s+so\s+hong)?\s*[:=\-]?\s*"
        r"(\d+(?:[,.]\d+)?)\s*(?:m[²2]|mv|met\s+vuong)(?![a-z0-9])"
        r"(?!\s*(?:[x×*]\s*\d|tho\s*cu\b|tc\b|san\b|"
        r"su\s*dung\b|xay\s*dung\b))",
        folded,
    ):
        area = parse_area_number(match.group(1))
        if area is not None and 5 < area < 100000:
            return area

    # A generated/truncated title can repeat the description's prefix. Count
    # that text once, without merging genuinely separate inline area offers.
    for boundary in re.finditer(r'\n', folded):
        prefix = folded[:boundary.start()].strip()
        remainder = folded[boundary.end():].strip()
        if prefix and remainder.startswith(prefix):
            folded = remainder
            break
    folded = _normalize_compact_dimension_text(folded)
    dimensions = [
        match for match in _DIM_PAIR_RE.finditer(folded)
        if _area_from_dimension_pair(match) is not None
    ]
    # Bare square-meter values are declared land totals only alongside one
    # unambiguous lot dimension pair. Other paths keep their existing policy.
    if len(dimensions) != 1 or is_multi_lot_listing(folded):
        return None
    # A closed total after labeled dimensions is a land-area declaration,
    # even without m²: "Dt. 6 x70.(410)." is not the rectangle's 420m².
    dimension = dimensions[0]
    if re.search(
        r'\b(?:dt|dien\s+tich)\s*[.:=\-]?\s*$',
        folded[:dimension.start()],
    ):
        total = re.match(
            r'\s*\.?\s*\(\s*(\d+(?:[,.]\d+)?)\s*'
            r'(?:m[²2]|mv|met\s+vuong)?\s*\)(?=\s*(?:[.;,]|$))',
            folded[dimension.end():],
        )
        if total:
            area = parse_area_number(total.group(1))
            if area is not None and 5 < area < 100000:
                return area
    # Do not replace an existing labeled/suffix measurement (including the
    # broker's single-m spelling) with an unrelated square-meter mention.
    if re.search(
        r'(?:\b(?:dt|dien\s*tich)(?:\s+dat)?\s*[:;=\-]?\s*|=\s*)'
        r'\d+(?:[,.]\d+)?\s*m(?:2|v|et\s+vuong)?\b(?!\s*[x×*])',
        folded,
    ):
        return None
    candidates = []
    for match in re.finditer(
        r'(?<![\w.,/])(\d+(?:[,.]\d+)?)\s*'
        r'(?:m[²2]|mv|met\s+vuong)(?![a-z0-9])', folded,
    ):
        prefix = folded[max(0, match.start() - 42):match.start()]
        suffix = folded[match.end():]
        dimension = dimensions[0]
        distance = max(dimension.start() - match.end(), match.start() - dimension.end(), 0)
        if (
            distance > 48
            or _is_non_land_area_context(folded, match.start(), match.end())
            or re.search(r'(?<![a-z])(?:tho\s*cu?|tc|odt)\s*[:=]?\s*$', prefix)
            or re.search(
                r'(?:[a-z]\s*[:=]|\b(?:hon|tren|khoang|gan|vao|ban\s*kinh?))\s*$',
                prefix,
            )
            or re.match(
                r'\s*(?:tho\s*cu?|tc|odt)\b(?!\s*[:=]?\s*\d)', suffix,
            )
            or re.match(r'\s*(?:xay\s*dung\b|[x×*]\s*\d)', suffix)
        ):
            continue
        area = parse_area_number(match.group(1))
        if area is not None and 5 < area < 100000:
            candidates.append(area)
    if len(candidates) == 1:
        return candidates[0]
    return None


def extract_area(text: str) -> Optional[float]:
    """
    Trả về m².
    Patterns:
      "1.826 m²" → 1826.0
      "110m2" → 110.0
      "4x20m" → 80.0  (tính diện tích từ kích thước)
      "DT: 5x18 = 90m²" → 90.0
      "124 m²" → 124.0
    Tránh nhầm với thổ cư: luôn loại trừ context "thổ cư / TC" ngay trước số.
    """
    t = _normalize_compact_dimension_text(
        unicodedata.normalize("NFKC", text or "").replace('\n', ' ')
    )
    # Keep line boundaries for the repeated title/description guard.
    explicit_total = extract_explicit_land_total(text)
    if explicit_total is not None:
        return explicit_total

    # Bước 0: Loại bỏ phần "thổ cư Xm²" / "TC Xm²" khỏi text trước khi parse
    # để tránh nhầm thổ cư với tổng DT
    t_clean = re.sub(
        r'(?:thổ\s*cư|tc|thổ)\s*[\d]+[,.]?[\d]*\s*(?:m[²2]?|mv)?',
        '', t, flags=re.IGNORECASE
    )
    t_clean = re.sub(
        r'[\d]+[,.]?[\d]*\s*(?:m[²2]?|mv)\s*(?:thổ\s*cư|tho\s*cu|tc)\b',
        '', t_clean, flags=re.IGNORECASE
    )
    t_fold = _ascii_fold(t_clean)

    # Explicit total area beats frontage-depth multiplication when both appear:
    # "15x71m. Tổng 1028m2" should be 1028m², not 1065m².
    m = re.search(r'(?:tong|tong\s*dt|dt\s*tong)[:\s]*([\d]+[,.]?[\d]*)\s*(?:m[²2]?|mv|met\s*vuong)', t_fold, re.IGNORECASE)
    if m:
        val = parse_area_number(m.group(1))
        if val is not None and 5 < val < 100000:
            return val

    # Irregular lots often state the measured area after dimensions:
    # "7x38 no hau 9m ~ 309m2" or "9.1 x 30 = 253 met vuong".
    # Trust that declared area over simple frontage-depth multiplication.
    for m in re.finditer(
        r'(?:=|~)\s*([\d]+[,.]?[\d]*)\s*(?:m[²2]?|mv|met\s*vuong)',
        t_fold,
        re.IGNORECASE,
    ):
        context = t_fold[max(0, m.start() - 48):m.start()]
        if re.search(r'(?:[\d]+[,.]?[\d]*\s*[x×\*]\s*[\d]+[,.]?[\d]*|dt|dien\s*tich|tong|ngang)', context):
            val = parse_area_number(m.group(1))
            if val is not None and 5 < val < 100000:
                return val

    # "ngang W x dài/sâu D" written in the title should outrank later
    # "thổ cư 60mv" snippets in the description.
    m = re.search(
        r'(?:ngang\s*)?([\d]+[,.]?[\d]*)\s*(?:m\s*)?(?:x\s*)?(?:dai|sau)\s*([\d]+[,.]?[\d]*)',
        t_fold,
        re.IGNORECASE,
    )
    if m:
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            return round(w * d, 1)

    # Ưu tiên 0: Phát hiện kích thước có m2 ở số đầu (môi giới ghi nhầm)
    # Ví dụ: "9m2 x 12.6m" -> 113.4 m2 thay vì 9.0 m2
    m_bug = re.search(r'\b([\d]+[,.]?[\d]*)\s*m[²2]\s*[x×]\s*([\d]+[,.]?[\d]*)\s*m?\b', t_clean, re.IGNORECASE)
    if m_bug:
        w = float(m_bug.group(1).replace(',', '.'))
        d = float(m_bug.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            return round(w * d, 1)

    # Ưu tiên 1: "= Xm²" sau kích thước "DT: 5x18 = 90m²"
    m = re.search(r'=\s*([\d]+[,.]?[\d]*)\s*m[²2]', t_clean, re.IGNORECASE)
    if m:
        val = parse_area_number(m.group(1))
        if val is not None and 5 < val < 100000:
            return val

    # Ưu tiên 2: "DT X m²" / "diện tích X m²"
    m = re.search(r'(?:dt|diện tích|tổng dt)[:\s]*([\d]+[,.]?[\d]*)\s*m[²2]', t_clean, re.IGNORECASE)
    if m:
        val = parse_area_number(m.group(1))
        if val is not None and 5 < val < 100000:
            return val

    # Ưu tiên 2b: "DT X mét" / "diện tích X mét" — FB hay dùng "mét" thay m²
    m = re.search(r'(?:dt|diện tích)[:\s]*([\d]+[,.]?[\d]*)\s*m[eé]t\b', t_clean, re.IGNORECASE)
    if m:
        val = parse_area_number(m.group(1))
        if val is not None and 5 < val < 10000:
            return val

    # Ưu tiên 2c: "DT X mv" / "Xmv" — "mv" = mét vuông (FB môi giới dùng)
    m = re.search(r'(?:dt|diện tích)[:\s]*([\d]+[,.]?[\d]*)\s*mv\b', t_clean, re.IGNORECASE)
    if m:
        val = parse_area_number(m.group(1))
        if val is not None and 5 < val < 10000:
            return val
    for m in re.finditer(r'\b([\d]+[,.]?[\d]*)\s*mv\b', t_clean, re.IGNORECASE):
        if _is_non_land_area_context(t_fold, m.start(), m.end()):
            continue
        val = parse_area_number(m.group(1))
        if val is not None and 5 < val < 10000:
            return val

    # Ưu tiên 2d: "Dt W dài D" → W × D (ví dụ "Dt : 4 dài 30" = 120m²)
    m = re.search(r'(?:dt|diện tích)[:\s]*([\d]+[,.]?[\d]*)\s*(?:m\s*)?dài\s*([\d]+[,.]?[\d]*)', t_clean, re.IGNORECASE)
    if m:
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            return round(w * d, 1)

    # Bare "W dai D" / "W sau D" without "DT" prefix.
    # Example: "4 dài 28 tc 60" -> 112m².
    m = re.search(r'(?<![/\d])([\d]+[,.]?[\d]*)\s*(?:m\s*)?(?:dai|sau)\s*([\d]+[,.]?[\d]*)', t_fold, re.IGNORECASE)
    if m:
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            return round(w * d, 1)

    # Ưu tiên 2e: "Dt W*D" — dấu * thay cho x (ví dụ "Dt:4,7*21,5" = 101m²)
    m = re.search(r'(?:dt|diện tích)[:\s]*([\d]+[,.]?[\d]*)\s*\*\s*([\d]+[,.]?[\d]*)', t_clean, re.IGNORECASE)
    if m:
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            return round(w * d, 1)

    # Ưu tiên 2f: "Dt W m x D" — mét sau chiều rộng (ví dụ "Dt 7,9m x 27" = 213m²)
    for m in re.finditer(r'(?:dt|diện tích)[:\s]*([\d]+[,.]?[\d]*)\s*m\s*[x×]\s*([\d]+[,.]?[\d]*)', t_clean, re.IGNORECASE):
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            return round(w * d, 1)

    # Ưu tiên 2g: "DT Xm" (single m trong context DT, ví dụ "diện tích:334m" hay "DT 68.9m")
    m = re.search(r'(?:dt|diện tích)[:\s]*([\d]+[,.]?[\d]*)\s*m\b(?!²|2)', t_clean, re.IGNORECASE)
    if m:
        val = parse_area_number(m.group(1))
        if val is not None and 5 < val < 10000:
            return val

    # Ưu tiên 3: dấu phân cách hàng nghìn kiểu VN:
    #   "1.826 m²"   → 1826   (dấu chấm hàng nghìn)
    #   "2.546,3 m²" → 2546.3 (chấm hàng nghìn + phẩy thập phân)
    for m in re.finditer(r'([\d]{1,3}(?:\.\d{3})+(?:,\d+)?)\s*m[²2]', t_clean, re.IGNORECASE):
        if _is_non_land_area_context(t_fold, m.start(), m.end()):
            continue
        return parse_area_number(m.group(1))

    # Ưu tiên 4: tính từ kích thước "DT: 5x20m" hoặc "diện tích: 5 x 20m"
    # (trước khi fallback sang m² tự do, tránh nhầm road_width)
    m = re.search(r'(?:dt|diện tích)[:\s]*([\d]+[,.]?[\d]*)\s*[x×]\s*([\d]+[,.]?[\d]*)', t_clean, re.IGNORECASE)
    if m:
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            return round(w * d, 1)

    # Bare "Wm x Dm", "W x D", or "W*D" variants.
    # Keep this before the free Xm2 fallback so "9.5m x 29m" is not read as 9.5m2.
    area = _first_valid_dimension_area(t_clean)
    if area is not None:
        return area

    # Facebook shorthand: "5x37tc 60" means 5m x 37m, then 60m2 thổ cư.
    area = _first_valid_dimension_area(t)
    if area is not None and re.search(r'[x×\*]\s*[\d]+[,.]?[\d]*\s*(?:tc|tho\s*cu)', _ascii_fold(t)):
        return area

    # Pattern thông thường "Xm²" — dùng t_clean để loại thổ cư
    for m in re.finditer(r'([\d]+[,.]?[\d]*)\s*m[²2]', t_clean, re.IGNORECASE):
        if _is_non_land_area_context(t_fold, m.start(), m.end()):
            continue
        val = parse_area_number(m.group(1))
        if val is not None and val > 5 and val < 100000:
            return val

    # Fallback: tính từ kích thước tự do "4x20", "5 x 18"
    return _first_valid_dimension_area(t_clean)


def _is_non_land_area_context(folded_text: str, start: int, end: int) -> bool:
    prefix = folded_text[max(0, start - 42):start]
    suffix = folded_text[end:min(len(folded_text), end + 18)]
    return bool(
        re.search(
            r'(?:tong\s+)?dien\s*tich\s*(?:san|xay\s*dung|su\s*dung)|'
            r'\b(?:dtsd|dt\s*sd|san|xay\s*dung|su\s*dung)\s*$',
            prefix,
            re.IGNORECASE,
        )
        or re.search(r'^\s*(?:san|su\s*dung)', suffix, re.IGNORECASE)
    )


# ═══════════════════════════════════════════════════════════════════
# 3. GIÁ / M²
# ═══════════════════════════════════════════════════════════════════

_MULTI_LOT_LABEL_RE = re.compile(
    r'(?<!quoc )(?<!dai )\blo\s*(?:so\s*)?\d{1,2}\b',
    re.IGNORECASE,
)
_MULTI_LOT_AREA_RE = re.compile(
    r'\b\d{2,5}(?:[,.]\d+)?\s*m2\b|'
    r'\b\d{1,3}(?:[,.]\d+)?\s*m?[²2]?\s*[x×]\s*'
    r'\d{1,3}(?:[,.]\d+)?\s*m?\b',
    re.IGNORECASE,
)
_MULTI_LOT_PRICE_RE = re.compile(
    r'\b\d{1,3}(?:[,.]\d{1,3})?\s*(?:ty|ti)\b|'
    r'\b\d{1,3}\s*(?:t|ty|ti)\s*\d{1,3}\b|'
    r'\b\d{3,4}\s*(?:tr|trieu)\b',
    re.IGNORECASE,
)
_MULTI_LOT_DIMENSION_PRICE_PAIR_RE = re.compile(
    r'\b\d{1,3}(?:[,.]\d+)?\s*m?\s*[x×]\s*\d{1,3}(?:[,.]\d+)?\s*m?\b'
    r'[^.;\n]{0,60}?\b(?:gia\s*(?:ban)?\s*:?\s*)?'
    r'(?:\d{1,3}(?:[,.]\d{1,3})?\s*(?:ty|ti)\b|'
    r'\d{1,3}\s*(?:t|ty|ti)\s*\d{1,3}\b)',
    re.IGNORECASE,
)
_MULTI_LOT_COUNT_RE = re.compile(
    r'\b(?:ban\s+(?:gap\s+)?)?(?:con\s+)?[2-9]\d?\s+'
    r'(?:lo|nen)(?:\s+(?:dat|lien\s+ke))?\b|'
    r'\b(?:ban\s+)?le\s+tung\s+lo\b|'
    r'\b(?:da\s+)?tach\s+(?:san\s+)?[2-9]\d?\s+thua\b|'
    r'\bgom\s+[2-9]\d?\s+so\b',
    re.IGNORECASE,
)
_MULTI_LOT_AREA_THO_CU_GROUP_RE = re.compile(
    r'\b(\d{2,5}(?:[,.]\d+)?)\s*m2\b[^.;\n]{0,36}?'
    r'\b(?:tho\s*cu|tc|odt)\s*(\d{1,5}(?:[,.]\d+)?)\s*m2\b',
    re.IGNORECASE,
)
_MULTI_LOT_PER_LOT_RE = re.compile(
    r'(?:/|\b(?:moi|tung)\s+)(?:lo|nen)\b|\b(?:hai|ba)\s+(?:lo|nen)\b',
    re.IGNORECASE,
)
_MULTI_UNIT_INVENTORY_CONTEXT_RE = re.compile(
    r'\b(?:tong\s*hop\s+)?gio\s+hang\b|\bquy\s+can\b|'
    r'\bcan\s+[1-5]\s+phong\s+ngu\b',
    re.IGNORECASE,
)
_MULTI_ASSET_RENTAL_CONTEXT_RE = re.compile(
    r'\b(?:may\s+can|nhieu\s+can|tro\s+moi|tro\s+cu|nha\s+tro|day\s+tro)\b',
    re.IGNORECASE,
)
_MULTI_ASSET_CODED_OFFER_RE = re.compile(
    r'\b\d{1,2}(?:[,.]\d+)?\s*m\s+'
    r'(?:[a-z]{1,3}\s*\d+[a-z]?\s*){1,3}'
    r'[^,.;\n]{0,24}?'
    r'(?:\d{1,3}\s*(?:ty|ti|t)\s*\d{1,3}|\d{4})\b',
    re.IGNORECASE,
)


def is_multi_lot_listing(title: str, description: str = "") -> bool:
    """Detect posts that advertise multiple lots with separate area/price pairs."""
    title_folded = _ascii_fold(title).strip()
    description_folded = _ascii_fold(description).strip()
    if title_folded and description_folded and title_folded in description_folded:
        text = description_folded
    elif title_folded and description_folded and description_folded in title_folded:
        text = title_folded
    else:
        text = " ".join(part for part in (title_folded, description_folded) if part)
    text = text.replace("đ", "d").replace("Đ", "d")
    if (
        _MULTI_ASSET_RENTAL_CONTEXT_RE.search(text)
        and len(_MULTI_ASSET_CODED_OFFER_RE.findall(text)) >= 2
    ):
        return True

    if _MULTI_LOT_COUNT_RE.search(text):
        return True

    if len(_MULTI_LOT_DIMENSION_PRICE_PAIR_RE.findall(text)) >= 2:
        return True

    if _MULTI_UNIT_INVENTORY_CONTEXT_RE.search(text):
        distinct_areas = {
            match.group(0).replace(',', '.')
            for match in _MULTI_LOT_AREA_RE.finditer(text)
        }
        distinct_prices = {
            match.group(0).replace(',', '.')
            for match in _MULTI_LOT_PRICE_RE.finditer(text)
        }
        if len(distinct_areas) >= 2 and len(distinct_prices) >= 2:
            return True

    area_tho_cu_groups = {
        (total.replace(',', '.'), residential.replace(',', '.'))
        for total, residential in _MULTI_LOT_AREA_THO_CU_GROUP_RE.findall(text)
    }
    if len(area_tho_cu_groups) >= 2 and _MULTI_LOT_PER_LOT_RE.search(text):
        return True

    labels = list(_MULTI_LOT_LABEL_RE.finditer(text))
    if len(labels) < 2:
        return False

    offer_like_chunks = 0
    for idx, match in enumerate(labels):
        next_start = labels[idx + 1].start() if idx + 1 < len(labels) else len(text)
        chunk = text[match.start():next_start]
        if _MULTI_LOT_AREA_RE.search(chunk) and _MULTI_LOT_PRICE_RE.search(chunk):
            offer_like_chunks += 1

    if offer_like_chunks >= 2:
        return True

    return (
        len(_MULTI_LOT_AREA_RE.findall(text)) >= 2
        and len(_MULTI_LOT_PRICE_RE.findall(text)) >= 2
    )


def extract_price_per_m2(text: str) -> Optional[float]:
    """
    Trả về triệu VND/m².
    Patterns:
      "6,85 tr/m²" → 6.85
      "8 tr/m²" → 8.0
      "13,63 tr/m²" → 13.63
      "66tr/1m" → 66.0 (giá/m ngang — khác!)
    """
    t = unicodedata.normalize("NFKC", text or "").lower()
    t_fold = _ascii_fold(t)
    reduced = re.search(r'\b(?:giam|ha|bot)\s+(?:con|xuong|chi\s*con)\s*'
                        r'(\d+(?:[,.]\d+)?)\s*(?:trieu|tr)\s*/\s*m(?:2|²)?\b', t_fold)
    if reduced:
        return float(reduced.group(1).replace(',', '.'))

    # tr/m² hoặc triệu/m²
    m = re.search(r'([\d]+[,.]?[\d]*)\s*tr(?:iệu)?[/\s]*m[²2]', t)
    if m:
        return float(m.group(1).replace(',', '.'))

    # Broker shorthand: "10Triệu/m" / "9,5 tr/m" means triệu mỗi m² in land posts.
    # Keep it separate from "66tr/1m" (price per frontage meter).
    m = re.search(r'([\d]+[,.]?[\d]*)\s*(?:tr|trieu)[/\s]*m\b', t_fold)
    if m:
        return float(m.group(1).replace(',', '.'))

    # Tính lại nếu có giá tổng và diện tích
    return None


# ═══════════════════════════════════════════════════════════════════
# 4. KÍCH THƯỚC (NGANG × SÂU)
# ═══════════════════════════════════════════════════════════════════

def extract_dimensions(text: str) -> Dict[str, Optional[float]]:
    """
    Trả về dict {frontage_m, depth_m}.
    Patterns thực tế:
      "ngang 22.5m sâu 82m"
      "4x34" / "4 x 34"
      "ngang 4m, dài 20m"
      "MT nở hậu 19,5m" → nở hậu (mặt tiền)
      "5x25 (nở hậu)"
      "DT:4x34 =138m2"
    """
    t = _normalize_compact_dimension_text(
        unicodedata.normalize("NFKC", text or "").lower().replace('\n', ' ')
    )
    t_fold = _ascii_fold(t)
    # Labeled broker shorthand: "ngang 8m8 dài 13,6m" means 8.8m.
    # Require the depth label; never decimalize an m2/m² area marker.
    t_fold = re.sub(
        r'(\bngang\s+)(\d{1,2})m((?!2\b)\d{1,2})(?=\s+(?:dai|sau)\b)',
        r'\1\2.\3',
        t_fold,
    )
    # Recover "ngan" only inside a complete, unit-bearing primary DT pair.
    # Unlabeled words, square units and truncated depth tokens stay untouched.
    t_fold = re.sub(
        r'(\b(?:dt|dien\s+tich)\s*[:=]?\s*)ngan'
        r'(?=\s+\d+(?:[,.]\d+)?\s*m\s*[x×]\s*(?:dai|sau)\s*'
        r'\d+(?:[,.]\d+)?\s*m(?![\w²]))',
        r'\1ngang',
        t_fold,
    )
    result = {'frontage_m': None, 'depth_m': None}

    # "ngang 7m x dài 21m" / "ngang 8,53 × dài 22m"
    m = re.search(r'ngang\s*([\d]+[,.]?[\d]*)\s*(?:m\s*)?(?:[x×]\s*)?(?:dai|sau)\s*([\d]+[,.]?[\d]*)', t_fold)
    if m:
        result['frontage_m'] = float(m.group(1).replace(',', '.'))
        result['depth_m'] = float(m.group(2).replace(',', '.'))
        return result

    # "ngang X sâu Y" / "ngang X dài Y"
    m = re.search(
        r'ngang\s*([\d]+[,.]?[\d]*)\s*(?:m\b)?\s*'
        r'(?:,\s*)?(?:sâu|dài|x)\s*([\d]+[,.]?[\d]*)',
        t,
    )
    if m:
        result['frontage_m'] = float(m.group(1).replace(',', '.'))
        result['depth_m'] = float(m.group(2).replace(',', '.'))
        return result

    # Bare "W dài D" / "W sâu D" without "ngang" or "DT" prefix.
    m = re.search(r'(?<![/\d])([\d]+[,.]?[\d]*)\s*(?:m\s*)?(?:dai|sau)\s*([\d]+[,.]?[\d]*)', t_fold)
    if m:
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            result['frontage_m'] = w
            result['depth_m'] = d
            return result

    # "9m2 x 12.6m" is a common broker typo for "9m x 12.6m".
    m = re.search(r'\b([\d]+[,.]?[\d]*)\s*m[²2]\s*[x×]\s*([\d]+[,.]?[\d]*)\s*m?\b', t, re.IGNORECASE)
    if m:
        w = float(m.group(1).replace(',', '.'))
        d = float(m.group(2).replace(',', '.'))
        if 2 <= w <= 50 and 5 <= d <= 500:
            result['frontage_m'] = w
            result['depth_m'] = d
            return result

    # "XxY", "Xm x Ym", or "X*Y" variants.
    pair = _first_valid_dimension_pair(t)
    if pair:
        w, d = pair
        result['frontage_m'] = w
        result['depth_m'] = d
        return result

    # A self-contained "(ngang 11)" labels frontage even without the m unit.
    # Require the closing parenthesis and a plausible width: never consume an
    # area unit, percentage, road label, or an arbitrary trailing word.
    m = re.search(r'\(\s*ngang\s+(\d+(?:[,.]\d+)?)\s*\)', t_fold)
    if m:
        width = float(m.group(1).replace(',', '.'))
        if 2 <= width <= 50:
            result['frontage_m'] = width
            return result

    # Explicit lot frontage, not the road's width or an area-unit token.
    m = re.search(r'\bmat\s+tien\s+rong\s+(\d+(?:[,.]\d+)?)\s*m(?![\w²])', t_fold)
    if m and not re.search(
        r'\b(?:duong|hem|lo\s+gioi)\s*(?:nhua|be\s+tong|dat)?\s*$',
        t_fold[:m.start()],
    ):
        width = float(m.group(1).replace(',', '.'))
        if 2 <= width <= 50:
            result['frontage_m'] = width
            return result

    # "ngang Xm" / "mặt tiền Xm" / "mt Xm"
    m = re.search(r'(?:ngang|mặt tiền|mt)\s*([\d]+[,.]?[\d]*)\s*m\b', t)
    if m:
        result['frontage_m'] = float(m.group(1).replace(',', '.'))
        return result

    m = re.search(
        r'(?:ngang|máº·t tiá»n|mt)\s*([\d]+[,.]?[\d]*)'
        r'(?=\s*(?:ná»Ÿ\s*h[áº­a]u|no\s*hau|tdt\b|thá»•\s*cÆ°|tho\s*cu|tc\b|$))',
        t,
        re.IGNORECASE,
    )
    if m:
        result['frontage_m'] = float(m.group(1).replace(',', '.'))

    if result['frontage_m'] is None:
        m = re.search(
            r'(?:ngang|mat\s*tien|mt)\s*([\d]+[,.]?[\d]*)'
            r'(?=\s*(?:no\s*hau|tdt\b|tho\s*cu|tc\b|$))',
            t_fold,
            re.IGNORECASE,
        )
        if m:
            result['frontage_m'] = float(m.group(1).replace(',', '.'))

    return result


# ═══════════════════════════════════════════════════════════════════
# 5. THỔ CƯ
# ═══════════════════════════════════════════════════════════════════

def extract_tho_cu(text: str, total_area: Optional[float] = None) -> Dict[str, Optional[float]]:
    """
    Trả về {tho_cu_m2, tho_cu_ratio}.
    Patterns:
      "300m² thổ cư" → tho_cu_m2=300
      "thổ cư 60m²" → 60
      "TC 35m" → 35
      "TC full" / "full thổ" / "100% thổ cư" → ratio=1.0
      "thổ cư 88m2, đất vườn 50m2"
    """
    t = unicodedata.normalize("NFKC", text or "").lower()
    folded = _ascii_fold(t)
    result = {'tho_cu_m2': None, 'tho_cu_ratio': None}

    num = r'(\d+(?:[,.]\d+)?)'
    unit = r'(m[²2]?|mv)'
    label = r'(?:tho\s*cu|tho|tcu|tc|odt|dat\s*o(?:\s*do\s*thi)?)'

    def _value(raw: str) -> Optional[float]:
        return parse_area_number(raw)

    area = _value(total_area)

    def _negated(start: int) -> bool:
        before = folded[max(0, start - 20):start]
        return bool(re.search(r'\b(?:chua|khong|ko|k)\s*$', before))

    def _finish(val: float):
        result['tho_cu_m2'] = val
        if area and area > 0:
            result['tho_cu_ratio'] = round(val / area, 3)
        return result

    full_patterns = [
        # Source-backed broker spelling of "full thổ cư"; require the whole phrase.
        r'(?<![a-z0-9])(?:phun|fun)\s+tho\s*cu\b',
        rf'(?:full\s*{label}|{label}\s*(?:full|fun))',
        rf'100(?:[,.]0+)?\s*%\s*{label}',
        rf'{label}(?:\s|[.:：\-]){{0,8}}100(?:[,.]0+)?\s*%',
    ]
    for pat in full_patterns:
        m = re.search(pat, folded)
        if m and area and not _negated(m.start()):
            return _finish(area)

    # Compact broker forms:
    # "5x37tc 60m", "5x37tc.75m" => value after tc.
    # "10 x 24tc full/fun" => full residential, not depth=24.
    compact_full = re.search(
        rf'[x×\*]\s*\d+(?:[,.]\d+)?\s*(?:m\s*)?tc\s*(?:full|fun)\b',
        folded,
    )
    if compact_full and area and not _negated(compact_full.start()):
        return _finish(area)

    # "dat tho cu 6 x 31" describes a residential lot with dimensions.
    # The first number is frontage, not residential area.
    label_dimension_re = rf'(?<![a-z0-9]){label}\s*{num}\s*(?:m\s*)?[x\u00d7\*]\s*\d+(?:[,.]\d+)?'
    m = re.search(label_dimension_re, folded)
    if m and area and not _negated(m.start()):
        return _finish(area)

    # Three-value broker shorthand: frontage x depth x residential area.
    # The third value is residential area only when it is immediately
    # followed by an explicit residential-land label.
    three_value = re.search(
        rf'(?<!\d)\d+(?:[,.]\d+)?\s*(?:m\s*)?[x×\*]\s*'
        rf'\d+(?:[,.]\d+)?\s*(?:m\s*)?[x×\*]\s*'
        rf'{num}\s*(?:m[²2]?|mv)?\s*{label}\b',
        folded,
    )
    if three_value and not _negated(three_value.start()):
        value = _value(three_value.group(1))
        if value is not None and 5 <= value <= 10000:
            return _finish(value)

    label_matches = []
    compact_value_re = rf'[x×\*]\s*\d+(?:[,.]\d+)?\s*(?:m\s*)?tc\s*[\s.:：,\-]*{num}(?!\d)(?![,.]\d)\s*{unit}?'
    for m in re.finditer(compact_value_re, folded):
        val = _value(m.group(1))
        if val is not None and 5 <= val <= 10000 and not _negated(m.start()):
            label_matches.append((bool(m.group(2)), val))

    # Label before number: "thổ 60", "thổ sẵn 80", "100tc" variants
    # are common in Facebook broker posts.
    filler = r'(?:(?:\s|[.:：,\-])+(?:san|moi\s+lo|tung\s+lo|moi\s+nen|co)?)?'
    label_before_re = rf'(?<![a-z0-9]){label}{filler}\s*{num}(?!\d)(?![,.]\d)(?!\s*%)(?:\s*{unit})?(?![a-z])'
    for m in re.finditer(label_before_re, folded):
        val = _value(m.group(1))
        before = folded[max(0, m.start() - 12):m.start()]
        after = folded[m.end():m.end() + 12]
        if re.search(r'\bphong\s*$', before) or re.match(r'\s*phong\s+', after):
            continue
        if re.match(r'\s*(?:m\s*)?[x\u00d7\*]\s*\d', after):
            continue
        if val is not None and 5 <= val <= 10000 and not _negated(m.start()):
            label_matches.append((bool(m.group(2)), val))

    # Number before label: "300 tc", "60m2 odt", "có 200 thổ cư".
    # Skip total-area snippets like "125m2 thổ cư 60m2"; the real
    # residential value follows the label in those cases.
    number_before_re = rf'{num}(?!\d)(?![,.]\d)\s*{unit}?\s*{label}\b'
    for m in re.finditer(number_before_re, folded):
        val = _value(m.group(1))
        before = folded[max(0, m.start() - 4):m.start()]
        after = folded[m.end():m.end() + 24]
        following_value = re.match(
            rf'\s*(?:[.:：,\-]|\s)*(?:san|moi\s+lo|tung\s+lo)?\s*{num}',
            after,
        )
        # A following room/front count (e.g. "2 mặt tiền") is not a
        # competing residential area; apply the same valid-value range.
        following_area = _value(following_value.group(1)) if following_value else None
        has_value_after_label = following_area is not None and 5 <= following_area <= 10000
        if re.search(r'[x×\*]\s*$', before):
            continue
        if has_value_after_label:
            continue
        if val is not None and 5 <= val <= 10000 and not _negated(m.start()):
            label_matches.append((bool(m.group(2)), val))

    if label_matches:
        matches = label_matches
        if area and area > 0:
            valid = [item for item in matches if item[1] <= area * 1.05]
            if valid:
                matches = valid
        _, val = next((item for item in matches if item[0]), matches[0])
        return _finish(val)

    # Bare "5x30 thổ cư." usually means the whole lot is residential.
    bare_full_re = rf'\d+(?:[,.]\d+)?\s*(?:m)?\s*[x×\*]\s*\d+(?:[,.]\d+)?\s*(?:m)?[^\n]{{0,16}}{label}\s*(?:[).,;]|$)'
    m = re.search(bare_full_re, folded)
    if (
        m
        and area
        and not _negated(m.start())
        and not re.search(rf'\b(?:chua|khong|ko|k)\s+{label}', m.group(0))
    ):
        return _finish(area)

    return result


# ═══════════════════════════════════════════════════════════════════
# 6. LỘ GIỚI ĐƯỜNG (ROAD WIDTH)
# ═══════════════════════════════════════════════════════════════════

def extract_road_width(text: str) -> Optional[float]:
    """
    Trả về lộ giới đường (m).
    Patterns:
      "đường nhựa rộng 7m" → 7.0
      "đường 12m" → 12.0
      "lộ giới 22m" → 22.0
      "đường bê tông 4m" → 4.0
      "đường nhựa lớn 22m thông" → 22.0
    """
    t = text.lower()
    folded = _ascii_fold(t)

    patterns = [
        r'lo\s*gioi\s*([\d]+[,.]?[\d]*)\s*m',
        r'duong\s*(?:nhua|be\s*tong|dat|lien\s*xa|noi\s*bo)?(?:\s*rong)?\s*([\d]+[,.]?[\d]*)\s*m',
        r'rong\s*([\d]+[,.]?[\d]*)\s*m\b',
        r'lộ\s*giới\s*([\d]+[,.]?[\d]*)\s*m',
        r'đường\s*(?:nhựa|bê\s*tông|đất|liên\s*xã|nội\s*bộ)?(?:\s*rộng)?\s*([\d]+[,.]?[\d]*)\s*m',
        r'rộng\s*([\d]+[,.]?[\d]*)\s*m\b',
    ]
    for pat in patterns:
        m = re.search(pat, t)
        if m:
            val = float(m.group(1).replace(',', '.'))
            if 2 <= val <= 60:  # lộ giới hợp lý
                # Reject only when this candidate ends the frontage phrase;
                # an earlier nearby lot width must not hide a later road width.
                local = folded[max(0, m.start() - 26):m.end()]
                if re.search(
                    r"\b(?:mat\s*tien|ngang|mat\s+ngang)\s*(?:dat\s*)?(?:rong\s*)?"
                    r"\d+(?:[,.]\d+)?\s*m\b$",
                    local,
                ):
                    continue
                return val
    return None


# ═══════════════════════════════════════════════════════════════════
# 7. LOẠI ĐƯỜNG & ROAD TIER
# ═══════════════════════════════════════════════════════════════════

def extract_road_type(text: str) -> str:
    """Trả về canonical road_type."""
    normalized = unicodedata.normalize("NFKC", text or "")
    t = normalized.lower()
    folded = _ascii_fold(normalized)
    # Observed concrete typos need a road label and explicit width. Normalize
    # only existing direct surfacing, not nearby/planned roads or house material.
    for material in reversed(list(re.finditer(
        r'\bduong\s+(bettong|be\s+tog|petong)\b'
        r'\s+\d+(?:[.,]\d+)?\s*m\b(?![²2])', folded,
    ))):
        before = re.split(r'[,.;\n\r]', folded[:material.start()])[-1]
        after = re.split(r'[,.;\n\r]', folded[material.end():])[0]
        if re.search(r'\b(?:gan|cach|sat|ke|ra|du\s+kien|quy\s+hoach|sap|se)\b', before):
            continue
        if re.search(r'\b(?:du\s+kien|quy\s+hoach|sap|se)\b', after):
            continue
        folded = folded[:material.start(1)] + 'be tong' + folded[material.end(1):]
    # Existing asphalt frontage can override only weak slash/car-access guesses.
    # Keep concrete/earth, explicit alleys and nearby/planned main roads intact.
    explicit_asphalt = not re.search(
        r'be\s*tong|duong\s+dat|dat\s+hien\s+huu|(?:ba|3)\s*gac|'
        r'xe\s*may|hem\s*nho|duong\s*nho\s*hep|'
        r'\bhem\s*(?:oto|o\s*to|xe\s*hoi)\b|'
        r'\b(?:mtkd|mt\s*kd|mat\s*tien\s*kinh\s*doanh)\b', folded,
    ) and any(
        not re.search(
            r'(?:\b(?:gan|cach|sat|ke|tu|ra|nhanh|hem|ngo|loi|du\s+kien|quy\s+hoach)'
            r'(?:\s+ben)?(?:\s+(?:mat\s+tien|truc))?|\d+\s*/)\s*$', folded[:m.start()],
        ) and not re.match(
            r'\s*(?:lon\s*|\d+(?:[,.]\d+)?\s*m\s*)?cach\b|'
            r'[^.;\n]{0,30}\b(?:du\s+kien|quy\s+hoach|ben\s+ngoai)\b',
            folded[m.end():],
        )
        for m in re.finditer(r'\bduong\s+nhua\b', folded)
    )
    if not explicit_asphalt and re.search(r'(?:^|\b)(?:dat|nha|ban)?\s*\d+\s*/\s*[a-z]', folded[:500]):
        return 'be_tong'
    if re.search(r'(?:duong|hem|ngo|loi)\s*(?:ba|3)\s*gac|(?:ba|3)\s*gac', folded):
        return 'hem_ba_gac'
    if re.search(r'xe\s*may|hem\s*nho|duong\s*nho\s*hep', folded):
        return 'hem_xe_may'
    if re.search(r'(?:duong|hem)\s*(?:oto|o\s*to|xe\s*hoi)|(?:oto|o\s*to|xe\s*hoi)\s*(?:vao|toi|den|thong)', folded):
        # Explicit concrete-road evidence beats generic car access, not an
        # explicit car alley or a nearby road / concrete building material.
        concrete_roads = re.finditer(r'\bduong\s+be\s*tong\b', folded)
        if not re.search(r'\bhem\s+(?:oto|o\s*to|xe\s*hoi)\b', folded) and any(
            not re.search(r'\b(?:gan|cach)\s*$', folded[:m.start()])
            for m in concrete_roads
        ):
            return 'be_tong'
        if explicit_asphalt:
            return 'duong_nhua'
        return 'hem_xe_hoi'
    if re.search(r'\b(?:mtkd|mt\s*kd|mat\s*tien\s*kinh\s*doanh)\b', folded):
        return 'mat_tien_kinh_doanh'
    # ASCII folding must not turn the locality "Bình Dương Đất ..." into
    # an earth-road label. A separate real "đường đất" remains evidence.
    surface_folded = re.sub(r'\bbinh\s+duong\b', ' ', folded)
    if 'đường đất' in t or 'duong dat' in surface_folded or 'dat hien huu' in folded:
        return 'duong_dat'
    if 'bê tông' in t or 'be tong' in folded or 'betong' in folded:
        return 'be_tong'
    if re.search(r'\b(?:cach|gan)\s+(?:duong\s+)?nhua\b', folded):
        return 'unknown'
    # Planned surfacing is not an existing asphalt surface. Mask only the
    # prospective phrase, retaining any separate current-surface evidence.
    surface_text = re.sub(
        r'\b(?:chuan\s+bi|sap)\s+(?:rai|do)\s+(?:(?:nhua|asphalt)\b\s*)+',
        ' ', folded,
    )
    if 'nhua' in surface_text or 'asphalt' in surface_text:
        return 'duong_nhua'
    if re.search(r'\b(?:mat\s*tien|\bmt\b)\s+(?:duong\s+)?d?x\b', folded):
        return 'duong_nhua'
    if re.search(r'\bdx\s*\d{2,3}\b', folded):
        return 'duong_nhua'
    if re.search(r'\b(?:db|dh|dha|da|dl|dj|ni|nj|ng|nh|ne|de|na|nf|dk)\s*\d+[\da-z]*\b', folded):
        return 'duong_nhua'
    return 'unknown'


# ── Road Tier ────────────────────────────────────────────────────────
# Tier 1 — Mặt tiền đường có tên (lộ giới phân biệt sau khi có đủ data)
# Tier 2 — Mặt tiền đường DX / đường có mã hoặc tên rõ.
# Tier 3 — Đường hẻm/bê tông ≥5m (ô tô thoải mái) + hẻm default (no width info)
# Tier 4 — Đường hẻm/bê tông 3–5m (ô tô khó)
# Tier 5 — Đường hẻm/bê tông <3m (xe máy)
# 0     — Không rõ (neutral, không điều chỉnh fair value)
# ─────────────────────────────────────────────────────────────────────

# Whitelist đường có tên tại Tân An / Thủ Dầu Một (từ data thực tế)
# Cập nhật thêm khi có thêm data hoặc khi user confirm
# QL13 bị loại trừ: commercial, không so sánh chung với đất ở
_NAMED_ROADS = [
    # --- Tân An / TBH (original 14) ---
    'lê chí dân', 'mạc đĩnh chi', 'phan đăng lưu', 'nguyễn thị hiếu',
    'hồ văn cống', 'huỳnh thị hiếu', 'võ cái', 'lò lu', 'nguyễn tri phương',
    'trần văn ơn', 'đinh bộ lĩnh', 'hùng vương', 'trần hưng đạo',
    'lê hồng phong', 'cách mạng tháng 8',
    # --- Mở rộng TDM (from data analysis 2026-05-06) ---
    'phạm ngọc thạch', 'nguyễn chí thanh', 'huỳnh văn luỹ', 'huỳnh văn lũy',
    'nguyễn đức thuận', 'bùi quốc khánh', 'bùi ngọc thu',
    'mỹ phước tân vạn', 'đại lộ bình dương',
    'tạo lực', 'trần ngọc lên', 'thích quảng đức',
    'nguyễn thị minh khai', 'nguyễn văn trỗi', 'võ văn kiệt',
    'lào cai', 'phạm thị tân', 'nguyễn văn linh', 'ngô gia tự',
    'nguyễn hữu cảnh', 'trần bình trọng', 'nguyễn thái bình',
    'nguyễn văn tiết', 'tô vĩnh diện', 'nguyễn bình',
    'yersin', 'bạch đằng', 'lý thường kiệt',
    # --- Bổ sung TDM (2026-05-07) ---
    'lê lợi', 'nguyễn trãi', 'chu văn an', 'nguyễn du', 'phan bội châu',
    'ngô quyền', 'đinh tiên hoàng', 'hoàng văn thụ', 'nguyễn an ninh',
    'trần phú', 'lạc long quân', 'tô hiệu', 'nguyễn thái học',
    # KHÔNG thêm QL13 — commercial, không so sánh chung với đất ở
]

# Regex bê tông/hẻm + số mét
_BT_WIDTH_RE = re.compile(
    r'(?:bê\s*tông|be\s*tong|hẻm|hem|đường\s*hẻm|duong\s*hem|ngõ|ngo)\s*'
    r'(?:(?:xe\s*hơi|ô\s*tô|ôtô|oto|thông|bê\s*tông|be\s*tong|rộng)\s*)?'
    r'(?:rộng\s*)?(\d+(?:[,.]\d+)?)\s*m\b',
    re.IGNORECASE
)

# Regex lộ giới đường — bắt "lộ giới 8m", "lộ 6m", "đường nhựa 6m", "MT 30m", "mặt tiền 6m"
# Logic giá trị: dùng để infer Tier 2 khi có width mặt đường rõ ràng
_ROAD_WIDTH_RE = re.compile(
    r'(?:lộ(?:\s*giới)?|lo(?:\s*gioi)?|mặt\s*tiền|mat\s*tien|\bmt\b|'
    r'đường(?:\s*(?:nhựa|bê\s*tông))?|duong(?:\s*(?:nhua|be\s*tong))?)'
    r'\s*(?:rộng\s*)?(\d+(?:[,.]\d+)?)\s*m\b',
    re.IGNORECASE
)

# Broker typo: "đường 4m2" often means road width 4m, not 4m² area.
_ROAD_WIDTH_M2_TYPO_RE = re.compile(
    r'(?:đường|duong|hẻm|hem|ngõ|ngo|lộ|lo)\s*(?:rộng\s*)?(\d+(?:[,.]\d+)?)\s*m2\b',
    re.IGNORECASE,
)

# Chuẩn hóa biến thể ô tô (thiếu dấu, liền chữ)
_AUTO_RE = re.compile(r'(?:ô\s*tô|ôtô|oto|xe\s*hơi|xe\s*tải)', re.IGNORECASE)
_AUTO_ROAD_RE = re.compile(
    r'(?:đường|duong|hẻm|hem|ngõ|ngo|lối|loi)\s*[^,.;\n]{0,25}'
    r'(?:ô\s*tô|ôtô|oto|xe\s*hơi|xe\s*tải)|'
    r'(?:ô\s*tô|ôtô|oto|xe\s*hơi|xe\s*tải)\s*[^,.;\n]{0,25}'
    r'(?:vào|tới|đến|ra\s*vào|thông)\s*(?:đất|nhà|cửa)?',
    re.IGNORECASE,
)

# DX road pattern
_DX_RE = re.compile(r'\b(?:d|đ)x\s*\.?\s*\d{2,3}\b', re.IGNORECASE)

# Chỉ dấu "không phải mặt tiền chính" — áp cho cả DX và đường nhựa.
# (User feedback: "nhánh DX là tier 3", "gần DX65 chứ k phải thuộc DX65",
#                 "1 xẹt đường nhựa thuộc tier 3", "cách DX 30m")
# Tín hiệu "nhánh/xẹt/xẹc" — chắc chắn không phải mặt đường chính (vị trí bất kỳ)
# xẹc/xẹt = variant cách viết của "1 block off" trong BĐS miền Nam
_NHANH_XEET_RE = re.compile(
    r'\bnhánh\b|\bnhanh\s+(?:\d+|đường|duong|dx\d*|hẻm|hem)\b|\bx[ẹe][ct]\b|1\s*x[ẹe][ct]',
    re.IGNORECASE,
)
# Tín hiệu "gần/cách" — chỉ có ý nghĩa khi nằm TRƯỚC DX/đường.
# "gần DX65" = không trên DX → tier 3. "DX25 gần chợ" = trên DX, gần chợ → tier 2.
_GAN_CACH_RE = re.compile(r'\bg[ầa]n\b|\bc[áa]ch\b|\bngay\b', re.IGNORECASE)

# "Sân ô tô / chỗ đậu ô tô" = vị trí đậu xe TRONG nhà, KHÔNG phải đường vào.
# (User feedback: "sân ô tô chứ không phải đường ô tô")
_SAN_AUTO_RE = re.compile(
    r'sân\s*(?:ô\s*tô|ôtô|oto|xe\s*hơi)|chỗ\s*(?:đậu|đỗ)\s*(?:ô\s*tô|ôtô|oto|xe\s*hơi)',
    re.IGNORECASE,
)

# Hẻm/đường quá nhỏ: ba gác/xe máy.
_SMALL_ACCESS_RE = re.compile(
    r'(?:đường|duong|hẻm|hem|ngõ|ngo|lối|loi)\s*(?:xe\s*)?(?:ba|3)\s*gác|'
    r'(?:xe\s*)?(?:ba|3)\s*gác\s*(?:vào|tới|đến|ra\s*vào)?|'
    r'(?:xe\s*máy|xe\s*may|hẻm\s*nhỏ|hem\s*nho|đường\s*nhỏ\s*hẹp|duong\s*nho\s*hep)',
    re.IGNORECASE,
)

# Có đường/hẻm thông nhưng không rõ bề rộng/chất liệu: xem như hẻm/đường nội bộ cần kiểm tra.
_ROAD_THONG_RE = re.compile(
    r'(?:đường|duong|hẻm|hem|ngõ|ngo)\s+thông(?:\s+(?:tứ|tu|4)\s+hướng|\s+dài)?',
    re.IGNORECASE,
)

# Tín hiệu mặt tiền — dùng raw pattern để \b là word boundary (không phải backspace)
_MT_RE = re.compile(r'mặt tiền|mat tien|mặt phố|mat pho|mặt đường|mat duong|\bmt\b', re.IGNORECASE)

# "Mặt lộ" / "tiếp giáp đường" — Tier 2 signals bị thiếu trong cascade cũ
_MAT_LO_RE = re.compile(
    r'mặt\s*lộ|mat\s*lo|tiếp\s*giáp\s*đường|tiep\s*giap\s*duong|'
    r'sát\s*đường\s*(?:lớn|chính|nhựa)|sat\s*duong\s*(?:lon|chinh|nhua)',
    re.IGNORECASE,
)

# "Đường số X" — đường địa phương đánh số (Bình Dương), thường là Tier 2
_DUONG_SO_RE = re.compile(r'(?:đường|duong)\s*(?:số|so)\s*\d+', re.IGNORECASE)

# Mỹ Phước/KCN grid road codes that brokers often write as "đường TC 1A", "đường DB6".
_MP_CODED_ROAD_RE = re.compile(
    r'(?:đường|duong)\s+(?:tc|db|dh|dha|da|dl|dj|ni|ng|nh|ne|de|na)\s*[\da-z]+\b',
    re.IGNORECASE,
)

_HEM_RE = re.compile(r'\b(?:hẻm|hem|hẽm|ngõ|ngo)\b', re.IGNORECASE)


def _has_clear_named_road_reference(text: str) -> bool:
    if not text:
        return False
    folded = _ascii_fold(unicodedata.normalize("NFKC", text).lower())
    road_context_re = re.compile(
        r'(?:duong|mat\s*tien|mat\s*duong|\bmt\b|tiep\s*giap|sat\s*duong|lo\s*gioi)'
        r'[^,.;\n]{0,35}$',
        re.IGNORECASE,
    )
    landmark_context_re = re.compile(
        r'(?:gan|cach|truong|cho|benh\s*vien|bv|ubnd|kcn|khu\s*cong\s*nghiep)'
        r'[^,.;\n]{0,35}$',
        re.IGNORECASE,
    )
    for road in _NAMED_ROADS:
        needle = _ascii_fold(road)
        start = 0
        while True:
            idx = folded.find(needle, start)
            if idx < 0:
                break
            before = folded[max(0, idx - 60):idx]
            if road_context_re.search(before) and not landmark_context_re.search(before):
                return True
            start = idx + len(needle)
    return False


def extract_road_tier(title: str, description: str = '') -> int:
    """
    Phân loại đường thành 4 tier cho mục đích định giá.

    Returns:
        0 — không rõ (neutral, treat như Tier 2 — không apply multiplier)
        1 — Mặt tiền đường có tên (Lê Chí Dân, Nguyễn Thị Hiếu...) — 2x DX
        2 — Đường DX / đường có mã hoặc tên rõ — baseline (= median)
        3 — Hẻm bê tông xe hơi vào được (>3m)
        4 — Hẻm xe máy (<3m)

    Calibration (từ user):
        Đường tên ≥ 2× đường DX
        Đường có mã/tên rõ ≥ đường nhựa không tên/hẻm base
        Ngưỡng phân biệt: 3m (xe hơi vào được hay không)
        QL13 → KHÔNG phân Tier 1 (commercial, bỏ qua)

    Cascade (ưu tiên từ trên xuống):
        1. Tên đường whitelist + mặt tiền → Tier 1
        2. DX (bất kể MT hay không) → Tier 2
        3. Mặt tiền/đường nhựa không tên (không hẻm context) → Tier 3
        4. Đường nhựa thông thường (không hẻm context) → Tier 3
        5. Parse width "bê tông/hẻm Xm": ≥3m → Tier 3, <3m → Tier 4
        6. Keyword ô tô/xe tải không có width → Tier 3
        7. Keyword hẻm/ngõ không có width → Tier 3 (default xe hơi vào được)
        8. Xe máy / hẻm nhỏ → Tier 4
        9. Không có tín hiệu → 0 (neutral)
    """
    text = unicodedata.normalize("NFKC", title + ' ' + (description or '')).lower()
    # Nearby district routes also match the broad My Phuoc DH grid pattern.
    # Exclude only those qualified code mentions from tier evidence; retain
    # other direct-road mentions and leave location/width extraction untouched.
    text, nearby_dh_count = re.subn(
        r'(\b(?:gần|gan|cách|cach|sát|sat)\s+'
        r'(?:(?:đường|duong)\s+)?(?:(?:lớn|lon)\s+)?)'
        r'[dđ]h\s*\d{3}\b',
        ' ', text,
    )
    title_lower = unicodedata.normalize("NFKC", title or "").lower()
    text_fold = _ascii_fold(text)
    title_fold = _ascii_fold(title_lower)
    has_mt   = bool(_MT_RE.search(text))
    has_hem  = bool(_HEM_RE.search(text))
    has_auto = bool(_AUTO_RE.search(text))
    has_auto_road = bool(_AUTO_ROAD_RE.search(text))
    # Loại false positive: "sân ô tô" / "chỗ đậu ô tô" là chỗ đậu xe trong nhà.
    # Nếu cùng tin có "đường/hẻm oto" riêng thì vẫn giữ tín hiệu đường.
    if has_auto and _SAN_AUTO_RE.search(text) and not has_auto_road:
        has_auto = False
    has_nhua = 'nhựa' in text or 'nhua' in text_fold
    # Logic giá trị: "kinh doanh"/"mtkd" = mặt tiền kinh doanh = đường lớn → Tier 2
    has_kd   = any(kw in text_fold for kw in ['mtkd', 'mt kd', 'kinh doanh', 'mt kinh doanh'])

    # --- Title-specific signals (title authoritative, desc can mention "hẻm" as nearby) ---
    has_mt_title = bool(_MT_RE.search(title_lower))
    has_kd_title = any(kw in title_fold for kw in ['mtkd', 'mt kd', 'kinh doanh'])
    has_hem_title = bool(_HEM_RE.search(title_lower))
    # "nhánh / xẹt / xẹc / N/" trong title = ngõ nhánh, không phải mặt tiền chính
    # N/ = ký hiệu hẻm số N (VD: "2/ Huỳnh Văn Luỹ" = hẻm thứ 2 đường Huỳnh Văn Luỹ)
    has_nhanh_title = bool(re.search(
        r'\bnhánh\b|\bnhanh\s+(?:\d+|đường|duong|dx\d*|hẻm|hem)\b|\bx[ẹe][ct]\b|1\s*x[ẹe][ct]|\b\d+\s*/',
        title_lower, re.IGNORECASE,
    ) or re.search(
        r'\bnhanh\s+(?:\d+|duong|dx\d*|hem)\b|\bx[ee][ct]\b|1\s*x[ee][ct]|\b(?:1\s*)?s(?:ec|et)\b|\b\d+\s*/',
        title_fold, re.IGNORECASE,
    ))

    # Pre-extract road width (mặt đường) — dùng trong nhiều nhánh logic.
    # "đường 3m" / "đường nhựa 3m" / "lộ giới 8m" → road_width = 3.0 / 8.0
    # Chỉ skip khi TITLE nói hẻm — desc có thể đề cập hẻm gần đó
    road_width = None
    _m_w = _ROAD_WIDTH_RE.search(text) or _ROAD_WIDTH_M2_TYPO_RE.search(text)
    if _m_w and not has_hem_title:
        try:
            _w = float(_m_w.group(1).replace(',', '.'))
            if 1 <= _w <= 60 and not (_m_w.re is _ROAD_WIDTH_M2_TYPO_RE and _w > 12):
                road_width = _w
        except (ValueError, IndexError):
            pass

    # Pre-check nhánh/xẹt trong toàn text — chỉ dấu "đường nhánh" mạnh.
    # "nhánh 114" / "1 xẹt Huỳnh Thị Hiếu" → nên là Tier 3 dù không có width / DX.
    has_nhanh_strong = bool(
        _NHANH_XEET_RE.search(text)
        or re.search(r'\b(?:1\s*)?s(?:ec|et)\b', text_fold, re.IGNORECASE)
        or re.search(r'(?:^|\D)\d+\s*/\s*[a-z]', text_fold, re.IGNORECASE)
    )
    near_nhua_only = bool(re.search(r'\b(?:cach|gan)\s+(?:duong\s+)?nhua\b', text_fold))

    # --- Đường quy hoạch Mỹ Phước (config-driven) ---
    from config.area_profiles import detect_subward_from_street
    _mp_sw, _mp_width, _mp_tier = detect_subward_from_street(text)
    if _mp_tier is not None:
        return _mp_tier

    if has_nhanh_strong and not _DX_RE.search(text):
        return 3

    # "Đất 1/ Lê Hồng Phong" is a branch/alley address, even if the broker
    # later writes "mặt tiền kinh doanh nhựa"; treat as concrete car alley.
    if has_nhanh_title and not _DX_RE.search(text):
        return 3

    # --- Tier 1: Mặt tiền đường có tên (whitelist) ---
    # _MT_RE đã fix — \bmt\b bây giờ là word boundary đúng (không phải backspace).
    desc_lower = (description or '').lower()

    # Hẻm trong desc CÓ số đo chiều rộng = đường vào thực của property (không phải landmark nearby).
    # Dùng để chặn Tier 2 gate khi title có "mặt tiền" nhưng desc mô tả "hẻm 4m bê tông".
    _has_hem_road_in_desc = bool(_BT_WIDTH_RE.search(desc_lower))

    # PRIMARY: named road trong TITLE + MT (title hoặc desc) + không hẻm/nhánh trong title
    _road_in_title = _has_clear_named_road_reference(title_lower)
    if _road_in_title and not _DX_RE.search(title_lower) and not has_hem_title and not has_nhanh_title:
        # Cần tín hiệu MT — loại "cách Nguyễn Chí Thanh 50m" (proximity, không có MT)
        if has_mt_title or has_kd_title or has_mt or has_kd:
            return 1

    # SECONDARY: named road trong DESC + MT trong TITLE + không hẻm anywhere + không DX
    # Bắt các listing mà agent ghi tên đường trong desc (e.g., "NHÀ MẶT TIỀN – Hồ Văn Cống")
    # Điều kiện chặt hơn PRIMARY để tránh false positive từ landmark mentions.
    if not has_hem and not has_nhanh_strong and not _DX_RE.search(text):
        _road_in_desc = _has_clear_named_road_reference(desc_lower)
        if _road_in_desc and not _road_in_title:
            # MT phải có trong TITLE (không chỉ desc) — loại "gần đường XYZ" trong title
            if has_mt_title or has_kd_title:
                return 1

    # --- DX road: default Tier 2 (mặt tiền DX hoặc khẳng định trên DX). ---
    # Down-grade → Tier 3 khi:
    #   a) "nhánh/xẹt" xuất hiện bất kỳ xung quanh DX
    #   b) "gần/cách" xuất hiện TRƯỚC DX (= listing gần DX, không trên DX)
    #   c) "hẻm" xuất hiện TRƯỚC DX trong chuỗi (= hẻm dẫn đến/gần DX)
    # "DX25 gần chợ" = trên DX, gần chợ → vẫn Tier 2.
    m_dx = _DX_RE.search(text)
    if m_dx:
        s, e = m_dx.span()
        branch_context = text[max(0, s - 25):min(len(text), e + 10)]
        before_dx = text[max(0, s - 25):s]
        hem_before = bool(_HEM_RE.search(before_dx))
        if re.search(r'(?:^|\D)\d+\s*/\s*$', before_dx, re.IGNORECASE):
            return 3
        if (_NHANH_XEET_RE.search(branch_context)  # nhánh/xẹt tied to the DX code
                or _GAN_CACH_RE.search(before_dx)   # gần/cách TRƯỚC DX
                or hem_before):                     # hẻm TRƯỚC DX
            return 3
        return 2

    # Explicit numbered local streets are tier 2, not unnamed asphalt.
    # A nearby route, alley, or unit-bearing measurement must not promote it.
    if not has_hem and not _has_hem_road_in_desc:
        for local_road in re.finditer(
            r'\b(?:duong|mat\s*tien|mt)\s+(?:duong\s+)?'
            r'(?:(?:nhua|be\s+tong)\s+)?'
            r'(?:an\s+tay\s+0\d{2}|khanh\s+binh\s+\d{1,4}[a-d]?)'
            r'(?!\w|[.,]\d|\s*(?:m|km)(?:2|²)?\b)', text_fold,
        ):
            before = re.split(r'[.,;\n\r]', text_fold[max(0, local_road.start() - 80):local_road.start()])[-1]
            if not re.search(r'\b(?:gan|cach|sat|ke|canh|doi\s*dien|thong\s*ra|noi\s*ra|thong\s*tu|xuong|ra)\b', before):
                return 2

    # --- Unnamed asphalt road / business frontage ---
    # Block bằng has_hem_title + _has_hem_road_in_desc:
    #   has_hem_title: hẻm trong TITLE → không phải mặt tiền đường lớn
    #   _has_hem_road_in_desc: desc có "hẻm Xm" có số đo → đó là đường vào thực, không phải hẻm lân cận
    if (has_mt or has_kd) and has_nhua and not has_hem_title and not _has_hem_road_in_desc:
        if near_nhua_only:
            return 3
        # Nhánh/xẹt đường nhựa → Tier 3 (user: "1 xẹt đường nhựa thuộc tier 3")
        if has_nhanh_strong:
            return 3
        # Unnamed asphalt road is not enough evidence for tier 2.
        return 3

    if (
        any(kw in text for kw in ['bê tông', 'be tong'])
        and re.search(r'\b(?:2|hai)\s+mặt\s+đường\b|\b(?:2|hai)\s+mat\s+duong\b|mặt\s+đường\s+trước\s+sau|mat\s+duong\s+truoc\s+sau', text)
    ):
        return 3

    # Generic MT/MTKD without a clear road name/code is not tier 1/2 evidence.
    if (has_mt or has_kd) and not has_hem_title and not _has_hem_road_in_desc:
        return 3

    # --- Tier 2: Đường nhựa thông thường, không hẻm title ---
    if has_nhua and not has_hem_title and not _has_hem_road_in_desc:
        if near_nhua_only:
            return 3
        # Nhánh/xẹt đường nhựa → Tier 3
        if has_nhanh_strong:
            return 3
        # Unnamed asphalt road is not enough evidence for tier 2.
        return 3

    # --- Tier 2: Signals bổ sung (2026-05-07) ---
    # "Mặt lộ" / "tiếp giáp đường" / "sát đường lớn" — viết tắt/biến thể của mặt tiền
    if _MAT_LO_RE.search(text) and not has_hem_title:
        return 2

    # "Đường nội bộ" / "lộ nội bộ" — đường trong KDC, thường rải nhựa
    if any(kw in text for kw in ['đường nội bộ', 'duong noi bo', 'lộ nội bộ', 'lo noi bo', 'nội khu', 'noi khu']) and not has_hem_title:
        return 2

    # "Đường số X" — đường địa phương đánh số (khác DX), thường là đường nhựa Tier 2
    if _DUONG_SO_RE.search(text) and not has_hem_title:
        return 2

    # "Đường TC 1A" / "đường DB6" — mã đường nội khu Mỹ Phước/KCN, thường là đường quy hoạch.
    if _MP_CODED_ROAD_RE.search(text) and not has_hem_title:
        return 2

    # "Lộ giới" without a clear road code/name is width-only road evidence.
    if ('lộ giới' in text or 'lo gioi' in text) and not has_hem_title:
        return 3

    # Logic giá trị: lộ giới/đường có width đo được — width quyết định tier.
    # "đường 6m" / "lộ giới 8m" không hẻm + có chỉ dấu mặt tiền/nhựa → Tier 3 nếu không có mã/tên đường rõ.
    # "lộ 6m" / "đường 3m" hoặc "đường 4m bê tông" hoặc "nhánh đường 5m" → Tier 3.
    m_road = _ROAD_WIDTH_RE.search(text) or _ROAD_WIDTH_M2_TYPO_RE.search(text)
    if m_road and not has_hem_title:
        try:
            width = float(m_road.group(1).replace(',', '.'))
            if m_road.re is _ROAD_WIDTH_M2_TYPO_RE and width > 12:
                raise ValueError
            if 3 <= width <= 60:      # sanity — loại "300m²", "1500m"
                # Nhánh / xẹt → Tier 3 (đường nhánh nhỏ)
                if _NHANH_XEET_RE.search(text):
                    return 3
                # Đường bê tông (xe hơi vào được nhưng KHÔNG phải đường nhựa lớn) → Tier 3
                if any(kw in text for kw in ['bê tông', 'be tong']):
                    return 3
                # Width-only evidence is tier 3 unless an earlier clear road name/code matched.
                if width < 5 and not has_mt and not has_kd and not has_nhua:
                    return 4 if width < 3 else 3
                return 3
        except (ValueError, IndexError):
            pass

    # --- Parse chiều rộng bê tông/hẻm ---
    m = _BT_WIDTH_RE.search(text)
    if m:
        width = float(m.group(1).replace(',', '.'))
        if width >= 3:
            return 3   # xe hơi vào được
        return 4       # xe máy <3m

    # Ba gác/xe máy/hẻm nhỏ là đường vào hẹp, phải xét trước fallback hẻm default.
    if _SMALL_ACCESS_RE.search(text):
        return 4

    # Bê tông không có width → Tier 3 (default xe hơi vào được).
    # (User: "bê tông thì tier 3 rồi")
    if any(kw in text for kw in ['bê tông', 'be tong', 'btxm', 'bt xi măng']):
        return 3

    # Có chỉ dấu "nhánh / xẹt / 1/" (không cần DX/nhựa kèm) → Tier 3.
    # has_nhanh_title bắt "1/ Hồ Văn Cống" (hẻm ký hiệu theo kiểu địa chỉ VN)
    # (User: "Nhánh 114, hẻm bê tông là tier 3"; "1 xẹt Huỳnh Thị Hiếu là tier 3")
    if has_nhanh_strong or has_nhanh_title:
        return 3

    # Logic giá trị: ô tô/xe tải vào/tới/đậu — bắt thêm variants thiếu (oto/ôtô/xe hơi)
    if has_auto_road:
        return 3
    if (has_auto_road or has_auto) and any(kw in text for kw in [
        'vào', 'thông', 'đi', 'đậu', 'tới', 'đến', 'ra vào', 'đường', 'hẻm'
    ]):
        return 3

    # Đường/hẻm thông nhưng chưa rõ rộng/chất liệu: không nâng lên tier 2, chỉ ghi nhận là đường nội bộ/hẻm.
    if _ROAD_THONG_RE.search(text):
        return 3

    # --- Hẻm/ngõ không có width → Tier 3 (default hẻm ô tô vào được) ---
    if has_hem:
        return 3

    # Generic road class without a clear street name/code remains tier 3.
    if any(kw in text for kw in ['đê bao', 'de bao', 'bờ kè', 'bo ke', 'đường tỉnh', 'duong tinh', 'đường liên xã', 'duong lien xa', 'đường liên huyện', 'duong lien huyen']):
        return 3

    # --- Xe máy / hẻm nhỏ → Tier 4 ---
    if _SMALL_ACCESS_RE.search(text):
        return 4

    # A removed nearby DH landmark must not hide a recognized direct concrete
    # typo road. Reuse the surface guard and keep the existing width threshold.
    if nearby_dh_count and extract_road_type(text) == 'be_tong':
        concrete_width = re.search(
            r'\bduong\s+(?:bettong|be\s+tog|petong)\s+'
            r'(\d+(?:[.,]\d+)?)\s*m\b(?![²2])', text_fold,
        )
        if concrete_width:
            width = float(concrete_width.group(1).replace(',', '.'))
            if 1 <= width <= 60:
                return 3 if width >= 3 else 4

    return 0   # không rõ → neutral (treat như Tier 2, không điều chỉnh fair value)


# ═══════════════════════════════════════════════════════════════════
# 8. PHÁP LÝ
# ═══════════════════════════════════════════════════════════════════

def extract_legal(text: str) -> Dict[str, Any]:
    """
    Patterns:
      "SHR" / "sổ hồng riêng" → shr=True
      "GCN QSDĐ" / "sổ đỏ" → gcn=True
      "chưa có sổ" → no_so=True
      "đang làm sổ" → dang_lam_so=True
    """
    t = _ascii_fold(text)
    dang_lam_so = bool(re.search(r'dang lam so|dang hoan cong|dang cap(?: so)?|dang ra so|cho so', t))
    pending_so = bool(re.search(r'dang lam so|dang cap so|dang ra so|cho so', t))
    no_so = bool(re.search(
        r'chua co so|chua so|khong co so|khong so|vi bang|giay tay|giay viet tay',
        t,
    ) or pending_so)
    return {
        'has_shr':     bool(re.search(r'\bshr\b|so hong rieng', t)),
        'has_gcn':     bool(re.search(r'gcn|qsdd|so do|giay chung nhan', t)),
        'no_so':       no_so,
        'dang_lam_so': dang_lam_so,
        'has_so':      not no_so,  # default True; False chỉ khi ghi rõ không có sổ
    }


# ═══════════════════════════════════════════════════════════════════
# 9. LOẠI TÀI SẢN
# ═══════════════════════════════════════════════════════════════════
# Slug → broad type ("dat" | "nha" | "chung_cu" | "kho_xuong" | None)
# chốt nhánh trước, content refine trong nhánh (dat_nen, nha_dat vs nha_tro).
# Facebook (url_hint=None) đi cascade cũ với bổ sung kho_xuong detection.
#
# Thứ tự pattern matter: chung_cu / kho_xuong khớp TRƯỚC dat/nha vì có substring trùng.
# Ví dụ "ban-kho-nha-xuong-" chứa "-nha-" → nếu match "nha" trước sẽ sai.
_URL_HINT_PATTERNS = [
    # BatDongSan
    (re.compile(r'/ban-can-ho-chung-cu-|/ban-can-ho-'),                                       'chung_cu'),
    (re.compile(r'/ban-kho-nha-xuong-|/ban-nha-xuong-|/ban-kho-xuong-'),                      'kho_xuong'),
    (re.compile(r'/ban-dat-dat-nen-|/ban-dat-vuon-|/ban-dat-nong-nghiep-|/ban-dat-tho-cu-'),  'dat'),
    (re.compile(r'/ban-nha-dat-|/nha-dat-ban-|/ban-nha-rieng-|/ban-nha-mat-pho-|/ban-nha-pho-'), 'nha'),
    # Guland
    (re.compile(r'/mua-ban-can-ho-chung-cu-|/mua-ban-can-ho-|/mua-ban-chung-cu-'),            'chung_cu'),
    (re.compile(r'/mua-ban-kho-nha-xuong-|/mua-ban-nha-xuong-|/mua-ban-kho-xuong-'),          'kho_xuong'),
    (re.compile(r'/mua-ban-dat-tho-cu-|/mua-ban-dat-nen-|/mua-ban-dat-vuon-|/mua-ban-dat-nong-nghiep-'), 'dat'),
    (re.compile(r'/mua-ban-nha-mat-pho-|/mua-ban-nha-rieng-|/mua-ban-nha-pho-|/mua-ban-nha-tro-|/mua-ban-phong-tro-'), 'nha'),
]


def extract_url_hint(url: str) -> Optional[str]:
    """Trả 'dat' | 'nha' | 'chung_cu' | 'kho_xuong' | None.

    Dùng broad type encoded trong slug của BDS / Guland làm constraint cho
    `classify_property_type`. Facebook URLs không match → None → cascade cũ.
    """
    if not url:
        return None
    u = url.lower()
    for pat, hint in _URL_HINT_PATTERNS:
        if pat.search(u):
            return hint
    return None


# ═══════════════════════════════════════════════════════════════════
# Các loại canonical user-facing: dat_nen | nha_dat | chung_cu | nha_tro
#
# Cascade logic (ưu tiên từ trên xuống):
#   1. Keyword cứng vườn/CLN → dat_nen
#   2. Keyword cứng nhà/công trình → nha_dat
#   3. area > 1000m² + không có nhà → dat_nen
#   4. Còn lại → dat_nen (default Tân An)
#
# Source label mapping: normalize nhãn từ Guland/BDS về canonical.
# ═══════════════════════════════════════════════════════════════════

# Map nhãn raw từ nguồn → canonical (trước khi chạy cascade)
_SOURCE_LABEL_MAP = {
    # Guland labels
    'đất vườn':     'dat_nen',
    'đất nền':      'dat_nen',
    'nhà phố':      'nha_dat',   # Guland dùng "Nhà phố" cho cả nhà đất
    'nhà':          'nha_dat',
    'nhà trọ':      'nha_tro',
    # BatDongSan labels
    'Đất nền':      'dat_nen',
    'Đất vườn':     'dat_nen',
    'Nhà phố':      'nha_dat',
    'Nhà':          'nha_dat',
    'Nhà trọ':      'nha_tro',
    # Legacy extractor labels
    'dat_nen':      'dat_nen',
    'dat_vuon':     'dat_nen',
    'nha_dat':      'nha_dat',
    'nha_pho':      'nha_dat',
    'nha_cap4':     'nha_dat',
    'nha':          'nha_dat',
    'nha_tro':      'nha_tro',
    'dat_lon':      'dat_nen',
    # Kho/nhà xưởng — Guland / BDS
    'nhà kho/nhà xưởng': 'kho_xuong',
    'kho, nhà xưởng':    'kho_xuong',
    'kho nhà xưởng':     'kho_xuong',
    'Nhà xưởng':         'kho_xuong',
    'kho xưởng':         'kho_xuong',
    'nhà xưởng':         'kho_xuong',
    'kho_xuong':         'kho_xuong',
    # Chung cư variants
    'Chung cư':          'chung_cu',
    'Căn hộ':            'chung_cu',
    'chung cư':          'chung_cu',
    'căn hộ':            'chung_cu',
    'chung_cu':          'chung_cu',
}

# Keyword hard vườn/CLN vẫn nhận diện là đất.
_VUON_KW = [
    'đất vườn', 'đất cln', 'đất cây lâu năm', 'đất nông nghiệp',
    'đất rẫy', 'đất trồng', 'ao vườn', 'vườn cây', 'vườn trái cây',
    'đất ruộng', 'đất lúa', 'đất canh tác', 'cây ăn trái',
    'đê sông', 'đất đê', 'đất bãi',
]

# Keyword hard → nha_dat (có công trình trên đất)
_NHA_KW = [
    'bán nhà', 'cần bán nhà', 'chính chủ bán nhà',
    'nhà cấp 4', 'nhà cp4', 'nhà 1 trệt', 'nhà 2 tầng', 'nhà 3 tầng',
    'nhà mới xây', 'nhà mới', 'nhà ở', 'nhà riêng',
    'phòng ngủ', 'wc', 'nhà vệ sinh', 'nhà bếp', 'bếp ăn',
    'sân thượng', 'trệt lầu', 'diện tích xây dựng',
    'nhà mặt tiền', 'nhà kinh doanh',
    'căn nhà', 'ngôi nhà',
    'biệt thự',
]

# Keyword hard → kho_xuong (tách khỏi _NHA_KW vì giá/m² và logic định giá khác hẳn)
_KHO_XUONG_KW = [
    'nhà xưởng', 'kho xưởng', 'nhà kho', 'bán xưởng', 'cho thuê xưởng',
    'xưởng sản xuất', 'xưởng may', 'xưởng gỗ', 'xưởng cơ khí',
    'kho đang cho thuê', 'kho hiện hữu',
]

# Chung cư content detection — dùng cho cả url_hint=None override
_CHUNG_CU_RE = re.compile(
    r'\bchung\s*cư\b|\bcăn\s*hộ\b|\bbiconsi\b|\bblock\s*[a-z0-9]+\b',
    re.IGNORECASE,
)


_POTENTIAL_USE_BUILDING_RE = re.compile(
    r'\b(?:phu\s*hop|thich\s*hop|co\s*the|dat\s*de|de)\b.{0,80}'
    r'\b(?:lam|xay|xay\s*dung|kinh\s*doanh)\b.{0,180}'
    r'\b(?:toa\s*nha|van\s*phong|cong\s*ty|khach\s*san|can\s*ho|'
    r'chung\s*cu|nha\s*nghi|biet\s*thu|villa|nha\s*tro|phong\s*tro|can\s*tro)\b'
    r'(?:\s+dich\s+vu)?(?:\s*,\s*nha\s+o(?=\s*(?:[,.;…]|$)))?',
    re.IGNORECASE,
)


def _strip_potential_use_building_context(text: str) -> str:
    folded = _ascii_fold(text).replace("Ã„â€˜", "d").replace("Ã„Â", "d")
    folded = _ascii_fold(text)
    return _POTENTIAL_USE_BUILDING_RE.sub(" ", folded)


def _strip_nearby_chung_cu_context(text: str) -> str:
    """Remove apartment keywords when they describe a nearby landmark, not the asset."""
    folded = _ascii_fold(text).replace("Ä‘", "d").replace("Ä", "d")
    folded = _strip_potential_use_building_context(text)
    # An area-sized land block ("block 150m2") is not an apartment unit ID.
    # Keep other apartment/unit evidence intact, even in the same listing.
    if re.search(r'\b(?:lo\s+dat|dat\s+(?:nen|trong|kdc))\b', folded):
        folded = re.sub(
            r'\bblock\s*\d+(?:[,.]\d+)?\s*m(?:2|²)\b',
            ' ', folded, flags=re.IGNORECASE,
        )
    # Comparison targets ("thấp hơn cả chung cư") are not the offered asset.
    # Strip only that target phrase; retain other actual apartment/unit evidence.
    folded = re.sub(
        r'\b(?:re|thap)\s+hon\s+(?:ca\s+)?(?:gia\s+)?(?:chung\s*cu|can\s*ho)\b',
        ' ', folded, flags=re.IGNORECASE,
    )
    folded = re.sub(
        r'\b(?:gan|sat|canh|ke|doi\s*dien|cach|duong\s*vao)\b.{0,120}'
        r'\b(?:khu\s*do\s*thi|toa\s*nha|block|chung\s*cu|can\s*ho)\b.{0,80}'
        r'\b(?:block|chung\s*cu|can\s*ho)\b',
        ' ',
        folded,
        flags=re.IGNORECASE,
    )
    folded = re.sub(
        r'\b(?:gan|sat|canh|ke|doi\s*dien|cach|duong\s*vao)\b.{0,80}'
        r'\b(?:block|chung\s*cu|can\s*ho|biconsi)\b',
        ' ',
        folded,
        flags=re.IGNORECASE,
    )
    return folded


def _has_chung_cu_keyword(text: str) -> bool:
    folded = _ascii_fold(text).replace("Ä‘", "d").replace("Ä", "d")
    return bool(_CHUNG_CU_RE.search(text) or re.search(
        r'\bchung\s*cu\b|\bcan\s*ho\b|\bbiconsi\b|\bblock\s*[a-z0-9]+\b|'
        r'\bcan\s+[1-5]\s+phong\s+ngu\b',
        folded,
        flags=re.IGNORECASE,
    ))


def _is_social_housing_text(text: str) -> bool:
    """Detect NOXH/Becamex social-housing units, not land near that landmark."""
    t = _ascii_fold(text).replace("đ", "d").replace("Đ", "d")
    has_social_kw = bool(re.search(r'\bnha\s*(?:o\s*)?xa\s*hoi\b|\bnoxh\b', t))
    has_becamex_dinh_hoa = bool(re.search(r'\bbecamex\b.{0,40}\bdinh\s*hoa\b|\bdinh\s*hoa\b.{0,40}\bbecamex\b', t))
    has_unit_kw = bool(re.search(
        r'\bcan\s*ho\b|\bchung\s*cu\b|\bblock\s*[a-z0-9]+\b|'
        r'\btang\s*\d+\b|\blau\s*\d+\b|\b\d+\s*pn\b|\bpk\b|\bwc\b|'
        r'\bthang\s*may\b',
        t,
    ))
    has_land_asset_kw = bool(re.search(r'\bdat\b|\blo\s*dat\b|\bdat\s*nen\b|\btho\s*cu\b', t))
    if has_becamex_dinh_hoa and has_land_asset_kw and not has_social_kw and not has_unit_kw:
        return False
    if not (has_social_kw or has_becamex_dinh_hoa):
        return False

    is_land_near_landmark = bool(re.search(
        r'\b(?:dat|lo\s*dat|dat\s*nen|tho\s*cu)\b.{0,40}'
        r'\b(?:gan|sat|canh|ke|doi\s*dien|cach|duong\s*vao)\b.{0,50}'
        r'\b(?:nha\s*(?:o\s*)?xa\s*hoi|noxh|becamex\b.{0,25}dinh\s*hoa)\b',
        t,
    ))
    if is_land_near_landmark and not has_unit_kw:
        return False
    return True


def _is_kho_xuong_text(text: str) -> bool:
    """True nếu nội dung chỉ rõ kho/nhà xưởng (cho Facebook hoặc URL không rõ)."""
    if any(kw in text for kw in _KHO_XUONG_KW):
        return True
    folded = _ascii_fold(text).replace("đ", "d")
    return bool(re.search(
        r'\b(?:ban|can\s+ban|cho\s+thue)\s+(?:nha\s+)?(?:kho|xuong)\b|'
        r'\b(?:kho|xuong)\s+(?:dang\s+cho\s+thue|hien\s+huu)\b',
        folded,
        re.IGNORECASE,
    ))

# Keyword phủ định nhà (dùng để loại false positive nha_dat)
# 2026-05-05: cũng dùng để chặn nhầm đất nông nghiệp thành loại riêng.
_LAND_ONLY_KW = [
    'đất trống', 'không có nhà', 'chưa có nhà', 'đất ở',
    'đất thổ cư', 'đất phân lô', 'đất kdc', 'đất khu dân cư',
    'lô đất', 'đất nền',
    # 2026-05-05: thêm signal mặt tiền / kinh doanh — đất vườn không có
    'mặt tiền', 'mt kinh doanh', 'mt đường',
]

# Ngưỡng diện tích legacy; hiện mọi biến thể đất gom về dat_nen.
_AREA_VUON_THRESHOLD = 500.0

# Ngưỡng thổ cư legacy; hiện mọi biến thể đất gom về dat_nen.
_THO_CU_VUON_RATIO = 0.05

# Pattern đường DX (đường nhựa nội thị Bình Dương) → KHÔNG phải đất vườn
# VD: "đường dx117", "dx 121", "dx129"
_DX_ROAD_RE = re.compile(r'\bdx\s*\d{2,3}\b')


def _is_dx_road(text: str) -> bool:
    """True nếu tin rao nằm trên đường DX (đường nhựa nội thị Bình Dương)."""
    return bool(_DX_ROAD_RE.search(text))


# Constants used by both classify_property_type và _classify_dat_only
_PRICE_VUON_MAX = 8.0  # triệu/m² — đất nông nghiệp TDM thực tế 1-6, > 8 chắc chắn đô thị


def _classify_dat_only(
    text: str,
    area_m2: Optional[float],
    tho_cu_m2: Optional[float],
    price_per_m2: Optional[float],
    has_land_only_kw: bool,
    raw_source_label: str,
) -> str:
    """Nhánh khi slug đã chốt là 'dat' — chỉ chọn dat_nen.

    Bỏ qua nha_kw / strong_house. Vẫn áp các blocker (land_only_kw, price,
    DX road, area threshold) nhưng không tách đất vườn thành loại riêng.
    """
    _price_ok = (price_per_m2 is None or price_per_m2 <= _PRICE_VUON_MAX)

    # 1. Keyword vườn/CLN (blocked by land_only_kw / price)
    if any(kw in text for kw in _VUON_KW) and not has_land_only_kw and _price_ok:
        return 'dat_nen'

    # 2. Thổ cư < 5% — gần như toàn CLN
    if tho_cu_m2 is not None and area_m2 and area_m2 > 0:
        if (tho_cu_m2 / area_m2) < _THO_CU_VUON_RATIO and not has_land_only_kw:
            return 'dat_nen'

    # 3. Land-only keyword (lô đất, đất nền, mặt tiền) → dat_nen
    if has_land_only_kw:
        return 'dat_nen'

    # 4. Đường DX → đất nền nội thị
    if _is_dx_road(text):
        return 'dat_nen'

    # 5. Area >= 500m² + không DX vẫn là dat_nen.
    if area_m2 and area_m2 >= _AREA_VUON_THRESHOLD:
        if tho_cu_m2 is not None and area_m2 > 0 and (tho_cu_m2 / area_m2) >= 0.20:
            return 'dat_nen'
        if price_per_m2 is not None and price_per_m2 > _PRICE_VUON_MAX:
            return 'dat_nen'
        return 'dat_nen'

    # 6. Source label hint legacy.
    if normalize_property_type(_SOURCE_LABEL_MAP.get(raw_source_label)) == 'dat_nen':
        return 'dat_nen'

    # 7. Default — đất đô thị
    return 'dat_nen'


def _has_source_category_land_override(
    text: str,
    area_m2: Optional[float],
    tho_cu_m2: Optional[float],
    url_hint: Optional[str],
) -> bool:
    apartment_text = _strip_nearby_chung_cu_context(text)
    has_conflicting_category = (
        url_hint in {'chung_cu', 'kho_xuong'}
        or _has_chung_cu_keyword(apartment_text)
        or _is_kho_xuong_text(text)
    )
    if not has_conflicting_category:
        return False

    folded = _ascii_fold(text).replace("Ä‘", "d").replace("Ä", "d")
    has_land_asset = bool(re.search(
        r'\b(?:ban|can\s+ban|lo)\s+dat\b|'
        r'\blo\s+dat\b|'
        r'\bdat\s+(?:nen|vuon|tho\s*cu|nong\s*nghiep|cln|nhanh?)\b|'
        r'\bchua\s*(?:co\s*)?tho\s*cu\b',
        folded,
    ))
    has_land_scale_or_legal = bool(
        (area_m2 and area_m2 >= 300)
        or tho_cu_m2 is not None
        or re.search(r'\bchua\s*(?:co\s*)?tho\s*cu\b|\bcln\b|\bdat\s*nong\s*nghiep\b', folded)
        or re.search(r'\b\d+(?:[,.]\d+)?\s*[x×]\s*\d+(?:[,.]\d+)?\b', folded)
    )
    has_unit_evidence = bool(re.search(
        r'\bblock\s*[a-z0-9]+\b|\btang\s*\d+\b|\blau\s*\d+\b|'
        r'\b\d+\s*pn\b|\b\d+\s*wc\b|\bthang\s*may\b',
        folded,
    ))
    return has_land_asset and has_land_scale_or_legal and not has_unit_evidence


def _has_no_tho_cu_land(text: str) -> bool:
    folded = _ascii_fold(text).replace("Ä‘", "d").replace("Ä", "d")
    return bool(re.search(r'\bchua\s*(?:co\s*)?tho\s*cu\b', folded))


def _has_land_with_bonus_house(text: str) -> bool:
    folded = _ascii_fold(text).replace("Ä‘", "d").replace("Ä", "d")
    has_land_asset = bool(re.search(
        r'\b(?:ban\s+)?(?:lo\s+)?dat\b|\blo\s+dat\b|\bdat\s+(?:nen|tho\s*cu|kdc)\b',
        folded,
    ))
    has_bonus_house = bool(re.search(
        r'\btang\s+(?:can\s+)?(?:nha|nha\s*cap\s*4)\b|'
        r'\btang\s+(?:gpxd|gp\s*xd|giay\s*phep\s*xay\s*dung)\b',
        folded,
    ))
    return has_land_asset and has_bonus_house


def classify_property_type(
    title: str,
    description: str,
    area_m2: Optional[float] = None,
    tho_cu_m2: Optional[float] = None,
    raw_source_label: str = '',
    price_per_m2: Optional[float] = None,
    url_hint: Optional[str] = None,
) -> str:
    """
    Phân loại 2 tầng: slug → broad type → content refine.

    `url_hint` ('dat' | 'nha' | 'chung_cu' | 'kho_xuong' | None) chốt nhánh:
      - 'chung_cu' / 'kho_xuong'  → short-circuit return ngay
      - 'dat'                      → chỉ chọn dat_nen (bỏ qua nhánh nhà)
      - 'nha'                      → chỉ chọn nha_dat / nha_tro (bỏ qua nhánh đất)
      - None (Facebook)            → cascade cũ (đầy đủ keyword logic) + kho_xuong fallback

    Trả về một trong 6 giá trị: dat_nen | nha_dat | nha_tro | chung_cu | kho_xuong | nha_o_xa_hoi.
    """
    text = (title + ' ' + (description or '')).lower().strip()

    # NOXH/Becamex Định Hòa là thị trường căn hộ đặc thù, không so chung với nhà đất.
    if _is_social_housing_text(text):
        return 'nha_o_xa_hoi'

    source_category_land_override = _has_source_category_land_override(
        text, area_m2, tho_cu_m2, url_hint,
    )
    if source_category_land_override and area_m2 and area_m2 >= _AREA_VUON_THRESHOLD and _has_no_tho_cu_land(text):
        return 'dat_nen'
    if source_category_land_override:
        return _classify_dat_only(
            text, area_m2, tho_cu_m2, price_per_m2,
            any(kw in text for kw in _LAND_ONLY_KW), raw_source_label,
        )

    # ── Bước 0: url_hint short-circuit cho chung_cu / kho_xuong ──
    if (
        area_m2
        and area_m2 >= _AREA_VUON_THRESHOLD
        and _has_no_tho_cu_land(text)
        and not any(kw in text for kw in _LAND_ONLY_KW)
    ):
        return 'dat_nen'

    if url_hint == 'chung_cu':
        return 'chung_cu'
    if url_hint == 'kho_xuong':
        return 'kho_xuong'

    # ── Content override #1: Chung cư trumps mọi nhánh khi nội dung rõ ràng ──
    # (Áp dụng cho mọi url_hint còn lại — kể cả 'dat' / 'nha' / None)
    if _has_chung_cu_keyword(_strip_nearby_chung_cu_context(text)):
        return 'chung_cu'

    # ── Content override #2: Kho/nhà xưởng — chỉ khi url_hint cho phép ──
    # Không ép sang kho_xuong khi URL nói rõ "đất" (slug=dat).
    if url_hint in (None, 'nha') and _is_kho_xuong_text(text):
        return 'kho_xuong'

    # --- Pre-compute flags TRƯỚC tất cả steps ---
    # 2026-05-05: compute sớm để block false-positive garden-land heuristics từ step 1 (vuon_kw) và
    # step 3 (thổ cư < 5%). VD: mô tả pháp lý "thổ cư 100m², đất trồng cây 309m²" chứa
    # "đất trồng" (vuon_kw) nhưng cũng có "mặt tiền" (land_only_kw) → thực tế là đất nền.
    has_land_only_kw = any(kw in text for kw in _LAND_ONLY_KW)
    if _has_land_with_bonus_house(text):
        return _classify_dat_only(
            text, area_m2, tho_cu_m2, price_per_m2,
            True, raw_source_label,
        )

    # 2026-05-06: Pre-compute has_house_kw TRƯỚC step 1 để block vuon_kw khi listing
    # có BOTH "đất trồng" (vuon) VÀ "nhà cấp 4"/"phòng ngủ"/"trệt lầu" (nhà).
    # VD: "Nhà trệt lầu... đất trồng cây lâu năm" → step 1 cũ fire vuon, bỏ qua nhà.
    # Strip phrase mô tả TIỀM NĂNG xây — không phải có nhà sẵn:
    #   "có thể xây nhà" / "xây được 2 căn nhà" / "tha hồ xây biệt thự" / "đất để xây nhà"
    # (user feedback L#1164: "đất chứ k phải nhà đất (họ ghi có thể xây nhà)").
    text_for_nha = re.sub(
        r'(?:có\s*thể|có\s*thẻ|sẽ|được|phù\s*hợp|thích\s*hợp|tha\s*hồ|đất\s*để|đất\s*dùng\s*để)'
        r'\s*(?:dùng\s*để\s*)?(?:xây|cất|làm)(?:\s*dựng)?\s*'
        r'(?:\d+\s*)?(?:căn\s*|ngôi\s*)?(?:nhà|biệt\s*thự|villa|nhà\s*xưởng)'
        r'(?:\s*ở)?(?:\s*,\s*(?:biệt\s*thự|villa)'
        r'(?=\s*(?:[,.;]|hoặc\s+đầu\s+tư|$)))*',
        ' ', text, flags=re.IGNORECASE,
    )
    # Pattern "xây đc/được N căn nhà" / "xây 2 căn nhà" — chủ động phía trước
    text_for_nha = re.sub(
        r'(?:xây|cất|làm)(?:\s*dựng)?\s*(?:đc|được|đk)?\s*\d+\s*(?:căn\s*|ngôi\s*)?(?:nhà|biệt\s*thự|villa)',
        ' ', text_for_nha, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = _strip_potential_use_building_context(text_for_nha)
    text_for_nha_ascii = re.sub(
        r'\b(?:gan|sat|canh|ke|doi\s*dien|cach|duong\s*vao)\b.{0,50}'
        r'\bnha\s*(?:o\s*)?xa\s*hoi\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\b(?:gan|sat|canh|ke|doi\s*dien|cach|duong\s*vao)\b.{0,50}'
        r'\btoa\s*nha\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\b(?:gan|sat|canh|ke|doi\s*dien|cach|duong\s*vao|noi\s*co|khu\s*do\s*thi)\b.{0,140}'
        r'\b(?:nha\s*o\s*lien\s*ke|biet\s*thu|villa)\b(?:\s+nha\s+vuon)?',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    # A neighbourhood of villas is not a villa on this lot. Keep the match
    # phrase-local so a separate existing-house description is not swallowed.
    text_for_nha_ascii = re.sub(
        r'\bkhu\s+toan\s+(?:biet\s*thu|villa)\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\b(?:xay|cat|lam)\b.{0,30}\b(?:biet\s*thu|villa|nha)(?:\s*duoc)?\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\bxay\s*dung\s*nha\s*o\s*tron\s*goi\b|'
        r'\bky\s*gui\s*-?\s*mua\s*ban\s*bat\s*dong\s*san\b|'
        r'\bho\s*tro\s*khach\s*hang\s*lam\s*so\s*sach\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\b(?:phu\s*hop|thich\s*hop|co\s*the|[dđ]at\s*[dđ]e|[dđ]e)'
        r'\s*(?:[dđ]e\s*)?(?:xay|cat|lam)(?:\s*dung)?\s*'
        r'(?:\d+\s*)?(?:can\s*|ngoi\s*)?(?:nha|biet\s*thu|villa|nha\s*xuong)(?:\s*o)?\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\bxay(?:\s*dung)?\s*(?:\d+\s*)?tret(?:\s*(?:\d+\s*)?(?:lau|tang))+\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\b(?:xung\s*quanh|hang\s*xom|khu\s*vuc|sat\s*ben|noi\s*co)\b.{0,120}'
        r'\b(?:nha\s*(?:lau|cap|moi|o)?|biet\s*thu|villa)\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\b(?:xung\s*quanh|hang\s*xom|khu\s*vuc|sat\s*ben)\b.{0,70}\bnha\s*(?:lau|cap|moi|o)?\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    text_for_nha_ascii = re.sub(
        r'\b(?:dan\s*cu(?:\s*va)?\s*)?nha\s*o\s*xung\s*quanh\b.{0,30}\b(?:dong|hien\s*huu)\b',
        ' ', text_for_nha_ascii, flags=re.IGNORECASE,
    )
    title_ascii = _ascii_fold(title or '')
    if re.search(r'\b(?:dat|lo)\b', title_ascii) and not re.search(r'\bnha\b', title_ascii):
        # A generic viewing CTA cannot turn an explicit land/lot offer into a
        # house. Physical layout/house keywords below still retain precedence.
        text_for_nha_ascii = re.sub(r'\bxem\s*nha\b', ' ', text_for_nha_ascii)
    text_ascii = text_for_nha_ascii
    has_house_kw = any(_contains_folded_keyword(text_for_nha_ascii, kw) for kw in _NHA_KW) or bool(re.search(
        r'(^|\n)\s*[^\w\s]*\s*nha\b|'
        r'\bnha\s*(?:tret|lau|cap|moi)\b|'
        r'\btret\s*lau\b|\bgac\s*lung\b|'
        r'\b\d+\s*pn\b|\b\d+\s*wc\b|'
        r'\bphong\s*(?:ngu|khach|tho)\b|'
        r'\bbep\b|\bmay\s*lanh\b|\bsan\s*o\s*to\b|\bsan\s*oto\b|'
        r'\bxem\s*nha\b(?!\s*dat\b)',
        text_ascii,
        re.IGNORECASE,
    ))

    # --- Bước 0b: Nhà trọ → nha_tro (tách khỏi nha_dat — rental yield pricing) ---
    text_for_tro = _ascii_fold(text)
    # Neighbourhood rentals are not buildings on the offered lot. Consume only
    # a bounded list of context words, never a sale/layout/income clause.
    text_for_tro = re.sub(
        r'\b(?:xung\s+quanh|khu\s+vuc)\s+'
        r'(?:(?:nhieu|cong\s+ty|cty|va|dan\s+cu|dong|duc|co)\b[\s,]*){0,12}'
        r'(?:nha|phong|day|khu|can)\s+tro\b',
        ' ', text_for_tro, flags=re.IGNORECASE,
    )
    text_for_tro = re.sub(
        r'\b(?:phu\s*hop|thich\s*hop|co\s*the|[dđ]at\s*[dđ]e|[dđ]e\s*xay|xay|lam)'
        r'\b.{0,70}\b(?:nha|phong|day|khu|can)?\s*tro(?:\s*dau\s*tu)?\b',
        ' ', text_for_tro, flags=re.IGNORECASE,
    )
    if has_land_only_kw:
        text_for_tro = re.sub(r'\bphong\s*tro\s*dau\s*tu\b', ' ', text_for_tro, flags=re.IGNORECASE)
    if re.search(r'\b(?:nha|phong|day|khu|can)\s*tro\b|kinh\s*doanh\s*tro\b', text_for_tro):
        return 'nha_tro'

    # ── url_hint branching ──
    # 'nha': slug đã chốt là nhà — nha_tro đã handled, mặc định nha_dat.
    if url_hint == 'nha':
        return 'nha_dat'

    # 'dat': slug đã chốt là đất — chạy nhánh dat-only (bỏ qua nha_kw, strong_house).
    if url_hint == 'dat':
        return _classify_dat_only(
            text, area_m2, tho_cu_m2, price_per_m2,
            has_land_only_kw, raw_source_label,
        )

    # url_hint = None (Facebook hoặc URL không match) → cascade cũ ↓

    # Chỉ dấu nhà MẠNH: "nhà cấp 4 mới", "N căn nhà đang..."
    # (nhà trọ đã xử lý ở step 0b)
    has_strong_house = bool(re.search(
        r'nhà\s*cấp\s*4\s*(?:mới|đẹp|trên\s*đất)|\d+\s*căn\s*nhà\s*đang',
        text, re.IGNORECASE,
    ))

    # --- Bước 1: Strong house → nha_dat (trước vuon) ---
    has_title_land_intent = bool(re.match(
        r'^\s*(?:giap\s*chu\s+|chinh\s*chu\s+|can\s+ban\s+)?(?:ban\s+)?(?:lo\s+)?dat\b',
        title_ascii,
    ))
    has_existing_house_layout = bool(re.search(
        r'\bnha\s*cap\s*4\b|'
        r'\bnha\s*(?:tret|moi)\b|'
        r'\btret\s*lau\b|\bgac\s*lung\b|'
        r'\b\d+\s*pn\b|\b\d+\s*wc\b|'
        r'\bphong\s*(?:ngu|khach|tho)\b|'
        r'\bbep\b|\bsan\s*o\s*to\b|\bsan\s*oto\b|'
        r'\bxem\s*nha\b',
        text_ascii,
        re.IGNORECASE,
    ))
    if (
        has_title_land_intent
        and not has_strong_house
        and not has_existing_house_layout
        and not any(kw in text for kw in _VUON_KW)
        and not (area_m2 and area_m2 >= _AREA_VUON_THRESHOLD and tho_cu_m2 is None)
    ):
        return _classify_dat_only(
            text, area_m2, tho_cu_m2, price_per_m2,
            True, raw_source_label,
        )
    if has_strong_house:
        return 'nha_dat'

    # --- Bước 2: Keyword cứng vườn/CLN → dat_nen ---
    # Chỉ fire khi KHÔNG có land_only_kw, house_kw, hoặc giá > 8 tr/m² contradicting.
    # VD 1: "đất trồng cây" + "mặt tiền" → land_only blocks → dat_nen
    # VD 2: "đất trồng cây" + "nhà cấp 4" → house blocks → nha_dat
    # VD 3: "đất trồng cây lâu năm" (pháp lý) + giá 18 tr/m² → price blocks → dat_nen
    # Lý do price block: đất nông nghiệp TDM thực tế 1-6 tr/m². Nếu vuon_kw chỉ xuất
    # hiện trong mô tả pháp lý ("thổ cư X, đất trồng cây Y") mà giá > 8 → chắc chắn
    # đất đô thị có zoning nông nghiệp, không phải đất vườn thuần.
    _price_ok = (price_per_m2 is None or price_per_m2 <= _PRICE_VUON_MAX)
    if any(kw in text for kw in _VUON_KW) and not has_land_only_kw and not has_house_kw and _price_ok:
        return 'dat_nen'

    # --- Bước 3: Keyword cứng → nha_dat ---
    # 2026-05-06: bỏ "not has_land_only_kw" — nhà luôn thắng đất. VD: "bán nhà 3 tầng
    # lô đất 120m²" → "nhà 3 tầng" (house) + "lô đất" (land_only) → nha_dat, không dat_nen.
    # Phrase "potential build" đã bị strip ở text_for_nha nên false-positive thấp.
    if has_house_kw:
        return 'nha_dat'

    # --- Bước 3: Thổ cư < 5% vẫn là dat_nen ---
    # Chỉ áp dụng khi KHÔNG có land_only_kw contradicting. VD: "lô góc 2 mặt tiền" +
    # thổ cư 30/908m² = 3.3% từng bị tách loại, nhưng "lô đất"+"mặt tiền" cho thấy
    # đây là đất nền trong khu TĐC giá 60 tr/m². land_only_kw → block → dat_nen (step 4).
    if tho_cu_m2 is not None and area_m2 and area_m2 > 0:
        tho_cu_ratio = tho_cu_m2 / area_m2
        if tho_cu_ratio < _THO_CU_VUON_RATIO and not has_land_only_kw:
            return 'dat_nen'

    # --- Bước 4: Land-only keyword → dat_nen ---
    # 2026-05-05: compute sớm (trước step 1) và dùng làm blocker cho vuon/thổ cư rules.
    # Listings có "lô đất", "đất nền", "mặt tiền", "đất thổ cư" chắc chắn KHÔNG phải
    # đất nông nghiệp, dù pháp lý ghi "đất trồng cây lâu năm" hay thổ cư < 5%.
    if has_land_only_kw:
        return 'dat_nen'

    # --- Bước 5: Đường DX → chặn vườn, giữ lại dat_nen ---
    on_dx_road = _is_dx_road(text)

    # --- Bước 6: Numeric rule — area >= 500m² + không nhà + không DX vẫn là dat_nen ---
    # 2026-05-05: hạ thổ cư exception từ 80% → 20%. Lý do: thổ cư 54% (500/932m²)
    # rõ ràng KHÔNG phải đất nông nghiệp thuần, nhưng ngưỡng 80% bỏ sót toàn bộ.
    # Thực tế TDM: đất vườn thuần có thổ cư 0-5%, đất hỗn hợp 20%+ là đất ở + vườn phụ.
    # 2026-05-06: thêm price check — đất vườn TDM thực tế 1-6 tr/m². Nếu giá > 8 tr/m²
    # mà không có keyword vuon/CLN nào → gần như chắc chắn là đất đô thị (dat_nen).
    # Áp dụng cho listing title generic "Bán đất XXXm² giá Y tỷ" không có mô tả.
    if area_m2 and area_m2 >= _AREA_VUON_THRESHOLD and not has_house_kw and not on_dx_road:
        if tho_cu_m2 is not None and area_m2 > 0 and (tho_cu_m2 / area_m2) >= 0.20:
            return 'dat_nen'
        if price_per_m2 is not None and price_per_m2 > _PRICE_VUON_MAX:
            return 'dat_nen'
        return 'dat_nen'

    # NOTE: Đã thử rule "lô >=500m² trên DX → unknown" (loại khỏi regression)
    # nhưng làm mất user-validated good signal (L#1061 "đất mặt tiền dx 516m² giá rẻ
    # là đúng"). Trả về dat_nen như cũ cho lô lớn trên DX, để model tự xử lý qua
    # size_multiplier (line 254-257 valuation.py).

    # --- Bước 7: Source label hint ---
    mapped = normalize_property_type(_SOURCE_LABEL_MAP.get(raw_source_label, ''))
    if mapped in ('dat_nen', 'nha_dat'):
        return mapped

    # --- Bước 8: Default → dat_nen ---
    return 'dat_nen'


def extract_property_type(title: str, description: str) -> str:
    """Legacy wrapper — dùng classify_property_type mới."""
    return classify_property_type(title, description)


# ═══════════════════════════════════════════════════════════════════
# 10. TÍN HIỆU HOT (bán gấp / ngộp)
# ═══════════════════════════════════════════════════════════════════

HOT_SIGNALS = [
    'bán gấp', 'cần bán gấp', 'bán nhanh', 'cắt lỗ', 'ngộp',
    'kẹt tiền', 'cần tiền gấp', 'giảm giá mạnh', 'giảm sâu',
    'bán lỗ', 'thanh lý', 'bán dưới giá thị trường',
]

def extract_is_hot(text: str) -> bool:
    t = text.lower()
    return any(s in t for s in HOT_SIGNALS)


# ═══════════════════════════════════════════════════════════════════
# 11. SĐT
# ═══════════════════════════════════════════════════════════════════

def extract_phone(text: str) -> Optional[str]:
    """Lấy SĐT đầu tiên hợp lệ (Việt Nam)."""
    # Chuẩn hóa: bỏ dấu chấm, gạch ngang giữa số
    t = re.sub(r'(\d)[.\-](\d)', r'\1\2', text)
    m = re.search(r'(0[3-9]\d{8})', t)
    return m.group(1) if m else None


# ═══════════════════════════════════════════════════════════════════
# 12. MASTER EXTRACTOR — gọi tất cả functions trên
# ═══════════════════════════════════════════════════════════════════

def extract_all(title: str, description: str, source_price_str: str = '',
                badge_area_m2: Optional[float] = None,
                badge_ppm2: Optional[float] = None) -> Dict[str, Any]:
    """
    Entry point chính. Truyền vào title + description + chuỗi giá gốc.
    badge_area_m2 / badge_ppm2: giá trị từ structured badge (BDS) — ưu tiên tuyệt đối.
    Trả về dict đầy đủ features.
    """
    full_text = title + '\n' + description

    # Giá — ưu tiên chuỗi giá riêng (từ badge BDS) nếu có
    price_total = extract_price(source_price_str) if source_price_str else None
    if price_total is None:
        title_price = extract_price(title)
        description_price = extract_price(description)
        price_total = title_price
        if price_total is None:
            price_total = description_price
        elif description_price and description_price > price_total * 1.15:
            price_total = description_price
        elif description_price and description_price > price_total:
            # A generated title can end inside #7tỷ2 at #7tỷ. Only recover
            # the suffix when the description repeats that exact title prefix;
            # unrelated prices still use the existing selection threshold.
            title_folded = _ascii_fold(title).lower().strip()
            description_folded = _ascii_fold(description).lower().strip()
            amount = re.search(r'(?<![\w,.])(\d+)\s*(?:ty|ti)$', title_folded)
            if amount and description_folded.startswith(title_folded):
                rest = re.match(
                    r'\d{1,3}(?:\s*(?:trieu|tr))?\b'
                    r'(?!\s*(?:m[2²]|m\s*vuong|met\s*vuong)\b)',
                    description_folded[len(title_folded):],
                )
                if (rest and title_price == float(amount.group(1))
                        and extract_price(amount.group() + rest.group()) == description_price):
                    price_total = description_price

    # Diện tích — badge ưu tiên tuyệt đối, chỉ parse text nếu không có badge
    if badge_area_m2 is not None:
        area_m2 = badge_area_m2
    else:
        area_m2 = extract_explicit_land_total(full_text) or declared_total_area(full_text) or extract_area(full_text)

    # Giá/m² — badge ưu tiên tuyệt đối
    if badge_ppm2 is not None:
        ppm2 = badge_ppm2
    else:
        ppm2 = extract_price_per_m2(full_text)
        if ppm2 is None and price_total and area_m2 and area_m2 > 0:
            ppm2 = round(price_total * 1000 / area_m2, 2)  # triệu/m²

    # Kích thước
    dims = extract_dimensions(full_text)

    # Thổ cư
    tho_cu = extract_tho_cu(full_text, area_m2)

    # Legal
    legal = extract_legal(full_text)

    # Loại BĐS
    prop_type = extract_property_type(title, description)

    # Sanity check giá/m² — loại outlier rõ ràng
    if ppm2 and (ppm2 < 0.2 or ppm2 > 300):
        ppm2 = None  # cờ để Haiku review sau

    return {
        # Giá
        'price_total':      price_total,       # tỷ VND
        'price_per_m2':     ppm2,              # triệu/m²
        # Diện tích
        'area_m2':          area_m2,
        'frontage_m':       dims['frontage_m'],
        'depth_m':          dims['depth_m'],
        # Thổ cư
        'tho_cu_m2':        tho_cu['tho_cu_m2'],
        'tho_cu_ratio':     tho_cu['tho_cu_ratio'],
        # Đường
        'road_width_m':     extract_road_width(full_text),
        'road_type':        extract_road_type(full_text),
        # Pháp lý
        'has_so':           legal['has_so'],
        'has_shr':          legal['has_shr'],
        'no_so':            legal['no_so'],
        # Phân loại
        'property_type':    prop_type,
        'tx_type':          'thue' if any(k in full_text.lower() for k in ['cho thuê','cần thuê']) else 'ban',
        # Tín hiệu
        'is_hot':           extract_is_hot(full_text),
        'phone':            extract_phone(full_text),
        # Flag cho Haiku review
        'needs_ai_review':  ppm2 is None or prop_type == 'dat',
    }


# ═══════════════════════════════════════════════════════════════════
# PARSER THEO TỪNG NGUỒN
# ═══════════════════════════════════════════════════════════════════

def parse_batdongsan_card(raw_lines: list) -> Dict[str, Any]:
    """
    Parse card từ BatDongSan.com.vn.
    raw_lines từ .re__card-info innerText:
      [0] Title
      [1] Giá ("12,5 tỷ")
      [2] DT ("1.826 m²")         ← badge — luôn ưu tiên
      [3] Giá/m² ("6,85 tr/m²")  ← badge — luôn ưu tiên
      [4] Địa chỉ
      [5..] Mô tả
    """
    if len(raw_lines) < 2:
        return {}

    title = raw_lines[0]
    price_str = raw_lines[1] if len(raw_lines) > 1 else ''

    # Detect badge lines (DT và giá/m²)
    badge_area_m2   = None
    badge_ppm2      = None
    desc_start      = 2

    for i, line in enumerate(raw_lines[2:], start=2):
        # Kiểm tra tr/m TRƯỚC m² để tránh "13,63 tr/m²" bị nhầm là badge DT
        if 'tr/m' in line.lower():
            badge_ppm2 = extract_price_per_m2(line)
            desc_start = i + 1
        elif 'm²' in line or 'm2' in line.lower():
            badge_area_m2 = extract_area(line)
            desc_start = i + 1
        elif i >= 4:   # Địa chỉ + mô tả bắt đầu từ đây
            break

    description = '\n'.join(raw_lines[desc_start:])

    # Truyền badge vào extract_all để không bị description override
    features = extract_all(title, description, source_price_str=price_str,
                           badge_area_m2=badge_area_m2, badge_ppm2=badge_ppm2)
    return features


def parse_facebook_post(text: str) -> Dict[str, Any]:
    """Parse bài đăng free-form từ Facebook."""
    lines = text.strip().split('\n')
    title = lines[0] if lines else ''
    description = '\n'.join(lines[1:])
    return extract_all(title, description)


def parse_guland_card(raw_text: str) -> Dict[str, Any]:
    """Parse card từ Guland (tương tự free-form)."""
    lines = raw_text.strip().split('\n')
    title = lines[0] if lines else ''
    description = '\n'.join(lines[1:])
    return extract_all(title, description)
