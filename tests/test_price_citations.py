from datetime import date
import json
import re

from tests.test_data_price_seo import make_app, packet, row


def datasets(html):
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return [obj for obj in map(json.loads, scripts) if obj.get('@type') == 'Dataset']


def test_directory_and_schema_keep_the_actual_retained_month(monkeypatch, tmp_path):
    from services import data_price_seo as prices
    import app

    monkeypatch.setattr(prices, 'snapshot_root', lambda: tmp_path)
    web, mod = make_app(monkeypatch, tmp_path)
    old = packet(mod, as_of=date(2026, 10, 31))
    mod.freeze_snapshot(old, tmp_path)
    mod.freeze_snapshot(packet(mod, [row(41, last_seen_at='2026-11-01')], date(2026, 11, 1)), tmp_path)
    client = web.test_client()
    html = client.get('/gia-dat/phu-loi').text
    dataset, = datasets(html)
    assert dataset['temporalCoverage'] == '2026-10-01/2026-10-31'
    assert dataset['version'] == old['snapshot_id']
    link = '/gia-dat/phu-loi/ban-luu/' + old['snapshot_id']
    assert dataset['isBasedOn'] == 'https://radarbds.vn' + link
    assert [m['value'] for m in dataset['variableMeasured']] == [20, 20]
    for m in dataset['variableMeasured']:
        assert m['valueReference']['value'] == 15
        assert 'Phú Lợi, Thủ Dầu Một' in m['description'] and '15 mẫu' in m['description']
    assert '15 mẫu đất nền' in client.get(link).text
    assert not datasets(client.get('/gia-dat/phu-my').text)
    radar = app.app.test_client()
    editions = radar.get('/agent/site.json').json['citation']['asking_prices']['editions']
    assert len(editions) == 2
    edition = next(e for e in editions if e['url'].endswith('/phu-loi'))
    assert edition['permalink'] == dataset['isBasedOn']
    assert edition['sample_count'] == 15 and edition['period_end'] == '2026-10-31'
    assert edition['permalink'] in radar.get('/llms.txt').text
    (tmp_path / 'latest.json').write_text('{}')
    assert not radar.get('/agent/site.json').json['citation']['asking_prices']['editions']


def test_report_uses_segment_counts_and_skips_small_samples():
    import app
    client = app.app.test_client()
    hi = client.get('/bao-cao/hiep-thanh-thang-11-2026').text
    dataset, = datasets(hi)
    assert dataset['temporalCoverage'] == '2026-11-01/2026-11-30'
    assert [(m['value'], m['valueReference']['value']) for m in dataset['variableMeasured']] == [
        (19.27, 19), (40.98, 22)]
    assert '79 mẫu' not in dataset['description']
    assert '19,27 tr/m² · 19 mẫu đất nền · tháng 11/2026' in hi
    assert not datasets(client.get('/bao-cao/hiep-thanh-thang-11-2026?pdf_export=1').text)
    dh = client.get('/bao-cao/dinh-hoa-thang-11-2026').text
    assert 'Chưa đủ mẫu · 13 mẫu đất nền · tháng 11/2026' in dh
    assert all('đất nền' not in m['name'] for d in datasets(dh) for m in d['variableMeasured'])
    master = client.get('/bao-cao/bds-binh-duong-thang-11-2026').text
    assert '79 (mọi loại)' in master and '19,27 tr/m² · 19 mẫu đất nền' in master
    assert 'Chưa đủ mẫu · 13 mẫu đất nền · tháng 11/2026' in master


def test_every_published_report_can_be_annotated_without_changing_saved_data():
    import app
    from services.price_citations import add_web_report_citations
    from services.report_buyer import prepare_buyer_report

    pages = app._published_report_pages()
    assert pages
    for raw in pages:
        page = prepare_buyer_report(raw, pages=app.SEO_PAGES)
        add_web_report_citations(page, app._public_url(page['path']), *app._report_period_key(page))
        for m in page.get('price_dataset', {}).get('variableMeasured', []):
            assert m['valueReference']['value'] >= 15
            assert m['value'] > 0
            assert m['description'] in page['buyer']['summary']
        assert 'price_dataset' not in raw
