"""Offline proximity to mapped infrastructure, not a safety prediction."""
import math
import sqlite3
from contextlib import closing
from collections import Counter, defaultdict
from backend.services import infrastructure_service as svc

CATEGORIES = ('street_lamps', 'police_stations', 'hospitals', 'clinics', 'fire_stations', 'bus_stops', 'railway_stations')
# Local planar approximation within Southern India; not a navigation distance.
RADII = {'street_lamps': 0.05, 'bus_stops': 0.25, 'railway_stations': 0.25}


def assess_route(points, distance_km):
    unavailable = {'status': 'unavailable'}
    try:
        if not 2 <= len(points) <= 50000 or not svc.DB_PATH.is_file():
            return unavailable
        pts = [svc.coordinates(*p) for p in points]
        # Restrict approximation to region of the source extract, not a coverage guarantee.
        if any(not (6 <= y <= 22 and 72 <= x <= 86) for y,x in pts):
            return unavailable
        lat0, lon0 = pts[0]
        sx = 111.195 * math.cos(math.radians(sum(p[0] for p in pts)/len(pts)))
        def xy(y,x): return ((x-lon0)*sx,(y-lat0)*111.195)
        vertices = [xy(*p) for p in pts]
        if sum(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(vertices,vertices[1:])) > 300:
            return unavailable
        # Spatial buckets keep point/segment matching bounded for long routes.
        cells = defaultdict(list)
        for a,b in zip(vertices,vertices[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1]
            for i in range(math.floor(min(a[0],b[0])-1), math.floor(max(a[0],b[0])+1)+1):
                for j in range(math.floor(min(a[1],b[1])-1), math.floor(max(a[1],b[1])+1)+1):
                    cells[i,j].append((a[0],a[1],dx,dy,dx*dx+dy*dy))
        counts = Counter(dict.fromkeys(CATEGORIES,0)); nearest = {}
        with closing(sqlite3.connect(svc.DB_PATH.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
            meta = dict(conn.execute('SELECT key,value FROM metadata'))
            rows = conn.execute('SELECT category,latitude,longitude FROM infrastructure WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?', (min(p[0] for p in pts)-0.011,max(p[0] for p in pts)+0.011,min(p[1] for p in pts)-1.1/sx,max(p[1] for p in pts)+1.1/sx))
            for category,y,x in rows:
                if category not in counts: continue
                px,py=xy(y,x)
                best=math.inf
                for ax,ay,dx,dy,length2 in cells.get((math.floor(px),math.floor(py)),()):
                    t=max(0,min(1,((px-ax)*dx+(py-ay)*dy)/length2)) if length2 else 0
                    best=min(best,math.hypot(px-ax-t*dx,py-ay-t*dy))
                if best <= RADII.get(category,1.0):
                    counts[category]+=1
                    nearest[category]=min(best,nearest.get(category,math.inf))
        return {'status':'mapped_records','counts':dict(counts),'nearest_m':{k:round(v*1000) for k,v in nearest.items()},'lamp_records_per_km':round(counts['street_lamps']/distance_km,2) if distance_km>0 else None,'source_file':meta.get('source_file','Unknown')}
    except (sqlite3.Error,OSError,ValueError,TypeError,OverflowError):
        return unavailable
