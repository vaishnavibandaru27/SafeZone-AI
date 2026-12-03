"""Phase 5A: extract an offline regional candidate road graph (not a navigation engine).
Standard library only. Run from women_safety_v2. Source PBF and existing databases are read-only.
"""
import argparse
from pathlib import Path
import struct
import zlib
import json
import math
import sqlite3
from contextlib import closing
import tempfile
from collections import defaultdict, Counter
from itertools import zip_longest

MAX_BLOB = 32 * 1024 * 1024

def varint(data, i):
    value = 0
    for shift in range(0, 70, 7):
        if i >= len(data):
            raise ValueError('Truncated varint')
        b = data[i]; i += 1
        value |= (b & 127) << shift
        if b < 128:
            return value, i
    raise ValueError('Invalid varint')

def fields(data):
    i = 0
    while i < len(data):
        tag, i = varint(data, i)
        number, wire = tag >> 3, tag & 7
        if not number:
            raise ValueError('Invalid field number')
        if wire == 0:
            value, i = varint(data, i)
        elif wire in (1, 2, 5):
            if wire == 2:
                size, i = varint(data, i)
            else:
                size = 8 if wire == 1 else 4
            if size > len(data) - i:
                raise ValueError('Truncated field')
            value = data[i:i+size]; i += size
        else:
            raise ValueError(f'Unsupported wire type: {wire}')
        yield number, value

def exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise ValueError('Truncated PBF block')
    return data

def blocks(stream):
    while True:
        prefix = stream.read(4)
        if not prefix:
            return
        size = struct.unpack('>I', prefix)[0]
        if not 0 < size < 65536:
            raise ValueError('Invalid BlobHeader length')
        header = dict(fields(exact(stream, size)))
        size = header[3]
        if not 0 < size <= MAX_BLOB:
            raise ValueError('Invalid Blob size')
        blob = dict(fields(exact(stream, size)))
        if 1 in blob:
            payload, codec = blob[1], 'raw'
        elif 3 in blob:
            expected = blob.get(2)
            if not isinstance(expected, int) or not 0 < expected < MAX_BLOB:
                raise ValueError('Invalid raw_size')
            dec = zlib.decompressobj()
            payload = dec.decompress(blob[3], expected+1)
            if len(payload) != expected or not dec.eof or dec.unused_data or dec.unconsumed_tail:
                raise ValueError('Invalid compressed payload')
            codec = 'zlib'
        else:
            raise ValueError('Unsupported PBF compression')
        yield header[1].decode('ascii'), payload, codec

ROAD_TYPES = set('motorway motorway_link trunk trunk_link primary primary_link secondary secondary_link tertiary tertiary_link unclassified residential living_street service road track pedestrian footway path cycleway steps bridleway'.split())
CAR_TYPES = ROAD_TYPES - set('track pedestrian footway path cycleway steps bridleway'.split())
ALLOW = {'yes', 'permissive', 'designated'}
SOURCE = 'southern-zone-261127.osm.pbf'


def unpack(msg):
    result = defaultdict(list)
    for k,v in fields(msg): result[k].append(v)
    return result


def one(d,k,default=None):
    a=d.get(k,[])
    if len(a)>1: raise ValueError(f'Duplicate scalar field {k}')
    return a[0] if a else default


def packed(d,k):
    for v in d.get(k,[]):
        if isinstance(v,int): yield v; continue
        i=0
        while i<len(v):
            n,i=varint(v,i); yield n


def signed(n): return (n>>1)^-(n&1)
def int64(n): return n-(1<<64) if n>=1<<63 else n


def deltas(d,k):
    n=0
    for v in packed(d,k):
        n+=signed(v); yield n


def tagmap(d,strings):
    out={}
    for k,v in zip_longest(packed(d,2),packed(d,3)):
        if k is None or v is None or not k: raise ValueError('Invalid tag arrays')
        out[strings[k]]=strings[v]
    return out


def dense_tags(d, strings, n):
    it=iter(packed(d,10)); first=next(it,None)
    if first is None:
        for _ in range(n): yield {}
        return
    k=first
    for i in range(n):
        tags={}
        while k:
            v=next(it,None)
            if v is None: raise ValueError('Truncated dense tags')
            tags[strings[k]]=strings[v]; k=next(it,None)
            if k is None: raise ValueError('Missing dense tag delimiter')
        yield tags
        k=next(it,None)
        if k is None and i+1<n: raise ValueError('Truncated dense tag array')
    if k is not None: raise ValueError('Extra dense tags')


def groups(path, label):
    with path.open('rb') as stream:
        it=blocks(stream)
        kind,payload,_=next(it)
        if kind!='OSMHeader': raise ValueError('Missing OSMHeader')
        required={v.decode() for k,v in fields(payload) if k==4}
        if 'OsmSchema-V0.6' not in required or required-{'OsmSchema-V0.6','DenseNodes'}:
            raise ValueError(f'Unsupported required features: {required}')
        count=0
        for kind,payload,_ in it:
            if kind!='OSMData': continue
            count+=1
            if count%1000==0: print(f'{label}: {count:,} blocks scanned ({stream.tell()/path.stat().st_size:.1%})',flush=True)
            d=unpack(payload)
            # Decode string table lazily only for a group of interest.
            gran=one(d,17,100); lat0=int64(one(d,19,0)); lon0=int64(one(d,20,0))
            if not isinstance(gran,int) or gran<=0: raise ValueError('Invalid granularity')
            rawstrings=one(d,1)
            if rawstrings is None: raise ValueError('Missing StringTable')
            strings=None
            for rawgroup in d.get(2,[]):
                g=unpack(rawgroup)
                if not ((label=='Nodes' and (1 in g or 2 in g)) or (label=='Ways/relations' and (3 in g or 4 in g))): continue
                if strings is None: strings=[v.decode('utf-8') for k,v in fields(rawstrings) if k==1]
                yield g,strings,gran,lat0,lon0
        print(f'{label}: {count:,} blocks scanned (complete)',flush=True)


def regions_for(root,raw):
    db=root/'datasets/infrastructure/processed/route_context.db'
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        meta=dict(c.execute('SELECT key,value FROM metadata'))
    if meta.get('source_file')!=raw.name: raise ValueError('PBF filename does not match context snapshot metadata')
    regions=json.loads(meta['coverage_regions'])
    if not isinstance(regions,list) or not 1<=len(regions)<=32: raise ValueError('Invalid regions')
    out=[]
    for a in regions:
        s,n,w,e=map(float,a)
        if not (-90<=s<n<=90 and -180<=w<e<=180): raise ValueError('Invalid regional bounds')
        out.append((s,n,w,e))
    return out


def region_bits(lat,lon,regions):
    bits=0
    for i,(s,n,w,e) in enumerate(regions):
        if s<=lat<=n and w<=lon<=e: bits|=1<<i
    return bits


def coords(i,lat,lon,g,la,lo):
    lat=(la+g*lat)*1e-9; lon=(lo+g*lon)*1e-9
    if i<=0 or not (-90<=lat<=90 and -180<=lon<=180): raise ValueError('Invalid OSM node')
    return lat,lon


def read_nodes(path,regions):
    nodes={}; tags={}
    def save(i,lat,lon,tag):
        bits=region_bits(lat,lon,regions)
        if bits:
            if i in nodes: raise ValueError('Duplicate regional node ID')
            nodes[i]=(lat,lon,bits)
            if tag: tags[i]=tag
    for g,strings,gran,la,lo in groups(path,'Nodes'):
        for raw in g.get(1,[]):
            d=unpack(raw); i=signed(one(d,1)); lat,lon=coords(i,signed(one(d,8)),signed(one(d,9)),gran,la,lo)
            save(i,lat,lon,tagmap(d,strings))
        for raw in g.get(2,[]):
            d=unpack(raw); ids=list(deltas(d,1)); lats=deltas(d,8); lons=deltas(d,9)
            for i,a,b,t in zip_longest(ids,lats,lons,dense_tags(d,strings,len(ids))):
                if None in (i,a,b,t): raise ValueError('Dense node array lengths differ')
                lat,lon=coords(i,a,b,gran,la,lo); save(i,lat,lon,t)
    return nodes,tags


def car_direction(t):
    """Conservative candidate direction, not a comprehensive legal-access resolver."""
    if t.get('highway') not in CAR_TYPES or t.get('area')=='yes': return 'excluded'
    if t.get('ford') not in (None,'no') or t.get('service') in {'driveway','parking_aisle','drive-through','emergency_access'}: return 'excluded'
    if any('conditional' in k or k in {'access:forward','access:backward','vehicle:forward','vehicle:backward','motor_vehicle:forward','motor_vehicle:backward','motorcar:forward','motorcar:backward','oneway:vehicle','oneway:motor_vehicle','oneway:motorcar','maxwidth','maxheight','maxlength','maxweight','maxaxleload'} for k in t): return 'review'
    for k in ('motorcar','motor_vehicle','vehicle','access'):
        if k in t:
            if t[k] not in ALLOW: return 'excluded'
            break
    o=t.get('oneway')
    if o in ('yes','1','true'): return 'forward'
    if o=='-1': return 'reverse'
    if o in ('no','0','false'): return 'both'
    if o is not None: return 'review'
    return 'forward' if t.get('junction') in ('roundabout','circular') or t.get('highway')=='motorway' else 'both'


def length_m(a,b):
    p,q=math.radians(a[0]),math.radians(b[0]); dp=q-p; dl=math.radians(b[1]-a[1]); h=math.sin(dp/2)**2+math.cos(p)*math.cos(q)*math.sin(dl/2)**2
    return 12742000*math.asin(math.sqrt(min(1,max(0,h))))

SCHEMA='''
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE nodes(id INTEGER PRIMARY KEY,latitude REAL NOT NULL,longitude REAL NOT NULL,region_mask INTEGER NOT NULL,tags_json TEXT NOT NULL);
CREATE TABLE ways(id INTEGER PRIMARY KEY,highway TEXT NOT NULL,car_direction TEXT NOT NULL,tags_json TEXT NOT NULL);
CREATE TABLE segments(way_id INTEGER NOT NULL,sequence INTEGER NOT NULL,from_node INTEGER NOT NULL,to_node INTEGER NOT NULL,length_m REAL NOT NULL CHECK(length_m>0),region_mask INTEGER NOT NULL,PRIMARY KEY(way_id,sequence),FOREIGN KEY(way_id) REFERENCES ways(id),FOREIGN KEY(from_node) REFERENCES nodes(id),FOREIGN KEY(to_node) REFERENCES nodes(id)) WITHOUT ROWID;
CREATE TABLE restrictions(id INTEGER PRIMARY KEY,tags_json TEXT NOT NULL,members_json TEXT NOT NULL);
'''

def build(root,raw,out):
    regions=regions_for(root,raw)
    print('Source:',raw,'\nCoverage regions:',regions,flush=True)
    before=(raw.stat().st_size,raw.stat().st_mtime_ns)
    nodes,node_tags=read_nodes(raw,regions)
    print(f'Regional nodes collected: {len(nodes):,}',flush=True)
    if not nodes: raise ValueError('No nodes in coverage regions')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        temp=Path(td)/'road_network.db'
        with closing(sqlite3.connect(temp)) as c:
            c.executescript(SCHEMA)
            used=set(); way_ids=set(); restrictions=[]; stats=Counter()
            for g,strings,_,_,_ in groups(raw,'Ways/relations'):
                for blob in g.get(3,[]):
                    d=unpack(blob); t=tagmap(d,strings)
                    if t.get('highway') not in ROAD_TYPES or t.get('area')=='yes': continue
                    wid=int64(one(d,1)); refs=list(deltas(d,8)); rows=[]
                    if wid<=0: raise ValueError('Invalid way ID')
                    for seq,(a,b) in enumerate(zip(refs,refs[1:])):
                        x=nodes.get(a); y=nodes.get(b)
                        if not x or not y or not (x[2]&y[2]): continue
                        dist=length_m(x,y)
                        if dist<=0: continue
                        rows.append((wid,seq,a,b,dist,x[2]&y[2])); used.update((a,b))
                    if not rows: continue
                    direction=car_direction(t); stats[direction]+=1; way_ids.add(wid)
                    c.execute('INSERT INTO ways VALUES (?,?,?,?)',(wid,t['highway'],direction,json.dumps(t,ensure_ascii=False)))
                    c.executemany('INSERT INTO segments VALUES (?,?,?,?,?,?)',rows)
                for blob in g.get(4,[]):
                    d=unpack(blob); t=tagmap(d,strings)
                    if not (t.get('type','').startswith('restriction') or any(k=='restriction' or k.startswith('restriction:') for k in t)): continue
                    rid=int64(one(d,1)); members=[]
                    for role,ref,typ in zip_longest(packed(d,8),deltas(d,9),packed(d,10)):
                        if None in (role,ref,typ) or typ not in (0,1,2): raise ValueError('Invalid relation members')
                        members.append((('node','way','relation')[typ],ref,strings[role]))
                    restrictions.append((rid,t,members))
            if (raw.stat().st_size,raw.stat().st_mtime_ns)!=before: raise RuntimeError('PBF changed during extraction')
            if not used: raise ValueError('No connected road segments extracted')
            c.executemany('INSERT INTO nodes VALUES (?,?,?,?,?)',((i,*nodes[i],json.dumps(node_tags.get(i,{}),ensure_ascii=False)) for i in used))
            for rid,t,members in restrictions:
                if any((typ=='way' and ref in way_ids) or (typ=='node' and ref in used) for typ,ref,_ in members):
                    c.execute('INSERT INTO restrictions VALUES (?,?,?)',(rid,json.dumps(t,ensure_ascii=False),json.dumps(members,ensure_ascii=False)))
            meta={'schema':'1','source_file':raw.name,'source_bytes':str(before[0]),'coverage_regions':json.dumps(regions),'routing_ready':'false','description':'Candidate graph only. Turn restrictions and barriers retained but not enforced; conditional access and local traffic rules not resolved. No live routing. Segments clipped to endpoints in same region.','attribution':'OpenStreetMap contributors; ODbL','source_url':'https://www.openstreetmap.org/copyright'}
            c.executemany('INSERT INTO metadata VALUES (?,?)',meta.items())
            c.executescript('CREATE INDEX seg_from ON segments(from_node); CREATE INDEX seg_to ON segments(to_node); CREATE INDEX node_lat_lon ON nodes(latitude,longitude);')
            c.commit()
            if c.execute('PRAGMA quick_check').fetchone()[0]!='ok' or c.execute('PRAGMA foreign_key_check').fetchone(): raise RuntimeError('Database integrity check failed')
            for name in ('nodes','ways','segments','restrictions'):
                print(f'{name.capitalize()}: {c.execute("SELECT COUNT(*) FROM "+name).fetchone()[0]:,}')
            print('Car candidate directions (ways):',dict(stats))
            for i,region in enumerate(regions,1):
                bit=1<<(i-1)
                print(f'Region {i}:',c.execute('SELECT COUNT(*) FROM segments WHERE region_mask & ?',(bit,)).fetchone()[0],'segments')
        temp.replace(out)
    print('Database:',out.resolve(),'\nSize (MiB):',round(out.stat().st_size/1024**2,2))
    print('ROAD NETWORK EXTRACTION PASSED (candidate graph; not navigation-ready)')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('.'))
    parser.add_argument('--pbf',type=Path)
    args=parser.parse_args(); root=args.root.resolve()
    raw=args.pbf or root/'datasets/infrastructure/raw'/SOURCE
    build(root,raw,root/'datasets/infrastructure/processed/road_network.db')
