"""Existing price-reading owner: remove unbound July claims, keep useful method."""
import json
import re
import statistics
from pathlib import Path
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG='cach-xem-gia-dat-binh-duong-khong-bi-so-sai'
PATH='/tin-tuc/'+SLUG
STALE=['8.235','1.060','19,6','30,7','4.315','3.721','3.725','3.032','1.373','1.071','15,9','21,1','16,5','22,9','15,2','32,7','22,2','39,5','17,5','30,2','23,8','34,8','2,35','2,79','2026-07-20','một nửa số tin thấp hơn mức này']
def render():
    with radar_app.app.test_request_context(PATH):return radar_app.seo_article_page(SLUG)

def test_unbound_july_counts_prices_rankings_removed_from_all_fields():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    for marker in STALE:assert marker not in text
    for key in ['market_snapshot','dashboard_preview','asking_price_href','buyer_intent']:assert key not in page
    assert page['article']['charts']==[]
    assert 'tab=signals' not in text

def test_keeps_existing_intent_url_original_date_and_section_anchors():
    page=SEO_ARTICLES[SLUG]
    assert page['path']==PATH and page['article']['published_at']=='2026-07-22'
    assert page['article']['modified_at']=='2026-12-27'
    assert page['hero_title']=='Cách xem giá đất Bình Dương không bị so sai'
    assert 40<=len(page['article']['intro'][0].split())<=60
    assert {'vi-sao-de-so-sai','cach-doc-dung','doc-bang-du-lieu','luu-y-an-toan'}.issubset({s['id'] for s in page['article']['sections']})

def test_distinguishes_scope_period_and_duplicate_lot_from_listing_count():
    text=json.dumps(SEO_ARTICLES[SLUG],ensure_ascii=False)
    for marker in ['tháng đã đóng','14 ngày','không cộng hai nhóm','không phải hai lô','không tự chứng minh giá tăng','dưới 15']:
        assert marker in text
    table=SEO_ARTICLES[SLUG]['article']['data_tables'][0]
    assert table['title']=='Có thể dùng hai con số này để so trực tiếp không?'
    assert len(table['rows'])==5

def test_corrects_median_ties_without_publishing_new_market_prices():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    assert statistics.median([18,22,22,26,30])==22
    assert '18, 22, 22, 26, 30' in text
    assert 'giả định' in text and 'giá bằng trung vị' in text
    assert 'không phải giá đất Thủ Dầu Một' in text
    assert 'gia-trung-vi-la-gi-khi-xem-gia-dat' in text

def test_instructions_do_not_receive_market_snapshot_notice_or_fake_chart():
    page=SEO_ARTICLES[SLUG];html=render()
    assert page['article']['table_context']=='illustrative'
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'article-bar-chart' not in html
    assert page['source_note'] in html

def test_primary_cta_targets_actual_comparison_sheet_not_known_invalid_feed():
    page=SEO_ARTICLES[SLUG]
    assert page['primary_href']=='#phieu-doi-chieu-gia'
    assert page['final_cta']['button_href']==page['primary_href']
    assert 'không mở danh sách tin' in page['next_step_text']
    section=next(s for s in page['article']['sections'] if s['id']=='phieu-doi-chieu-gia')
    for marker in ['Địa bàn','Loại tài sản','Nguồn và kỳ','Thông tin lô','Kết luận tạm']:
        assert marker in json.dumps(section,ensure_ascii=False)

def test_visible_faq_matches_schema_and_original_rights_cleared_image():
    page=SEO_ARTICLES[SLUG];html=render();nodes=[]
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S):
        block=json.loads(raw);nodes.extend(block.get('@graph',[block]))
    article=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert article['datePublished']=='2026-07-22' and article['dateModified']=='2026-12-27'
    image=page['article']['illustration']
    assert article['image'].endswith(image['src']) and image['src'] in html
    assert Path(__file__).resolve().parents[1].joinpath(image['src'].lstrip('/')).is_file()
    assert image['width']==1200 and image['height']==680
    assert 'Sơ đồ gốc' in image['caption'] and 'không phải ảnh chụp dữ liệu' in image['caption']
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [(x['name'],x['acceptedAnswer']['text']) for x in faq['mainEntity']]==[(x['q'],x['a']) for x in page['faq']]
    assert page['article']['faq']==page['faq'] and len(page['faq'])==5

def test_sources_and_limits_no_private_listing_data():
    page=SEO_ARTICLES[SLUG];text=json.dumps(page,ensure_ascii=False)
    assert '27/12/2026' in page['source_note'] and 'không công bố giá mới' in page['source_note']
    source=next(s for s in page['article']['sections'] if s['id']=='nguon-va-gioi-han')
    for marker in ['RICS','4.1.4','4.3','09/10/2019','không phải quy định pháp luật Việt Nam']:
        assert marker in json.dumps(source,ensure_ascii=False)
    assert 'https://www.rics.org/content/dam/ricsglobal/documents/standards/comparable_evidence_in_real_estate_valuation.pdf' in text
    assert not re.search(r'(?:\+84|0)(?:[ .-]?\d){9}',text)
    assert 'guland.vn' not in text and '/listing/' not in text
