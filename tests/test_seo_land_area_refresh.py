"""Land-area guide: no unbound small-sample prices or liquidity inference."""
import json
import re
from decimal import Decimal
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG='dat-nen-binh-duong-bao-nhieu-m2-thi-de-ban'
PATH='/tin-tuc/'+SLUG
STALE=['488','289','190/318','37,9','23,2','19,3','17,1','25/09','08/10','120-200 m² có','source=','is_blacklisted','review_hidden','0/289']

def render():
    with radar_app.app.test_request_context(PATH):
        return radar_app.seo_article_page(SLUG)

def test_unbound_cohorts_and_small_sample_prices_removed_on_all_surfaces():
    page=SEO_ARTICLES[SLUG]
    text=json.dumps(page,ensure_ascii=False)
    for marker in STALE:assert marker not in text
    for key in ['market_snapshot','dashboard_preview']:assert key not in page
    assert page['article']['charts']==[]
    assert 'tab=signals' not in text and '/dinh-gia-bds' not in text

def test_area_counts_are_not_demand_or_sale_speed():
    text=json.dumps(SEO_ARTICLES[SLUG],ensure_ascii=False)
    for marker in ['số tin không cho biết lô nào bán nhanh','không xếp hạng khoảng diện tích','không suy hình dạng từ diện tích','không tự coi toàn bộ diện tích là đất ở']:
        assert marker in text

def test_hypothetical_larger_plot_has_lower_unit_price_but_higher_total():
    page=SEO_ARTICLES[SLUG]
    table=next(t for t in page['article']['data_tables'] if t['title']=='Ví dụ giả định: đơn giá thấp hơn, tổng tiền vẫn cao hơn')
    assert len(table['rows'])==2
    assert [r['area'] for r in table['rows']]==['100 m² đất','150 m² đất']
    assert [r['unit'] for r in table['rows']]==['24 triệu/m² đất','19 triệu/m² đất']
    assert [r['total'] for r in table['rows']]==['2,4 tỷ đồng','2,85 tỷ đồng']
    assert [r['remainder'] for r in table['rows']]==['600 triệu đồng','150 triệu đồng']
    assert Decimal('2400')/100==24 and Decimal('2850')/150==19
    assert Decimal('3000')-Decimal('2400')==600 and Decimal('3000')-Decimal('2850')==150
    assert 'giả định' in table['note'] and 'không phải tin rao' in table['note']
    assert 'chưa tính chi phí' in table['note']

def test_owner_dates_intent_and_legacy_anchors_preserved():
    page=SEO_ARTICLES[SLUG]
    assert page['path']==PATH
    assert page['article']['published_at']=='2026-09-18'
    assert page['article']['modified_at']=='2026-12-25'
    assert 'Đất nền Bình Dương theo diện tích' in page['hero_title']
    assert 40<=len(page['article']['intro'][0].split())<=60
    old={'khoang-120-200-nhieu-tin-nhat','gia-m2-theo-khoang-dien-tich','loai-duong-va-du-lieu-thieu','chon-theo-phuong'}
    assert old.issubset({s['id'] for s in page['article']['sections']})

def test_educational_tables_have_illustrative_notice_not_market_provenance():
    page=SEO_ARTICLES[SLUG]
    assert page['article'].get('table_context')=='illustrative'
    html=render()
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'article-bar-chart' not in html
    assert page['source_note'] in html

def test_cta_opens_area_worksheet_not_blocked_guest_listing_flow():
    page=SEO_ARTICLES[SLUG]
    assert page['primary_href']=='#phieu-chon-dien-tich'
    assert page['final_cta']['button_href']==page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    note=next(s for s in page['article']['sections'] if s['id']=='phieu-chon-dien-tich')
    for field in ['Tổng ngân sách','Diện tích đất','Ngang và sâu','Điểm chưa xác minh','Ngày quan sát']:
        assert field in json.dumps(note,ensure_ascii=False)
    assert page['secondary_href']=='/tin-tuc/cach-doc-gia-m2-dat-nen-binh-duong'

def test_faq_schema_and_rights_cleared_illustration_match_visible_content():
    page=SEO_ARTICLES[SLUG];html=render();nodes=[]
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S):
        block=json.loads(raw);nodes.extend(block.get('@graph',[block]))
    article=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert article['datePublished']=='2026-09-18' and article['dateModified']=='2026-12-25'
    im=page['article']['illustration']
    assert article['image'].endswith(im['src']) and im['src'] in html
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()
    assert im['width']==1200 and im['height']==680
    assert 'Sơ đồ gốc' in im['caption'] and 'giả định' in im['caption']
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [(x['name'],x['acceptedAnswer']['text']) for x in faq['mainEntity']]==[(x['q'],x['a']) for x in page['faq']]
    assert len(page['faq'])==5
    assert page['article']['faq']==page['faq']

def test_method_reference_is_dated_and_no_private_listing_material():
    page=SEO_ARTICLES[SLUG]
    assert '25/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    source=next(s for s in page['article']['sections'] if s['id']=='nguon-va-gioi-han')
    text=json.dumps(source,ensure_ascii=False)
    for marker in ['RICS','4.1.4','6.1','09/10/2019','không phải quy định pháp luật Việt Nam']:
        assert marker in text
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text
    text=json.dumps(page,ensure_ascii=False)
    assert not re.search(r'(?:\+84|0)(?:[ .-]?\d){9}',text)
    assert 'guland.vn' not in text and '/listing/' not in text
