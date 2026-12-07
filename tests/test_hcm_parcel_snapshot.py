import json
from copy import deepcopy
import pytest

from services.planning_parcels import capture
from services.planning_live_parcels import LiveParcels, LEGACY_DISTRICTS


def refs():
    return [a for a in LiveParcels().areas if a['district'] not in LEGACY_DISTRICTS]


class Source:
    def __init__(self, area, empty=False):
        self.area, self.empty = area, empty
    def request(self, path, *, params):
        if params.get('returnCountOnly'):
            return {'count': 0 if self.empty else 1}
        if params.get('returnIdsOnly'):
            return {'objectIds': [42]}
        return {'spatialReference': {'wkid': 4326}, 'features': [{
            'attributes': {'OBJECTID': 42, 'MaPhuongXa': self.area['code'],
                           'MaQuanHuyen': self.area['district'], 'SoTo': '1',
                           'SoThua': '2', 'DienTich': 100, 'Owner': 'PRIVATE'},
            'geometry': {'rings': [[[106.7,10.7],[106.701,10.7],[106.701,10.701],
                                    [106.7,10.701],[106.7,10.7]]]}}]}


def test_expanded_capture_only_accepts_registered_scope_and_strips_private_fields(tmp_path):
    area=refs()[0]
    result=capture(tmp_path, Source(area), area, allow_expanded=True)
    assert result['count']==1 and 'PRIVATE' not in json.dumps(result)
    bad=deepcopy(area);bad['district']='999'
    with pytest.raises(ValueError, match='Unknown'):
        capture(tmp_path, Source(bad), bad, allow_expanded=True)


def test_zero_source_snapshot_and_empty_ward_index_use_reference_bounds(tmp_path):
    from services.planning_parcel_catalog import build_catalog, ParcelCatalog
    area=refs()[0]
    capture(tmp_path/area['code'], Source(area, empty=True), area, allow_expanded=True)
    catalog=ParcelCatalog(build_catalog(tmp_path,[area],coordinate_bounds=LiveParcels.coordinate_bounds,allow_empty=True))
    assert catalog.areas[0]['count']==0
    assert catalog.areas[0]['bounds']==area['bounds']
    assert catalog.areas[0]['sample_id'] is None


@pytest.fixture
def archive(tmp_path):
    for index, area in enumerate(refs()):
        capture(tmp_path/area['code'],Source(area,empty=index!=0),area,allow_expanded=True)
    return tmp_path


def test_complete_immutable_publication_and_tamper_preserve_previous(archive):
    from scripts.build_hcm_parcel_snapshot import publish
    from services.planning_hcm_catalog import load_catalog
    result=publish(archive,source_expanded_count=2)
    assert result['source_count']==result['accepted']==1 and result['unmapped_or_changed_source_count']==1
    catalog=load_catalog(archive)
    assert len(catalog.areas)==331 and catalog.feature(42)['properties']['sheet']=='1'
    published=(archive/'catalog.json').read_bytes()
    folder=archive/refs()[0]['code']
    (folder/'parcels.geojson').write_bytes((folder/'parcels.geojson').read_bytes()+b' ')
    with pytest.raises(ValueError,match='hash'):
        publish(archive)
    assert (archive/'catalog.json').read_bytes()==published
    assert load_catalog(archive).feature(42)
    index=archive/f"parcels-{result['sha256'][:16]}.sqlite"
    with index.open('r+b') as stream:
        stream.seek(100);stream.write(b'TAMPER')
    with pytest.raises(ValueError,match='hash'):
        load_catalog(archive)


def test_subset_can_resume_but_never_activate(tmp_path):
    from scripts.build_hcm_parcel_snapshot import run,publish
    area=refs()[0]
    result=run(tmp_path,max_areas=1,client=Source(area))
    assert result['status']=='collecting' and len(result['completed_areas'])==1
    assert not (tmp_path/'catalog.json').exists()
    with pytest.raises(ValueError,match='complete'):
        publish(tmp_path,[area])
    class NoRequests:
        def request(self,*args,**kwargs):
            raise AssertionError('Verified smoke ward must resume without upstream')
    result=run(tmp_path,area_codes=[area['code']],client=NoRequests())
    assert len(result['completed_areas'])==1


def base_catalog(directory):
    import sqlite3
    from config.planning_parcels import PARCEL_AREAS
    path=directory/'base.sqlite'
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE areas(code TEXT PRIMARY KEY, metadata TEXT);CREATE TABLE parcels(id INTEGER PRIMARY KEY,area TEXT,feature TEXT);CREATE VIRTUAL TABLE bounds USING rtree(id,west,east,south,north);")
        for area in PARCEL_AREAS:
            conn.execute('INSERT INTO areas VALUES (?,?)',(area['code'],json.dumps(dict(area,area_id=area['code'],count=0,excluded_count=0,sample_id=None))))
    return path


def test_verified_snapshot_cells_search_and_original_make_no_upstream_requests(archive,monkeypatch):
    from flask import Flask
    from scripts.build_hcm_parcel_snapshot import publish
    from services.planning_parcel_catalog import install_catalog
    from services.planning_parcel_tiles import install as install_cells
    from services.planning_parcels import PublicGIS
    publish(archive)
    def forbidden(*args,**kwargs):
        raise AssertionError('Snapshot boundaries and basic cards must not query upstream')
    monkeypatch.setattr(PublicGIS,'request',forbidden)
    app=Flask(__name__)
    catalog,expanded=install_catalog(app,base_catalog(archive),expanded=True,hcm_supplemental=archive)
    assert not expanded.needs_viewport((106.6999,10.6999,106.7011,10.7011),catalog.areas)
    install_cells(app,catalog,expanded,archive/'cache','hcm-test')
    client=app.test_client()
    area=refs()[0]['code']
    assert client.get('/local-planning/parcels/search.json?area='+area+'&sheet=1&parcel=2').json['matched']==1
    assert client.get('/local-planning/parcels/viewport.json?bbox=106.6999,10.6999,106.7011,10.7011').json['matched']==1
    assert client.get('/api/planning/parcel-original/hcm-test/42.json').json['id']==42
    from math import asinh,tan,radians,pi
    x=int((106.7005+180)/360*2**17);y=int((1-asinh(tan(radians(10.7005)))/pi)/2*2**17)
    result=client.get(f'/api/planning/parcel-cells/hcm-test/snapshot/{x}/{y}.json')
    assert result.status_code==200 and result.json['needs_live'] is False
    assert [f['id'] for f in result.json['features']]==[42]
    assert client.get('/local-planning/parcels/999/planning.json?area=26740').status_code==404
    # A road/empty ward miss remains a local answer after full-source capture.
    for latitude,longitude in ((10.702,106.702), next(a['center'] for a in refs() if a['code']=='26740')):
        response=client.get('/local-planning/parcels/coordinates.json',query_string=dict(
            system='wgs84',first=str(latitude),second=str(longitude)))
        assert response.status_code==200 and response.json['matched']==0
    # Verified empty wards are answered locally too.
    assert client.get('/local-planning/parcels/search.json?area='+refs()[1]['code']+'&sheet=1&parcel=2').json['matched']==0


def test_catalog_rejects_id_collisions_and_preserves_prior_version(archive):
    from scripts.build_hcm_parcel_snapshot import publish
    from services.planning_hcm_catalog import load_catalog,CombinedCatalog
    from services.planning_parcel_catalog import ParcelCatalog
    import sqlite3
    publish(archive)
    base=ParcelCatalog(base_catalog(archive));base.version='prior-bp-release'
    supplement=load_catalog(archive)
    combined=CombinedCatalog(base,supplement)
    base.version='different-bp-release'
    assert CombinedCatalog(base,supplement).version!=combined.version
    with sqlite3.connect(base.path) as conn:
        conn.execute('INSERT INTO parcels VALUES (?,?,?)',(42,'25765','{}'))
    with pytest.raises(ValueError,match='identifiers'):
        CombinedCatalog(base,supplement)


@pytest.mark.parametrize('field,value',[('status','collecting'),('areas',[]),('accepted',9),('source_count',9)])
def test_manifest_tampering_is_rejected(archive,field,value):
    from scripts.build_hcm_parcel_snapshot import publish,write_json
    from services.planning_hcm_catalog import load_catalog
    publish(archive)
    path=archive/'catalog.json';manifest=json.loads(path.read_bytes())
    manifest[field]=value;write_json(path,manifest)
    with pytest.raises(ValueError):
        load_catalog(archive)


def test_all_http_calls_including_guest_packets_are_throttled(monkeypatch):
    import requests
    from scripts import build_hcm_parcel_snapshot as builder
    clock=[100.0];starts=[]
    monkeypatch.setattr(builder.time,'monotonic',lambda:clock[0])
    monkeypatch.setattr(builder.time,'sleep',lambda delay:clock.__setitem__(0,clock[0]+delay))
    def transport(*args,**kwargs):
        starts.append(clock[0])
    monkeypatch.setattr(requests.Session,'request',transport)
    client=builder.CaptureGIS()
    client.session.get('https://example.test')
    client.session.post('https://example.test')
    client.session.get('https://example.test')
    assert starts==[100.0,101.0,102.0]
    with pytest.raises(ValueError):
        builder.CaptureGIS(interval=.1)



def test_missing_id_in_known_snapshot_area_never_falls_through_to_live(tmp_path,monkeypatch):
    from flask import Flask
    from services.planning_parcel_catalog import install_catalog
    from services.planning_parcels import PublicGIS
    def forbidden(*args,**kwargs):
        raise AssertionError('A known snapshot area miss must not request upstream GIS')
    monkeypatch.setattr(PublicGIS,'request',forbidden)
    app=Flask(__name__)
    class Remote:
        areas=[]
        feature=forbidden
    install_catalog(app,base_catalog(tmp_path),expanded=Remote())
    response=app.test_client().get('/local-planning/parcels/999/planning.json?area=25765')
    assert response.status_code==404


@pytest.mark.parametrize('covered,expected',[
    ({'hcm'},['bp','kh']),({'hcm','bp'},['kh']),({'hcm','bp','kh'},[])])
def test_coordinate_miss_skips_covered_providers_but_keeps_other_sources(covered,expected):
    from services.planning_dongnai_parcels import RegionalParcels
    calls=[]
    class Provider:
        excluded_districts=set()
        def __init__(self,key):
            self.key=key
            self.areas=[dict(code=key,area_id=key,district='1',bounds=[[10,106],[11,107]])]
        def point(self,*args):
            calls.append(self.key)
            return dict(features=[],truncated=False)
    regional=RegionalParcels(Provider('hcm'),Provider('bp'),Provider('kh'))
    regional.snapshot_areas=covered
    assert regional.point(106.5,10.5)['matched']==0
    assert calls==expected
