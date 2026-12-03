"""Local-only experimental adapter. No silent provider fallback or safety claims."""
import math
import logging
from backend.services.project_coverage import in_chennai
import sqlite3
from threading import Lock
from backend.services import weighted_routing as weighted
from backend.services.route_infrastructure import assess_route

_busy = Lock()
COLORS = ('#2563eb','#7c3aed','#a16207','#0891b2','#64748b','#be185d')
MODE_LABELS = {'driving': 'car (assumed)', 'walking': 'walking (assumed)', 'cycling': 'cycling (assumed)'}


def research_routes(start, end, period, travel_mode='driving'):
    if travel_mode not in MODE_LABELS:
        return {'success': False, 'error': 'Invalid travel mode.'}, 400
    max_dist_m = 6000 if travel_mode == 'walking' else 15000
    if period not in ('auto','day','night') or not all(len(p)==2 and all(math.isfinite(v) for v in p) and abs(p[0])<=90 and abs(p[1])<=180 for p in (start,end)) or not 0 < weighted.graph.distance(start,end) <= max_dist_m:
        return {'success':False,'error':f'Offline research ({travel_mode}) requires distinct valid endpoints within {max_dist_m // 1000} km.'},400
    if not all(in_chennai(*p) for p in (start,end)):
        return {'success':False,'error':'Offline research coverage is Chennai region only.'},400
    if not _busy.acquire(blocking=False):
        return {'success':False,'error':'Offline research engine is busy. Try again.'},429
    try:
        if travel_mode == 'driving':
            out=weighted.run(start,end,period,diverse=True,include_routes=True)
        else:
            out=weighted.run(start,end,period,diverse=True,include_routes=True,travel_mode=travel_mode)
        details={d['route_id']:d for d in out['route_details']}
        routes=[]
        mode_tag = {'driving': 'car', 'walking': 'walking', 'cycling': 'cycling'}[travel_mode]
        for i,r in enumerate(out['routes']):
            pts=r['waypoints']; d=details[r['route_id']]
            if not 2<=len(pts)<=50000 or not all(len(p)==2 and all(math.isfinite(v) for v in p) and abs(p[0])<=90 and abs(p[1])<=180 for p in pts):
                raise ValueError('Invalid research geometry')
            routes.append(dict(
                r,
                name=f'Offline V3 {mode_tag} route {i+1}',
                type='ROAD',
                routing_engine='offline_research',
                is_safest=False,
                tag='RESEARCH ONLY',
                risk_score=None,
                safety_score=None,
                risk_level='UNKNOWN',
                hazards_avoided=None,
                safety_highlights=[],
                higher_mapped_evidence=False,
                travel_mode=MODE_LABELS[travel_mode],
                path_description='Experimental offline research path; assumed speeds, not for navigation.',
                distance_km=round(r['distance_km'],3),
                duration_minutes=round(r['duration_minutes'],3),
                shared_length_with_fastest_pct=d['shared_length_with_fastest_pct'],
                mode_breakdown=d.get('mode_breakdown'),
                infrastructure=assess_route(pts,r['distance_km']),
                line_style={'color':COLORS[i%len(COLORS)],'weight':5,'opacity':.85,'dashArray':'7, 5'},
            ))
        if not routes: raise ValueError('No research paths')
        comp = out['comparison']
        preferred = comp.get('infrastructure_preferred_route_id') if comp.get('status') == 'compared' else None
        return {
            'success':True,
            'origin':start,
            'destination':end,
            'routes':routes,
            'routing_engine':'offline_research',
            'travel_mode':travel_mode,
            'risk_status':'data_insufficient',
            'recommended_route_id':None,
            'infrastructure_preferred_route_id':preferred,
            'comparison_v2':comp,
            'research_context':{
                'origin_snap_m':out['origin_snap_m'],
                'destination_snap_m':out['destination_snap_m'],
                'grid_limited':out['grid_warning'] is not None,
                'travel_mode':travel_mode,
                'interpretation':weighted.DISCLAIMER,
            },
        },200
    except (ValueError,OSError,sqlite3.Error,KeyError,TypeError,OverflowError):
        logging.getLogger(__name__).exception("Offline research request failed")
        if not weighted.graph.DB.is_file():
            return {'success':False,'error':'Offline road_network.db is missing. Run "python -m scripts.install_datasets" to install processed geographical databases.'},503
        return {'success':False,'error':'Offline research route unavailable for these endpoints or data. No substitute route generated.'},503
    finally:
        _busy.release()
