"""Rebuild the original public OSM infrastructure snapshot directly from Geofabrik PBF."""
import argparse
from contextlib import closing
from pathlib import Path
from collections import Counter
import math, sqlite3, json
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'datasets/infrastructure'
CATEGORIES={'police':'police_stations','hospital':'hospitals','clinic':'clinics','fire_station':'fire_stations','pharmacy':'pharmacies'}

def category(t):
    return CATEGORIES.get(t.get('amenity')) or {'hospital':'hospitals','clinic':'clinics'}.get(t.get('healthcare')) or {'street_lamp':'street_lamps','bus_stop':'bus_stops'}.get(t.get('highway')) or ('railway_stations' if t.get('railway')=='station' else None)

def build(source, target):
    import osmium
    if not source.is_file(): raise FileNotFoundError(source)
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists(): raise FileExistsError('Target already exists; back it up and use a different output path.')
    tmp=target.with_suffix('.tmp.db')
    if tmp.exists(): raise FileExistsError(tmp)
    counts=Counter(); batch=[]
    try:
        with closing(sqlite3.connect(tmp)) as c,c:
            c.executescript('''CREATE TABLE infrastructure(id INTEGER PRIMARY KEY,osm_id INTEGER NOT NULL,osm_type TEXT NOT NULL,category TEXT NOT NULL,name TEXT,latitude REAL NOT NULL,longitude REAL NOT NULL,opening_hours TEXT,emergency TEXT,source TEXT NOT NULL,UNIQUE(osm_type,osm_id)); CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);''')
            def flush():
                c.executemany('INSERT OR IGNORE INTO infrastructure(osm_id,osm_type,category,name,latitude,longitude,opening_hours,emergency,source) VALUES (?,?,?,?,?,?,?,?,?)',batch); batch.clear()
            def add(obj,typ,lat,lon):
                kind=category(obj.tags)
                if not kind or not (math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180): return
                batch.append((obj.id,typ,kind,obj.tags.get('name') or None,round(lat,7),round(lon,7),obj.tags.get('opening_hours') or None,obj.tags.get('emergency') or None,'OpenStreetMap'))
                if len(batch)>=10000: flush()
            class Handler(osmium.SimpleHandler):
                def node(self,n):
                    if n.location.valid() and category(n.tags): add(n,'node',n.location.lat,n.location.lon)
                def way(self,w):
                    if not category(w.tags): return
                    if not (w.tags.get('amenity') in CATEGORIES or w.tags.get('healthcare') in ('hospital','clinic') or w.tags.get('railway')=='station'): return
                    pts=[(n.location.lat,n.location.lon) for n in w.nodes if n.location.valid()]
                    if pts: add(w,'way',sum(p[0] for p in pts)/len(pts),sum(p[1] for p in pts)/len(pts))
            Handler().apply_file(str(source),locations=True,filters=[osmium.filter.KeyFilter('amenity','healthcare','highway','railway')])
            flush()
            c.executescript('CREATE INDEX idx_category ON infrastructure(category); CREATE INDEX idx_coordinates ON infrastructure(latitude,longitude); CREATE INDEX idx_category_location ON infrastructure(category,latitude,longitude);')
            counts=dict(c.execute('SELECT category,COUNT(*) FROM infrastructure GROUP BY category'))
            c.executemany('INSERT INTO metadata VALUES (?,?)', {'source':'OpenStreetMap / Geofabrik','source_file':source.name,'licence':'ODbL 1.0','coverage':'Southern India','created_at':datetime.now(timezone.utc).isoformat(),'total_records':str(sum(counts.values())),'record_counts':json.dumps(counts),'limitations':'Mapped infrastructure only; facility operation and safety unverified. Relations excluded, representative way coordinates approximate.'}.items())
            if not counts or c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise RuntimeError('Database validation failed')
        tmp.replace(target)
    except BaseException:
        tmp.unlink(missing_ok=True); raise
    for k,v in sorted(counts.items()): print(f'{k}: {v:,}')
    print('Total records:',sum(counts.values()))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=DATA/'raw/southern-zone-261127.osm.pbf');p.add_argument('--output',type=Path,default=DATA/'processed/infrastructure.db');a=p.parse_args();build(a.source,a.output)
