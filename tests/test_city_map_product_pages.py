from __future__ import annotations

from html import unescape
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest


CITY_CASES = (
    (
        "/ban-do-thuan-an",
        "Thuận An",
        "thuan-an",
        "thuan-an-map-bundle",
        10,
        5,
        "Vĩnh Phú",
    ),
    (
        "/ban-do-di-an",
        "Dĩ An",
        "di-an",
        "di-an-map-bundle",
        7,
        3,
        "An Bình",
    ),
    (
        "/ban-do-ben-cat",
        "Bến Cát",
        "ben-cat",
        "ben-cat-map-bundle",
        8,
        6,
        "",
    ),
)


def _graph(response) -> list[dict]:
    blocks = re.findall(
        r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
        response.get_data(as_text=True),
        re.S,
    )
    assert blocks
    return json.loads(blocks[-1])["@graph"]


def test_ben_cat_search_snippet_and_boundary_links():
    import app as radar_app

    html = radar_app.app.test_client().get("/ban-do-ben-cat").get_data(as_text=True)
    assert "<title>Bản đồ Bến Cát trước và sau sáp nhập 2025 | Radar BDS</title>" in html
    assert 'rel="canonical" href="https://radarbds.vn/ban-do-ben-cat"' in html
    assert 'name="description" content="Xem miễn phí bản đồ 8 xã, phường cũ và 6 phường hiện tại của Bến Cát.' in html
    for boundary in ("legacy/area-my-phuoc", "current/area-ben-cat", "current/area-long-nguyen"):
        assert f'href="#layer-{boundary}"' in html


def test_di_an_lookup_example_links_both_present_day_boundaries():
    import app as radar_app

    client = radar_app.app.test_client()
    html = client.get("/ban-do-di-an").get_data(as_text=True)
    assert "Tân Đông Hiệp cũ nay thuộc phường nào?" in html
    for boundary in ("legacy/area-tan-dong-hiep", "current/area-di-an", "current/area-tan-dong-hiep"):
        assert f'href="#layer-{boundary}"' in html
    province = client.get("/ban-do-binh-duong").get_data(as_text=True)
    assert 'Đối chiếu ranh phường Dĩ An trước và sau sáp nhập' in province


@pytest.mark.parametrize(
    (
        "path",
        "city_name",
        "city_slug",
        "product_slug",
        "legacy_count",
        "current_count",
        "derived_name",
    ),
    CITY_CASES,
)
def test_city_page_has_unique_content_schema_and_server_checkout(
    path,
    city_name,
    city_slug,
    product_slug,
    legacy_count,
    current_count,
    derived_name,
):
    import app as radar_app

    response = radar_app.app.test_client().get(path)
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert f"<h1>Bản đồ TP {city_name}" in html
    assert f"Bản đồ TP {city_name} tương tác" in html
    assert f"{legacy_count} " in html
    assert f"{current_count} phường hiện tại" in html
    assert f'data-checkout-path="{path}/checkout"' in html
    assert f'data-product-slug="{product_slug}"' in html
    assert "/ban-do-thu-dau-mot/checkout" not in html
    assert "Hòa Phú và Phú Tân" not in html
    if derived_name:
        assert derived_name in html
        assert "ranh suy luận" in html

    graph = _graph(response)
    item_lists = [item for item in graph if item.get("@type") == "ItemList"]
    assert [item["numberOfItems"] for item in item_lists] == [
        legacy_count,
        current_count,
    ]
    product = next(item for item in graph if item.get("@type") == "Product")
    assert product["sku"] == f"{product_slug}-v1.0"
    datasets = [item for item in graph if item.get("@type") == "Dataset"]
    assert {item["@id"] for item in datasets} == {
        f"https://radarbds.vn{path}#dataset-legacy-{legacy_count}-{city_slug}",
        f"https://radarbds.vn{path}#dataset-current-{current_count}-{city_slug}",
    }


@pytest.mark.parametrize(
    "city_slug,edition,expected_count",
    tuple(
        (case[2], edition, count)
        for case in CITY_CASES
        for edition, count in (
            ("truoc-sap-nhap", case[4]),
            ("sau-sap-nhap", case[5]),
        )
    ),
)
def test_city_geojson_routes_are_allowlisted_and_cacheable(
    city_slug,
    edition,
    expected_count,
):
    import app as radar_app

    response = radar_app.app.test_client().get(
        f"/du-lieu/ban-do-{city_slug}/{edition}.geojson"
    )

    assert response.status_code == 200
    assert response.headers["Content-Type"] == (
        "application/geo+json; charset=utf-8"
    )
    assert response.headers["Cache-Control"] == "public, max-age=86400"
    assert len(response.get_json()["features"]) == expected_count


def test_unknown_city_or_edition_geojson_is_404():
    import app as radar_app

    client = radar_app.app.test_client()
    assert (
        client.get(
            "/du-lieu/ban-do-khong-ton-tai/truoc-sap-nhap.geojson"
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/du-lieu/ban-do-thuan-an/khong-hop-le.geojson"
        ).status_code
        == 404
    )


def test_all_city_maps_are_discoverable_from_public_surfaces():
    import app as radar_app

    client = radar_app.app.test_client()
    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    llms = client.get("/llms.txt").get_data(as_text=True)
    map_hub = client.get("/ban-do-binh-duong").get_data(as_text=True)
    planning_hub = client.get("/quy-hoach-binh-duong").get_data(as_text=True)

    for path, city_name, *_ in (
        (case[0], case[1], *case[2:])
        for case in (
            (
                "/ban-do-thu-dau-mot",
                "Thủ Dầu Một",
                "thu-dau-mot",
                "thu-dau-mot-map-bundle",
                14,
                5,
                "Hòa Phú",
            ),
            *CITY_CASES,
        )
    ):
        public_url = f"https://radarbds.vn{path}"
        assert sitemap.count(f"<loc>{public_url}</loc>") == 1
        assert llms.count(public_url) == 1
        assert f'href="{path}"' in map_hub
        assert f'href="{path}"' in planning_hub
        assert city_name in map_hub


def test_tracking_accepts_only_registered_city_map_identity_and_actions():
    import app as radar_app

    context = {
        "path": "/ban-do-di-an",
        "page_slug": "ban-do-di-an",
        "product_slug": "di-an-map-bundle",
        "token": "must-be-dropped",
        "query": "must-be-dropped",
    }
    assert radar_app._safe_product_tracking_context(context) == {
        "path": "/ban-do-di-an",
        "page_slug": "ban-do-di-an",
        "product_slug": "di-an-map-bundle",
    }
    assert (
        radar_app._safe_product_tracking_context(
            {
                "path": "/ban-do-di-an",
                "page_slug": "ban-do-thuan-an",
                "product_slug": "ben-cat-map-bundle",
            }
        )
        == {}
    )

    for city_slug in ("thu_dau_mot", "thuan_an", "di_an", "ben_cat"):
        prefix = f"{city_slug}_map"
        for suffix in (
            "product_viewed",
            "preview_selected",
            "purchase_clicked",
            "dashboard_clicked",
            "checkout_created",
            "qr_displayed",
            "payment_confirmed",
            "download_clicked",
        ):
            assert f"{prefix}_{suffix}" in radar_app.ALLOWED_TRACK_ACTIONS


def test_directory_search_hidden_state_cannot_be_overridden_by_card_layout():
    css = Path("static/css/thu_dau_mot_map_product.css").read_text(
        encoding="utf-8"
    )

    hidden_rule = re.search(
        r"\[data-map-directory-item\]\[hidden\]\s*\{([^}]*)\}",
        css,
        re.S,
    )
    assert hidden_rule
    assert re.search(
        r"display\s*:\s*none\s*!important",
        hidden_rule.group(1),
        re.I,
    )


@pytest.mark.parametrize(("slug", "district"), [("di-an", "724"), ("thuan-an", "725"), ("ben-cat", "721")])
def test_location_check_links_open_the_approved_layer_in_the_correct_district(slug, district):
    import app as radar_app

    html = radar_app.app.test_client().get(f"/ban-do-{slug}").get_data(as_text=True)
    ctas = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>Kiểm tra vị trí trên bản đồ</a>', html)
    assert len(ctas) == 2 and ctas[0] == ctas[1]
    link = urlsplit(unescape(ctas[0]))
    query, view = parse_qs(link.query), parse_qs(link.fragment)
    assert link.path == "/" and query["map"] == ["1"]
    assert query["planning"] == view["planning"] == ["urban_vision_100"]
    assert view["district"] == [district]
    assert view["province"] == ["binh-duong"]
    assert view["listings"] == ["0"] and view["base"] == ["satellite"]
