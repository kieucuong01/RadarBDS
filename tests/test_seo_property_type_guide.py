"""Educational property comparisons require explicit denominators and provenance."""
import json
import re
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG = 'vi-sao-khong-nen-so-nha-dat-chung-voi-dat-nen'
PATH = '/tin-tuc/' + SLUG


def render():
    with radar_app.app.test_request_context(PATH):
        return radar_app.seo_article_page(SLUG)


def test_instruction_tables_never_claim_to_be_a_market_snapshot():
    page = SEO_ARTICLES[SLUG]
    html = render()
    assert page['article'].get('table_context') == 'illustrative'
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'href="#nguon-va-gioi-han"' in html
    assert 'id="nguon-va-gioi-han"' in html


def test_composition_does_not_use_invented_percentage_bars():
    page = SEO_ARTICLES[SLUG]
    assert page['article']['charts'] == []
    assert 'article-bar-chart' not in render()
    image = page['article']['illustration']
    assert image['width'] == 1200 and image['height'] == 680
    assert 'không biểu thị tỷ lệ' in image['caption']
    assert Path(__file__).resolve().parents[1].joinpath(image['src'].lstrip('/')).is_file()
    assert image['alt'] in render()


def test_land_and_floor_area_are_not_interchangeable_denominators():
    page = SEO_ARTICLES[SLUG]
    table = next(t for t in page['article']['data_tables'] if t['title'] == 'Một giá rao, hai mẫu số: kết quả không cùng nghĩa')
    assert [r['gia_m2'] for r in table['rows']] == ['30 triệu/m² đất', '15 triệu/m² sàn']
    text = json.dumps(page, ensure_ascii=False)
    for marker in ['3 tỷ', '100 m²', '200 m²', 'giả định', 'không tách được giá đất', 'không được lấy chênh lệch trung vị']:
        assert marker in text
    assert 3_000_000_000 / 100 == 30_000_000
    assert 3_000_000_000 / 200 == 15_000_000


def test_cta_opens_the_comparison_note_not_the_blocked_signals_flow():
    page = SEO_ARTICLES[SLUG]
    assert page['primary_href'] == '#nen-lam-gi-truoc-khi-goi'
    assert page['final_cta']['button_href'] == page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    assert 'tab=signals' not in json.dumps(page)
    assert page['secondary_href'] == '/tin-tuc/cach-doc-gia-m2-dat-nen-binh-duong'
    assert not any('phuong-nao-thu-dau-mot-gia-dat-con-de-mua' in x['href'] for x in page['local_links'])
    section = next(s for s in page['article']['sections'] if s['id'] == 'nen-lam-gi-truoc-khi-goi')
    for marker in ['mẫu số', 'chưa xác minh', 'ngày']:
        assert marker in json.dumps(section, ensure_ascii=False)


def test_sources_are_named_and_editorial_date_is_not_a_price_update():
    page = SEO_ARTICLES[SLUG]
    assert '18/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    source = next(s for s in page['article']['sections'] if s['id'] == 'nguon-va-gioi-han')
    text = json.dumps(source, ensure_ascii=False)
    assert '6.1' in text and '6.2' in text and 'RICS' in text
    assert 'không phải quy định pháp luật Việt Nam' in text
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text


def test_owner_original_date_and_visible_faq_match_schema():
    page = SEO_ARTICLES[SLUG]
    assert page['path'] == PATH
    assert page['article']['published_at'] == '2026-07-25'
    assert page['article']['modified_at'] == '2026-12-18'
    assert 40 <= len(page['article']['intro'][0].split()) <= 60
    html = render()
    nodes = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        block = json.loads(raw)
        nodes.extend(block.get('@graph', [block]))
    article = next(n for n in nodes if n.get('@type') == 'BlogPosting')
    assert article['datePublished'] == '2026-07-25'
    assert article['dateModified'] == '2026-12-18'
    assert article['image'].endswith(page['article']['illustration']['src'])
    faq = next(n for n in nodes if n.get('@type') == 'FAQPage')
    assert [(x['name'], x['acceptedAnswer']['text']) for x in faq['mainEntity']] == [(x['q'], x['a']) for x in page['faq']]
    assert len(page['faq']) == 6
    assert page['source_note'] in html


def test_refresh_preserves_the_four_existing_section_anchors():
    ids = {section['id'] for section in SEO_ARTICLES[SLUG]['article']['sections']}
    assert {'nha-dat-co-gia-tri-cong-trinh', 'mot-gia-chung-de-gay-nham',
            'cach-radar-tach-du-lieu', 'nen-lam-gi-truoc-khi-goi'}.issubset(ids)
