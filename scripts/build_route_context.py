"""Build a separate, reproducible OSM context snapshot. Run from project root."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import math
import json
import time
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'datasets/infrastructure'
DB = DATA / 'processed/route_context.db'
# Rectangles, not administrative boundaries. (south, north, west, east)
DEMO_REGIONS = [(12.75, 13.35, 79.95, 80.40), (16.75, 17.25, 81.50, 82.10)]


def in_scope(lat, lon, regions):
    return not regions or any(s <= lat <= n and w <= lon <= e for s,n,w,e in regions)


def overlaps(a, b, regions):
    return not regions or any(max(a[0],b[0]) >= s and min(a[0],b[0]) <= n
        and max(a[1],b[1]) >= w and min(a[1],b[1]) <= e for s,n,w,e in regions)



def categories(tags):
    result = set()
    if tags.get('shop') not in (None, '', 'no', 'vacant', 'closed'):
        result.add('shops')
    amenity = tags.get('amenity')
    if amenity in ('restaurant', 'cafe', 'fast_food', 'food_court'):
        result.add('food')
    if amenity in ('marketplace', 'bank', 'atm', 'fuel'):
        result.add(amenity)
    building = tags.get('building')
    if building in ('residential', 'apartments', 'house', 'detached', 'semidetached_house', 'terrace', 'bungalow', 'dormitory'):
        result.add('residential_buildings')
    if building in ('commercial', 'retail', 'office', 'supermarket'):
        result.add('commercial_buildings')
    if tags.get('highway') == 'crossing': result.add('crossings')
    if tags.get('highway') == 'traffic_signals': result.add('traffic_signals')
    if tags.get('man_made') == 'surveillance' and tags.get('surveillance:type') == 'camera' and tags.get('surveillance:zone') != 'private':
        result.add('mapped_cameras')
    return result


def road_categories(tags):
    if not tags.get('highway') or tags.get('area') == 'yes': return set()
    if tags.get('highway') in ('proposed', 'construction', 'abandoned', 'razed'): return set()
    result = set()
    if tags.get('lit') in ('yes','no'): result.add('road_lit_' + tags.get('lit'))
    sw = [tags.get(k) for k in ('sidewalk','sidewalk:both','sidewalk:left','sidewalk:right')]
    if any(v in ('yes','both','left','right','separate') for v in sw) or tags.get('footway') == 'sidewalk': result.add('sidewalk_evidence')
    elif tags.get('sidewalk') in ('no','none') or tags.get('sidewalk:both') == 'no': result.add('sidewalk_no')
    if tags.get('tunnel') not in (None,'','no','building_passage'): result.add('tunnel')
    if tags.get('highway') in ('primary','secondary','tertiary','trunk','motorway'): result.add('major_road')
    if tags.get('highway') in ('footway','pedestrian','path','steps'): result.add('pedestrian_way')
    return result


def valid(lat, lon):
    return math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180


def init(conn):
    conn.executescript('''CREATE TABLE context(category TEXT NOT NULL, osm_type TEXT NOT NULL, osm_id INTEGER NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, hours TEXT);
    CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);''')


def build(source, output=DB, regions=DEMO_REGIONS):
    import osmium
    if not source.is_file(): raise FileNotFoundError(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix('.tmp.db')
    if tmp.exists(): raise RuntimeError('Temporary context database exists; inspect it before removing it.')
    counts = Counter(); batch=[]
    started=time.monotonic(); last=started; visited=0
    print('Scope:', 'full extract' if not regions else 'Chennai and Rajahmundry-area rectangles', flush=True)
    print('Scanning PBF with native tag filtering; location indexing still covers the full source.', flush=True)
    def progress():
        nonlocal visited, last
        visited+=1
        if visited % 10000 == 0 and time.monotonic()-last>=5:
            last=time.monotonic()
            print(f'Scanned tagged objects: {visited:,} | rows queued: {sum(counts.values()):,} | elapsed: {last-started:.0f}s', flush=True)
    try:
        with closing(sqlite3.connect(tmp)) as conn, conn:
            # The temp database is disposable; the final snapshot is published only after validation.
            conn.execute('PRAGMA temp_store=FILE')
            init(conn)
            def flush():
                conn.executemany('INSERT INTO context VALUES (?,?,?,?,?,?)', batch)
                batch.clear()
            def add(osm_id, typ, cat, lat, lon, hours):
                if not valid(lat, lon) or not in_scope(lat,lon,regions): return
                batch.append((cat,typ,osm_id,lat,lon,hours))
                counts[cat]+=1
                if len(batch)>=10000: flush()
            class Handler(osmium.SimpleHandler):
                def node(self, n):
                    progress()
                    if not n.location.valid(): return
                    lat,lon=n.location.lat,n.location.lon
                    if not in_scope(lat,lon,regions): return
                    tags=n.tags; cats=categories(tags)
                    if not cats: return
                    hours=(tags.get('opening_hours') or '')[:200]
                    for cat in cats: add(n.id,'node',cat,lat,lon,hours)
                def way(self,w):
                    progress()
                    tags=w.tags; cats=categories(tags); roads=road_categories(tags)
                    if not cats and not roads: return
                    pts=[]
                    for node in w.nodes:
                        loc=node.location
                        if not loc.valid(): return
                        pts.append((loc.lat,loc.lon))
                    if not pts: return
                    lo=(min(p[0] for p in pts),min(p[1] for p in pts))
                    hi=(max(p[0] for p in pts),max(p[1] for p in pts))
                    if not overlaps(lo,hi,regions): return
                    hours=(tags.get('opening_hours') or '')[:200]; oid=w.id
                    if cats:
                        unique=pts[:-1] if len(pts)>1 and pts[0]==pts[-1] else pts
                        lat=sum(p[0] for p in unique)/len(unique)
                        lon=sum(p[1] for p in unique)/len(unique)
                        for cat in cats: add(oid,'way',cat,lat,lon,hours)
                    if not roads: return
                    for a,b in zip(pts,pts[1:]):
                        if not overlaps(a,b,regions): continue
                        length=111195*math.hypot(b[0]-a[0],(b[1]-a[1])*math.cos(math.radians((a[0]+b[0])/2)))
                        n=max(1,math.ceil(length/25))
                        if n>10000: continue
                        for i in range(n):
                            t=(i+.5)/n
                            lat=a[0]+t*(b[0]-a[0]); lon=a[1]+t*(b[1]-a[1])
                            if in_scope(lat,lon,regions):
                                for cat in roads: add(oid,'road_sample',cat,lat,lon,hours)
            Handler().apply_file(str(source),locations=True,filters=[osmium.filter.KeyFilter('shop','amenity','building','highway','man_made')])
            print('PBF scan complete. Creating SQLite index...',flush=True)
            flush()
            conn.execute('CREATE INDEX context_lat_lon ON context(latitude,longitude)')
            conn.executemany('INSERT INTO metadata VALUES (?,?)', [('source_file',source.name),('source','OpenStreetMap contributors / Geofabrik'),('license','ODbL 1.0'),('processed_at',datetime.now(timezone.utc).isoformat()),('schema','1'),('coverage_regions',json.dumps(regions or []))])
            if not counts: raise RuntimeError('No context records extracted')
            print('Checking database integrity...',flush=True)
            if conn.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise RuntimeError('Context database integrity check failed')
        tmp.replace(output)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    for key,num in sorted(counts.items()): print(f'{key}: {num:,}')
    print('Context database:',output)
    print('Total feature/sample rows:',sum(counts.values()))
    print('Road sample rows are not unique roads. OSM coverage is incomplete.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=DATA/'raw/southern-zone-261127.osm.pbf')
    parser.add_argument('--full',action='store_true',help='Extract the entire Southern India snapshot (larger and slower).')
    args=parser.parse_args()
    build(args.source,regions=[] if args.full else DEMO_REGIONS)
