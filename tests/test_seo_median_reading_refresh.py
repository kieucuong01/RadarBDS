"""Correct median definitions, reproducible examples, and useful small-n CTA."""
from pathlib import Path
import json,re,statistics
import app as radar_app
from config.seo_articles import SEO_ARTICLES
SLUG='gia-trung-vi-la-gi-khi-xem-gia-dat'
PATH='/tin-tuc/'+SLUG

def test_original_owner_dates_and_no_universal_strict_half_claim():
    p=SEO_ARTICLES[SLUG]
    assert p['path']==PATH and p['article']['published_at']=='2026-07-25'
    assert p['article']['modified_at']=='2026-12-15'
    text=json.dumps(p,ensure_ascii=False).lower()
    for misleading in ['50/50','50% tin','một nửa số tin thấp hơn','một nửa số tin cao hơn']:
        assert misleading not in text
    assert 'bằng trung vị' in text

def test_odd_even_and_tied_examples_recompute():
    p=SEO_ARTICLES[SLUG]
    table=p['article']['data_tables'][0]
    assert 'giả định' in table['note'] and 'không phải giá thị trường' in table['note']
    assert len(table['rows'])==3
    for row in table['rows']:
        values=[float(x.strip()) for x in row['values'].split(';')]
        assert statistics.median(values)==float(row['median'])
        assert statistics.mean(values)==float(row['mean'])
    assert table['rows'][1]['values']=='10; 20; 30; 40'
    assert table['rows'][2]['values']=='10; 20; 20; 20; 100'

def test_small_sample_rule_and_missing_values_not_zero():
    p=SEO_ARTICLES[SLUG]
    s=next(s for s in p['article']['sections'] if s['id']=='mau-it-doc-the-nao')
    text=json.dumps(s,ensure_ascii=False)
    for term in ['15','tháng','khu vực','loại hình','không phải','chưa đủ dữ liệu']:
        assert term in text
    assert 'không điền thành 0' in json.dumps(p,ensure_ascii=False)
    assert p['article']['charts']==[]

def test_educational_cta_and_reviewed_links():
    p=SEO_ARTICLES[SLUG]
    assert p['primary_href']=='#mau-it-doc-the-nao'
    assert p['final_cta']['button_href']==p['primary_href']
    assert 'không mở danh sách tin' in p['next_step_text']
    assert 'tab=signals' not in json.dumps(p)
    assert p['secondary_href']=='/tin-tuc/cach-doc-gia-m2-dat-nen-binh-duong'
    assert all('phuong-nao-thu-dau-mot-gia-dat-con-de-mua' not in l['href'] for l in p['local_links'])

def test_original_illustration_and_primary_reference():
    p=SEO_ARTICLES[SLUG]
    im=p['article']['illustration']
    assert 'giả định' in im['caption'] and 'Radar BDS' in im['caption']
    assert Path(__file__).resolve().parents[1].joinpath(im['src'].lstrip('/')).is_file()
    text=json.dumps(p,ensure_ascii=False)
    assert 'https://www.itl.nist.gov/div898/handbook/eda/section3/eda351.htm' in text
    assert '13/12/2026' in text
    assert 40<=len(p['article']['intro'][0].split())<=60

def test_rendered_schema_faq_dates_source_and_no_false_chart():
    p=SEO_ARTICLES[SLUG]
    with radar_app.app.test_request_context(PATH): html=radar_app.seo_article_page(SLUG)
    assert 'id="mau-it-doc-the-nao"' in html
    assert '50/50' not in html and '50% tin' not in html
    assert 'article-bar-chart' not in html
    blocks=[json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S)]
    nodes=[n for b in blocks for n in b.get('@graph',[b])]
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [x['name'] for x in faq['mainEntity']]==[x['q'] for x in p['faq']]
    assert [x['acceptedAnswer']['text'] for x in faq['mainEntity']]==[x['a'] for x in p['faq']]
    a=next(n for n in nodes if n.get('@type')=='BlogPosting')
    assert a['datePublished']=='2026-07-25' and a['dateModified']=='2026-12-15'
    assert a['image'].endswith(p['article']['illustration']['src'])
    for f in p['faq']: assert f['q'] in html and f['a'] in html


def test_hypothetical_tables_have_explicit_non_market_provenance():
    p=SEO_ARTICLES[SLUG]
    with radar_app.app.test_request_context(PATH): html=radar_app.seo_article_page(SLUG)
    assert 'Bảng số liệu trong bài là ảnh chụp tại kỳ' not in html
    assert 'Bảng hướng dẫn và ví dụ giả định' in html
    assert 'không phải ảnh chụp dữ liệu thị trường' in html
    assert p['article']['table_context']=='illustrative'
    assert 'href="#nguon-va-gioi-han"' in html
    assert any(s['id']=='nguon-va-gioi-han' for s in p['article']['sections'])


def test_source_disclosure_separates_formula_from_invented_prices():
    p=SEO_ARTICLES[SLUG]
    assert 'Nguồn công thức: NIST' in p['source_note']
    assert 'không phải dữ liệu giá của NIST' in p['source_note']
    f=next(f for f in p['faq'] if f['q']=='Các mức giá trong bảng ví dụ lấy từ đâu?')
    assert 'giả định' in f['a'] and 'không phải' in f['a']
    with radar_app.app.test_request_context(PATH): html=radar_app.seo_article_page(SLUG)
    assert p['source_note'] in html
    assert f['q'] in html and f['a'] in html
