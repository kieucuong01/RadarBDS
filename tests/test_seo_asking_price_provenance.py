"""Asking-price educational tables must not impersonate a market snapshot."""
import json
import re
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG = 'gia-rao-khac-gia-giao-dich-the-nao'
PATH = '/tin-tuc/' + SLUG


def render():
    with radar_app.app.test_request_context(PATH):
        return radar_app.seo_article_page(SLUG)


def test_educational_tables_do_not_claim_a_market_period():
    page = SEO_ARTICLES[SLUG]
    html = render()
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert page['article']['table_context'] == 'illustrative'
    assert 'Bảng hướng dẫn và ví dụ giả định' in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'href="#nguon-va-gioi-han"' in html
    assert 'id="nguon-va-gioi-han"' in html


def test_process_is_not_a_fabricated_quantitative_chart():
    page = SEO_ARTICLES[SLUG]
    assert page['article']['charts'] == []
    html = render()
    assert 'article-bar-chart' not in html
    im = page['article']['illustration']
    assert 'sơ đồ' in im['caption'].lower() and 'Radar BDS' in im['caption']
    assert 'không biểu thị tỷ lệ' in im['caption']
    assert im['width'] == 1200 and im['height'] == 680
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()
    assert im['alt'] in html and im['caption'] in html


def test_owner_url_and_original_publication_are_preserved():
    page = SEO_ARTICLES[SLUG]
    assert page['path'] == PATH
    assert page['article']['published_at'] == '2026-07-25'
    assert page['article']['modified_at'] == '2026-12-17'
    assert 40 <= len(page['article']['intro'][0].split()) <= 60


def test_cta_opens_a_real_educational_next_step_not_signals():
    page = SEO_ARTICLES[SLUG]
    assert page['primary_href'] == '#ghi-ro-loai-gia'
    assert page['final_cta']['button_href'] == page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    assert 'tab=signals' not in json.dumps(page)
    assert page['secondary_href'] == '/tin-tuc/cach-doc-gia-m2-dat-nen-binh-duong'
    section = next(s for s in page['article']['sections'] if s['id'] == 'ghi-ro-loai-gia')
    assert 'chưa xác minh' in json.dumps(section, ensure_ascii=False)
    assert not any(l['href'].endswith('/phuong-nao-thu-dau-mot-gia-dat-con-de-mua') for l in page['local_links'])


def test_source_scope_is_editorial_not_new_local_statistics():
    page = SEO_ARTICLES[SLUG]
    assert '17/12/2026' in page['source_note']
    assert 'không công bố giá mới' in page['source_note']
    section = next(s for s in page['article']['sections'] if s['id'] == 'nguon-va-gioi-han')
    text = json.dumps(section, ensure_ascii=False)
    assert '4.1.4' in text and 'RICS' in text
    assert 'không phải quy định pháp luật Việt Nam' in text
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text
    faq = next(f for f in page['faq'] if f['q'] == 'Các bảng trong bài có phải dữ liệu giao dịch ở Thủ Dầu Một không?')
    assert 'Không.' in faq['a'] and 'biên tập' in faq['a']


def test_rendered_schema_matches_visible_faq_dates_and_artwork():
    page = SEO_ARTICLES[SLUG]
    html = render()
    nodes = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        block = json.loads(raw)
        nodes.extend(block.get('@graph', [block]))
    article = next(n for n in nodes if n.get('@type') == 'BlogPosting')
    assert article['datePublished'] == '2026-07-25'
    assert article['dateModified'] == '2026-12-17'
    assert article['image'].endswith(page['article']['illustration']['src'])
    faq = next(n for n in nodes if n.get('@type') == 'FAQPage')
    assert [(f['name'], f['acceptedAnswer']['text']) for f in faq['mainEntity']] == [(f['q'], f['a']) for f in page['faq']]
    for f in page['faq']:
        assert f['q'] in html and f['a'] in html
    assert page['source_note'] in html


def test_existing_explanatory_table_rows_remain_intact():
    tables = SEO_ARTICLES[SLUG]['article']['data_tables']
    assert len(tables) == 2
    assert [r['loai'] for r in tables[0]['rows']] == ['Giá rao', 'Giá giao dịch', 'Giá thẩm định']
    assert [r['buoc'] for r in tables[1]['rows']] == ['1', '2', '3', '4']
