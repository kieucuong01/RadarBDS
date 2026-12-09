"""Prevent a stale ward ranking from masquerading as verified price history."""
import json
from decimal import Decimal
from pathlib import Path
import re

import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG = "dat-nen-thu-dau-mot-phuong-nao-nhieu-tin-giam-gia"
PATH = f"/tin-tuc/{SLUG}"


def test_price_drop_owner_preserves_original_url_and_publication():
    page = SEO_ARTICLES[SLUG]
    assert page["path"] == PATH
    assert page["article"]["published_at"] == "2026-09-20"
    assert page["article"]["modified_at"] == "2026-12-09"
    assert page["scope_label"] == "Thủ Dầu Một · đất nền"


def test_price_drop_owner_removes_old_claims_across_all_surfaces():
    page = SEO_ARTICLES[SLUG]
    text = json.dumps(page, ensure_ascii=False)
    for stale in ("121 tin", "16,7%", "3/18", "12,2 tr/m²", "19,7 tr/m²", "34,4 tr/m²", "13/179", "price_dropped=1", "source='facebook'", "Định Hòa đứng đầu"):
        assert stale not in text
    for removed in ("market_snapshot", "dashboard_preview", "value_cards"):
        assert removed not in page
    assert page["article"].get("charts", []) == []
    assert "chưa có dữ liệu mới" in " ".join(page["article"]["intro"])
    assert "20/09/2026" in " ".join(page["article"]["intro"])
    assert 40 <= len(page["article"]["intro"][0].split()) <= 60
    assert "phường nào có nhiều" not in page["hero_title"].lower()


def test_price_drop_example_is_explicitly_hypothetical_and_recomputable():
    page = SEO_ARTICLES[SLUG]
    table = page["article"]["data_tables"][0]
    assert "giả định" in table["note"].lower()
    assert "không phải tin rao" in table["note"].lower()
    old, new = table["rows"]
    assert Decimal(old["price_million"]) - Decimal(new["price_million"]) == Decimal("120")
    assert (Decimal(old["price_million"]) - Decimal(new["price_million"])) / Decimal(old["price_million"]) * 100 == Decimal("5")
    for row in table["rows"]:
        assert Decimal(row["price_million"]) / Decimal(row["area_m2"]) == Decimal(row["unit_million"].replace(",", "."))
        assert "ward" not in row
    text = json.dumps(page, ensure_ascii=False)
    assert "không chứng minh người bán lỗ" in text
    assert "ngày quan sát" in text
    assert "đất nền" in text and "nhà đất" in text
    assert "cùng một lô" in text


def test_price_drop_cta_is_a_real_in_page_check_not_a_known_bad_signal_feed():
    page = SEO_ARTICLES[SLUG]
    assert page["primary_href"] == "#doi-chieu-cung-lo"
    assert page["final_cta"]["button_href"] == page["primary_href"]
    assert any(s["id"] == "doi-chieu-cung-lo" for s in page["article"]["sections"])
    assert "không mở danh sách tin giảm giá" in page["next_step_text"]
    assert "tab=signals" not in json.dumps(page, ensure_ascii=False)
    assert page["article"]["illustration"]["src"].endswith("tdm-price-drop-check-20261209.webp")
    assert "giả định" in page["article"]["illustration"]["caption"]
    assert Path(__file__).resolve().parents[1].joinpath(page["article"]["illustration"]["src"].lstrip("/")).is_file()


def test_price_drop_rendered_body_and_schema_agree():
    page = SEO_ARTICLES[SLUG]
    with radar_app.app.test_request_context(PATH):
        html = radar_app.seo_article_page(SLUG)
    assert 'id="doi-chieu-cung-lo"' in html
    assert '"datePublished": "2026-09-20"' in html
    assert '"dateModified": "2026-12-09"' in html
    assert "16,7%" not in html and "12,2 tr/m²" not in html
    for faq in page["faq"]:
        assert faq["q"] in html and faq["a"] in html
    schema = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    nodes = [n for block in schema for n in block.get("@graph", [block])]
    faq_schema = next(n for n in nodes if n.get("@type") == "FAQPage")
    assert [n["name"] for n in faq_schema["mainEntity"]] == [f["q"] for f in page["faq"]]
    assert [n["acceptedAnswer"]["text"] for n in faq_schema["mainEntity"]] == [f["a"] for f in page["faq"]]
