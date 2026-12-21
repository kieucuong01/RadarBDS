"""MOS explanation: current method, not old inventory or promised returns."""
import json
import re
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG = 'mos-la-gi-loc-tin-duoi-gia-co-so'
PATH = '/tin-tuc/' + SLUG


def render():
    with radar_app.app.test_request_context(PATH):
        return radar_app.seo_article_page(SLUG)


def test_unbound_august_market_claims_removed_from_all_surfaces():
    page = SEO_ARTICLES[SLUG]
    text = json.dumps(page, ensure_ascii=False)
    for stale in ['2.250', '1.684', '1.262', '21,5 tr/m²', '13,0 tr/m²', '21,3%', 'snapshot live', '289 tin', '281 tin', '11/08/2026']:
        assert stale not in text
    assert page['article']['charts'] == []
    assert 'article-bar-chart' not in render()


def test_mos_denominator_is_reference_price_not_asking_price():
    text = json.dumps(SEO_ARTICLES[SLUG], ensure_ascii=False)
    assert 'MOS = (giá cơ sở − giá rao) / giá cơ sở × 100%' in text
    table = next(t for t in SEO_ARTICLES[SLUG]['article']['data_tables'] if t['title'] == 'Ví dụ giả định: giá rao không đổi, MOS vẫn có thể đổi')
    assert [r['mos'] for r in table['rows']] == ['20%', '11,1%', '0%']
    assert (25 - 20) / 25 * 100 == 20
    assert round((22.5 - 20) / 22.5 * 100, 1) == 11.1
    assert (20 - 20) / 20 * 100 == 0
    assert 'không phải lợi nhuận 20%' in text


def test_reference_change_not_same_lot_price_drop():
    text = json.dumps(SEO_ARTICLES[SLUG], ensure_ascii=False)
    for marker in ['giá rao không đổi', 'không chứng minh người bán vừa giảm giá', 'cùng một lô', 'hai mốc', 'giá cơ sở không có hoặc không dương', 'MOS âm']:
        assert marker in text
    assert '15% là mốc tốt nhất' not in text
    assert 'không có mốc phù hợp cho mọi phường' in text


def test_educational_tables_have_accurate_provenance():
    page = SEO_ARTICLES[SLUG]
    assert page['article'].get('table_context') == 'illustrative'
    html = render()
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert page['source_note'] in html


def test_preserved_url_original_date_and_all_legacy_anchors():
    page = SEO_ARTICLES[SLUG]
    assert page['path'] == PATH
    assert page['article']['published_at'] == '2026-08-11'
    assert page['article']['modified_at'] == '2026-12-21'
    assert {'mos-la-gi', 'chon-moc-10-15-20', 'tach-loai-hinh', 'mo-phuong-nao-truoc', 'quy-trinh-loc-dashboard'}.issubset({s['id'] for s in page['article']['sections']})
    assert 40 <= len(page['article']['intro'][0].split()) <= 60


def test_real_cta_is_reading_note_not_blocked_signal_flow():
    page = SEO_ARTICLES[SLUG]
    assert page['primary_href'] == '#quy-trinh-loc-dashboard'
    assert page['final_cta']['button_href'] == page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    assert 'tab=signals' not in json.dumps(page)
    note = next(s for s in page['article']['sections'] if s['id'] == 'quy-trinh-loc-dashboard')
    for marker in ['Giá rao', 'Giá cơ sở', 'Ngày quan sát', 'chưa xác minh']:
        assert marker in json.dumps(note, ensure_ascii=False)
    assert page['secondary_href'] == '/tin-tuc/dat-nen-thu-dau-mot-phuong-nao-nhieu-tin-giam-gia'


def test_visible_faq_schema_and_original_artwork_match():
    page = SEO_ARTICLES[SLUG]
    html = render()
    nodes = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        block = json.loads(raw)
        nodes.extend(block.get('@graph', [block]))
    article = next(n for n in nodes if n.get('@type') == 'BlogPosting')
    assert article['datePublished'] == '2026-08-11'
    assert article['dateModified'] == '2026-12-21'
    image = page['article']['illustration']
    assert article['image'].endswith(image['src'])
    assert Path(__file__).resolve().parents[1].joinpath(image['src'].lstrip('/')).is_file()
    assert image['width'] == 1200 and image['height'] == 680
    assert 'Sơ đồ gốc' in image['caption'] and 'giả định' in image['caption']
    faq = next(n for n in nodes if n.get('@type') == 'FAQPage')
    assert [(x['name'], x['acceptedAnswer']['text']) for x in faq['mainEntity']] == [(x['q'], x['a']) for x in page['faq']]
    assert len(page['faq']) == 5


def test_primary_sources_have_limited_method_scope_and_no_pii():
    page = SEO_ARTICLES[SLUG]
    assert '21/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    source = next(s for s in page['article']['sections'] if s['id'] == 'nguon-va-gioi-han')
    text = json.dumps(source, ensure_ascii=False)
    for marker in ['RICS', '4.1.4', '09/10/2019', 'không phải quy định pháp luật Việt Nam', 'không chứng nhận mô hình Radar']:
        assert marker in text
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text
    assert 'https://radarbds.vn/san-deal-bds' in text
    assert not re.search(r'(?:\+84|0)(?:[ .-]?\d){9}', json.dumps(page, ensure_ascii=False))
    assert 'guland.vn' not in json.dumps(page)
