"""Raw listing counts cannot rank which asset type is easier to compare."""
import json
import re
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES
SLUG='dat-nen-hay-nha-dat-thu-dau-mot-dang-de-so-gia-hon'
PATH='/tin-tuc/'+SLUG
STALE=['1323','1.323','514 tin','521 tin','20,3 tr/m²','32,4 tr/m²','112 tin','52 tin','169 dấu hiệu','2,40 tỷ','2,95 tỷ','2026-07-11','đất nền dễ đọc hơn','Đất nền dễ so giá/m² hơn','is_active','property_type','price_dropped']
def render():
    with radar_app.app.test_request_context(PATH):return radar_app.seo_article_page(SLUG)
def test_removes_unbound_july_comparison_on_all_surfaces():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    for s in STALE:assert s not in text,s
    assert page['article']['charts']==[]
    assert 'tab=signals' not in text and '/dinh-gia-bds' not in text
    assert 'market_snapshot' not in page and 'dashboard_preview' not in page

def test_preserves_url_original_date_and_legacy_anchors():
    p=SEO_ARTICLES[SLUG]
    assert p['path']==PATH and p['article']['published_at']=='2026-07-25'
    assert p['article']['modified_at']=='2027-01-01'
    assert {'dat-nen-de-so-hon','nha-dat-kho-so-hon','hanh-dong'}.issubset({s['id'] for s in p['article']['sections']})
    assert 40<=len(p['article']['intro'][0].split())<=60

def test_comparability_depends_on_information_not_type_or_raw_count():
    text=json.dumps(SEO_ARTICLES[SLUG],ensure_ascii=False)
    for s in ['không mặc định đất nền dễ so hơn','số tin không đo độ dễ so giá','chưa rõ không phải bằng 0','không suy chi phí xây dựng','không bảo đảm mỗi hồ sơ là một lô riêng']:
        assert s in text,s

def test_hypothetical_funnel_counts_are_not_local_inventory_or_prices():
    p=SEO_ARTICLES[SLUG];table=p['article']['data_tables'][1]
    assert table['title']=='Ví dụ giả định: nhiều tin hơn, chưa chắc có nhiều hồ sơ so được hơn'
    assert [r['land'] for r in table['rows']]==['12 hồ sơ','7 hồ sơ','4 hồ sơ']
    assert [r['house'] for r in table['rows']]==['8 hồ sơ','7 hồ sơ','6 hồ sơ']
    assert 12-5==7 and 7-3==4 and 8-1==7 and 7-1==6
    assert 'giả định' in table['note'] and 'không phải thống kê Thủ Dầu Một' in table['note']
    assert 'không chứng minh nhóm nhà dễ so hơn trên thị trường' in json.dumps(p,ensure_ascii=False)

def test_instruction_notice_and_original_figure_do_not_imply_market_snapshot():
    p=SEO_ARTICLES[SLUG];html=render()
    assert p['article']['table_context']=='illustrative'
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'article-bar-chart' not in html
    im=p['article']['illustration']
    assert im['src']=='/static/images/seo/type-readiness-20270101.webp'
    assert im['width']==1200 and im['height']==680
    assert 'Sơ đồ gốc' in im['caption'] and 'giả định' in im['caption']
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()

def test_cta_opens_readiness_note_not_blocked_feed():
    p=SEO_ARTICLES[SLUG]
    assert p['primary_href']=='#hanh-dong'
    assert p['final_cta']['button_href']==p['primary_href']
    assert 'không mở danh sách tin' in p['next_step_text']
    section=next(s for s in p['article']['sections'] if s['id']=='hanh-dong')
    for s in ['Mục tiêu mua','Loại tài sản','Diện tích đất','Ngày quan sát','Thông tin thiếu','Bước tiếp theo']:
        assert s in json.dumps(section,ensure_ascii=False)
    assert p['secondary_href']=='/tin-tuc/vi-sao-khong-nen-so-nha-dat-chung-voi-dat-nen'

def test_faq_schema_dates_and_figure_match_real_render():
    p=SEO_ARTICLES[SLUG];html=render();nodes=[]
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S):
        block=json.loads(raw);nodes.extend(block.get('@graph',[block]))
    article=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert article['datePublished']=='2026-07-25' and article['dateModified']=='2027-01-01'
    assert article['image'].endswith(p['article']['illustration']['src'])
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [(e['name'],e['acceptedAnswer']['text']) for e in faq['mainEntity']]==[(x['q'],x['a']) for x in p['faq']]
    assert p['article']['faq']==p['faq'] and len(p['faq'])==5

def test_dated_method_source_and_no_private_listing_or_new_market_claim():
    p=SEO_ARTICLES[SLUG];text=json.dumps(p,ensure_ascii=False)
    assert '01/01/2027' in p['source_note'] and 'không công bố giá mới' in p['source_note']
    source=next(s for s in p['article']['sections'] if s['id']=='nguon-va-gioi-han')
    for s in ['RICS','09/10/2019','không phải quy định pháp luật Việt Nam','mục 2','mục 5']:
        assert s in json.dumps(source,ensure_ascii=False),s
    assert not re.search(r'(?:\+84|0)(?:[ .-]?\d){9}',text)
    assert 'guland.vn' not in text and '/listing/' not in text
