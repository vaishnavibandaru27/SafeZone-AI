"""Experimental MCDA mapped-evidence index; never a crime probability or safe-route guarantee."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
import math
import json
import re
import sqlite3
from pathlib import Path
from backend.services import infrastructure_service as svc
from backend.services import context_scoring_v2 as v2
from backend.services import population_service as pop
from backend.services import illumination_service as illum

CONTEXT_DB = Path(__file__).resolve().parents[2]/'datasets/infrastructure/processed/route_context.db'
IST=timezone(timedelta(hours=5,minutes=30))
DAY={'lighting':10,'activity':25,'settlement':10,'emergency':25,'transport':15,'pedestrian':15}
NIGHT={'lighting':30,'activity':25,'settlement':5,'emergency':25,'transport':10,'pedestrian':5}
RADII={'street_lamps':50,'police_stations':1000,'hospitals':1000,'clinics':1000,'fire_stations':1000,'pharmacies':250,'bus_stops':250,'railway_stations':250,'shops':100,'food':100,'marketplace':150,'bank':100,'atm':100,'fuel':150,'residential_buildings':100,'commercial_buildings':100,'crossings':50,'traffic_signals':50,'mapped_cameras':50,'road_lit_yes':25,'road_lit_no':25,'sidewalk_evidence':25,'sidewalk_no':25,'tunnel':25,'major_road':25,'pedestrian_way':25}
ACTIVITY={'shops','food','marketplace','bank','atm','fuel','pharmacies'}
EMERGENCY={'police_stations','hospitals','clinics','fire_stations'}
CELL=250
_DAYS={'mo':0,'tu':1,'we':2,'th':3,'fr':4,'sa':5,'su':6}


def _day_matches(spec, weekday):
    spec = spec.strip().lower()
    if not spec:
        return True
    tokens = [tok.strip() for tok in spec.split(',') if tok.strip()]
    # Daily / all-week specs work even when weekday is omitted.
    if any(tok == 'mo-su' for tok in tokens):
        return True
    if weekday is None:
        return False
    for tok in tokens:
        if tok == 'ph':
            continue
        if '-' in tok:
            parts = tok.split('-', 1)
            if parts[0] in _DAYS and parts[1] in _DAYS:
                a, b = _DAYS[parts[0]], _DAYS[parts[1]]
                if (a <= weekday <= b) if a <= b else (weekday >= a or weekday <= b):
                    return True
        elif tok in _DAYS and _DAYS[tok] == weekday:
            return True
    return False


def _time_in_ranges(ranges_str, minute):
    found_any = False
    for span in ranges_str.split(','):
        span = span.strip()
        if not span:
            continue
        m = re.fullmatch(r'(\d{1,2})[:.](\d\d)\s*-\s*(\d{1,2})[:.](\d\d)', span)
        if not m:
            return None
        h1, m1, h2, m2 = map(int, m.groups())
        if h1 > 23 or h2 > 24 or m1 > 59 or m2 > 59 or (h2 == 24 and m2):
            return None
        a, b = h1 * 60 + m1, h2 * 60 + m2
        if a == b:
            if a == 0 and b == 0:
                return None
            # e.g. 09:30-09:30 is ambiguous
            return None
        found_any = True
        if (a <= minute < b) if a < b else (minute >= a or minute < b):
            return True
    return False if found_any else None


def scheduled_open(hours, minute, weekday=None):
    """Parse common unambiguous OSM opening_hours rules; return None when unknown."""
    hours=(hours or '').strip()
    if not hours:
        return None
    if hours in ('24/7', '00:00-24:00', '24 hours'):
        return True
    m=re.fullmatch(r'(\d\d):(\d\d)\s*-\s*(\d\d):(\d\d)',hours)
    if m:
        return _time_in_ranges(hours, minute)
    # Semicolon-separated rules like "Mo-Fr 09:00-18:00; Sa 09:00-14:00" or "Mo-Su 06:00-22:00"
    rules = [r.strip() for r in hours.split(';') if r.strip()]
    matched_rule = False
    result = False
    for rule in rules:
        # Handle optional leading day selector followed by time ranges
        rm = re.fullmatch(r'(?:((?:mo|tu|we|th|fr|sa|su|ph)(?:\s*[-,]\s*(?:mo|tu|we|th|fr|sa|su|ph))*)\s+)?(.+)', rule, re.I)
        if not rm:
            return None
        day_spec, time_spec = rm.group(1), rm.group(2).strip()
        if day_spec:
            if not _day_matches(day_spec, weekday):
                # If weekday is None and rule has non-daily days, return None unless another Mo-Su rule matched.
                if weekday is None:
                    return None
                continue
        if time_spec.lower() in ('off', 'closed'):
            matched_rule = True
            result = False
            continue
        if time_spec in ('24/7', '00:00-24:00'):
            matched_rule = True
            result = True
            continue
        open_now = _time_in_ranges(time_spec, minute)
        if open_now is None:
            return None
        matched_rule = True
        result = open_now
    if matched_rule:
        return result
    return False if weekday is not None and len(rules) >= 1 and all(re.match(r'^(?:mo|tu|we|th|fr|sa|su|ph)', r, re.I) for r in rules) else None


def context_period(value='auto', now=None):
    now=now or datetime.now(IST)
    if value not in ('auto','day','night'): raise ValueError('Invalid assessment period')
    return ('day' if 6<=now.hour<18 else 'night') if value=='auto' else value


def samples(vertices):
    """Uniform arc-length intervals, weighted by interval length; midpoint samples."""
    edges=[]; total=0
    for a,b in zip(vertices,vertices[1:]):
        length=math.dist(a,b)
        if length:
            edges.append((total,total+length,a,b)); total+=length
    if not 0<total<=150000: raise ValueError('Route outside analysis length limit')
    n=math.ceil(total/100); width=total/n; j=0
    for i in range(n):
        target=(i+.5)*width
        while edges[j][1]<target: j+=1
        start,end,a,b=edges[j]; t=(target-start)/(end-start)
        yield a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),width


def evidence_deficit(index):
    """Complement of a mapped-evidence index, NOT measured danger or crime risk."""
    if isinstance(index, bool) or not isinstance(index, (int, float)):
        return None
    if not math.isfinite(index) or not 0 <= index <= 100:
        return None
    return round(100 - index, 1)


def evaluate(points, period='auto', now=None):
    return _evaluate(points, period, now, point_only=False)


def evaluate_location(lat, lon, period='auto', now=None):
    """Assess mapped indicators near one selected point, without requiring a route."""
    result = _evaluate([(lat, lon)], period, now, point_only=True)
    # A descriptive index can use fixed weights when at least one indicator exists.
    # Do not reweight observed positive indicators to imply that missing indicators are safe.
    dims = result.get('dimensions', {})
    count = sum(v > 0 for v in dims.values())
    value = None
    if count:
        value = round(sum(result['weights'][k]*v/100 for k,v in dims.items()), 1)
    return {
        'status': result['status'], 'reason': result.get('reason'),
        'index': value, 'infrastructure_deficit': evidence_deficit(value),
        'dimensions_detected': count, 'dimension_count': 6,
        'dimensions': dims, 'weights': result.get('weights', {}),
        'period': result['period'], 'scenario_time_ist': result.get('scenario_time_ist'),
        'source_file': result.get('source_file'),
        'context_v2': result.get('context_v2'),
    }


def _evaluate(points, period='auto', now=None, point_only=False):
    now=now or datetime.now(IST)
    period=context_period(period,now)
    weights=DAY if period=='day' else NIGHT
    unavailable={'status':'unavailable','index':None,'infrastructure_deficit':None,'crime_risk':None,'samples':[],'period':period,'context_v2':{'version':v2.VERSION,'status':'unavailable','index':None,'infrastructure_deficit':None}}
    try:
        if not (len(points)==1 if point_only else 2<=len(points)<=50000) or not CONTEXT_DB.is_file() or not svc.DB_PATH.is_file(): return unavailable
        pts=[svc.coordinates(*p) for p in points]
        if any(not (6<=lat<=22 and 72<=lon<=86) for lat,lon in pts): return unavailable
        lat0,lon0=pts[0]; sx=111195*math.cos(math.radians(lat0))
        def xy(lat,lon): return (lon-lon0)*sx,(lat-lat0)*111195
        vertices=[xy(*p) for p in pts]; segments=[(0.0,0.0,1.0)] if point_only else list(samples(vertices))
        bbox=(min(p[0] for p in pts)-.01,max(p[0] for p in pts)+.01,min(p[1] for p in pts)-1100/sx,max(p[1] for p in pts)+1100/sx)
        grid=defaultdict(list); rows_seen=0; meta=[]
        for path,table,field in ((svc.DB_PATH,'infrastructure','opening_hours'),(CONTEXT_DB,'context','hours')):
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
                meta.append(dict(conn.execute('SELECT key,value FROM metadata')))
                if table=='context':
                    regions=json.loads(meta[-1].get('coverage_regions','[]'))
                    # Require the complete route and its query buffer inside one region.
                    if regions and not any(s<=bbox[0] and bbox[1]<=n and w<=bbox[2] and bbox[3]<=e for s,n,w,e in regions):
                        return dict(unavailable, reason='outside_context_coverage')
                # Table/field names are fixed internal constants, coordinates are bound.
                for cat,lat,lon,hours in conn.execute(f'SELECT category,latitude,longitude,{field} FROM {table} WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? LIMIT 400001',bbox):
                    rows_seen+=1
                    if rows_seen>400000: return unavailable
                    if cat not in RADII: continue
                    x,y=xy(*svc.coordinates(lat,lon)); grid[math.floor(x/CELL),math.floor(y/CELL)].append((cat,x,y,hours))
        if not meta[0].get('source_file') or meta[0]['source_file']!=meta[1].get('source_file') or meta[1].get('schema')!='1': return unavailable
        lengths=defaultdict(float); total=0; gap=0; longest=0; checks=0; sample_evidence=[]
        v2_segments=[]
        minute=now.hour*60+now.minute if (period==context_period('auto',now)) else (14*60 if period=='day' else 22*60)
        weekday=now.weekday()
        sample_points = [(lat0+y/111195,lon0+x/sx) for x,y,_ in segments]
        population_source, population_samples = pop.lookup_many(sample_points)
        illumination_source, illumination_samples = illum.lookup_many(sample_points)
        for (x,y,length), population, illumination in zip(segments,population_samples,illumination_samples):
            found=set(); active=set()
            nearest={}; scheduled={}; unknown_hours={}; closed_hours={}
            for ix in range(math.floor((x-1000)/CELL),math.floor((x+1000)/CELL)+1):
                for iy in range(math.floor((y-1000)/CELL),math.floor((y+1000)/CELL)+1):
                    bucket=grid.get((ix,iy),())
                    checks+=len(bucket)
                    if checks>5_000_000: return unavailable
                    for cat,px,py,hours in bucket:
                        d2=(x-px)**2+(y-py)**2
                        if d2>RADII[cat]**2: continue
                        found.add(cat)
                        # Retain nearest distances without an additional database query.
                        d=math.sqrt(d2)
                        nearest[cat]=min(d,nearest.get(cat,math.inf))
                        if cat in ACTIVITY:
                            opened=scheduled_open(hours,minute,weekday)
                            if opened is True:
                                active.add(cat); target=scheduled
                            elif opened is False: target=closed_hours
                            else: target=unknown_hours
                            target[cat]=min(d,target.get(cat,math.inf))
            for cat in found: lengths[cat]+=length
            dims={
                'lighting':bool(('road_lit_yes' in found or 'street_lamps' in found) and 'road_lit_no' not in found),
                'activity':bool((found & ACTIVITY) if period=='day' else active),
                'settlement':bool(found & {'residential_buildings','commercial_buildings'}),
                'emergency':bool(found & EMERGENCY),
                'transport':bool(found & {'bus_stops','railway_stations'}),
                'pedestrian':bool(found & {'sidewalk_evidence','crossings','pedestrian_way'} and 'sidewalk_no' not in found),
            }
            assessment=v2.assess_sample(nearest,scheduled,RADII,period,unknown_hours,closed_hours,population,illumination)
            v2_segments.append((length,assessment))
            sample_evidence.append({'latitude':round(lat0+y/111195,6), 'longitude':round(lon0+x/sx,6), 'mapped_dimensions':[k for k,v in dims.items() if v],
                'v2_support_index':round(assessment['support_index'],1),
                'population_context':population, 'illumination_context':illumination, 'v2_states':assessment['states'], 'v2_positive_dimensions':assessment['positive_dimensions'],
                'v2_segment_length_m':None if point_only else round(length,2)})
            for k,v in dims.items():
                if v: lengths[k]+=length
            if active: lengths['scheduled_activity']+=length
            if any(dims.values()): lengths['any_evidence']+=length; gap=0
            else: gap+=length; longest=max(gap,longest)
            total+=length
        pct=lambda k: round(100*lengths[k]/total,1)
        dimensions={k:pct(k) for k in weights}
        # Evidence support is NOT mapping completeness. No evidence is not a negative safety observation.
        sufficient=pct('any_evidence')>=60 and sum(v>=20 for v in dimensions.values())>=3
        index=round(sum(weights[k]*dimensions[k]/100 for k in weights),1) if sufficient else None
        context_v2=v2.summarize(v2_segments,period,point_only)
        context_v2['population_context']=pop.summarize(population_samples,[s[2] for s in segments],population_source,point_only)
        context_v2['illumination_context']=illum.summarize(illumination_samples,[s[2] for s in segments],illumination_source,point_only,period)
        return {'status':'mapped_evidence' if sufficient else 'limited_evidence','index':index,'infrastructure_deficit':evidence_deficit(index),'samples':sample_evidence,'period':period,'weights':weights,'dimensions':dimensions,'metrics':{k:pct(k) for k in RADII},'scheduled_activity_pct':pct('scheduled_activity'),'scenario_time_ist':f'{minute//60:02d}:{minute%60:02d}','evidence_pct':pct('any_evidence'),'longest_evidence_gap_m':round(longest),'sample_count':len(segments),'source_file':meta[0]['source_file'],'crime_risk':None,'context_v2':context_v2}
    except (sqlite3.Error,OSError,ValueError,TypeError,OverflowError): return unavailable


def preferred_route(routes):
    if len(routes)<2: return None
    entries=[r.get('context_assessment',{}) for r in routes]
    if any(e.get('status')!='mapped_evidence' or not isinstance(e.get('index'),(int,float)) for e in entries): return None
    if len({(e.get('source_file'),e.get('period')) for e in entries})!=1: return None
    if max(e['evidence_pct'] for e in entries)-min(e['evidence_pct'] for e in entries)>15: return None
    ranked=sorted(routes,key=lambda r:r['context_assessment']['index'],reverse=True)
    if ranked[0]['context_assessment']['index']-ranked[1]['context_assessment']['index']<5: return None
    return ranked[0]['route_id']
