"""Experimental infrastructure-weighted offline car routing. Not navigation-ready."""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime
import json
import math
from pathlib import Path
import sqlite3
import time
from backend.services import offline_routing as graph, route_context as rc
from backend.services import context_scoring_v2 as scoring
from backend.services import population_service as pop, illumination_service as illum
from backend.services.route_comparison_v2 import compare, MAX_EXTRA_TIME

CELL_M=200
STRENGTHS=(1.0,3.0,6.0)
DIVERSITY_STRENGTHS=(0.5,1.5,3.0)
MAX_SHARED_FRACTION=.80
MAX_DIVERSE_ADDITIONS=2
MAX_CELLS=25000
MAX_CHECKS=60_000_000
DISCLAIMER=graph.DISCLAIMER+' Costs reward mapped support, not measured safety. Missing indicators are not confirmed hazards.'


def weighted_cost(seconds,support,weight):
    if not all(math.isfinite(x) for x in (seconds,support,weight)) or seconds<=0 or not 0<=support<=100 or weight<0:
        raise ValueError('Invalid cost inputs')
    return seconds*(1+weight*(1-support/100))


class SupportGrid:
    """Coarse cell-centre approximation to V2.2, with batched read-only queries."""
    def __init__(self,coords,adj,bounds,period,now):
        self.period=period; self.lat0=bounds[0]; self.lon0=bounds[2]
        self.sx=111195*math.cos(math.radians((bounds[0]+bounds[1])/2))
        self.edge_cells={}; self.values={}; self.partial=0
        keys=set()
        for a,edges in adj.items():
            for b,way,m,seconds in edges:
                key=(min(a,b),max(a,b))
                if key in self.edge_cells: continue
                x,y=self.xy(*coords[a]); u,v=self.xy(*coords[b]); n=max(1,math.ceil(m/CELL_M))
                if n>500: raise ValueError('Road segment too long for grid')
                cells=tuple((math.floor((x+(u-x)*(i+.5)/n)/CELL_M),math.floor((y+(v-y)*(i+.5)/n)/CELL_M)) for i in range(n))
                self.edge_cells[key]=cells; keys.update(cells)
                if len(keys)>MAX_CELLS: raise ValueError('Support grid cell budget exceeded')
        if not keys: raise ValueError('No edges to assess')
        keys=sorted(keys)
        points=[(self.lat0+(j+.5)*CELL_M/111195,self.lon0+(i+.5)*CELL_M/self.sx) for i,j in keys]
        pad_lat=1100/111195; pad_lon=1100/self.sx
        bbox=(min(p[0] for p in points)-pad_lat,max(p[0] for p in points)+pad_lat,min(p[1] for p in points)-pad_lon,max(p[1] for p in points)+pad_lon)
        buckets=defaultdict(list); metas=[]; rows=0
        for path,table,field in ((rc.svc.DB_PATH,'infrastructure','opening_hours'),(rc.CONTEXT_DB,'context','hours')):
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as c:
                meta=dict(c.execute('SELECT key,value FROM metadata')); metas.append(meta)
                for cat,lat,lon,hours in c.execute(f'SELECT category,latitude,longitude,{field} FROM {table} WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? LIMIT 400001',bbox):
                    rows+=1
                    if rows>400000: raise ValueError('Support grid feature budget exceeded')
                    if cat not in rc.RADII: continue
                    x,y=self.xy(*rc.svc.coordinates(lat,lon))
                    buckets[(cat,math.floor(x/250),math.floor(y/250))].append((x,y,hours))
        if any(m.get('source_file')!=graph.SOURCE for m in metas) or metas[1].get('schema')!='1': raise ValueError('Context source/schema mismatch')
        regions=json.loads(metas[1]['coverage_regions'])
        ps,populations=pop.lookup_many(points); ls,lights=illum.lookup_many(points)
        if not ps or (period=='night' and not ls): raise ValueError('Environmental database unavailable')
        minute=now.hour*60+now.minute if period==rc.context_period('auto',now) else (840 if period=='day' else 1320)
        weekday=now.weekday()
        checks=0; available=0
        for key,point,population,light in zip(keys,points,populations,lights):
            lat,lon=point
            if not any(s<=lat-pad_lat and lat+pad_lat<=n and w<=lon-pad_lon and lon+pad_lon<=e for s,n,w,e in regions):
                self.values[key]=None; continue
            x,y=self.xy(lat,lon); nearest={}; active={}; unknown={}; closed={}
            for cat,radius in rc.RADII.items():
                for i in range(math.floor((x-radius)/250),math.floor((x+radius)/250)+1):
                    for j in range(math.floor((y-radius)/250),math.floor((y+radius)/250)+1):
                        bucket=buckets.get((cat,i,j),()); checks+=len(bucket)
                        if checks>MAX_CHECKS: raise ValueError('Support grid feature-check budget exceeded')
                        for px,py,hours in bucket:
                            d2=(x-px)**2+(y-py)**2
                            if d2>radius*radius: continue
                            d=math.sqrt(d2); nearest[cat]=min(d,nearest.get(cat,math.inf))
                            if cat in rc.ACTIVITY:
                                opening=rc.scheduled_open(hours,minute,weekday)
                                dest=active if opening is True else closed if opening is False else unknown
                                dest[cat]=min(d,dest.get(cat,math.inf))
            assessment=scoring.assess_sample(nearest,active,rc.RADII,period,unknown,closed,population,light)
            # Positive support only; full route scoring retains V2.2 evidence gate.
            self.values[key]=assessment['support_index']; available+=1
            self.partial+=assessment['positive_dimensions']<3
        if not available: raise ValueError('No cells within complete context query coverage')
        self.stats={'cell_size_m':CELL_M,'cells':len(keys),'cells_within_context_region':available,'cells_with_fewer_than_three_dimensions':self.partial,'feature_checks':checks,'population_source':ps,'illumination_source':ls}
        self.edge_support={key:sum(self.values[c] or 0 for c in cells)/len(cells) for key,cells in self.edge_cells.items()}

    def xy(self,lat,lon): return (lon-self.lon0)*self.sx,(lat-self.lat0)*111195
    def cost(self,weight):
        return lambda a,b,way,m,s:weighted_cost(s,self.edge_support[(min(a,b),max(a,b))],weight)


def overlap(a,b):
    edges=lambda nodes:set(zip(nodes,nodes[1:]))
    x,y=edges(a),edges(b)
    return round(100*len(x&y)/len(x|y),1) if x|y else 100.0


def physical_edges(nodes):
    return {tuple(sorted((a,b))) for a,b in zip(nodes,nodes[1:])}


def shared_fraction(coords, left, right):
    """Shared undirected edge length / shorter unique-edge path length.

    Node-pair metric, not a geometric corridor separation guarantee.
    """
    a,b=physical_edges(left),physical_edges(right)
    length=lambda edges: math.fsum(graph.distance(coords[u],coords[v]) for u,v in edges)
    denominator=min(length(a),length(b))
    return min(1.0,length(a&b)/denominator) if denominator>0 else 1.0


def _mode_breakdown(adj, nodes, way_meta):
    if not way_meta or len(nodes) < 2:
        return None
    edge_lookup = {}
    for u in set(nodes):
        for v, way, m, _ in adj.get(u, ()):
            if (u, v) not in edge_lookup:
                edge_lookup[(u, v)] = (way, m)
    total = 0.0
    buckets = defaultdict(float)
    for u, v in zip(nodes, nodes[1:]):
        rec = edge_lookup.get((u, v))
        if not rec:
            continue
        way, m = rec
        _, hw, sw, lit = way_meta.get(way, (None, 'road', False, False))
        total += m
        if hw in ('footway', 'pedestrian', 'path', 'bridleway'):
            buckets['footway_pedestrian_m'] += m
        elif hw == 'steps':
            buckets['steps_m'] += m
        elif hw == 'cycleway':
            buckets['cycleway_m'] += m
        elif hw in ('residential', 'living_street'):
            buckets['residential_living_m'] += m
        elif hw in ('primary', 'primary_link', 'secondary', 'secondary_link', 'tertiary', 'tertiary_link', 'trunk', 'trunk_link'):
            buckets['major_road_m'] += m
        else:
            buckets['other_road_m'] += m
        if sw:
            buckets['sidewalk_tagged_m'] += m
        if lit:
            buckets['lit_tagged_m'] += m
    if total <= 0:
        return None
    pct = lambda k: round(100 * buckets[k] / total, 1)
    return {
        'footway_pedestrian_pct': pct('footway_pedestrian_m'),
        'sidewalk_tagged_pct': pct('sidewalk_tagged_m'),
        'steps_pct': pct('steps_m'),
        'cycleway_pct': pct('cycleway_m'),
        'residential_living_pct': pct('residential_living_m'),
        'major_road_pct': pct('major_road_m'),
        'lit_tagged_pct': pct('lit_tagged_m'),
    }


def diverse_candidates(coords,adj,rules,a,b,grid,paths,attempts,travel_mode='driving'):
    """Bounded overlap-penalized searches; preserve access rules and base time.

    Mutates the supplied candidate list. No diversity attempt if grid failed.
    """
    baseline=paths[0][1]['assumed_seconds']; additions=0
    for penalty in DIVERSITY_STRENGTHS:
        reused=set().union(*(physical_edges(p['nodes']) for _,p in paths))
        base_cost=grid.cost(1.0)
        def cost(u,v,way,m,seconds):
            return base_cost(u,v,way,m,seconds)+seconds*penalty*(tuple(sorted((u,v))) in reused)
        record={'strategy':'overlap_penalty','weight':1.0,'overlap_penalty':penalty}
        try:
            candidate=graph.search(coords,adj,rules,a,b,edge_cost=cost) if travel_mode=='driving' else graph.search(coords,adj,rules,a,b,edge_cost=cost,travel_mode=travel_mode)
            nodes=candidate['nodes']; extra=candidate['assumed_seconds']/baseline-1
            shared=max(shared_fraction(coords,nodes,p['nodes']) for _,p in paths)
            record.update(extra_time_pct=round(100*extra,2),max_shared_length_pct=round(100*shared,2),distance_km=round(candidate['distance_m']/1000,3),assumed_minutes=round(candidate['assumed_seconds']/60,3))
            if len(nodes)!=len(set(nodes)): reason='repeated_nodes'
            elif extra>MAX_EXTRA_TIME+1e-9: reason='exceeds_detour_limit'
            elif shared>MAX_SHARED_FRACTION+1e-9: reason='too_similar'
            else:
                reason='accepted'; additions+=1
                candidate=dict(candidate,generation_strategy='overlap_penalty',overlap_penalty=penalty)
                paths.append((1.0,candidate))
            record['status']=reason
        except ValueError as e: record.update(status='unavailable',reason=str(e))
        attempts.append(record)
        if additions>=MAX_DIVERSE_ADDITIONS: break


def run(start,end,period='auto',db=graph.DB,padding_km=5,geometry=None,now=None,diverse=False,include_routes=False,travel_mode='driving'):
    if travel_mode not in graph.MODE_SPEEDS: raise ValueError('Invalid travel mode')
    begin=time.perf_counter(); now=now or datetime.now(rc.IST); period=rc.context_period(period,now)
    if not all(len(p)==2 and -90<=p[0]<=90 and -180<=p[1]<=180 for p in (start,end)) or not 0<graph.distance(start,end)<=30000 or not 1<=padding_km<=15: raise ValueError('Invalid endpoints or search window')
    coords,adj,incoming,rules,stats=(graph.load_graph(db,start,end,padding_km) if travel_mode=='driving' else graph.load_graph(db,start,end,padding_km,travel_mode=travel_mode))
    way_meta = stats.pop('way_meta', None)
    a,da=graph.nearest(start,coords,adj.keys()); b,dbm=graph.nearest(end,coords,incoming)
    if a==b: raise ValueError('Both endpoints snap to the same road node')
    fastest=graph.search(coords,adj,rules,a,b) if travel_mode=='driving' else graph.search(coords,adj,rules,a,b,travel_mode=travel_mode)
    paths=[(0.0,fastest)]; attempts=[]; grid_stats=None; warning=None
    try:
        grid=SupportGrid(coords,adj,stats['search_bounds'],period,now); grid_stats=grid.stats
        for weight in STRENGTHS:
            try:
                cost=grid.cost(weight); candidate=graph.search(coords,adj,rules,a,b,edge_cost=cost) if travel_mode=='driving' else graph.search(coords,adj,rules,a,b,edge_cost=cost,travel_mode=travel_mode)
                extra=candidate['assumed_seconds']/fastest['assumed_seconds']-1
                reason='accepted'
                if any(candidate['nodes']==p['nodes'] for _,p in paths): reason='duplicate_geometry'
                elif extra>MAX_EXTRA_TIME+1e-9: reason='exceeds_detour_limit'
                else: paths.append((weight,candidate))
                attempts.append({'weight':weight,'status':reason,'extra_time_pct':round(100*extra,2),'distance_km':round(candidate['distance_m']/1000,3),'assumed_minutes':round(candidate['assumed_seconds']/60,3)})
            except ValueError as e: attempts.append({'weight':weight,'status':'unavailable','reason':str(e)})
        if diverse:
            if travel_mode=='driving': diverse_candidates(coords,adj,rules,a,b,grid,paths,attempts)
            else: diverse_candidates(coords,adj,rules,a,b,grid,paths,attempts,travel_mode=travel_mode)
    except (ValueError,OSError,sqlite3.Error,KeyError,TypeError) as e: warning=str(e)
    routes=[]; features=[]; details=[]
    for i,(weight,p) in enumerate(paths):
        rid=f'offline_{i}'; waypoints=[coords[n] for n in p['nodes']]
        assessment=rc.evaluate(waypoints,period,now)
        mb = _mode_breakdown(adj, p['nodes'], way_meta)
        routes.append({'route_id':rid,'distance_km':p['distance_m']/1000,'duration_minutes':p['assumed_seconds']/60,'context_assessment':assessment, **({'waypoints':waypoints} if include_routes else {})})
        details.append({'route_id':rid,'generation_weight':weight,'generation_strategy':p.get('generation_strategy','fastest' if weight==0 else 'infrastructure_weight'),'overlap_penalty':p.get('overlap_penalty'),'shared_length_with_fastest_pct':round(100*shared_fraction(coords,fastest['nodes'],p['nodes']),2),'path_nodes':len(p['nodes']),'expanded_states':p['expanded_states'],'edge_overlap_with_fastest_pct':overlap(fastest['nodes'],p['nodes']),**({'mode_breakdown':mb} if mb else {})})
        features.append({'type':'Feature','properties':{'route_id':rid,'travel_mode':travel_mode,'generation_weight':weight,'generation_strategy':p.get('generation_strategy','fastest' if weight==0 else 'infrastructure_weight'),'overlap_penalty':p.get('overlap_penalty'),'interpretation':DISCLAIMER},'geometry':{'type':'LineString','coordinates':[[lon,lat] for lat,lon in waypoints]}})
    comparison=compare(routes)
    out={'status':'experimental_weighted_candidates' if len(paths)>1 else 'experimental_single_candidate','travel_mode':travel_mode,'period':period,'graph':stats,'grid':grid_stats,'grid_warning':warning,'origin_snap_m':round(da,2),'destination_snap_m':round(dbm,2),'diversity_enabled':diverse,'generation_attempts':attempts,'route_details':details,'comparison':comparison,'runtime_seconds':round(time.perf_counter()-begin,3),'interpretation':DISCLAIMER}
    if include_routes: out['routes']=routes
    if geometry:
        with Path(geometry).open('x',encoding='utf-8') as f: json.dump({'type':'FeatureCollection','features':features},f,allow_nan=False)
        out['geometry_file']=str(geometry)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('start_lat','start_lon','end_lat','end_lon'): p.add_argument(name,type=float)
    p.add_argument('--period',choices=('auto','day','night'),default='auto'); p.add_argument('--padding-km',type=float,default=5); p.add_argument('--geometry',type=Path); p.add_argument('--diverse',action='store_true',help='Try bounded overlap-penalized alternatives'); p.add_argument('--mode',choices=('driving','walking','cycling'),default='driving')
    args=p.parse_args()
    try:
        kwargs = {'padding_km': args.padding_km, 'geometry': args.geometry, 'diverse': args.diverse}
        if args.mode != 'driving':
            kwargs['travel_mode'] = args.mode
        print(json.dumps(run((args.start_lat,args.start_lon),(args.end_lat,args.end_lon),args.period,**kwargs),indent=2,allow_nan=False));return 0
    except (ValueError,OSError,sqlite3.Error) as e:
        print(json.dumps({'status':'unavailable','reason':str(e),'interpretation':DISCLAIMER},indent=2));return 1

if __name__=='__main__': raise SystemExit(main())
