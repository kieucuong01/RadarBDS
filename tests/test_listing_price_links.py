"""Listing links must use actual eligible frozen pages, never invented slugs."""
from datetime import date
from html.parser import HTMLParser
import json

import pytest
from services import data_price_seo as price


def rows(ward='Phú Lợi', n=15, start=1, seen='2026-11-28'):
    return [dict(id=start+i, source='facebook', ward=ward, property_type='dat_nen',
                 tx_type='ban', price_ty=2, price_per_m2=20, area_m2=100,
                 last_seen_at=seen, is_active=1) for i in range(n)]


def freeze(root, records, day=date(2026, 11, 28)):
    snap = price.build_snapshot(records, as_of=day,
        generated_at=day.isoformat()+'T12:00:00+07:00', source_commit='a'*40)
    price.freeze_snapshot(snap, root)
    return snap


@pytest.fixture
def packet_root(monkeypatch, tmp_path):
    monkeypatch.setattr(price, 'snapshot_root', lambda: tmp_path)
    return tmp_path


def listing(**changes):
    return dict(dict(id=42, ward='Phú Lợi', property_type='dat_nen', tx_type='ban',
                     title='PRIVATE 0901234567', description='', price_ty=2,
                     area_m2=100, source='facebook'), **changes)


def test_exact_eligible_ward_link_has_only_registered_public_context(packet_root):
    freeze(packet_root, rows())
    assert price.listing_price_link(listing()) == {
        'href': '/gia-dat/phu-loi', 'name': 'Phú Lợi', 'scope_role': 'exact'}


def test_fourteen_local_samples_use_named_parent_not_local_price(packet_root):
    freeze(packet_root, rows(n=14)+rows('Tân An', n=1, start=100))
    assert price.listing_price_link(listing()) == {
        'href': '/gia-dat/thu-dau-mot', 'name': 'Thủ Dầu Một', 'scope_role': 'parent'}


def test_fourteen_parent_samples_have_no_price_link(packet_root):
    freeze(packet_root, rows(n=14))
    assert price.listing_price_link(listing()) is None


@pytest.mark.parametrize('ward', ['Mỹ Phước', 'Mỹ Phước 1', 'Mỹ Phước 2', 'Mỹ Phước 3', 'Mỹ Phước 4'])
def test_grouped_my_phuoc_page_is_named_as_its_real_scope(packet_root, ward):
    freeze(packet_root, rows(ward))
    link = price.listing_price_link(listing(ward=ward))
    assert link['href'] == '/gia-dat/my-phuoc'
    assert link['name'] == 'Mỹ Phước'
    assert link['scope_role'] == ('exact' if ward == 'Mỹ Phước' else 'grouped')


@pytest.mark.parametrize('ward', ['Thới Hòa', 'Chánh Phú Hòa', 'An Tây'])
def test_unregistered_exact_ward_links_only_to_actual_named_parent(packet_root, ward):
    freeze(packet_root, rows(ward))
    assert price.listing_price_link(listing(ward=ward)) == {
        'href': '/gia-dat/ben-cat', 'name': 'Bến Cát', 'scope_role': 'parent'}


@pytest.mark.parametrize('ward', [None, '', 'Other', 'Long Nguyên', 'Bến Cát mới', 'Phú Lợi <script>', 'Phu Loi'])
def test_unknown_or_broad_location_never_invents_a_slug(packet_root, ward):
    freeze(packet_root, rows())
    assert price.listing_price_link(listing(ward=ward)) is None


@pytest.mark.parametrize('changes', [{'property_type':'nha_dat'}, {'property_type':None},
                                    {'tx_type':'thue'}, {'tx_type':None}])
def test_non_land_or_unproven_sale_has_no_land_price_link(packet_root, changes):
    freeze(packet_root, rows())
    assert price.listing_price_link(listing(**changes)) is None


@pytest.mark.parametrize('state', ['absent', 'broken_json', 'hash_mismatch'])
def test_unavailable_or_corrupt_packet_omits_link_without_breaking_detail(packet_root, state):
    if state != 'absent':
        freeze(packet_root, rows())
        pointer = packet_root/'latest.json'
        if state == 'broken_json':
            pointer.write_text('{broken')
        else:
            data=json.loads(pointer.read_text());data['sha256']='0'*64
            pointer.write_text(json.dumps(data))
    assert price.listing_price_link(listing()) is None


def test_real_closed_month_retention_still_links_to_eligible_ward(packet_root):
    freeze(packet_root, rows(seen='2026-10-31'), date(2026,10,31))
    freeze(packet_root, rows(n=1, seen='2026-11-01'), date(2026,11,1))
    assert price.listing_price_link(listing())['href'] == '/gia-dat/phu-loi'


class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.active=None
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=='a' and attrs.get('data-track-cta')=='listing_price_page':
            self.active={'href':attrs.get('href'),'text':''};self.links.append(self.active)
    def handle_data(self, data):
        if self.active is not None:self.active['text']+=data
    def handle_endtag(self, tag):
        if tag=='a':self.active=None


def render_detail(monkeypatch, data):
    import app as app_module
    monkeypatch.setattr(app_module, '_public_cache_enabled', lambda: True)
    monkeypatch.setattr(app_module,'load_listing_detail',lambda *args,**kwargs:data)
    return app_module.app.test_client().get('/listing/42?utm_source=test')


@pytest.mark.parametrize('ward,expected,name,scope_note', [
    ('Phú Lợi','/gia-dat/phu-loi','Phú Lợi',None),
    ('Mỹ Phước 3','/gia-dat/my-phuoc','Mỹ Phước','Phạm vi nhóm khu Mỹ Phước'),
    ('Thới Hòa','/gia-dat/ben-cat','Bến Cát','Phạm vi vùng cha Bến Cát'),
])
def test_guest_detail_renders_crawlable_correctly_named_price_context(packet_root,monkeypatch,ward,expected,name,scope_note):
    freeze(packet_root, rows(ward))
    response=render_detail(monkeypatch,{'listing':listing(ward=ward),'images':[],
                                    'history':[],'map_location':None})
    assert response.status_code==200
    text=response.get_data(as_text=True);parser=Links();parser.feed(text)
    assert parser.links==[{'href':expected,'text':'Giá rao đất nền tại '+name}]
    if scope_note:assert scope_note in text
    assert '<link rel="canonical" href="https://radarbds.vn/listing/42">' in text
    assert 'PRIVATE 0901234567' not in parser.links[0]['text']
    # Listing HTML is outside the public-cache allowlist on the unchanged base.
    # This slice must not opt it into shared caching or change that contract.
    assert 'X-Radar-Public-Cache' not in response.headers
    assert 'public' not in response.headers.get('Cache-Control', '').lower()


def test_detail_with_missing_snapshot_remains_available_without_backlink(packet_root,monkeypatch):
    response=render_detail(monkeypatch,{'listing':listing(),'images':[],'history':[],'map_location':None})
    assert response.status_code==200
    parser=Links();parser.feed(response.get_data(as_text=True));assert parser.links==[]


def test_unavailable_listing_does_not_load_price_context(packet_root,monkeypatch):
    def forbidden(*args,**kwargs):
        pytest.fail('unavailable/private listing reached price snapshot loader')
    monkeypatch.setattr(price,'page_snapshots',forbidden)
    response=render_detail(monkeypatch,None)
    assert response.status_code==404
    assert 'data-track-cta="listing_price_page"' not in response.get_data(as_text=True)
