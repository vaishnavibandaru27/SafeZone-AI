"""Experimental offline OSM graph search (driving, walking, cycling), not navigation-ready."""
import argparse
from collections import defaultdict
from contextlib import closing
import heapq
import itertools
import json
import math
from pathlib import Path
import sqlite3
import time

DB = Path(__file__).resolve().parents[2] / 'datasets/infrastructure/processed/road_network.db'
SOURCE = 'southern-zone-261127.osm.pbf'
SPEEDS = {'motorway':80,'motorway_link':40,'trunk':60,'trunk_link':35,'primary':45,'primary_link':30,'secondary':35,'secondary_link':25,'tertiary':30,'tertiary_link':20,'unclassified':25,'residential':20,'living_street':10,'service':15,'road':15}
WALKING_SPEEDS = {'footway':4.8,'pedestrian':4.8,'living_street':4.8,'residential':4.8,'unclassified':4.8,'tertiary':4.8,'tertiary_link':4.5,'secondary':4.6,'secondary_link':4.5,'service':4.5,'primary':4.3,'primary_link':4.3,'trunk':4.2,'trunk_link':4.2,'cycleway':4.5,'path':4.2,'track':4.2,'bridleway':4.2,'steps':2.5,'road':4.5}
CYCLING_SPEEDS = {'cycleway':16.0,'primary':15.0,'primary_link':13.0,'secondary':15.0,'secondary_link':13.0,'tertiary':15.0,'tertiary_link':13.0,'trunk':15.0,'trunk_link':13.0,'unclassified':14.0,'residential':14.0,'living_street':12.0,'service':11.0,'track':11.0,'path':11.0,'pedestrian':10.0,'footway':10.0,'road':12.0}
MODE_SPEEDS = {'driving': SPEEDS, 'walking': WALKING_SPEEDS, 'cycling': CYCLING_SPEEDS}
MAX_SPEED = max(SPEEDS.values()) / 3.6
ALLOW = {'yes','permissive','designated'}
SIDEWALK_POSITIVE = {'yes','both','left','right','separate'}
WALK_PASSABLE_BARRIERS = {'bollard','cycle_barrier','kissing_gate','stile','turnstile','kerb','sally_port','entrance','block','bump_gate','swing_gate','gate','lift_gate'}
CYCLE_PASSABLE_BARRIERS = {'bollard','kerb','cattle_grid','cycle_barrier','sally_port','entrance','gate','lift_gate','swing_gate'}
DISCLAIMER = 'Experimental cropped OSM graph; not navigation-ready. Assumed speeds, no live traffic, incomplete legal restrictions and no verified safety. Snaps to road nodes, not door-to-door.'


def distance(a,b):
    p,q = map(math.radians,(a[0],b[0]))
    h = math.sin((q-p)/2)**2 + math.cos(p)*math.cos(q)*math.sin(math.radians(b[1]-a[1])/2)**2
    return 12742000*math.asin(math.sqrt(min(1,max(0,h))))


def allowed_node(t, travel_mode='driving'):
    if t.get('ford') not in (None,'no') or t.get('highway')=='ford':
        return False
    if travel_mode == 'walking':
        barrier = t.get('barrier')
        if barrier not in (None, 'no') and barrier not in WALK_PASSABLE_BARRIERS:
            if t.get('foot') not in ALLOW:
                return False
        if 'foot' in t:
            return t['foot'] in ALLOW
        if 'access' in t:
            return t['access'] in ALLOW
        return True
    if travel_mode == 'cycling':
        barrier = t.get('barrier')
        if barrier not in (None, 'no') and barrier not in CYCLE_PASSABLE_BARRIERS:
            if t.get('bicycle') not in ALLOW:
                return False
        for k in ('bicycle', 'vehicle', 'access'):
            if k in t:
                return t[k] in ALLOW
        return True
    if t.get('barrier') not in (None,'no'):
        return False
    if any('conditional' in k or k.startswith(('maxheight','maxwidth','maxweight','maxlength','maxaxleload')) for k in t):
        return False
    for k in ('motorcar','motor_vehicle','vehicle','access'):
        if k in t: return t[k] in ALLOW
    return True


def way_direction(highway, t, car_direction, travel_mode='driving'):
    if travel_mode == 'driving':
        return car_direction if highway in SPEEDS else 'excluded'
    if highway not in MODE_SPEEDS[travel_mode] or t.get('area') == 'yes':
        return 'excluded'
    if t.get('ford') not in (None, 'no') or t.get('motorroad') == 'yes':
        return 'excluded'
    if travel_mode == 'walking':
        if highway in ('motorway', 'motorway_link'):
            return 'excluded'
        if highway in ('trunk', 'trunk_link'):
            sw = any(t.get(k) in SIDEWALK_POSITIVE for k in ('sidewalk', 'sidewalk:both', 'sidewalk:left', 'sidewalk:right'))
            if t.get('foot') not in ALLOW and not sw:
                return 'excluded'
        if t.get('service') in {'driveway', 'parking_aisle', 'emergency_access'} and t.get('foot') not in ALLOW:
            return 'excluded'
        if 'foot' in t:
            if t['foot'] not in ALLOW:
                return 'excluded'
        elif 'access' in t:
            if t['access'] not in ALLOW:
                return 'excluded'
        if highway == 'cycleway' and t.get('foot') in ('no', 'private'):
            return 'excluded'
        of = t.get('oneway:foot')
        if of in ('yes', '1', 'true'):
            return 'forward'
        if of == '-1':
            return 'reverse'
        return 'both'
    # cycling
    if highway in ('motorway', 'motorway_link', 'steps'):
        return 'excluded'
    if highway in ('trunk', 'trunk_link', 'footway', 'pedestrian', 'bridleway') and t.get('bicycle') not in ALLOW:
        return 'excluded'
    if t.get('service') in {'driveway', 'parking_aisle', 'emergency_access'} and t.get('bicycle') not in ALLOW:
        return 'excluded'
    for k in ('bicycle', 'vehicle', 'access'):
        if k in t:
            if t[k] not in ALLOW:
                return 'excluded'
            break
    ob = t.get('oneway:bicycle')
    if ob in ('no', '0', 'false'):
        return 'both'
    if ob in ('yes', '1', 'true'):
        return 'forward'
    if ob == '-1':
        return 'reverse'
    o = t.get('oneway')
    if o in ('yes', '1', 'true'):
        return 'forward'
    if o == '-1':
        return 'reverse'
    if o in ('no', '0', 'false'):
        return 'both'
    return 'forward' if t.get('junction') in ('roundabout', 'circular') else 'both'


def restriction_rules(rows, travel_mode='driving'):
    """Parse ordinary via-node restrictions and via-way no_* restrictions.

    Genuinely unsupported restrictions conservatively exclude involved ways.
    Walking ignores vehicle turn restrictions. Cycling honours `except=bicycle`.
    """
    if travel_mode == 'walking':
        return defaultdict(list), set(), 0, 0
    rules=defaultdict(list); blocked=set(); supported=unsupported=0
    seq_no=defaultdict(set)
    known={'no_left_turn','no_right_turn','no_straight_on','no_u_turn','only_left_turn','only_right_turn','only_straight_on'}
    for tags_json,members_json in rows:
        t=json.loads(tags_json); members=json.loads(members_json)
        if travel_mode == 'cycling' and 'bicycle' in (t.get('except') or '').lower():
            continue
        src=[r for typ,r,role in members if typ=='way' and role=='from']
        dst=[r for typ,r,role in members if typ=='way' and role=='to']
        via_n=[r for typ,r,role in members if typ=='node' and role=='via']
        via_w=[r for typ,r,role in members if typ=='way' and role=='via']
        kind=t.get('restriction')
        has_extra = any(k=='except' or k.startswith('restriction:') or 'conditional' in k for k in t)
        if (t.get('type')=='restriction' and kind in known and len(members)==3 and len(src)==len(dst)==len(via_n)==1
            and not has_extra and (src[0]!=dst[0] or kind=='no_u_turn')):
            rules[(via_n[0],src[0])].append((kind,dst[0])); supported+=1
        elif (t.get('type')=='restriction' and kind and kind.startswith('no_') and kind in known
              and len(src)==1 and len(dst)==1 and not via_n and len(via_w)>=1 and len(members)==2+len(via_w)
              and not has_extra):
            seq_no[(src[0], *via_w)].add(dst[0]); supported+=1
        else:
            blocked.update(r for typ,r,role in members if typ=='way'); unsupported+=1
    if seq_no:
        rules['__seq_no__'] = dict(seq_no)
    return rules,blocked,supported,unsupported


def allowed_turn(rules,node,in_way,prev,out_way,nxt):
    for kind,target in rules.get((node,in_way),()):
        if kind.startswith('only_') and out_way!=target: return False
        if kind.startswith('no_') and out_way==target:
            if kind!='no_u_turn' or in_way!=out_way or prev==nxt: return False
    return True


def load_graph(db,start,end,padding_km=5,travel_mode='driving'):
    if travel_mode not in MODE_SPEEDS: raise ValueError('Invalid travel mode')
    if not db.is_file(): raise ValueError('road_network.db missing')
    speeds = MODE_SPEEDS[travel_mode]
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        meta=dict(c.execute('SELECT key,value FROM metadata'))
        if meta.get('schema')!='1' or meta.get('source_file')!=SOURCE: raise ValueError('Unexpected road graph schema/source')
        regions=json.loads(meta['coverage_regions'])
        matching=[(i,r) for i,r in enumerate(regions) if all(r[0]<=p[0]<=r[1] and r[2]<=p[1]<=r[3] for p in (start,end))]
        if not matching: raise ValueError('Endpoints must be in the same extracted region')
        i,(s,n,w,e)=matching[0]; bit=1<<i
        latpad=padding_km/110; lonpad=latpad/max(.1,math.cos(math.radians(max(abs(start[0]),abs(end[0])))))
        bounds=(max(s,min(start[0],end[0])-latpad),min(n,max(start[0],end[0])+latpad),max(w,min(start[1],end[1])-lonpad),min(e,max(start[1],end[1])+lonpad))
        rules,blocked,ns,nu=restriction_rules(c.execute('SELECT tags_json,members_json FROM restrictions'), travel_mode=travel_mode)
        coords={nid:(a,b) for nid,a,b,t in c.execute('SELECT id,latitude,longitude,tags_json FROM nodes WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? AND region_mask & ?',(*bounds,bit)) if allowed_node(json.loads(t), travel_mode=travel_mode)}
        adjacency=defaultdict(list); incoming=set(); edge_count=0; way_meta={}
        if travel_mode == 'driving':
            query='''SELECT s.from_node,s.to_node,s.length_m,s.way_id,w.highway,w.car_direction,NULL
              FROM nodes n JOIN segments s ON s.from_node=n.id JOIN ways w ON w.id=s.way_id
              WHERE n.latitude BETWEEN ? AND ? AND n.longitude BETWEEN ? AND ? AND s.region_mask & ?
              AND w.car_direction IN ('forward','reverse','both')'''
        else:
            query='''SELECT s.from_node,s.to_node,s.length_m,s.way_id,w.highway,w.car_direction,w.tags_json
              FROM nodes n JOIN segments s ON s.from_node=n.id JOIN ways w ON w.id=s.way_id
              WHERE n.latitude BETWEEN ? AND ? AND n.longitude BETWEEN ? AND ? AND s.region_mask & ?'''
        for a,b,m,way,highway,car_dir,t_json in c.execute(query,(*bounds,bit)):
            if a not in coords or b not in coords or way in blocked or highway not in speeds or not math.isfinite(m) or m<=0: continue
            if travel_mode == 'driving':
                direction = car_dir
            else:
                if way not in way_meta:
                    t = json.loads(t_json)
                    direction = way_direction(highway, t, car_dir, travel_mode=travel_mode)
                    sw = any(t.get(k) in SIDEWALK_POSITIVE for k in ('sidewalk','sidewalk:both','sidewalk:left','sidewalk:right')) or t.get('footway')=='sidewalk'
                    way_meta[way] = (direction, highway, sw, t.get('lit')=='yes')
                else:
                    direction = way_meta[way][0]
                if direction == 'excluded': continue
            seconds=m/(speeds[highway]/3.6)
            if direction in ('both','forward'):
                adjacency[a].append((b,way,m,seconds)); incoming.add(b); edge_count+=1
            if direction in ('both','reverse'):
                adjacency[b].append((a,way,m,seconds)); incoming.add(a); edge_count+=1
        for edges in adjacency.values(): edges.sort()
        stats = {
            'region':i+1,
            'travel_mode':travel_mode,
            'search_bounds':bounds,
            'directed_edges':edge_count,
            'allowed_nodes_in_window':len(coords),
            'simple_restrictions_in_snapshot':ns,
            'unsupported_restrictions_in_snapshot':nu,
            'ways_excluded_for_unsupported_restrictions':len(blocked),
        }
        if way_meta:
            stats['way_meta'] = way_meta
        return coords,adjacency,incoming,rules,stats


def nearest(point,coords,eligible,limit=300):
    if not eligible: raise ValueError('No eligible road nodes')
    node=min(eligible,key=lambda n:(distance(point,coords[n]),n))
    m=distance(point,coords[node])
    if m>limit: raise ValueError(f'Nearest eligible road node is {m:.1f} m away; exceeds {limit} m snap limit')
    return node,m


def search(coords,adj,rules,start,goal,algorithm='astar',max_states=1000000,edge_cost=None,travel_mode='driving'):
    if algorithm not in ('astar','dijkstra'): raise ValueError('Unknown algorithm')
    if travel_mode not in MODE_SPEEDS: raise ValueError('Invalid travel mode')
    mode_max_speed = max(MODE_SPEEDS[travel_mode].values()) / 3.6
    seq_no = rules.get('__seq_no__', {}) if isinstance(rules, dict) else {}
    seq_prefixes = set()
    for seq in seq_no:
        for k in range(1, len(seq) + 1):
            seq_prefixes.add(seq[:k])
    # State includes incoming way (or tracked via-way trail) and previous node for turn rules.
    begin=(start,(),None); costs={begin:0.0}; parents={}; counter=itertools.count(); queue=[]
    def h(n): return distance(coords[n],coords[goal])/mode_max_speed if algorithm=='astar' else 0
    heapq.heappush(queue,(h(start),next(counter),0.0,begin)); expanded=0
    while queue:
        _,_,g,state=heapq.heappop(queue)
        if g!=costs.get(state): continue
        node,trail,prev=state; expanded+=1
        in_way = trail[-1] if trail else None
        if node==goal:
            path=[node]; total_m=0; total_seconds=0
            while state!=begin:
                state,m,seconds=parents[state]; total_m+=m; total_seconds+=seconds; path.append(state[0])
            return {'nodes':path[::-1],'distance_m':total_m,'assumed_seconds':total_seconds,'objective_seconds':g,'expanded_states':expanded}
        if expanded>=max_states: raise ValueError('Search state budget exceeded')
        for nxt,out_way,m,seconds in adj.get(node,()):
            if not allowed_turn(rules,node,in_way,prev,out_way,nxt): continue
            if seq_no and trail in seq_no and out_way in seq_no[trail]: continue
            if seq_prefixes:
                if trail and trail[-1] == out_way:
                    cand = trail
                else:
                    cand = trail + (out_way,)
                next_trail = cand if cand in seq_prefixes else ((out_way,) if (out_way,) in seq_prefixes else (out_way,))
            else:
                next_trail = (out_way,)
            dest=(nxt,next_trail,node)
            cost=seconds if edge_cost is None else edge_cost(node,nxt,out_way,m,seconds)
            if not math.isfinite(cost) or cost<seconds: raise ValueError('Invalid weighted edge cost')
            ng=g+cost
            if ng<costs.get(dest,math.inf):
                costs[dest]=ng; parents[dest]=(state,m,seconds); heapq.heappush(queue,(ng+h(nxt),next(counter),ng,dest))
                if len(costs)>max_states: raise ValueError('Search state budget exceeded')
    raise ValueError('No connected candidate route in search window')


def run(start,end,db=DB,padding_km=5,geometry=None,travel_mode='driving'):
    if travel_mode not in MODE_SPEEDS: raise ValueError('Invalid travel mode')
    if not all(len(p)==2 and -90<=p[0]<=90 and -180<=p[1]<=180 for p in (start,end)): raise ValueError('Invalid coordinates')
    if not 1<=padding_km<=15 or not 0<distance(start,end)<=30000: raise ValueError('Use distinct endpoints within 30 km and padding of 1–15 km')
    coords,adj,incoming,rules,stats=load_graph(db,start,end,padding_km,travel_mode=travel_mode)
    a,da=nearest(start,coords,adj.keys()); b,dbm=nearest(end,coords,incoming)
    if a==b: raise ValueError('Both endpoints snap to the same road node')
    stats_out = {k: v for k, v in stats.items() if k != 'way_meta'}
    result={'status':'experimental_graph_route','travel_mode':travel_mode,'graph':stats_out,'origin_snap_m':round(da,2),'destination_snap_m':round(dbm,2),'algorithms':{},'interpretation':DISCLAIMER}
    paths={}
    for algorithm in ('astar','dijkstra'):
        t=time.perf_counter(); path=search(coords,adj,rules,a,b,algorithm,travel_mode=travel_mode); paths[algorithm]=path
        result['algorithms'][algorithm]={'distance_km':round(path['distance_m']/1000,3),'assumed_travel_minutes':round(path['assumed_seconds']/60,3),'path_nodes':len(path['nodes']),'expanded_states':path['expanded_states'],'runtime_seconds':round(time.perf_counter()-t,3)}
    result['equal_cost']=math.isclose(paths['astar']['assumed_seconds'],paths['dijkstra']['assumed_seconds'],rel_tol=1e-9,abs_tol=1e-7)
    if not result['equal_cost']: raise ValueError('A* and Dijkstra disagree; graph route not published')
    if geometry:
        # Standard GeoJSON order: longitude, latitude. No synthetic endpoint connectors.
        feature={'type':'Feature','properties':{'status':result['status'],'travel_mode':travel_mode,'interpretation':DISCLAIMER},'geometry':{'type':'LineString','coordinates':[[coords[n][1],coords[n][0]] for n in paths['astar']['nodes']]}}
        with Path(geometry).open('x',encoding='utf-8') as f: json.dump(feature,f)
        result['geometry_file']=str(geometry)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('start_lat','start_lon','end_lat','end_lon'): p.add_argument(n,type=float)
    p.add_argument('--padding-km',type=float,default=5); p.add_argument('--geometry',type=Path); p.add_argument('--mode',choices=('driving','walking','cycling'),default='driving')
    args=p.parse_args()
    try: print(json.dumps(run((args.start_lat,args.start_lon),(args.end_lat,args.end_lon),padding_km=args.padding_km,geometry=args.geometry,travel_mode=args.mode),indent=2))
    except (ValueError,OSError,sqlite3.Error) as e:
        print(json.dumps({'status':'unavailable','reason':str(e),'interpretation':DISCLAIMER},indent=2)); raise SystemExit(1)
