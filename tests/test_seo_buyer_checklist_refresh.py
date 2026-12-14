"""Existing buyer-guide correction: no stale claims; actionable road questions."""
from pathlib import Path
import json,re
from decimal import Decimal
import app as radar_app
from config.seo_articles import SEO_ARTICLES
SLUG='5-buoc-kiem-tra-gia-rao-truoc-khi-di-xem-dat-binh-duong'
PATH='/tin-tuc/'+SLUG

def test_keeps_owner_and_original_date_removes_old_snapshot_everywhere():
    p=SEO_ARTICLES[SLUG]
    assert p['path']==PATH and p['article']['published_at']=='2026-09-13'
    assert p['article']['modified_at']=='2026-12-14'
    text=json.dumps(p,ensure_ascii=False)
    for old in ['611','316/','107/','163 dòng','39,4','17,3','19/10','02/11/2026','14 ngày gần nhất','source=','is_active=','crawled_at']:
        assert old not in text
    for k in ['market_snapshot','dashboard_preview','value_cards']:assert k not in p
    assert p['article']['charts']==[]

def test_road_claims_separate_surface_status_and_width_basis():
    text=json.dumps(SEO_ARTICLES[SLUG],ensure_ascii=False)
    for phrase in ['đang làm nhựa','chưa hoàn thành','cả vỉa hè','phần xe chạy','chưa rõ','người đăng','không phải lộ giới']:
        assert phrase in text
    assert '4 + 8 + 4 = 16' in text
    assert '16 m là phần xe chạy' not in text

def test_hypothetical_price_examples_recompute_and_never_market_counts():
    p=SEO_ARTICLES[SLUG]
    table=next(t for t in p['article']['data_tables'] if t['title']=='Tự tính lại tổng giá và đơn giá trước khi so')
    assert 'giả định' in table['note'] and 'không phải tin rao' in table['note']
    assert len(table['rows'])==2
    for row in table['rows']:
        assert Decimal(row['total_million'])/Decimal(row['area'])==Decimal(row['unit_price'])
    assert 4+8+4==16

def test_cta_is_explicit_in_page_worksheet_not_blocked_feed():
    p=SEO_ARTICLES[SLUG]
    assert p['primary_href']=='#phieu-hoi-duong-vao'
    assert p['final_cta']['button_href']==p['primary_href']
    assert 'không mở danh sách tin' in p['next_step_text']
    assert p['hide_lead_capture'] is True
    assert 'tab=signals' not in json.dumps(p)
    s=next(s for s in p['article']['sections'] if s['id']=='phieu-hoi-duong-vao')
    assert len(s['bullets'])>=5
    assert p['secondary_href']=='/tin-tuc/cach-doc-gia-m2-dat-nen-binh-duong'

def test_source_rights_and_answer_first_intro():
    p=SEO_ARTICLES[SLUG]
    im=p['article']['illustration']
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()
    assert 'giả định' in im['caption'] and 'Radar BDS' in im['caption']
    text=json.dumps(p,ensure_ascii=False)
    assert 'https://congbaocdn.chinhphu.vn/' in text
    assert '14/12/2026' in text
    assert 40<=len(p['article']['intro'][0].split())<=60

def test_rendered_faq_schema_dates_and_no_stale_price_chart():
    p=SEO_ARTICLES[SLUG]
    with radar_app.app.test_request_context(PATH):html=radar_app.seo_article_page(SLUG)
    assert 'id="phieu-hoi-duong-vao"' in html
    for old in ['611 dòng','316/611','107/611','17,3','39,4','14 ngày gần nhất','article-bar-chart','Mở Radar để lọc tin đáng kiểm tra']:
        assert old not in html
    blocks=[json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S)]
    nodes=[n for b in blocks for n in b.get('@graph',[b])]
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [x['name'] for x in faq['mainEntity']]==[x['q'] for x in p['faq']]
    assert [x['acceptedAnswer']['text'] for x in faq['mainEntity']]==[x['a'] for x in p['faq']]
    a=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert a['datePublished']=='2026-09-13' and a['dateModified']=='2026-12-14'
    assert a['image'].endswith(p['article']['illustration']['src'])
    for f in p['faq']:assert f['q'] in html and f['a'] in html


def test_illustrative_tables_never_render_a_market_snapshot_notice():
    p=SEO_ARTICLES[SLUG]
    with radar_app.app.test_request_context(PATH):html=radar_app.seo_article_page(SLUG)
    assert p['article'].get('table_context')=='illustrative'
    assert 'Bảng hướng dẫn và ví dụ giả định' in html
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'href="#nguon-va-gioi-han"' in html


def test_market_snapshot_notice_remains_the_default(monkeypatch):
    monkeypatch.delitem(SEO_ARTICLES[SLUG]['article'],'table_context',raising=False)
    with radar_app.app.test_request_context(PATH):html=radar_app.seo_article_page(SLUG)
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' in html
