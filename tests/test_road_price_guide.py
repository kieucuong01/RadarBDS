from html import escape
import json
import re
from urllib.parse import parse_qs, urlsplit

from config.road_price_guide import GUIDE, PDF, ROWS, SLUG
from services.tphcm_land_prices import search_key


def test_road_guide_has_one_public_owner_and_dated_source():
    from app import app
    client = app.test_client()
    path = GUIDE["path"]
    response = client.get(path)
    assert response.status_code == 200
    html = response.text
    url = "https://radarbds.vn" + path
    assert f'rel="canonical" href="{url}"' in html
    assert html.count("<h1>") == 1 and "noindex" not in html
    assert html.count('data-track-cta="road_guide_lookup"') == len(ROWS) + 1
    assert "Số liệu theo kỳ" not in html and "Nghị quyết 87/2025/NQ-HĐND" in html
    assert "Trừ đất thuộc cụm công nghiệp" in html
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    graph = [obj for block in blocks for obj in json.loads(block).get("@graph", [])]
    article, = [obj for obj in graph if obj["@type"] == "BlogPosting"]
    assert article["citation"] == PDF and article["url"] == url
    assert client.get("/sitemap.xml").text.count(f"<loc>{url}</loc>") == 1
    for src in ["/tin-tuc", "/quy-hoach-binh-duong/duong-my-phuoc-tan-van", "/bang-gia-dat-tphcm"]:
        assert f'href="{path}"' in client.get(src).text
    assert client.get("/static/css/road_price_guide.css").status_code == 200
    assert client.get("/kien-thuc/" + SLUG).status_code == 301


def test_every_guide_link_returns_the_intended_ward_and_source_price():
    from app import app
    client = app.test_client()
    html = client.get(GUIDE["path"]).text
    assert len(ROWS) == 11 and len({r["ward"] for r in ROWS}) == 8
    assert len({(r["page"], r["number"]) for r in ROWS}) == len(ROWS)
    for row in ROWS:
        assert f'href="{escape(row["lookup"])}"' in html
        assert f'href="{PDF}#page={row["page"]}"' in html
        query = urlsplit(row["lookup"]).query
        area = parse_qs(query)["area"][0]
        result = client.get("/api/tphcm-land-prices?" + query).json
        assert result["items"] and all(item["area"] == area for item in result["items"])
        matches = [item for item in result["items"]
                   if search_key(item["street"]).startswith("my phuoc tan van")
                   and item["page"] == row["page"] and item["residential"] == row["residential"]]
        assert len(matches) == 1
        assert ("TRỪ ĐẤT" in matches[0]["street"]) == row["industrial_excluded"]
        assert f"{row['residential'] * 1000:,}".replace(",", ".") in html


def test_selected_area_does_not_match_phu_in_phuong():
    from services.tphcm_land_prices import search_land_prices

    rows = [{"area": "PHƯỜNG PHÚ LỢI"}, {"area": "PHƯỜNG HÒA LỢI"}]
    for name in ("PHƯỜNG PHÚ LỢI", "Phường Phú Lợi"):
        result = search_land_prices(rows, query="", area=name, page=1, limit=10)
        assert [r["area"] for r in result["items"]] == ["PHƯỜNG PHÚ LỢI"]
    assert search_land_prices(rows, query="", area="loi", page=1, limit=10)["total"] == 2
