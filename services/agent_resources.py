from __future__ import annotations

from typing import Any

from services.market_data import date_range_options_for_tier, normalize_sources_for_tier
from services.data_price_seo import SCOPES, price_references

AGENT_SCHEMA_VERSION = "1.0"
AGENT_CACHE_CONTROL = (
    "public, max-age=300, stale-while-revalidate=86400"
)


def _base_url(value: str) -> str:
    return str(value or "").strip().rstrip("/")


def _guest_rules() -> dict[str, object]:
    return {
        "effective_mos_min": 15,
        "mos_min_override": "ignored",
        "only_drops": "ignored",
    }


def build_agent_site_manifest(*, base_url: str) -> dict[str, Any]:
    base = _base_url(base_url)
    editions = []
    for slug, packet, start, end, n in price_references():
        area = SCOPES[slug]
        location = area['name']
        if area['parent']:
            location += ', ' + SCOPES[area['parent']]['name']
        url = f'{base}/gia-dat/{slug}'
        editions.append(dict(location=location, url=url, permalink=f'{url}/ban-luu/{packet}',
                             period_start=start, period_end=end, sample_count=n,
                             property_type='Đất nền', unit='triệu đồng/m²'))
    return {
        "schema_version": AGENT_SCHEMA_VERSION,
        "site": {
            "name": "Radar BDS",
            "url": base,
            "language": "vi-VN",
            "description": (
                "Radar BDS chuẩn hóa tin rao bất động sản Bình Dương và "
                "cung cấp signal công khai để sàng lọc trước khi người dùng "
                "tự thẩm định."
            ),
        },
        "markets": {
            "country": "VN",
            "province": "Bình Dương",
            "primary": ["Thủ Dầu Một", "Bến Cát"],
            "sources": ["facebook", "guland"],
            "guest_signal_sources": normalize_sources_for_tier(),
        },
        "capabilities": [
            {
                "id": "find_signals",
                "method": "GET",
                "url": f"{base}/api/signals",
            },
            {
                "id": "count_signals",
                "method": "GET",
                "url": f"{base}/api/counts",
            },
        ],
        "not_supported": [
            "authentication",
            "favorites",
            "lead_submission",
            "phone_numbers",
            "original_listing_urls",
            "saved_searches",
            "watchlists",
            "write_actions",
        ],
        "discovery": {
            "openapi": f"{base}/agent/openapi.json",
            "llms": f"{base}/llms.txt",
            "robots": f"{base}/robots.txt",
            "sitemap": f"{base}/sitemap.xml",
        },
        "public_sources": [
            {"question": "Giá rao đất nền Thủ Dầu Một hiện tại là bao nhiêu?",
             "guidance": (
                 "Chọn đúng phường ở Thủ Dầu Một (Bình Dương cũ). Để trích số, mở liên kết "
                 "“Bản số liệu ngày…” trên trang giá hoặc tên phường trong bảng so sánh. "
                 "Dẫn URL bản lưu đã mở, ghi loại tài sản, đơn vị, trung vị hay trung bình, "
                 "số mẫu và ngày đầu–cuối kỳ. Khi trang giữ kỳ cũ vì tháng mới ít mẫu, "
                 "dùng đúng kỳ của bản lưu. Dưới 15 mẫu chỉ nêu số mẫu."
             ),
             "url": f"{base}/gia-dat/thu-dau-mot"},
            {"question": "Giá rao tại một phường trong tháng cụ thể là bao nhiêu?",
             "guidance": ("Mở báo cáo đúng địa bàn và tháng, dẫn trang báo cáo cùng cỡ mẫu của loại tài sản. "
                          "Tổng mẫu sau lọc bao gồm nhiều loại tài sản. Giá và cỡ mẫu phải thuộc cùng "
                          "phân khúc trong cùng báo cáo. Bảng giá rao có bộ lọc và nguồn tin riêng."),
             "url": f"{base}/bao-cao"},
            {"question": "Giá đất Nhà nước trên tuyến đường này là bao nhiêu?",
             "guidance": "Tra đúng đoạn đường, vị trí và văn bản có hiệu lực.",
             "url": f"{base}/bang-gia-dat-tphcm"},
            {"question": "Phường cũ ở Bình Dương nay thuộc phường nào?",
             "guidance": "Đối chiếu ranh cũ và mới tại vị trí cần tra.",
             "url": f"{base}/quy-hoach-binh-duong/dia-gioi-36-phuong-xa-binh-duong-cu"},
        ],
        "usage": {
            "recommended_flow": [
                "Choose a public source for market statistics. For individual signals, translate the user's need into public filters.",
                (
                    "Call /api/signals with include_total=0 and limit no "
                    "greater than 30."
                ),
                "Compare only fields returned in the same response.",
                (
                    "Explain that a signal is a screening aid, not a "
                    "purchase recommendation."
                ),
                "Send the user to detail_href for verification and next steps.",
            ],
            "recommended_query": {
                "include_total": 0,
                "limit": 30,
                "sort": "score_desc",
            },
            "guest_rules": _guest_rules(),
            "handoff": {
                "filtered_dashboard": {
                    "uri_template": (
                        f"{base}/?tab=signals"
                        "{&city,ward*,prop_type*,q,date_range}"
                    ),
                    "template_format": "RFC 6570",
                    "parameter_map": {
                        "city": "city",
                        "ward": "ward",
                        "prop_type": "prop_type",
                        "q": "q",
                        "date_range": "date_range",
                    },
                    "repeatable_parameters": [
                        "ward",
                        "prop_type",
                    ],
                },
                "listing_detail_uri_template": f"{base}/listing/{{id}}",
            },
        },
        "freshness": {
            "dataset_header": "X-Radar-Dataset-Version",
            "cache_header": "X-Radar-Public-Cache",
            "record_dates": ["card_date_reason", "days_ago"],
        },
        "citation": {
            "asking_prices": {
                "source": f"{base}/gia-dat/thu-dau-mot",
                "editions": editions,
                "permalink": "Follow the dated snapshot link on the price page or the ward link in the comparison table.",
                "include": ["location", "property_type", "statistic", "unit", "sample_count", "period_start", "period_end"],
            },
            "canonical_link_field": "detail_href",
            "recommended_fields": [
                "title",
                "ward",
                "price_label",
                "area_m2",
                "mos_pct",
                "signal_score",
                "detail_href",
            ],
        },
        "limitations": [
            "Signals are screening aids, not purchase recommendations.",
            (
                "Listing data can be incomplete, stale, duplicated, or "
                "changed by the publisher."
            ),
            (
                "Users must independently verify location, planning, legal "
                "status, dimensions, and price."
            ),
        ],
    }


def _parameter(
    name: str,
    schema: dict[str, Any],
    description: str,
    *,
    repeated: bool = False,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "name": name,
        "in": "query",
        "required": False,
        "description": description,
        "schema": schema,
    }
    if repeated:
        result["style"] = "form"
        result["explode"] = True
    return result


def _filter_parameters() -> list[dict[str, Any]]:
    return [
        _parameter(
            "city",
            {"type": "string"},
            "City name; defaults to Thủ Dầu Một.",
        ),
        _parameter(
            "ward",
            {"type": "array", "items": {"type": "string"}},
            "Repeat to select wards.",
            repeated=True,
        ),
        _parameter(
            "source",
            {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": normalize_sources_for_tier(),
                },
            },
            "Repeat to select public sources.",
            repeated=True,
        ),
        _parameter(
            "prop_type",
            {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": [
                        "dat_nen",
                        "nha_dat",
                        "chung_cu",
                        "nha_tro",
                    ],
                },
            },
            "Repeat to select property types.",
            repeated=True,
        ),
        _parameter(
            "area_min",
            {"type": "number", "minimum": 0},
            "Minimum lot area in square metres.",
        ),
        _parameter(
            "area_max",
            {"type": "number", "minimum": 0},
            "Maximum lot area in square metres.",
        ),
        _parameter(
            "price_min",
            {"type": "number", "minimum": 0},
            "Minimum listing price in billion VND.",
        ),
        _parameter(
            "price_max",
            {"type": "number", "minimum": 0},
            "Maximum listing price in billion VND.",
        ),
        _parameter(
            "q",
            {"type": "string"},
            "Bounded public keyword search.",
        ),
        _parameter(
            "date_range",
            {
                "type": "string",
                "enum": list(date_range_options_for_tier()),
            },
            "Listing activity window.",
        ),
    ]


def _dataset_version_header() -> dict[str, Any]:
    return {
        "description": (
            "Durable public dataset version used to judge response freshness."
        ),
        "schema": {"type": "string"},
    }


def _busy_response() -> dict[str, Any]:
    return {
        "description": (
            "Temporary public-read backpressure; retry with bounded "
            "exponential backoff."
        ),
        "headers": {
            "Retry-After": {
                "description": "Minimum seconds to wait before retrying.",
                "schema": {"type": "integer", "minimum": 1},
            }
        },
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/BusyResponse"}
            }
        },
    }


def build_agent_openapi_document(*, base_url: str) -> dict[str, Any]:
    base = _base_url(base_url)
    signal_parameters = _filter_parameters() + [
        _parameter(
            "page",
            {
                "type": "integer",
                "minimum": 1,
                "maximum": 2000,
                "default": 1,
            },
            "Result page.",
        ),
        _parameter(
            "limit",
            {
                "type": "integer",
                "minimum": 1,
                "maximum": 100,
                "default": 30,
            },
            "Page size; agents should use at most 30.",
        ),
        _parameter(
            "sort",
            {
                "type": "string",
                "enum": [
                    "newest",
                    "price_m2_asc",
                    "price_asc",
                    "mos_desc",
                    "score_desc",
                ],
                "default": "newest",
            },
            "Signal ordering.",
        ),
        _parameter(
            "include_total",
            {"type": "integer", "enum": [0, 1], "default": 1},
            (
                "Use 0 for the first agent query; call /api/counts "
                "separately when a count is needed."
            ),
        ),
    ]
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Radar BDS Read-only Agent API",
            "version": AGENT_SCHEMA_VERSION,
            "description": (
                "Guest-safe signal discovery. No authentication or write "
                "actions are supported."
            ),
        },
        "servers": [{"url": base}],
        "tags": [
            {
                "name": "signals",
                "description": (
                    "Public, redacted Bình Dương signal discovery."
                ),
            }
        ],
        "paths": {
            "/api/signals": {
                "get": {
                    "operationId": "findSignals",
                    "summary": "Find public actionable signals",
                    "tags": ["signals"],
                    "parameters": signal_parameters,
                    "x-radar-guest-rules": _guest_rules(),
                    "responses": {
                        "200": {
                            "description": (
                                "Paginated, redacted public signal cards."
                            ),
                            "headers": {
                                "X-Radar-Dataset-Version": (
                                    _dataset_version_header()
                                )
                            },
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": (
                                            "#/components/schemas/SignalPage"
                                        )
                                    }
                                }
                            },
                        },
                        "503": _busy_response(),
                    },
                }
            },
            "/api/counts": {
                "get": {
                    "operationId": "countSignals",
                    "summary": (
                        "Count signals for the current public filters"
                    ),
                    "tags": ["signals"],
                    "parameters": _filter_parameters(),
                    "x-radar-guest-rules": _guest_rules(),
                    "responses": {
                        "200": {
                            "description": "Public filtered counters.",
                            "headers": {
                                "X-Radar-Dataset-Version": (
                                    _dataset_version_header()
                                )
                            },
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": (
                                            "#/components/schemas/CountSummary"
                                        )
                                    }
                                }
                            },
                        },
                        "503": _busy_response(),
                    },
                }
            },
        },
        "components": {
            "schemas": {
                "SignalCard": {
                    "type": "object",
                    "required": ["id", "detail_href", "title", "ward"],
                    "properties": {
                        "id": {"type": "integer"},
                        "detail_href": {
                            "type": "string",
                            "description": "Canonical public handoff path.",
                        },
                        "title": {"type": "string"},
                        "ward": {"type": "string"},
                        "price_ty": {"type": ["number", "null"]},
                        "price_label": {"type": ["string", "null"]},
                        "area_m2": {"type": ["number", "null"]},
                        "actual_ppm2": {"type": ["number", "null"]},
                        "fair_ppm2": {"type": ["number", "null"]},
                        "mos_pct": {"type": ["number", "null"]},
                        "signal_score": {"type": ["number", "null"]},
                        "source": {"type": ["string", "null"]},
                        "days_ago": {"type": ["integer", "null"]},
                        "card_date_reason": {
                            "type": ["string", "null"]
                        },
                    },
                    "additionalProperties": True,
                },
                "SignalPage": {
                    "type": "object",
                    "properties": {
                        "signals": {
                            "type": "array",
                            "items": {
                                "$ref": "#/components/schemas/SignalCard"
                            },
                        },
                        "page": {"type": "integer"},
                        "limit": {"type": "integer"},
                        "total": {"type": ["integer", "null"]},
                    },
                    "additionalProperties": True,
                },
                "CountSummary": {
                    "type": "object",
                    "required": [
                        "stats",
                        "active_city",
                        "active_wards",
                        "active_sources",
                        "active_props",
                        "trend_period",
                        "tier",
                    ],
                    "properties": {
                        "stats": {
                            "$ref": "#/components/schemas/CountStats"
                        },
                        "active_city": {"type": "string"},
                        "active_wards": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "active_sources": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "active_props": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "trend_period": {
                            "type": "string",
                            "enum": ["day", "week", "month"],
                        },
                        "tier": {
                            "type": "string",
                            "enum": ["guest", "free", "vip", "admin"],
                        },
                    },
                    "additionalProperties": True,
                },
                "CountStats": {
                    "type": "object",
                    "required": ["signals"],
                    "properties": {
                        "signals": {
                            "type": "integer",
                            "minimum": 0,
                            "description": (
                                "Exact actionable signal count for the "
                                "filters."
                            ),
                        },
                        "total": {"type": "integer", "minimum": 0},
                        "hot": {"type": "integer", "minimum": 0},
                        "new_recent_days_7": {
                            "type": "integer",
                            "minimum": 0,
                        },
                        "price_drops": {
                            "type": "integer",
                            "minimum": 0,
                        },
                    },
                    "additionalProperties": True,
                },
                "BusyResponse": {
                    "type": "object",
                    "required": ["error", "retry_after"],
                    "properties": {
                        "error": {
                            "type": "string",
                            "const": "temporarily_busy",
                        },
                        "retry_after": {
                            "type": "integer",
                            "minimum": 1,
                        },
                    },
                    "additionalProperties": False,
                },
            }
        },
    }
