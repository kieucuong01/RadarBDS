"""Guest-only sitemap: real SQL privacy negatives and public discovery contract."""
from contextlib import contextmanager
from datetime import date
import importlib.util
import os
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import uuid

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[1]
NS = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}


def module():
    spec = importlib.util.spec_from_file_location('listing_sitemap_under_test', ROOT / 'services/listing_sitemap.py')
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


@pytest.fixture
def database(monkeypatch):
    from db.connection import PgConnection
    assert 'test' in urlsplit(os.environ['DATABASE_URL']).path
    raw = psycopg.connect(os.environ['DATABASE_URL'])
    raw.execute('CREATE TEMP TABLE listings (LIKE public.listings INCLUDING DEFAULTS)')
    raw.commit()
    conn = PgConnection(raw)
    yield conn
    raw.rollback()
    raw.close()


def insert(conn, identity=1, **changes):
    values = dict(id=identity, source='facebook', url='https://example.test/' + uuid.uuid4().hex,
        title='PRIVATE_TITLE', contact_phone='PRIVATE_PHONE', seller_name='PRIVATE_SELLER',
        ward='Phú Lợi', property_type='dat_nen', tx_type='ban', price_ty=2.0, area_m2=100.,
        is_active=1, review_hidden=0, is_blacklisted=0, probably_sold=0, possibly_duplicate=0,
        source_status='unknown', first_seen_at='2026-10-05T12:00:00', last_seen_at='2026-12-01T12:00:00',
        updated_at='2026-12-01T12:00:00', price_updated_at=None)
    values.update(changes)
    columns = list(values)
    conn.execute('INSERT INTO listings (' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')', list(values.values()))
    conn.commit()


def attach(monkeypatch, mod, conn):
    @contextmanager
    def connection():
        try:
            yield conn
        finally:
            conn.rollback()
    monkeypatch.setattr(mod, 'get_conn', connection)


def test_real_sql_projects_only_canonical_and_material_lastmod(monkeypatch, database):
    mod = module()
    insert(database, price_updated_at='2026-11-02T00:00:00+07:00')
    attach(monkeypatch, mod, database)
    assert mod.listing_sitemap_entries() == [dict(path='/listing/1', lastmod='2026-11-02')]


@pytest.mark.parametrize('change', [
    {'source':'guland'}, {'source':'batdongsan'}, {'is_active':0}, {'review_hidden':1},
    {'is_blacklisted':1}, {'probably_sold':1}, {'possibly_duplicate':1}, {'duplicate_of_id':99},
    {'source_status':'inactive'}, {'ward':None}, {'ward':' '}, {'price_ty':0}, {'price_ty':None},
    {'price_ty':float('nan')}, {'price_ty':float('inf')}, {'area_m2':0}, {'area_m2':None},
    {'area_m2':float('nan')}, {'area_m2':float('inf')},
])
def test_real_sql_excludes_private_inactive_duplicate_or_invalid_rows(monkeypatch, database, change):
    mod = module()
    insert(database, **change)
    attach(monkeypatch, mod, database)
    assert mod.listing_sitemap_entries() == []


def test_sparse_recent_slice_fills_from_older_eligible_ids(monkeypatch, database):
    mod = module()
    monkeypatch.setattr(mod, 'MAX_LISTINGS', 3)
    monkeypatch.setattr(mod, 'RECENT_ID_SPAN', 3)
    for identity in (1, 4, 7, 8, 10):
        insert(database, identity, review_hidden=int(identity == 8))
    attach(monkeypatch, mod, database)
    assert [r['path'] for r in mod.listing_sitemap_entries()] == [
        '/listing/10', '/listing/7', '/listing/4'
    ]


def test_real_sql_bounds_newest_ids_without_full_count_or_valuation(monkeypatch, database):
    mod = module()
    # Bound is fixed in production; shrink only this test's workload.
    monkeypatch.setattr(mod, 'MAX_LISTINGS', 3)
    monkeypatch.setattr(mod, 'RECENT_ID_SPAN', 3)
    for identity in range(1, 6):
        insert(database, identity)
    seen = []
    original = database.execute
    def execute(sql, params=None):
        seen.append((sql, params))
        return original(sql, params)
    monkeypatch.setattr(database, 'execute', execute)
    attach(monkeypatch, mod, database)
    assert [r['path'] for r in mod.listing_sitemap_entries()] == ['/listing/5', '/listing/4', '/listing/3']
    sql, params = next((s,p) for s,p in seen if 'FROM listings l' in s)
    assert 'LIMIT ?' in sql and params[-1] == 3
    assert 'l.id > ?' in sql and params[-2] == 2
    assert len([s for s, _ in seen if 'FROM listings l' in s]) == 1
    assert all(x not in sql.lower() for x in ('count(', 'valuation_results', 'latest_valuation', 'l.*', 'contact_phone', 'seller_name'))
    assert seen[0][0] == 'SET TRANSACTION READ ONLY'
    assert any('statement_timeout' in s for s,p in seen)


@pytest.mark.parametrize('first,price,expected', [
    ('2026-10-05T12:00:00', None, '2026-10-05'),
    ('2026-10-05T12:00:00', '2026-11-02T00:00:00+07:00', '2026-11-02'),
    ('2026-11-02', '2026-10-05', '2026-11-02'),
    (None, None, ''), ('bad', None, ''),
    ('2027-01-01', '2027-02-01', ''),
    ('2026-10-05', '2027-01-01', '2026-10-05'),
    ('2026-11-01T20:00:00Z', None, '2026-11-02'),
])
def test_lastmod_uses_known_creation_or_material_price_change_not_crawl(first, price, expected):
    mod = module()
    assert mod.listing_lastmod(first, price, today=date(2026,12,1)) == expected


def test_public_route_is_discovered_in_robots_without_replacing_existing_sitemap(monkeypatch):
    import app as radar_app
    from services import listing_sitemap
    monkeypatch.setattr(listing_sitemap, 'listing_sitemap_entries', lambda: [dict(path='/listing/7', lastmod='2026-11-02')])
    client = radar_app.app.test_client()
    robots = client.get('/robots.txt').get_data(as_text=True)
    assert 'Sitemap: https://radarbds.vn/sitemap.xml' in robots
    assert 'Sitemap: https://radarbds.vn/sitemap-listings.xml' in robots
    response = client.get('/sitemap-listings.xml?tier=admin&source=guland&limit=999999')
    assert response.status_code == 200
    xml = ET.fromstring(response.data)
    assert [x.text for x in xml.findall('s:url/s:loc', NS)] == ['https://radarbds.vn/listing/7']
    assert xml.find('s:url/s:lastmod', NS).text == '2026-11-02'
    assert response.headers['X-Radar-Listing-Sitemap'] == 'guest-facebook-v1'
    assert response.headers['X-Radar-Listing-Sitemap-Count'] == '1'
    assert 'private' in response.headers['Cache-Control'] and 'no-store' in response.headers['Cache-Control']
    assert not response.headers.get('X-Radar-Public-Cache')
    assert client.head('/sitemap-listings.xml').status_code == 200


def test_database_error_fails_closed_without_empty_success_or_secret(monkeypatch):
    import app as radar_app
    from services import listing_sitemap
    def fail():
        raise RuntimeError('PRIVATE_DATABASE_SECRET')
    monkeypatch.setattr(listing_sitemap, 'listing_sitemap_entries', fail)
    response = radar_app.app.test_client().get('/sitemap-listings.xml')
    assert response.status_code == 503
    assert 'PRIVATE_DATABASE_SECRET' not in response.get_data(as_text=True)
    assert 'no-store' in response.headers['Cache-Control']
    assert response.headers['Retry-After'] == '300'
    assert not response.headers.get('X-Radar-Listing-Sitemap-Count')


def test_empty_known_result_is_valid_xml_not_a_database_failure(monkeypatch):
    import app as radar_app
    from services import listing_sitemap
    monkeypatch.setattr(listing_sitemap, 'listing_sitemap_entries', lambda: [])
    response = radar_app.app.test_client().get('/sitemap-listings.xml')
    assert response.status_code == 200
    assert ET.fromstring(response.data).findall('s:url', NS) == []
    assert response.headers['X-Radar-Listing-Sitemap-Count'] == '0'
