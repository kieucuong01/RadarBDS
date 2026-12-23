"""A ward asking-price guide must not imply a parcel valuation from stale medians."""
import json
import re
from decimal import Decimal
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG='cach-dinh-gia-nha-dat-binh-duong-bang-gia-rao-theo-phuong'
PATH='/tin-tuc/'+SLUG

def render():
    with radar_app.app.test_request_context(PATH):
        return radar_app.seo_article_page(SLUG)

def test_old_unbound_prices_counts_and_tool_promises_removed_everywhere():
    page=SEO_ARTICLES[SLUG]
    text=json.dumps(page,ensure_ascii=False)
    for stale in ['2.665','321 tin','14,8 tr/m²','17,3 tr/m²','20,5 tr/m²','22,7 tr/m²','43,0 tr/m²','11,8 tr/m²','46,7 tr/m²','34,4 tr/m²','03/08/2026','snapshot live','is_hot','review hidden']:
        assert stale not in text
    assert page['article']['charts']==[]
    assert 'market_snapshot' not in page and 'dashboard_preview' not in page
    assert '/dinh-gia-bds' not in text and 'tab=signals' not in text

def test_same_ward_is_only_a_start_not_an_automatic_valuation():
    text=json.dumps(SEO_ARTICLES[SLUG],ensure_ascii=False)
    for marker in ['cùng phường chưa đủ','không lấy trung vị phường nhân diện tích','không tự cộng hoặc trừ một tỷ lệ','không phải khoảng giá trị của lô cần mua','không suy chi phí xây dựng']:
        assert marker in text

def test_hypothetical_comparables_keep_unknown_road_out_of_calculation():
    page=SEO_ARTICLES[SLUG]
    table=next(t for t in page['article']['data_tables'] if t['title']=='Ví dụ giả định: cùng phường nhưng không phải tin nào cũng dùng được')
    assert [r['unit'] for r in table['rows']]==['21 triệu/m² đất','20 triệu/m² đất','20 triệu/m² đất']
    assert Decimal('2520')/Decimal('120')==21
    assert Decimal('2160')/Decimal('108')==20
    assert Decimal('2400')/Decimal('120')==20
    assert 'Chưa rõ đường vào' in table['rows'][2]['condition']
    assert 'Giữ ngoài phép so' in table['rows'][2]['decision']
    assert 'giả định' in table['note'] and 'không phải tin rao' in table['note']

def test_preserve_owner_original_date_and_all_legacy_section_anchors():
    page=SEO_ARTICLES[SLUG]
    assert page['path']==PATH
    assert page['article']['published_at']=='2026-08-03'
    assert page['article']['modified_at']=='2026-12-23'
    assert {'dung-phuong-dung-loai-hinh','dung-gia-rao-nhu-moc-loc','quy-trinh-truoc-khi-goi-moi-gioi'}.issubset({s['id'] for s in page['article']['sections']})
    assert 40<=len(page['article']['intro'][0].split())<=60

def test_instructions_are_not_presented_as_market_measurements():
    page=SEO_ARTICLES[SLUG]
    assert page['article'].get('table_context')=='illustrative'
    html=render()
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'article-bar-chart' not in html
    assert page['source_note'] in html

def test_cta_opens_actual_comparison_note_not_blocked_listing_flow():
    page=SEO_ARTICLES[SLUG]
    assert page['primary_href']=='#quy-trinh-truoc-khi-goi-moi-gioi'
    assert page['final_cta']['button_href']==page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    note=next(s for s in page['article']['sections'] if s['id']=='quy-trinh-truoc-khi-goi-moi-gioi')
    for marker in ['Ngày quan sát','Diện tích đất','Đường vào','Điểm chưa xác minh','Giá rao']:
        assert marker in json.dumps(note,ensure_ascii=False)
    assert page['secondary_href']=='/tin-tuc/cach-doc-gia-m2-dat-nen-binh-duong'

def test_faq_schema_image_and_visible_dates_match():
    page=SEO_ARTICLES[SLUG]
    html=render();nodes=[]
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S):
        block=json.loads(raw);nodes.extend(block.get('@graph',[block]))
    article=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert article['datePublished']=='2026-08-03' and article['dateModified']=='2026-12-23'
    im=page['article']['illustration']
    assert article['image'].endswith(im['src'])
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()
    assert im['width']==1200 and im['height']==680
    assert 'Sơ đồ gốc' in im['caption'] and 'không phải dữ liệu thị trường' in im['caption']
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [(x['name'],x['acceptedAnswer']['text']) for x in faq['mainEntity']]==[(x['q'],x['a']) for x in page['faq']]
    assert len(page['faq'])==5

def test_primary_method_source_has_date_and_limited_scope_without_pii():
    page=SEO_ARTICLES[SLUG]
    assert '23/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    source=next(s for s in page['article']['sections'] if s['id']=='nguon-va-gioi-han')
    text=json.dumps(source,ensure_ascii=False)
    for marker in ['RICS','4.1.3','4.1.4','4.4','09/10/2019','không phải quy định pháp luật Việt Nam']:
        assert marker in text
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text
    assert not re.search(r'(?:\+84|0)(?:[ .-]?\d){9}',json.dumps(page,ensure_ascii=False))
    assert 'guland.vn' not in json.dumps(page)
