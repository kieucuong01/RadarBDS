from html import unescape
import re

from tests.test_data_price_seo import make_app, packet, row


def test_price_directory_only_links_to_published_scopes(monkeypatch, tmp_path):
    import app
    from services import data_price_seo as prices

    monkeypatch.setattr(prices, "snapshot_root", lambda: tmp_path)
    client = app.app.test_client()
    assert '/gia-dat/phu-loi' not in client.get('/dinh-gia-bds').text
    prices.freeze_snapshot(packet(prices), tmp_path)
    for path in ('/', '/dinh-gia-bds', '/binh-duong', '/ban-do-thu-dau-mot'):
        html = client.get(path).text
        assert 'href="/gia-dat/thu-dau-mot"' in html
        assert 'href="/gia-dat/ben-cat"' not in html
        if path != '/':
            assert 'href="/gia-dat/phu-loi"' in html
            assert 'href="/gia-dat/phu-my"' not in html
    (tmp_path / 'latest.json').write_text('{}')
    assert '/gia-dat/phu-loi' not in client.get('/dinh-gia-bds').text


def test_official_examples_are_actual_calculator_rows():
    import app
    from services.tphcm_land_prices import land_price_row_key

    html = app.app.test_client().get('/bang-gia-dat-tphcm').text
    keys = re.findall('data-row-key="([a-f0-9]+)"', html)
    assert len(set(keys)) == 3
    examples = [r for r in app._load_tphcm_land_price_data()['rows'] if land_price_row_key(r) in keys]
    assert len(examples) == 3
    for r in examples:
        assert r['street'] in unescape(html)
        assert f"{r['residential'] * 1000:,}".replace(',', '.') in html


def test_quick_check_requires_eligible_local_evidence(monkeypatch, tmp_path):
    app, _ = make_app(monkeypatch, tmp_path, [row(i) for i in range(15)])
    client = app.test_client()
    assert 'data-median="20.0"' in client.get('/gia-dat/phu-loi').text
    assert 'data-median=' not in client.get('/gia-dat/phu-my').text
