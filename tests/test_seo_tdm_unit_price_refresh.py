"""Keep the TDM unit-price intent owner truthful without new market data."""
import json
from decimal import Decimal
from html import unescape
import re

import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG = "dat-nen-thu-dau-mot-duoi-20-trieu-m2-con-o-phuong-nao"
PATH = f"/tin-tuc/{SLUG}"
BUDGET_GUIDE = "/tin-tuc/nha-dat-thu-dau-mot-duoi-3-ty-phuong-nao-nhieu-lua-chon"


def test_unit_price_owner_keeps_url_and_original_publication():
    page = SEO_ARTICLES[SLUG]
    assert page["path"] == PATH
    assert page["article"]["published_at"] == "2026-07-27"
    assert page["article"]["modified_at"] == "2026-12-30"
    assert page["scope_label"] == "Thủ Dầu Một"


def test_unit_price_owner_removes_stale_market_claims_from_every_surface():
    page = SEO_ARTICLES[SLUG]
    text = json.dumps(page, ensure_ascii=False)
    for stale in ("15,7", "18,8", "19,3", "20,6", "21,5", "94 tin", "96 tin", "80 tin", "14 ngày", "Hiệp An là mốc thấp nhất"):
        assert stale not in text
    assert page["article"].get("charts", []) == []
    assert "Danh sách ở đầu trang" in " ".join(page["article"]["intro"])
    assert "27/07/2026" in " ".join(page["article"]["intro"])
    assert "còn ở phường nào" not in page["hero_title"]
    assert 40 <= len(page["article"]["intro"][0].split()) <= 60


def test_unit_price_owner_uses_labeled_hypothetical_arithmetic_not_listings():
    table = SEO_ARTICLES[SLUG]["article"]["data_tables"][0]
    assert "giả định" in table["note"].lower()
    assert "không phải tin rao" in table["note"].lower()
    assert len(table["rows"]) == 3
    for row in table["rows"]:
        assert "ward" not in row
        assert Decimal(row["unit_million"]) * Decimal(row["area_m2"]) / 1000 == Decimal(row["total_billion"].replace(",", "."))
    totals = [Decimal(row["total_billion"].replace(",", ".")) for row in table["rows"]]
    assert totals == [Decimal("1.8"), Decimal("3.6"), Decimal("2")]
    text = json.dumps(SEO_ARTICLES[SLUG], ensure_ascii=False)
    assert "diện tích toàn thửa" in text
    assert "diện tích đất ở" in text
    assert "đất nền" in text and "nhà đất" in text


def test_unit_price_owner_links_to_verified_budget_guide_not_known_bad_feed():
    page = SEO_ARTICLES[SLUG]
    assert page["primary_href"] == BUDGET_GUIDE
    assert page["final_cta"]["button_href"] == BUDGET_GUIDE
    assert page["secondary_href"] == "#vi-du-tong-gia"
    assert not any("tab=signals" in json.dumps(page[key], ensure_ascii=False) for key in ("primary_href", "final_cta", "local_links"))
    assert "Liên kết không mở danh sách tin" in page["next_step_text"]


def test_unit_price_owner_rendered_faq_and_schema_agree():
    with radar_app.app.test_request_context(PATH):
        html = radar_app.seo_article_page(SLUG)
    assert 'id="vi-du-tong-gia"' in html
    assert "15,7 tr/m²" not in html
    assert '"datePublished": "2026-07-27"' in html
    assert '"dateModified": "2026-12-30"' in html
    assert len(SEO_ARTICLES[SLUG]["faq"]) == 4
    for item in SEO_ARTICLES[SLUG]["faq"]:
        assert item["q"] in html and item["a"] in html
    final = re.search(r'<section\b[^>]*class=["\'][^"\']*\bseo-final-cta\b[^"\']*["\'][^>]*>(.*?)</section>', html, re.S).group(1)
    final_text = unescape(re.sub(r"<[^>]+>", " ", final))
    assert "Bước kiểm tra tiếp theo" in final_text
    assert "Xem tin thực tế" not in final_text
    assert BUDGET_GUIDE in final
