"""Offline VIIRS annual area radiance; not street illumination or live conditions."""
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / 'datasets/environment/processed/illumination.db'
PREFIX = 'VNL_npp_2024_global_vcmslcfg_v2_c202502261200'
SOURCE = PREFIX + '.average_masked.dat.tif.gz'
COVERAGE_SOURCE = PREFIX + '.cf_cvg.dat.tif.gz'
MIN_OBSERVATIONS = 10
MAX_STRENGTH = .5
SATURATION_RADIANCE = 30.0


def lookup_many(points):
    missing = [None] * len(points)
    try:
        with closing(sqlite3.connect(DB_PATH.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
            meta = dict(conn.execute('SELECT key,value FROM metadata'))
            expected = {'schema':'1','reference_year':'2024','crs':'EPSG:4326','radiance_source':SOURCE,'coverage_source':COVERAGE_SOURCE}
            if any(meta.get(k)!=v for k,v in expected.items()): return None, missing
            a,b,c,d,e,f = json.loads(meta['transform'])
            width,height = int(meta['width']),int(meta['height'])
            regions = json.loads(meta['coverage_regions'])
            if not (all(math.isfinite(x) for x in (a,b,c,d,e,f)) and b==d==0 and a>0 and e<0 and all(math.isclose(abs(x),1/240,rel_tol=.01) for x in (a,e)) and width>0 and height>0): return None, missing
            cache={}; results=[]
            for lat,lon in points:
                if not any(s<=lat<=n and w<=lon<=z for s,n,w,z in regions): results.append(None); continue
                row,col = math.floor((lat-f)/e),math.floor((lon-c)/a)
                if not (0<=row<height and 0<=col<width): results.append(None); continue
                key=(row,col)
                if key not in cache:
                    rec=conn.execute('SELECT radiance,cloud_free_count FROM illumination WHERE row=? AND col=?',key).fetchone()
                    sample=None
                    if rec:
                        radiance,count=rec
                        if radiance is not None and (not isinstance(radiance,(int,float)) or not math.isfinite(radiance)): radiance=None
                        if not isinstance(count,int) or count<0: count=None
                        sample={'radiance':radiance,'cloud_free_count':count,'eligible_for_proxy':radiance is not None and count is not None and count>=MIN_OBSERVATIONS}
                    cache[key]=sample
                results.append(cache[key])
            return SOURCE,results
    except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,OverflowError):
        return None,missing


def proxy(sample):
    if not sample or not sample['eligible_for_proxy']: return 0.0
    return MAX_STRENGTH * min(1.0,max(0.0,sample['radiance'])/SATURATION_RADIANCE)


def summarize(samples,lengths,source,point_only,period):
    total=sum(lengths)
    valid=[(s,l) for s,l in zip(samples,lengths) if s and s['radiance'] is not None and (s['cloud_free_count'] or 0)>0]
    eligible=[(s,l) for s,l in valid if s['eligible_for_proxy']]
    known=sum(l for s,l in valid); usable=sum(l for s,l in eligible)
    out={'source_file':source,'coverage_source':COVERAGE_SOURCE if source else None,'reference_year':2024 if source else None,'status':'available' if known else 'unavailable','sample_coverage_pct':round(100*known/total,1),'proxy_eligible_coverage_pct':round(100*usable/total,1),'mean_radiance':round(sum(s['radiance']*l for s,l in eligible)/usable,2) if usable else None,'min_cloud_free_count':MIN_OBSERVATIONS,'max_proxy_strength_pct':50,'used_in_night_model':period=='night','interpretation':'Annual area radiance in nW/cm²/sr, not measured street illumination or current conditions. Proxy thresholds are experimental.'}
    if point_only: out['location_sample']=samples[0]
    return out
