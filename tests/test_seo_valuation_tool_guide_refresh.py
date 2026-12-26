"""Decision guide: evidence readiness before automatic asking-price comparison."""
import json
import re
from decimal import Decimal
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG='khi-nao-nen-dung-cong-cu-dinh-gia-truoc-khi-goi-moi-gioi'
PATH='/tin-tuc/'+SLUG
STALE=['17.373','2.569','16,3','22,8','15,8','29,9','34,9','38,7','23,8','716','675','301','269','436','337','giá rao live','Facebook live','is_active','is_hot','price_dropped']
def render():
    with radar_app.app.test_request_context(PATH):return radar_app.seo_article_page(SLUG)

def test_unqualified_prices_counts_and_pipeline_labels_removed_everywhere():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    for marker in STALE:assert marker not in text
    for field in ['market_snapshot','dashboard_preview','asking_price_href','buyer_intent']:assert field not in page
    assert page['article']['charts']==[]
    assert 'tab=signals' not in text

def test_decision_guide_allows_asking_missing_information_before_valuation():
    text=json.dumps(SEO_ARTICLES[SLUG],ensure_ascii=False)
    for marker in ['không cần chờ kết quả định giá','không tự điền diện tích còn thiếu','không phải giá nên trả','Thiếu vị trí','Đủ đầu vào']:
        assert marker in text
    assert 'Định giá trước, gọi sau.' not in text

def test_decision_example_separates_input_readiness_from_price_arithmetic():
    page=SEO_ARTICLES[SLUG]
    table=next(t for t in page['article']['data_tables'] if t['title']=='Ví dụ giả định: cùng giá chào, khác bước cần làm')
    assert len(table['rows'])==2
    assert table['rows'][0]['area']=='100 m² đất, theo lời rao'
    assert table['rows'][0]['unit']=='24 triệu/m² đất'
    assert table['rows'][1]['area']=='Chưa rõ diện tích đất'
    assert table['rows'][1]['unit']=='Chưa tính được'
    assert Decimal('2400')/Decimal('100')==Decimal('24')
    assert 'giả định' in table['note'] and 'không phải tin rao' in table['note']
    assert 'không phải kết quả của công cụ' in table['note']

def test_owner_original_date_and_existing_section_anchors_preserved():
    page=SEO_ARTICLES[SLUG]
    assert page['path']==PATH and page['article']['published_at']=='2026-08-04'
    assert page['article']['modified_at']=='2026-12-26'
    assert 'Khi nào nên dùng công cụ định giá' in page['hero_title']
    assert 40<=len(page['article']['intro'][0].split())<=60
    assert {'mo-cong-cu-khi-chua-co-moc-so','mo-cong-cu-khi-so-nhieu-phuong','goi-moi-gioi-sau-khi-da-loc'}.issubset({s['id'] for s in page['article']['sections']})

def test_educational_table_notice_and_nonstatistical_visual():
    page=SEO_ARTICLES[SLUG];html=render()
    assert page['article']['table_context']=='illustrative'
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'article-bar-chart' not in html
    assert page['source_note'] in html

def test_cta_opens_question_sheet_not_unverified_listing_or_tool_result():
    page=SEO_ARTICLES[SLUG]
    assert page['primary_href']=='#phieu-hoi-truoc-khi-dinh-gia'
    assert page['final_cta']['button_href']==page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    section=next(s for s in page['article']['sections'] if s['id']=='phieu-hoi-truoc-khi-dinh-gia')
    for field in ['Vị trí lô','Diện tích đất','Giá chào cả lô','Điểm chưa rõ','Ngày hỏi lại']:assert field in json.dumps(section,ensure_ascii=False)
    assert page['secondary_href']=='/tin-tuc/cach-dinh-gia-nha-dat-binh-duong-bang-gia-rao-theo-phuong'

def test_faq_schema_and_original_rights_cleared_visual_match():
    page=SEO_ARTICLES[SLUG];html=render();nodes=[]
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S):
        block=json.loads(raw);nodes.extend(block.get('@graph',[block]))
    a=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert a['datePublished']=='2026-08-04' and a['dateModified']=='2026-12-26'
    im=page['article']['illustration']
    assert a['image'].endswith(im['src']) and im['src'] in html
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()
    assert im['width']==1200 and im['height']==680
    assert 'Sơ đồ gốc' in im['caption'] and 'không phải kết quả định giá' in im['caption']
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [(x['name'],x['acceptedAnswer']['text']) for x in faq['mainEntity']]==[(x['q'],x['a']) for x in page['faq']]
    assert page['article']['faq']==page['faq'] and len(page['faq'])==5

def test_sources_limits_and_no_private_listing_information():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    assert '26/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    source=next(s for s in page['article']['sections'] if s['id']=='nguon-va-gioi-han')
    for marker in ['RICS','4.1.4','4.3','09/10/2019','không phải quy định pháp luật Việt Nam']:assert marker in json.dumps(source,ensure_ascii=False)
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text
    assert not re.search(r'(?:\+84|0)(?:[ .-]?\d){9}',text)
    assert 'guland.vn' not in text and '/listing/' not in text
