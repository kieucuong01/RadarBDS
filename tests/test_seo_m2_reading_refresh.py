"""Regression for an educational CTA and consistent price denominators."""
from decimal import Decimal
import json
from pathlib import Path
import re
import app as radar_app
from config.seo_articles import SEO_ARTICLES

SLUG='cach-doc-gia-m2-dat-nen-binh-duong'
PATH='/tin-tuc/'+SLUG

def test_owner_keeps_url_and_original_date():
    page=SEO_ARTICLES[SLUG]
    assert page['path']==PATH
    assert page['article']['published_at']=='2026-07-25'
    assert page['article']['modified_at']=='2026-12-12'

def test_land_filter_promise_replaced_by_real_educational_cta():
    page=SEO_ARTICLES[SLUG]
    assert page['primary_href']=='#ghi-thong-tin-so-sanh'
    assert page['final_cta']['button_href']==page['primary_href']
    assert any(s['id']=='ghi-thong-tin-so-sanh' for s in page['article']['sections'])
    assert 'không mở danh sách đất nền' in page['next_step_text']
    assert 'tab=signals' not in json.dumps(page,ensure_ascii=False)
    assert page['secondary_href']=='/tin-tuc/gia-trung-vi-la-gi-khi-xem-gia-dat'

def test_instruction_has_no_invented_quantitative_risk_chart():
    page=SEO_ARTICLES[SLUG]
    assert page['article']['charts']==[]
    assert 'cùng kỳ' in json.dumps(page['article']['data_tables'],ensure_ascii=False)
    assert 'số mẫu' in json.dumps(page['article']['data_tables'],ensure_ascii=False)
    assert 'Biết tin đang thấp/cao hơn mặt bằng' not in json.dumps(page,ensure_ascii=False)

def test_denominator_example_is_labelled_and_recomputable():
    page=SEO_ARTICLES[SLUG]
    table=page['article']['data_tables'][0]
    assert 'giả định' in table['note'] and 'không phải tin rao' in table['note']
    a,b=table['rows']
    for row in [a,b]:
        assert Decimal(row['price_million'])/Decimal(row['denominator_m2'])==Decimal(row['unit_million'])
    assert a['price_million']==b['price_million']=='2400'
    assert a['denominator_m2']=='120' and b['denominator_m2']=='60'
    text=json.dumps(page,ensure_ascii=False)
    assert 'không phải giá riêng của phần đất ở' in text
    assert 'lời người đăng' in text
    assert 40<=len(page['article']['intro'][0].split())<=60
    image=page['article']['illustration']
    assert 'giả định' in image['caption']
    assert Path(__file__).resolve().parents[1].joinpath(image['src'].lstrip('/')).is_file()

def test_rendered_faq_schema_and_cta_match():
    page=SEO_ARTICLES[SLUG]
    with radar_app.app.test_request_context(PATH): html=radar_app.seo_article_page(SLUG)
    assert 'id="ghi-thong-tin-so-sanh"' in html
    assert 'Mở dashboard để lọc đất nền' not in html
    assert '"datePublished": "2026-07-25"' in html
    assert '"dateModified": "2026-12-12"' in html
    blocks=[json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S)]
    nodes=[n for b in blocks for n in b.get('@graph',[b])]
    faq=next(n for n in nodes if n.get('@type')=='FAQPage')
    assert [x['name'] for x in faq['mainEntity']]==[x['q'] for x in page['faq']]
    assert [x['acceptedAnswer']['text'] for x in faq['mainEntity']]==[x['a'] for x in page['faq']]
    for f in page['faq']: assert f['q'] in html and f['a'] in html
