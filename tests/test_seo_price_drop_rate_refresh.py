"""Rates are counts, not prices; existing TDM owner must not rank stale cohorts."""
import json
import re
from decimal import Decimal as D
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES
SLUG='ty-le-cat-mau-nha-dat-thu-dau-mot-phuong-nao-can-kiem-tra'
PATH='/tin-tuc/'+SLUG
STALE=['1.062','40/','3,8%','4,3%','3,2%','6,8%','5,7%','5,6%','10,0%','48,2','44,0','28,6','3,38','4,15','28/08','10/09/2026','price_dropped','is_active','property_type','một nửa số tin thấp hơn']
def render():
    with radar_app.app.test_request_context(PATH):return radar_app.seo_article_page(SLUG)
def test_removes_unbound_september_counts_prices_rankings_everywhere():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    for s in STALE:assert s not in text,s
    for k in ['market_snapshot','dashboard_preview','asking_price_href','buyer_intent']:assert k not in page
    assert 'tab=signals' not in text and page['article']['charts']==[]
def test_preserves_original_publication_url_and_compatible_anchors():
    page=SEO_ARTICLES[SLUG]
    assert page['path']==PATH and page['article']['published_at']=='2026-09-10'
    assert page['article']['modified_at']=='2026-12-28'
    assert page['hero_title']=='Tỷ lệ tin giảm giá Thủ Dầu Một: khác mức giảm thế nào?'
    assert 40<=len(page['article']['intro'][0].split())<=60
    assert {'ty-le-toan-vung','phuong-can-uu-tien','tach-loai-hinh','doc-co-giam-gia','dung-radar'}.issubset({s['id'] for s in page['article']['sections']})
def test_distinguishes_incidence_price_change_and_percentage_points():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    assert D(4)/80*100==5 and (D(2500)-2250)/2500*100==10
    assert D(8)-5==3
    for s in ['4 / 80 × 100 = 5%','(2.500 − 2.250) / 2.500 × 100 = 10%','8% − 5% = 3 điểm phần trăm','không phải giá đất Thủ Dầu Một']:
        assert s in text,s
    table=page['article']['data_tables'][0]
    assert table['title']=='Ba con số phần trăm, ba ý nghĩa khác nhau'
    assert len(table['rows'])==3 and 'giả định' in table['note']
def test_unknown_history_and_zero_denominator_never_become_zero_rate():
    text=json.dumps(SEO_ARTICLES[SLUG],ensure_ascii=False)
    for s in ['chưa đủ dữ liệu','mẫu số bằng 0','chưa có giá cũ','không phải không giảm','đăng lại','ngày quan sát']:
        assert s in text,s
    assert 'đã bán' in text and 'không đo thanh khoản' in text
def test_separates_land_house_and_does_not_average_unequal_rates():
    page=SEO_ARTICLES[SLUG];table=page['article']['data_tables'][1]
    assert [r['type'] for r in table['rows']]==['Đất nền (giả định)','Nhà đất (giả định)','Gộp hai nhóm (giả định)']
    assert D(3)/20*100==15 and D(7)/100*100==7 and (D(5)+15)/2==10
    assert table['rows'][-1]['rate']=='7%'
    text=json.dumps(page,ensure_ascii=False)
    assert 'không lấy trung bình cộng' in text and 'dưới 15' in text
    assert 'không bảo đảm' in text
def test_educational_tables_have_honest_notice_and_no_market_chart():
    page=SEO_ARTICLES[SLUG];html=render()
    assert page['article']['table_context']=='illustrative'
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'article-bar-chart' not in html
    assert page['source_note'] in html
def test_primary_cta_opens_rate_worksheet_and_related_owner_not_blocked_feed():
    page=SEO_ARTICLES[SLUG]
    assert page['primary_href']=='#phieu-doc-ty-le'
    assert page['final_cta']['button_href']==page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    section=next(s for s in page['article']['sections'] if s['id']=='phieu-doc-ty-le')
    for s in ['Đại lượng','Tử số','Mẫu số','Phạm vi','Chưa rõ']:assert s in json.dumps(section,ensure_ascii=False)
    assert page['secondary_href']=='/tin-tuc/dat-nen-thu-dau-mot-phuong-nao-nhieu-tin-giam-gia'
def test_faq_schema_dates_and_original_image_match_render():
    page=SEO_ARTICLES[SLUG];html=render();nodes=[]
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S):
        block=json.loads(raw);nodes.extend(block.get('@graph',[block]))
    article=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert article['datePublished']=='2026-09-10' and article['dateModified']=='2026-12-28'
    im=page['article']['illustration'];assert article['image'].endswith(im['src']) and im['src'] in html
    assert im['width']==1200 and im['height']==680 and 'giả định' in im['caption']
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [(e['name'],e['acceptedAnswer']['text']) for e in faq['mainEntity']]==[(x['q'],x['a']) for x in page['faq']]
    assert page['article']['faq']==page['faq'] and len(page['faq'])==5
def test_dated_primary_sources_and_no_private_source_or_listing_data():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    assert '28/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    source=next(s for s in page['article']['sections'] if s['id']=='nguon-va-gioi-han')
    for s in ['RICS','4.1.4','4.4','09/10/2019','Ministry of Justice','không phải quy định pháp luật Việt Nam']:
        assert s in json.dumps(source,ensure_ascii=False)
    assert 'general_annex_10.0.pdf#page=9' in text
    assert not re.search(r'(?:\+84|0)(?:[ .-]?\d){9}',text)
    assert 'guland.vn' not in text and '/listing/' not in text
