"""Read-only immutable supplement for the registered old HCM and BRVT wards."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re

from services.planning_parcels import SOURCE
from services.planning_parcel_catalog import ParcelCatalog
from services.planning_live_parcels import LiveParcels, LEGACY_DISTRICTS


def load_catalog(directory, manifest=None):
    directory=Path(directory)
    manifest=json.loads((directory/'catalog.json').read_bytes()) if manifest is None else manifest
    digest=manifest['sha256']
    if not isinstance(digest,str) or not re.fullmatch('[a-f0-9]{64}',digest):
        raise ValueError('Invalid HCM snapshot digest')
    if any(type(manifest[k]) is not int or manifest[k]<0 for k in ('bytes','accepted','excluded','source_count')):
        raise ValueError('Invalid HCM snapshot totals')
    target=directory/f'parcels-{digest[:16]}.sqlite'
    if (manifest['status']!='complete' or manifest['source']!=SOURCE
            or manifest['scope']!='registered_old_hcm_and_ba_ria_vung_tau'
            or target.is_symlink() or target.stat().st_size!=manifest['bytes']):
        raise ValueError('Invalid HCM snapshot publication')
    with target.open('rb') as stream:
        if file_digest(stream,'sha256').hexdigest()!=digest:
            raise ValueError('HCM snapshot hash mismatch')
    catalog=ParcelCatalog(target)
    refs={a['code']:a for a in LiveParcels().areas if a['district'] not in LEGACY_DISTRICTS}
    if (set(manifest['areas'])!=set(refs) or len(manifest['areas'])!=len(refs)
            or {a['area_id'] for a in catalog.areas}!=set(refs) or len(catalog.areas)!=len(refs)
            or set(manifest['area_snapshots'])!=set(refs)):
        raise ValueError('Incomplete HCM snapshot area membership')
    accepted=excluded=source_count=0
    with catalog.connect() as conn:
        for area in catalog.areas:
            ref=refs[area['area_id']]
            record=manifest['area_snapshots'][area['area_id']]
            if ((area['ward'],area['city'],area['district'],area['source']) !=
                    (ref['ward'],ref['city'],ref['district'],SOURCE)
                    or any(type(area[k]) is not int or area[k]<0 for k in ('count','source_count','excluded_count'))
                    or area['count']+area['excluded_count']!=area['source_count']
                    or area['sha256']!=record['sha256']
                    or (area['count'],area['excluded_count'],area['source_count']) !=
                       (record['accepted'],record['excluded'],record['source_count'])
                    or conn.execute('SELECT count(*) FROM parcels WHERE area=?',(area['area_id'],)).fetchone()[0]!=area['count']):
                raise ValueError('HCM snapshot area totals/membership mismatch')
            accepted+=area['count'];excluded+=area['excluded_count'];source_count+=area['source_count']
        count,minimum,maximum=conn.execute('SELECT count(*),min(id),max(id) FROM parcels').fetchone()
        if ((accepted,excluded,source_count)!=(manifest['accepted'],manifest['excluded'],manifest['source_count'])
                or count!=accepted or accepted and not 0 < minimum <= maximum < 2**31
                or conn.execute('SELECT count(*) FROM bounds').fetchone()[0]!=accepted):
            raise ValueError('HCM snapshot totals/namespace mismatch')
    catalog.version=digest
    catalog.hcm_snapshot=True
    return catalog


class CombinedCatalog:
    def __init__(self,base,supplement):
        self.catalogs=(base,supplement)
        self.areas=base.areas+supplement.areas
        self.supplement_areas={a['area_id'] for a in supplement.areas}
        if len({a['area_id'] for a in self.areas})!=len(self.areas):
            raise ValueError('Overlapping HCM snapshot areas')
        def leaves(catalog):
            if hasattr(catalog,'catalogs'):
                return [leaf for child in catalog.catalogs for leaf in leaves(child)]
            return [catalog]
        for leaf in leaves(base):
            with leaf.connect() as conn:
                conn.execute('ATTACH DATABASE ? AS hcm',(supplement.path.as_uri()+'?mode=ro',))
                if conn.execute('SELECT 1 FROM parcels p JOIN hcm.parcels h ON h.id=p.id LIMIT 1').fetchone():
                    raise ValueError('Overlapping HCM snapshot identifiers')
        self.version=sha256((getattr(base,'version','')+supplement.version).encode()).hexdigest()
        self.hcm_snapshot=True

    def feature(self,identifier,area=None):
        if area:
            return self.catalogs[area in self.supplement_areas].feature(identifier,area)
        return self.catalogs[1].feature(identifier) or self.catalogs[0].feature(identifier)

    def _query(self,method,*args):
        rows,count=[],0
        for catalog in self.catalogs:
            features,matched=getattr(catalog,method)(*args)
            rows.extend(features);count+=matched
        return sorted(rows,key=lambda f:f['id'])[:1500],count

    def viewport(self,bbox):
        return self._query('viewport',bbox)

    def cell(self,bbox):
        return self._query('cell',bbox)

    def search(self,area,sheet,parcel):
        return self.catalogs[area in self.supplement_areas].search(area,sheet,parcel)

    def point(self,longitude,latitude):
        return [f for catalog in self.catalogs for f in catalog.point(longitude,latitude)]
