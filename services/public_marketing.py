"""Truthful public editorial context shared by Radar BDS marketing pages."""
from __future__ import annotations

from collections.abc import Mapping
import re


def readable_report_copy(value):
    """Translate display copy without changing report data or machine contracts."""
    text = str(value or "")
    for term, label in (("canonical", "đã lọc trùng"), ("actionable", "đáng kiểm tra"),
                        ("fair value", "giá tham khảo")):
        text = re.sub(r"\b" + re.escape(term) + r"\b", label, text, flags=re.IGNORECASE)
    return text


EDITORIAL_OWNER_NAME = "Nhóm dữ liệu Radar BDS"
EDITORIAL_OWNER_URL = "/san-deal-bds"
DEFAULT_CAVEAT = (
    "Dữ liệu dùng để sàng lọc ban đầu, không thay thế kiểm tra thực địa, "
    "quy hoạch, pháp lý hoặc định giá chính thức."
)
PUBLIC_LANGUAGE = "vi-VN"
PUBLIC_BRAND_DESCRIPTION = (
    "Radar BDS (Radar BĐS) là website dữ liệu nhà đất Bình Dương cũ, "
    "giúp tra bản đồ địa giới, xem quy hoạch theo lớp dữ liệu đang có, "
    "so giá rao theo phường và lọc tin đáng kiểm tra trước khi đi xem."
)
PUBLIC_CONTACT = {
    "phone": "0343216024",
    "telephone": "+84343216024",
    "email": "radarbds@gmail.com",
    "address": "57/19 ĐX126, Phường Phú An, TP HCM",
    "street": "57/19 ĐX126, Phường Phú An",
    "city": "TP HCM",
    "youtube": "https://www.youtube.com/@radarbds-vn",
    "facebook": "https://www.facebook.com/radarbdsvn/",
}


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def build_trust_context(page: Mapping[str, object], *, page_type: str) -> dict[str, str]:
    """Build visible claims only from page-owned timestamps and source fields."""
    article = _mapping(page.get("article"))
    report = _mapping(page.get("report"))
    snapshot = _mapping(page.get("live_snapshot"))
    values = {
        "owner_name": EDITORIAL_OWNER_NAME,
        "owner_url": EDITORIAL_OWNER_URL,
        "published_at": str(article.get("published_at") or report.get("published_at") or ""),
        "modified_at": str(
            article.get("modified_at")
            or report.get("data_as_of")
            or page.get("latest_modified_at")
            or page.get("updated_at")
            or ""
        ),
        "method_label": "Cách Radar BDS lọc và đối chiếu dữ liệu",
        "method_url": "/san-deal-bds",
        "caveat": DEFAULT_CAVEAT,
    }
    if page_type == "location":
        values["modified_at"] = str(snapshot.get("updated_iso") or "") if snapshot.get("available") else ""
        values["source_label"] = (
            "Tin rao công khai Radar BDS đang theo dõi."
            if snapshot.get("available")
            else "Dữ liệu trực tiếp tạm thời chưa khả dụng; trang giữ nội dung phương pháp thường trực."
        )
    elif page_type == "report":
        values["source_label"] = str(report.get("source_note") or "Dữ liệu Radar BDS đã sàng lọc.")
    else:
        values["source_label"] = str(page.get("source_note") or "Nội dung và dữ liệu biên tập bởi Radar BDS.")
    return {key: value for key, value in values.items() if value}


def build_public_entities(base_url: str) -> dict[str, dict[str, object]]:
    """Return fresh, stable schema entities for a public rendering context."""
    root = f"{str(base_url).rstrip('/')}/"
    organization_id = f"{root}#organization"
    website_id = f"{root}#website"
    return {
        "organization": {
            "@type": "Organization",
            "@id": organization_id,
            "name": "Radar BDS",
            "alternateName": "Radar BĐS",
            "description": PUBLIC_BRAND_DESCRIPTION,
            "url": root,
            "logo": {"@type": "ImageObject", "url": f"{root}static/images/app-icon-512.png"},
            "telephone": PUBLIC_CONTACT["telephone"],
            "email": PUBLIC_CONTACT["email"],
            "sameAs": [PUBLIC_CONTACT["youtube"], PUBLIC_CONTACT["facebook"]],
            "address": {
                "@type": "PostalAddress",
                "streetAddress": PUBLIC_CONTACT["street"],
                "addressLocality": PUBLIC_CONTACT["city"],
                "addressCountry": "VN",
            },
            "contactPoint": {
                "@type": "ContactPoint",
                "contactType": "customer support",
                "telephone": PUBLIC_CONTACT["telephone"],
                "email": PUBLIC_CONTACT["email"],
                "availableLanguage": "Vietnamese",
            },
        },
        "website": {
            "@type": "WebSite",
            "@id": website_id,
            "name": "Radar BDS",
            "url": root,
            "inLanguage": PUBLIC_LANGUAGE,
            "publisher": {"@id": organization_id},
        },
        "organization_ref": {"@id": organization_id},
        "website_ref": {"@id": website_id},
    }
