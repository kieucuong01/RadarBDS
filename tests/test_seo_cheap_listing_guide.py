"""A cheap asking-price guide must not turn old signal counts into proof."""
import json
import re
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG = 'tin-re-bat-thuong-binh-duong-can-kiem-tra-gi'
PATH = '/tin-tuc/' + SLUG


def render():
    with radar_app.app.test_request_context(PATH):
        return radar_app.seo_article_page(SLUG)


def test_removed_july_rankings_are_absent_from_every_public_field():
    page = SEO_ARTICLES[SLUG]
    text = json.dumps(page, ensure_ascii=False)
    for stale in ['95', '250', '244', '161', '22,8', '35,0', '14 ngày', 'cao nhất', 'Phường có nhiều dấu hiệu']:
        assert stale not in text
    assert page['article']['charts'] == []
    assert 'article-bar-chart' not in render()


def test_instruction_tables_have_instruction_provenance():
    page = SEO_ARTICLES[SLUG]
    assert page['article'].get('table_context') == 'illustrative'
    html = render()
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'id="nguon-va-gioi-han"' in html


def test_full_price_not_upfront_payment_is_the_numerator():
    page = SEO_ARTICLES[SLUG]
    table = next(t for t in page['article']['data_tables'] if t['title'] == 'Ví dụ giả định: 180 triệu có phải giá cả lô?')
    assert [r['ket_qua'] for r in table['rows']] == ['20 triệu/m² đất', 'Chưa tính được giá/m² đất']
    text = json.dumps(page, ensure_ascii=False)
    for marker in ['1,8 tỷ', '90 m²', '180 triệu', 'trả trước', 'chưa rõ tổng giá']:
        assert marker in text
    assert 1_800_000_000 / 90 == 20_000_000


def test_seller_claims_and_price_history_remain_distinct():
    text = json.dumps(SEO_ARTICLES[SLUG], ensure_ascii=False)
    for marker in ['lời người đăng', 'hai mốc', 'cùng một lô', 'không chứng minh', 'chưa xác minh', 'không kết luận tin giả']:
        assert marker in text
    assert 'được quan tâm' not in text


def test_cta_opens_an_actual_note_not_the_blocked_listing_flow():
    page = SEO_ARTICLES[SLUG]
    assert page['primary_href'] == '#phieu-kiem-tra-tin-re'
    assert page['final_cta']['button_href'] == page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    assert 'tab=signals' not in json.dumps(page)
    assert page['secondary_href'] == '/tin-tuc/gia-rao-khac-gia-giao-dich-the-nao'
    assert not any(x['href'] in ['/san-deal-bds', '/tin-tuc/phuong-nao-thu-dau-mot-gia-dat-con-de-mua'] for x in page['local_links'])
    section = next(s for s in page['article']['sections'] if s['id'] == 'phieu-kiem-tra-tin-re')
    for marker in ['Tổng giá cả lô', 'Nguồn và ngày', 'chưa xác minh']:
        assert marker in json.dumps(section, ensure_ascii=False)


def test_original_anchors_and_publication_date_are_preserved():
    page = SEO_ARTICLES[SLUG]
    assert page['path'] == PATH
    assert page['article']['published_at'] == '2026-07-27'
    assert page['article']['modified_at'] == '2026-12-19'
    assert {'gia-m2', 'dien-tich', 'duong-phap-ly', 'ly-do-giam', 'dung-radar'}.issubset({s['id'] for s in page['article']['sections']})
    assert 40 <= len(page['article']['intro'][0].split()) <= 60


def test_visible_faq_matches_schema_and_original_artwork():
    page = SEO_ARTICLES[SLUG]
    html = render()
    nodes = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        block = json.loads(raw)
        nodes.extend(block.get('@graph', [block]))
    article = next(n for n in nodes if n.get('@type') == 'BlogPosting')
    assert article['datePublished'] == '2026-07-27'
    assert article['dateModified'] == '2026-12-19'
    image = page['article']['illustration']
    assert article['image'].endswith(image['src'])
    assert Path(__file__).resolve().parents[1].joinpath(image['src'].lstrip('/')).is_file()
    assert image['width'] == 1200 and image['height'] == 680
    assert 'Sơ đồ gốc' in image['caption']
    faq = next(n for n in nodes if n.get('@type') == 'FAQPage')
    assert [(x['name'], x['acceptedAnswer']['text']) for x in faq['mainEntity']] == [(x['q'], x['a']) for x in page['faq']]
    assert len(page['faq']) == 5


def test_source_scope_is_not_a_legal_or_market_certification():
    page = SEO_ARTICLES[SLUG]
    assert '19/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    section = next(s for s in page['article']['sections'] if s['id'] == 'nguon-va-gioi-han')
    text = json.dumps(section, ensure_ascii=False)
    for marker in ['RICS', '4.1.4', '4.4', '09/10/2019', 'không phải quy định pháp luật Việt Nam']:
        assert marker in text
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text
