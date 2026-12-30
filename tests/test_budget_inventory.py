from contextlib import contextmanager
from decimal import Decimal

import pytest

from services import budget_inventory as budget


def example(i, **values):
    return dict(dict(id=i, ward='Định Hòa', area_m2=100, price_ty=1.5, property_type='dat_nen',
                     dropped=i % 4 == 0, signal=i % 2 == 0, local_path=None,
                     title='PRIVATE_TITLE', phone='PRIVATE_PHONE'), **values)


@pytest.mark.parametrize('slug,clause', [
    (budget.OWNER_SLUG, 'l.price_ty < 2'),
    (budget.TOTAL, 'l.price_ty < 3'),
    (budget.UNIT, 'l.price_ty::numeric * 1000 < 20 * l.area_m2::numeric')
])
def test_hard_caps_and_guest_guards(slug, clause, monkeypatch):
    monkeypatch.setattr(budget, 'get_durable_dataset_versions', lambda names: dict(signals=1, listings=1))
    monkeypatch.setattr(budget, 'listing_read_model_enabled', lambda v: v > 0)
    calls = []
    class Conn:
        def execute(self, sql, params=None):
            calls.append((sql, params))
            return self
        def fetchall(self):
            return []
    @contextmanager
    def conn():
        yield Conn()
    monkeypatch.setattr(budget, 'get_conn', conn)
    assert budget._read(slug) == ([], True)
    sql, params = calls[-1]
    assert calls[0][0] == 'SET TRANSACTION READ ONLY'
    assert clause in sql and "tx_type='ban'" in sql and 'duplicate_of_id IS NULL' in sql
    assert 'publisher_visible_public' in sql and 'rm.is_actionable' in sql
    assert 'rm.publisher_signal_eligible' in sql and 'rm.listing_is_signal' not in sql
    assert 'review_hidden' in sql and 'probably_sold' in sql and 'suspicious_bait' in sql
    assert params[-1] == budget.LIMIT + 1
    assert ('nha_dat' in params) == (slug == budget.TOTAL)
    assert '-1 months' in params


def test_budget_filters_and_pagination_do_not_mix_price_samples(monkeypatch):
    rows = [example(i) for i in range(1, 16)] + [example(20, ward='Hiệp An'), example(21, property_type='nha_dat')]
    monkeypatch.setattr(budget, '_read', lambda slug: (rows, True))
    info = budget.inventory(budget.TOTAL, {'ward': 'Định Hòa', 'p': '99'})
    assert info['summary'] == dict(count=16, signals=8, middle='15')
    assert info['wards'][1]['middle'] is None
    assert info['current']['count'] == 15
    assert len(info['cards']) == 7 and info['page'] == 2
    assert 'PRIVATE' not in str(info['cards'])
    assert budget.inventory(budget.TOTAL, {'kind':'nha_dat'})['shown'] == 1
    assert budget.inventory(budget.TOTAL, {'ward':'Định Hòa','view':'signals'})['shown'] == 7
    assert budget.inventory(budget.TOTAL, {'view':'drops'})['shown'] == 4
    assert budget.inventory(budget.UNIT, {'kind':'nha_dat','ward':'BAD','p':'9'*5000})['shown'] == 16
    assert budget.unit_label(Decimal('19.9999')) == '< 20'


@pytest.mark.parametrize('slug', budget.PAGES)
def test_public_budget_filters_have_one_canonical_with_no_index_variants(slug, monkeypatch):
    from app import app
    ward = 'Phú An' if slug == budget.OWNER_SLUG else 'Định Hòa'
    monkeypatch.setattr(budget, '_read', lambda code: ([example(i, ward=ward) for i in range(1, 17)], True))
    path = '/tin-tuc/' + slug
    client = app.test_client()
    page = client.get(path)
    assert page.status_code == 200 and 'no-store' in page.headers['Cache-Control']
    assert 'noindex' not in page.headers.get('X-Robots-Tag', '')
    assert 'data-budget-save' in page.text and page.text.count('data-buyer-listing-id=') == 8
    assert 'PRIVATE' not in page.text and 'utm_campaign=under3_tdm' not in page.text
    filtered = client.get(path, query_string={'ward':ward,'view':'drops'})
    assert filtered.status_code == 200 and not filtered.headers.get('X-Radar-Public-Cache')
    assert 'noindex' in filtered.headers['X-Robots-Tag']
    assert f'rel="canonical" href="https://radarbds.vn{path}"' in filtered.text
    assert filtered.text.count('data-buyer-listing-id=') == 4
    assert 'href="/listing/4"' in filtered.text and 'href="/listing/3"' not in filtered.text


def test_rollback_and_unavailable_do_not_invent_zero_signals(monkeypatch):
    monkeypatch.setattr(budget, '_read', lambda slug: ([example(1, signal=None)], False))
    view = budget.inventory(budget.TOTAL, {'view':'signals'})
    assert view['mode'] == 'all' and view['summary']['signals'] is None
    def fail(slug):
        raise TimeoutError("PRIVATE")
    monkeypatch.setattr(budget, '_read', fail)
    result = budget.inventory(budget.UNIT, {})
    assert result['available'] is False and 'summary' not in result and 'PRIVATE' not in str(result)
