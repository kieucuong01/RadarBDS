import gzip
import json
import os
import stat
import threading
from concurrent.futures import ThreadPoolExecutor

from flask import Flask
import pytest

from services.planning_parcel_tiles import CellBusy, CellCache, bounds, install


def test_cell_bounds_are_fixed_and_country_bounded():
    assert bounds(104354, 61498)[0] > 106
    for xy in [(-1,0),(131072,0),(1,1)]:
        with pytest.raises(ValueError):
            bounds(*xy)


def test_shared_cache_reuses_across_instances_and_does_not_cache_failures(tmp_path):
    path=tmp_path/'cache.sqlite'
    first,second=CellCache(path),CellCache(path)
    calls=[]
    def load():
        calls.append(1)
        return {'hello':'world'}
    assert first.get('one',load,300)[1] is False
    value,hit=second.get('one',load,300)
    assert hit and json.loads(gzip.decompress(value))=={'hello':'world'}
    assert len(calls)==1
    def broken():
        raise ValueError('upstream failed')
    with pytest.raises(ValueError):
        first.get('broken',broken,300)
    assert second.get('broken',load,300)[1] is False


def test_single_flight_is_shared_and_cold_work_is_bounded(tmp_path):
    caches=[CellCache(tmp_path/'cache.sqlite') for _ in range(3)]
    started=threading.Event();release=threading.Event()
    def slow():
        started.set();release.wait(5);return {}
    with ThreadPoolExecutor(2) as pool:
        result=pool.submit(caches[0].get,'key',slow,300)
        assert started.wait(2)
        try:
            with pytest.raises(CellBusy):
                caches[1].get('key',lambda: {},300)
        finally:
            release.set()
        result.result()
    assert caches[2].get('key',lambda: pytest.fail('cache miss'),300)[1]


def test_route_strips_private_fields_and_warm_requests_never_hit_source(tmp_path):
    class Catalog:
        areas=[]
        calls=0
        def feature(self,identifier):
            return None
        def viewport(self,bbox):
            self.calls+=1
            return [dict(type='Feature',id=1,geometry={'type':'Polygon','coordinates':[[[bbox[0]+.0001,bbox[1]+.0001],[bbox[2]-.0001,bbox[1]+.0001],[bbox[2]-.0001,bbox[3]-.0001],[bbox[0]+.0001,bbox[1]+.0001]]]} ,
                         properties={'id':1,'sheet':'3','parcel':'4','owner':'secret','phone':'secret'})],1
    catalog=Catalog();app=Flask(__name__)
    install(app,catalog,None,tmp_path,'release')
    client=app.test_client();url='/api/planning/parcel-cells/release/snapshot/104354/61498.json'
    first=client.get(url,headers={'Accept-Encoding':'gzip'})
    assert first.status_code==200
    assert first.headers['Content-Encoding']=='gzip'
    assert json.loads(gzip.decompress(first.data))['features'][0]['properties']=={'id':1,'sheet':'3','parcel':'4'}
    assert client.get(url).headers['X-Radar-Cell-Cache']=='HIT'
    assert catalog.calls==1
    assert client.get(url+'?anything=1').status_code==404
    assert client.get(url.replace('release/','wrong/')).status_code==404


def test_warm_thousand_requests_do_not_repeat_source_work(tmp_path):
    cache=CellCache(tmp_path/'cache.sqlite')
    cache.get('cell',lambda:{'features':[]},300)
    with ThreadPoolExecutor(16) as pool:
        hits=list(pool.map(lambda _:cache.get('cell',lambda:pytest.fail('source called'),300)[1],range(1000)))
    assert all(hits)


def test_snapshot_does_not_wait_for_or_call_live_gis(tmp_path):
    class Catalog:
        areas=[]
        def viewport(self,bbox):return [],0
        def feature(self,identifier):return None
    class Live:
        def needs_viewport(self,*args):return True
        def viewport(self,*args):raise AssertionError('Snapshot must not contact GIS')
    app=Flask(__name__);install(app,Catalog(),Live(),tmp_path,'release')
    response=app.test_client().get('/api/planning/parcel-cells/release/snapshot/104354/61498.json')
    assert response.status_code==200 and response.json['needs_live'] is True


def test_cache_policy_is_exact_and_keeps_credentials_errors_and_originals_private(tmp_path):
    from services.planning_live import planning_response_headers
    import app as radar_app
    class Catalog:
        areas=[]
        def viewport(self,bbox):return [],0
        def feature(self,identifier):return None
    app=Flask(__name__)
    # Match production registration order: planning policy runs before generic headers.
    app.after_request(radar_app.add_response_headers)
    install(app,Catalog(),None,tmp_path,'release')
    app.add_url_rule('/api/planning/parcels/config.json', 'parcel_config', lambda: {'public':True})
    app.add_url_rule('/api/planning/catalog.json', 'planning_live_catalog', lambda: {'layers':[]})
    app.after_request(planning_response_headers)
    client=app.test_client();url='/api/planning/parcel-cells/release/snapshot/104354/61498.json'
    anonymous=client.get(url)
    assert anonymous.headers['Cache-Control']=='public, max-age=86400'
    assert 'X-Radar-Public-Cache' not in anonymous.headers
    assert client.get(url,headers={'Authorization':'Bearer test'}).headers['Cache-Control']=='private, no-store'
    client.set_cookie('radar_session','test')
    assert client.get(url).headers['Cache-Control']=='private, no-store'
    client.delete_cookie('radar_session')
    assert client.get(url.replace('snapshot/','bad/')).headers['Cache-Control']=='private, no-store'
    assert client.get('/api/planning/parcel-original/release/1.json').headers['Cache-Control']=='private, no-store'
    for path in ('/api/planning/parcels/config.json','/api/planning/catalog.json'):
        assert client.get(path).headers['Cache-Control']=='public, max-age=60'
        assert 'X-Radar-Public-Cache' not in client.get(path).headers
        assert client.get(path,headers={'Authorization':'Bearer test'}).headers['Cache-Control']=='private, no-store'
        client.set_cookie('radar_session','test')
        assert client.get(path).headers['Cache-Control']=='private, no-store'
        client.delete_cookie('radar_session')


def test_slow_live_loads_cannot_starve_snapshot_cache(tmp_path):
    cache=CellCache(tmp_path/'cache.sqlite');release=threading.Event()
    started=[threading.Event(),threading.Event()]
    def load(index):
        started[index].set();release.wait(5);return {}
    with ThreadPoolExecutor(2) as pool:
        work=[pool.submit(cache.get,str(i),lambda i=i:load(i),300,group='live') for i in range(2)]
        assert all(event.wait(2) for event in started)
        try:
            assert cache.get('snapshot',lambda:{},300,group='snapshot')[1] is False
            with pytest.raises(CellBusy):cache.get('third-live',lambda:{},300,group='live')
        finally:release.set()
        for result in work:result.result()


def test_original_geometry_is_exact_and_never_uses_remote_lookup(tmp_path):
    west,south,east,north=bounds(104354,61498)
    original=dict(type='Feature',id=10,properties={'area':100,'owner':'private'},geometry={
        'type':'Polygon','coordinates':[[[west,south],[west+.0001,south+.0000001],
        [east,south],[east,north],[west,north],[west,south]]]})
    class Catalog:
        areas=[]
        def viewport(self,bbox):return [original],1
        def feature(self,identifier):return original
    class Live:
        def needs_viewport(self,*args):return False
        def feature(self,*args):raise AssertionError('Must never call GIS on basic selection')
    app=Flask(__name__);install(app,Catalog(),Live(),tmp_path,'release')
    client=app.test_client()
    display=client.get('/api/planning/parcel-cells/release/snapshot/104354/61498.json').json['features'][0]
    assert display['display_only'] is True
    assert display['geometry']!=original['geometry']
    exact=client.get('/api/planning/parcel-original/release/10.json').json
    assert exact['geometry']==original['geometry']
    assert 'owner' not in exact['properties']


@pytest.mark.parametrize('kind', ['snapshot', 'live'])
def test_routes_ignore_old_shared_cache_and_share_with_same_runtime_user(tmp_path, kind):
    class Catalog:
        areas = []
        calls = 0
        def viewport(self, bbox):
            self.calls += 1
            return [], 0
        def feature(self, identifier):
            return None
    class Live:
        calls = 0
        def needs_viewport(self, *args):
            return True
        def viewport(self, bbox):
            self.calls += 1
            return {'features': []}

    legacy = CellCache(tmp_path / 'parcel-cells-v1.sqlite')
    legacy.get(f'release:{kind}:104354:61498', lambda: {'legacy_shared': True}, 86400)
    catalog, live = Catalog(), Live()
    first = Flask(__name__)
    install(first, catalog, live, tmp_path, 'release')
    url = f'/api/planning/parcel-cells/release/{kind}/104354/61498.json'
    response = first.test_client().get(url)
    assert response.status_code == 200
    assert response.json.get('features') == []
    assert 'legacy_shared' not in response.json
    assert response.headers['X-Radar-Cell-Cache'] == 'MISS'

    second = Flask(__name__)
    install(second, catalog, live, tmp_path, 'release')
    assert second.test_client().get(url).headers['X-Radar-Cell-Cache'] == 'HIT'
    assert (catalog.calls, live.calls) == ((1, 0) if kind == 'snapshot' else (0, 1))
    payload, hit = legacy.get(f'release:{kind}:104354:61498', lambda: pytest.fail('legacy cache modified'), 86400)
    assert hit and json.loads(gzip.decompress(payload)) == {'legacy_shared': True}


def test_runtime_users_do_not_share_sqlite_or_journals(tmp_path, monkeypatch):
    class Catalog:
        areas = []
        calls = 0
        def viewport(self, bbox):
            self.calls += 1
            return [], 0
        def feature(self, identifier):
            return None

    catalog = Catalog()
    url = '/api/planning/parcel-cells/release/snapshot/104354/61498.json'
    for uid, expected_cache in ((105, 'MISS'), (1000, 'MISS'), (105, 'HIT')):
        monkeypatch.setattr(os, 'geteuid', lambda uid=uid: uid, raising=False)
        app = Flask(__name__)
        install(app, catalog, None, tmp_path, 'release')
        response = app.test_client().get(url)
        assert response.status_code == 200
        assert response.headers['X-Radar-Cell-Cache'] == expected_cache
    assert catalog.calls == 2
    assert (tmp_path / 'parcel-cells-uid-105' / 'parcel-cells-v1.sqlite').is_file()
    assert (tmp_path / 'parcel-cells-uid-1000' / 'parcel-cells-v1.sqlite').is_file()


@pytest.mark.skipif(not hasattr(os, 'geteuid'), reason='POSIX ownership and directory mode')
def test_runtime_cache_directory_is_owned_and_private_even_when_reused(tmp_path):
    class Catalog:
        areas = []
        def viewport(self, bbox):
            return [], 0
        def feature(self, identifier):
            return None

    directory = tmp_path / f'parcel-cells-uid-{os.geteuid()}'
    directory.mkdir(mode=0o770)
    directory.chmod(0o770)
    app = Flask(__name__)
    install(app, Catalog(), None, tmp_path, 'release')
    response = app.test_client().get('/api/planning/parcel-cells/release/snapshot/104354/61498.json')
    assert response.status_code == 200
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert directory.stat().st_uid == os.geteuid()
    for file in directory.iterdir():
        assert file.stat().st_uid == os.geteuid()


@pytest.fixture
def live_cell(tmp_path, monkeypatch):
    import services.planning_parcel_tiles as tiles
    from services.planning_live import planning_response_headers
    import app as radar_app
    clock = [1800000000.0]
    monkeypatch.setattr(tiles.time, 'time', lambda: clock[0])
    west, south, east, north = bounds(104354, 61498)
    feature = dict(type='Feature', id=7, properties={'id': 7, 'owner': 'private'}, geometry={
        'type': 'Polygon', 'coordinates': [[[west, south], [east, south], [east, north], [west, south]]]})
    class Catalog:
        areas = []
        def viewport(self, bbox): return [], 0
        def feature(self, identifier): return None
    class Live:
        error = None
        features = [feature]
        def needs_viewport(self, *args): return True
        def viewport(self, bbox):
            if self.error is not None: raise self.error
            return {'features': self.features}
    app = Flask(__name__)
    app.after_request(radar_app.add_response_headers)
    live = Live()
    install(app, Catalog(), live, tmp_path, 'release')
    app.after_request(planning_response_headers)
    cache = CellCache(next(tmp_path.rglob('parcel-cells-v1.sqlite')))
    return app.test_client(), live, cache, clock


def test_successful_live_cell_records_download_time_and_retains_public_fresh_policy(live_cell):
    client, live, cache, clock = live_cell
    response = client.get('/api/planning/parcel-cells/release/live/104354/61498.json')
    assert response.status_code == 200
    assert response.json['cached_at'] == 1800000000
    assert 'source_stale' not in response.json
    assert response.headers['Cache-Control'] == 'public, max-age=300'


@pytest.mark.parametrize('failure', ['request', 'value', 'geometry', 'source_busy', 'cell_busy'])
@pytest.mark.parametrize('legacy', [False, True])
def test_live_source_outage_returns_previous_nonempty_cell_privately(live_cell, failure, legacy):
    import requests
    from shapely.errors import GEOSException
    from services.planning_live_parcels import SourceBusy
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    fresh = client.get(url)
    assert fresh.status_code == 200
    if legacy:
        with cache.connect() as db:
            raw = json.loads(gzip.decompress(db.execute('SELECT payload FROM cells').fetchone()[0]))
            raw.pop('cached_at', None)
            db.execute('UPDATE cells SET payload=?', (gzip.compress(json.dumps(raw).encode()),))
    clock[0] += 400
    live.error = {'request': requests.Timeout(), 'value': ValueError('source invalid'),
                  'geometry': GEOSException(), 'source_busy': SourceBusy(), 'cell_busy': CellBusy()}[failure]
    response = client.get(url, headers={'Accept-Encoding': 'gzip'})
    assert response.status_code == 200
    stale = json.loads(gzip.decompress(response.data))
    assert stale['features'] == fresh.json['features']
    assert stale['source_stale'] is True
    assert stale['cached_at'] == 1800000000
    assert response.headers['X-Radar-Cell-Cache'] == 'STALE'
    assert response.headers['Cache-Control'] == 'private, no-store'
    assert 'X-Radar-Public-Cache' not in response.headers
    assert 'X-Radar-Cell-TTL' not in response.headers
    with cache.connect() as db:
        assert db.execute('SELECT count(*) FROM leases').fetchone()[0] == 0
    live.error = None
    recovered = client.get(url)
    assert recovered.headers['X-Radar-Cell-Cache'] == 'MISS'
    assert recovered.json['cached_at'] == clock[0]
    assert 'source_stale' not in recovered.json


@pytest.mark.parametrize('scenario', ['empty', 'too_old', 'other_release', 'never_loaded'])
def test_source_outage_never_uses_empty_old_or_other_release_cells(live_cell, scenario):
    import requests
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    if scenario == 'empty': live.features = []
    if scenario != 'never_loaded': assert client.get(url).status_code == 200
    if scenario == 'other_release':
        with cache.connect() as db:
            db.execute("UPDATE cells SET key='old-release:live:104354:61498'")
    clock[0] += 604801 if scenario == 'too_old' else 400
    live.error = requests.Timeout()
    response = client.get(url)
    assert response.status_code == 502
    assert response.headers['Cache-Control'] == 'private, no-store'
    with cache.connect() as db:
        assert db.execute('SELECT count(*) FROM leases').fetchone()[0] == 0


def test_snapshot_write_retains_expired_live_fallback_but_enforces_cache_bounds(live_cell, monkeypatch):
    import requests
    import services.planning_parcel_tiles as tiles
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    assert client.get(url).status_code == 200
    clock[0] += 400
    cache.get('release:snapshot:other:cell', lambda: {}, 86400)
    live.error = requests.Timeout()
    assert client.get(url).status_code == 200
    monkeypatch.setattr(tiles, 'MAX_BYTES', 40)
    cache.get('bounded', lambda: {}, 86400)
    with cache.connect() as db:
        size, count = db.execute('SELECT coalesce(sum(length(payload)),0),count(*) FROM cells').fetchone()
        assert size <= 40 and count <= 2048


@pytest.mark.parametrize('failure', ['storage', 'display_validation'])
def test_storage_and_local_validation_failures_never_hide_behind_stale(live_cell, monkeypatch, failure):
    import sqlite3
    import services.planning_parcel_tiles as tiles
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    assert client.get(url).status_code == 200
    clock[0] += 400
    def fail(*args, **kwargs):
        if failure == 'storage': raise sqlite3.OperationalError('disk failure')
        raise ValueError('invalid local display geometry')
    monkeypatch.setattr(CellCache if failure == 'storage' else tiles,
                        'get' if failure == 'storage' else 'display_features', fail)
    response = client.get(url)
    assert response.status_code == (503 if failure == 'storage' else 502)
    assert response.headers['Cache-Control'] == 'private, no-store'


@pytest.mark.parametrize('corruption', ['geometry', 'gzip', 'timestamp', 'size'])
def test_corrupt_or_unbounded_live_rows_never_become_successful_fallback(live_cell, monkeypatch, corruption):
    import requests
    import services.planning_parcel_tiles as tiles
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    assert client.get(url).status_code == 200
    with cache.connect() as db:
        raw = json.loads(gzip.decompress(db.execute('SELECT payload FROM cells').fetchone()[0]))
        if corruption == 'geometry': raw['features'][0]['geometry']['coordinates'] = [[]]
        if corruption == 'timestamp': raw['cached_at'] = clock[0]+1000
        payload = b'broken gzip' if corruption == 'gzip' else gzip.compress(json.dumps(raw).encode())
        db.execute('UPDATE cells SET payload=?', (payload,))
    if corruption == 'size': monkeypatch.setattr(tiles, 'MAX_BYTES', 20)
    clock[0] += 400
    live.error = requests.Timeout()
    response = client.get(url)
    assert response.status_code == 502
    assert response.headers['Cache-Control'] == 'private, no-store'


def test_busy_live_lease_can_serve_stale_without_releasing_other_workers_lease(live_cell):
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    assert client.get(url).status_code == 200
    clock[0] += 400
    with cache.connect() as db:
        db.execute('INSERT INTO leases VALUES (?,?)', ('live:release:live:104354:61498', clock[0]+300))
    response = client.get(url)
    assert response.status_code == 200
    assert response.headers['X-Radar-Cell-Cache'] == 'STALE'
    with cache.connect() as db:
        assert db.execute('SELECT count(*) FROM leases').fetchone()[0] == 1


@pytest.mark.parametrize('legacy', [False, True])
def test_stale_age_limit_uses_download_time_and_never_extends_on_reads(live_cell, legacy):
    import requests
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    assert client.get(url).status_code == 200
    if legacy:
        with cache.connect() as db:
            raw = json.loads(gzip.decompress(db.execute('SELECT payload FROM cells').fetchone()[0]))
            raw.pop('cached_at')
            db.execute('UPDATE cells SET payload=?', (gzip.compress(json.dumps(raw).encode()),))
    clock[0] += 604800
    live.error = requests.Timeout()
    assert client.get(url).status_code == 200
    clock[0] += 1
    assert client.get(url).status_code == 502


@pytest.mark.parametrize('corruption', ['too_many_features', 'outside_country', 'recompressed_size'])
def test_stale_fallback_enforces_feature_country_and_output_bounds(live_cell, monkeypatch, corruption):
    import requests
    import services.planning_parcel_tiles as tiles
    client, live, cache, clock = live_cell
    url = '/api/planning/parcel-cells/release/live/104354/61498.json'
    assert client.get(url).status_code == 200
    with cache.connect() as db:
        payload = db.execute('SELECT payload FROM cells').fetchone()[0]
        raw = json.loads(gzip.decompress(payload))
        if corruption == 'too_many_features':
            raw['features'] *= 1501
        elif corruption == 'outside_country':
            raw['features'][0]['geometry']['coordinates'] = [[[0, 0], [1, 0], [1, 1], [0, 0]]]
        else:
            monkeypatch.setattr(tiles, 'MAX_CELL_BYTES', len(payload)+1, raising=False)
        if corruption != 'recompressed_size':
            db.execute('UPDATE cells SET payload=?', (gzip.compress(json.dumps(raw).encode()),))
    clock[0] += 400
    live.error = requests.Timeout()
    response = client.get(url)
    assert response.status_code == 502
    assert response.headers['Cache-Control'] == 'private, no-store'
