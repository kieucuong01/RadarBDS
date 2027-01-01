"""Resume registered old HCM/BRVT ward capture and publish a verified immutable index."""
import argparse
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services.planning_parcels import PublicGIS, SOURCE, capture
from services.planning_live_parcels import LiveParcels, LEGACY_DISTRICTS, EXPANDED_WHERE
from services.planning_parcel_catalog import build_catalog


def references():
    return [a for a in LiveParcels().areas if a['district'] not in LEGACY_DISTRICTS]


def write_json(path, value):
    temporary=path.with_name(path.name+'.download')
    temporary.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')
    temporary.replace(path)


class CaptureBudget(Exception):
    pass


class CaptureGIS(PublicGIS):
    def __init__(self, interval=1.0, max_batches=None):
        super().__init__()
        if interval < 1 or not interval < 60:
            raise ValueError('Public GIS interval must be at least one second and below 60')
        self.last_request=0
        request=self.session.request
        def throttled(*args,**kwargs):
            time.sleep(max(0,interval-(time.monotonic()-self.last_request)))
            self.last_request=time.monotonic()
            return request(*args,**kwargs)
        # Includes the public guest handshake, not only the parcel queries.
        self.session.request=throttled
        self.batches=0
        self.max_batches=max_batches

    def request(self,path,*,params=None,body=None):
        if params and params.get('returnGeometry') == 'true':
            if self.max_batches is not None and self.batches >= self.max_batches:
                raise CaptureBudget()
            self.batches+=1
        return super().request(path,params=params,body=body)


def verify_area(directory, area):
    raw=(directory/'parcels.geojson').read_bytes()
    metadata=json.loads((directory/'metadata.json').read_bytes())
    data=json.loads(raw)
    if (sha256(raw).hexdigest()!=metadata['sha256'] or len(raw)!=metadata['bytes']
            or any(data[k]!=metadata[k] for k in ('area_id','ward','city','count','source_count','excluded_count','source'))
            or metadata['district']!=area['district']
            or (data['area_id'],data['ward'],data['city'],data['source']) != (area['code'],area['ward'],area['city'],SOURCE)
            or len(data['features'])!=data['count']
            or data['count']+data['excluded_count']!=data['source_count']):
        raise ValueError('Invalid ward snapshot metadata/hash')
    return metadata


def publish(directory, areas=None, source_expanded_count=None):
    directory=Path(directory)
    intended=references()
    areas=intended if areas is None else areas
    if areas != intended:
        raise ValueError('Only the complete registered HCM/BRVT scope can be published')
    records={a['code']:verify_area(directory/a['code'],a) for a in areas}
    target=build_catalog(directory,areas,coordinate_bounds=LiveParcels.coordinate_bounds,allow_empty=True)
    with target.open('rb') as stream:
        digest=file_digest(stream,'sha256').hexdigest()
    publication=dict(status='complete',source=SOURCE,scope='registered_old_hcm_and_ba_ria_vung_tau',
        sha256=digest,bytes=target.stat().st_size,areas=sorted(records),
        source_count=sum(a['source_count'] for a in records.values()),
        accepted=sum(a['count'] for a in records.values()),excluded=sum(a['excluded_count'] for a in records.values()),
        area_snapshots={code:dict(sha256=a['sha256'],source_count=a['source_count'],accepted=a['count'],excluded=a['excluded_count'])
                        for code,a in records.items()},captured_at=datetime.now(timezone.utc).isoformat(),
        source_expanded_count=source_expanded_count)
    if source_expanded_count is not None:
        publication['unmapped_or_changed_source_count']=source_expanded_count-publication['source_count']
    immutable=directory/f'parcels-{digest[:16]}.sqlite'
    if immutable.exists():
        with immutable.open('rb') as stream:
            if file_digest(stream,'sha256').hexdigest()!=digest:
                raise ValueError('Existing immutable index hash mismatch')
        target.unlink()
    else:
        target.replace(immutable)
    # Validate the candidate through the production reader before activation.
    from services.planning_hcm_catalog import load_catalog
    load_catalog(directory,publication)
    # The currently active manifest remains intact until the entire index exists.
    write_json(directory/'catalog.json',publication)
    return publication


def run(directory, *, max_areas=None,max_batches=None,area_codes=None,batch_size=500,interval=1.0,client=None,build_only=False):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    all_areas=references()
    areas=[a for a in all_areas if not area_codes or a['code'] in area_codes]
    if area_codes and {a['code'] for a in areas}!=set(area_codes):
        raise ValueError('Unknown or legacy area in HCM supplemental scope')
    if any(type(v) is not int or v <= 0 for v in (max_areas,max_batches) if v is not None):
        raise ValueError('Capture budgets must be positive')
    client=client or CaptureGIS(interval,max_batches)
    captured=0
    for area in areas:
        folder=directory/area['code']
        if (folder/'metadata.json').exists():
            verify_area(folder,area)
            print('verified',area['code'],area['ward'],flush=True)
            continue
        if build_only:
            raise ValueError('Missing intended ward capture: '+area['code'])
        if max_areas is not None and captured >= max_areas:
            break
        try:
            capture(folder,client,area,allow_expanded=True,batch_size=batch_size)
        except CaptureBudget:
            print('Batch budget reached; completed wards remain resumable',flush=True)
            break
        verify_area(folder,area);captured+=1
    complete=all((directory/a['code']/'metadata.json').exists() for a in all_areas)
    state=dict(status='complete' if complete else 'collecting',source=SOURCE,
               intended_areas=[a['code'] for a in all_areas],
               completed_areas=[a['code'] for a in all_areas if (directory/a['code']/'metadata.json').exists()])
    write_json(directory/'capture.json',state)
    if not complete:
        return state
    source_count=client.request('/rest/thua-dat/query',params={'f':'json','where':EXPANDED_WHERE,'returnCountOnly':'true'})['count'] if not build_only else None
    if source_count is not None and (type(source_count) is not int or source_count < 0):
        raise ValueError('Invalid expanded source count')
    return publish(directory,source_expanded_count=source_count)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,default=ROOT/'data/planning/hcm-parcels')
    parser.add_argument('--max-areas',type=int)
    parser.add_argument('--max-batches',type=int)
    parser.add_argument('--area',action='append',dest='area_codes',help='Registered supplemental ward code; smoke only until complete')
    parser.add_argument('--batch-size',type=int,default=500,choices=range(1,1001),metavar='1..1000')
    parser.add_argument('--interval',type=float,default=1.0)
    parser.add_argument('--build-only',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(**vars(args)),ensure_ascii=False))
