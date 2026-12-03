"""Read prepared WorldPop neighbourhood estimates. No raster dependencies at runtime."""
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / 'datasets/environment/processed/population.db'
SOURCE = 'ind_pop_2025_CN_100m_R2025A_v1.tif'
MIN_VALID = 20
MAX_STRENGTH = .6
SATURATION_PEOPLE = 1000


def lookup_many(points):
    """One read-only connection per assessment; missing cells stay unknown."""
    missing = [None] * len(points)
    try:
        with closing(sqlite3.connect(DB_PATH.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
            meta = dict(conn.execute('SELECT key,value FROM metadata'))
            if any(meta.get(k) != v for k,v in {'schema':'1','source_file':SOURCE,'reference_year':'2025','crs':'EPSG:4326','window_pixels':'5'}.items()):
                return None, missing
            a,b,c,d,e,f = json.loads(meta['transform'])
            width,height = int(meta['width']),int(meta['height'])
            regions = json.loads(meta['coverage_regions'])
            if not (all(math.isfinite(x) for x in (a,b,c,d,e,f)) and b==d==0 and a>0 and e<0 and all(math.isclose(abs(x),1/1200,rel_tol=.01) for x in (a,e)) and width>0 and height>0):
                return None, missing
            cache = {}; results=[]
            for lat,lon in points:
                if not any(s<=lat<=n and w<=lon<=z for s,n,w,z in regions):
                    results.append(None); continue
                row,col = math.floor((lat-f)/e),math.floor((lon-c)/a)
                if not (0<=row<height and 0<=col<width):
                    results.append(None); continue
                key=(row,col)
                if key not in cache:
                    rec=conn.execute('SELECT people,valid_pixels FROM population WHERE row=? AND col=?',key).fetchone()
                    val=None
                    if rec:
                        people,count=rec
                        if isinstance(count,int) and 0<=count<=25 and ((count==0 and people is None) or (count>0 and isinstance(people,(float,int)) and math.isfinite(people) and people>=0)):
                            val={'estimated_people_valid_cells':people,'valid_pixels':count,'total_pixels':25,'eligible_for_proxy':count>=MIN_VALID}
                    cache[key]=val
                results.append(cache[key])
            return SOURCE,results
    except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,OverflowError):
        return None,missing


def proxy(sample):
    """Uncalibrated settlement proxy, not actual crowding or a protective effect."""
    if not sample or not sample['eligible_for_proxy']:
        return 0.0
    return MAX_STRENGTH * min(1.0,sample['estimated_people_valid_cells']/SATURATION_PEOPLE)


def summarize(samples, lengths, source, point_only):
    total=sum(lengths)
    observed=[(s,l) for s,l in zip(samples,lengths) if s and s['valid_pixels']>0]
    known=sum(l for s,l in observed)
    eligible=sum(l for s,l in observed if s['eligible_for_proxy'])
    out={'source_file':source,'reference_year':2025 if source else None,'status':'available' if known else 'unavailable',
         'sample_coverage_pct':round(100*known/total,1),'proxy_eligible_coverage_pct':round(100*eligible/total,1),
         'min_valid_pixels':MIN_VALID,'window_pixels':25,'max_proxy_strength_pct':60,
         'mean_neighbourhood_people_valid_cells':round(sum(s['estimated_people_valid_cells']*l for s,l in observed)/known,2) if known else None,
         'interpretation':'Modelled residential population in valid cells of a 5 by 5 window; not live footfall. Route mean is not total route population.'}
    if point_only:
        out['location_sample']=samples[0]
    return out
