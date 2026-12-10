"""Buyer-facing evidence calculated from the asking prices actually shown."""
from statistics import median
import math

from services.listing_evidence import _date_label, _positive
from services.market_data import ROAD_TIER_LABELS


def _number(value):
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def comparison_summary(asking_ppm2, items, *, close_only=False):
    selected = [item for item in items if not close_only or item.get("comparison_group") == "close"]
    prices = [item["asking_ppm2"] for item in selected if _positive(item.get("asking_ppm2"))]
    parts = []
    if _positive(asking_ppm2):
        parts.append(f"Lô đang xem: {_number(asking_ppm2)} triệu/m².")
    n = len(prices)
    if not n:
        parts.append("Chưa có tin đủ gần đặc điểm để tính trung vị giá rao." if close_only and items
                     else "Chưa có tin rao đủ điều kiện để so đơn giá.")
    elif n < 5:
        kind = "gần đặc điểm" if close_only else "đối chiếu"
        parts.append(f"Chỉ có {n} tin rao {kind}. Mẫu còn ít để kết luận về mặt bằng giá.")
    else:
        kind = "gần đặc điểm" if close_only else "dưới đây"
        parts.append(f"Trung vị giá rao của {n} tin {kind}: {_number(median(prices))} triệu/m².")
    if close_only and len(items) > len(selected):
        parts.append(f"{len(items) - len(selected)} tin chỉ để tham khảo thêm, không gộp vào trung vị.")
    return " ".join(parts)


def residential_ratio(amount, area):
    if amount is None or not _positive(area):
        return None
    try:
        number = float(amount)
    except (ValueError, TypeError, OverflowError):
        return None
    return number / float(area) if math.isfinite(number) and 0 <= number <= float(area) else None


def comparison_fit(row, *, area, road_tier, tho_cu):
    same_road = road_tier in ROAD_TIER_LABELS and row.get("road_tier") == road_tier
    target_ratio = residential_ratio(tho_cu, area)
    sample_ratio = residential_ratio(row.get("tho_cu_m2"), row.get("area_m2"))
    land_gap = abs(target_ratio - sample_ratio) if target_ratio is not None and sample_ratio is not None else None
    same_land_use = target_ratio is not None and sample_ratio is not None and (target_ratio > 0) == (sample_ratio > 0)
    close = same_road and same_land_use and land_gap <= 0.20 + 1e-9
    return close, same_road, land_gap


def add_comparison_evidence(card, row, *, area, road_tier, tho_cu):
    card["asking_ppm2"] = _positive(row["price_per_m2"])
    card["observed_at_label"] = _date_label(row.get("last_seen_at")) or _date_label(row.get("crawled_at"))
    differences = []
    road = ROAD_TIER_LABELS.get(row.get("road_tier"))
    target_road = ROAD_TIER_LABELS.get(road_tier)
    if road and target_road and road != target_road:
        differences.append(f"Đường vào: {road.lower()} (lô đang xem: {target_road.lower()})")
    if not road or not target_road:
        differences.append("Chưa đủ dữ liệu đối chiếu đường vào")
    for label, target, sample in (
        ("Diện tích", area, row.get("area_m2")),
        ("Thổ cư", tho_cu, row.get("tho_cu_m2")),
    ):
        if target is None or sample is None:
            if label == "Thổ cư":
                differences.append("Chưa đủ dữ liệu đối chiếu thổ cư")
        elif abs(sample - target) >= 0.01:
            differences.append(f"{label} {'nhiều' if sample > target else 'ít'} hơn {_number(abs(sample - target))} m²")
    card["comparison_note"] = " · ".join(differences) or "Cùng nhóm đường, diện tích và diện tích thổ cư ghi nhận."
    return card
