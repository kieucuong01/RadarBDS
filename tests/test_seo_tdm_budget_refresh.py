"""Regression for the existing TDM budget intent owner, not a new article."""
from urllib.parse import urlsplit
import json

import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG = "nha-dat-thu-dau-mot-duoi-3-ty-phuong-nao-nhieu-lua-chon"
PATH = f"/tin-tuc/{SLUG}"
GUIDE = "/tin-tuc/cach-doc-gia-m2-dat-nen-binh-duong"


def test_budget_owner_keeps_original_publication_and_exact_path():
    page = SEO_ARTICLES[SLUG]
    assert page["path"] == PATH
    assert page["article"]["published_at"] == "2026-07-27"
    assert page["article"]["modified_at"] == "2026-12-05"


def test_budget_owner_does_not_republish_unsupported_july_market_ranking():
    page = SEO_ARTICLES[SLUG]
    text = json.dumps(page, ensure_ascii=False)
    assert "197" not in text
    assert "Hiệp An đang nhiều lựa chọn nhất" not in text
    assert "Facebook 14 ngày" not in text
    assert page["article"].get("charts", []) == []
    assert "chưa có thống kê mới" in page["article"]["intro"][0]
    assert "27/07/2026" in " ".join(page["article"]["intro"])


def test_budget_owner_uses_a_verified_educational_next_step_not_a_deal_feed():
    page = SEO_ARTICLES[SLUG]
    assert page["primary_href"] == GUIDE
    assert page["final_cta"]["button_href"] == GUIDE
    assert urlsplit(page["secondary_href"]).fragment == "cach-loc-tren-radar"
    assert "Săn Deal" in json.dumps(page["article"], ensure_ascii=False)
    assert "không phải toàn bộ tin rao" in json.dumps(page["article"], ensure_ascii=False)


def test_budget_owner_explains_price_boundary_without_inventing_supply():
    page = SEO_ARTICLES[SLUG]
    text = json.dumps(page["article"], ensure_ascii=False)
    assert "bao gồm mức 3 tỷ" in text
    assert "đất nền" in text and "nhà đất" in text
    assert all(row.get("ward") is None for table in page["article"].get("data_tables", []) for row in table.get("rows", []))
    assert len(page["article"]["intro"][0].split()) in range(40, 61)


def test_budget_owner_renders_new_guidance_and_matching_faq_schema():
    with radar_app.app.test_request_context(PATH):
        html = radar_app.seo_article_page(SLUG)
    assert "197" not in html
    assert 'id="cach-loc-tren-radar"' in html
    assert GUIDE in html
    assert "chưa có thống kê mới" in html
    assert '"datePublished": "2026-07-27"' in html
    assert '"dateModified": "2026-12-05"' in html
    for item in SEO_ARTICLES[SLUG]["faq"]:
        assert item["q"] in html
        assert item["a"] in html


def test_budget_owner_lead_capture_uses_geographic_scope():
    assert SEO_ARTICLES[SLUG]["scope_label"] == "Thủ Dầu Một"


def test_budget_owner_rendered_next_step_matches_the_educational_destination():
    import re
    from html import unescape

    with radar_app.app.test_request_context(PATH):
        html = radar_app.seo_article_page(SLUG)
    final = re.search(
        r'<section\b[^>]*class=["\'][^"\']*\bseo-final-cta\b[^"\']*["\'][^>]*>(.*?)</section>',
        html,
        re.S,
    ).group(1)
    def text(value):
        return unescape(re.sub(r"<[^>]+>", " ", value)).strip()
    heading = re.search(r"<h2\b[^>]*>(.*?)</h2>", final, re.S).group(1)
    assert text(heading) == SEO_ARTICLES[SLUG]["primary_cta"]
    assert "Xem tin thực tế" not in text(final)
    assert SEO_ARTICLES[SLUG].get("next_step_text") in text(final)
    assert re.search(r'<a\b[^>]*href=["\']([^"\']+)', final).group(1) == GUIDE
