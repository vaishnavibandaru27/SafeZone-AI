"""Compare actual provider candidates by experimental mapped-support criteria.
No crime probability, safety guarantee, or custom route generation.
"""
import argparse
import json
import math
from datetime import datetime
from backend.services import route_context as rc

MAX_EXTRA_TIME = .25
MIN_ADVANTAGE = 5.0
MAX_COVERAGE_DIFFERENCE = 15.0


def number(value, low=0, high=math.inf):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and low <= value <= high)


def compare(routes):
    """Rank only comparable assessments from the same snapshot and scenario.
    Each input route has context_assessment (the unchanged Phase 1 response).
    Returns a separate research result, never sets is_safest or risk_score.
    """
    out = {'status': 'not_comparable', 'reason': None,
           'fastest_route_id': None, 'infrastructure_preferred_route_id': None,
           'balanced_route_id': None, 'candidates': [],
           'interpretation': 'Experimental comparison of mapped support, not actual safety.'}
    if not routes:
        return dict(out, reason='no_routes')
    ids = [r.get('route_id') for r in routes]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        return dict(out, reason='invalid_route_ids')
    if any(not number(r.get('duration_minutes'), .01) or not number(r.get('distance_km'), .001) for r in routes):
        return dict(out, reason='invalid_travel_metrics')
    fastest = min(routes, key=lambda r:r['duration_minutes'])
    out['fastest_route_id'] = fastest['route_id']
    times = fastest['duration_minutes']
    assessments = [r.get('context_assessment') or {} for r in routes]
    signatures = [(a.get('source_file'), a.get('period'), a.get('scenario_time_ist'),
                   (a.get('context_v2') or {}).get('version')) for a in assessments]
    coverage = []
    population = [(a.get('context_v2') or {}).get('population_context') or {} for a in assessments]
    for r, a in zip(routes, assessments):
        v = a.get('context_v2') or {}
        mean, tail, cov, gap = (v.get(k) for k in ('index', 'low_tail_support_index', 'positive_indicator_coverage_pct', 'longest_sparse_support_m'))
        # The assessed geometry length is approximated by the sum of sample intervals.
        lengths = [s.get('v2_segment_length_m') for s in a.get('samples', [])]
        length = sum(lengths) if lengths and all(number(x, .001) for x in lengths) else 0
        extra = r['duration_minutes']/times - 1
        item = {'route_id': r['route_id'], 'distance_km':r['distance_km'],
                'duration_minutes':r['duration_minutes'], 'v2_status':v.get('status'),
                'support_index':mean, 'infrastructure_deficit':v.get('infrastructure_deficit'),
                'low_tail_support_index':tail, 'longest_sparse_support_m':gap,
                'positive_indicator_coverage_pct':cov, 'extra_time_pct':round(extra*100,1),
                'within_detour_limit':extra <= MAX_EXTRA_TIME + 1e-9,
                'infrastructure_utility':None, 'balanced_utility':None}
        valid = (v.get('status')=='mapped_evidence' and number(mean,0,100) and number(tail,0,100)
                 and number(cov,60,100) and number(gap,0) and length>0 and gap<=length+1
                 and number(v.get('dimensions_detected'),3,6))
        if valid:
            # Conservative, explicit research preferences: mean and low-support tail,
            # minus a penalty for continuous sparse support. Travel is separate.
            utility = .65*mean + .35*tail - 10*min(1,gap/length)
            item['infrastructure_utility'] = round(utility,2)
            item['balanced_utility'] = round(utility-20*extra,2)
            coverage.append(cov)
        out['candidates'].append(item)
    if len(routes)<2:
        return dict(out, status='single_route', reason='no_alternative_returned')
    if len(coverage)!=len(routes):
        return dict(out, reason='some_routes_have_limited_evidence')
    if any(not all(sig) for sig in signatures) or len(set(signatures))!=1:
        return dict(out, reason='different_snapshot_or_scenario')
    if max(coverage)-min(coverage)>MAX_COVERAGE_DIFFERENCE:
        return dict(out, reason='different_positive_indicator_coverage')
    if any(population):
        sources = {p.get('source_file') for p in population}
        pop_coverage = [p.get('proxy_eligible_coverage_pct') for p in population]
        if len(sources)!=1 or any(not number(c,0,100) for c in pop_coverage) or max(pop_coverage)-min(pop_coverage)>MAX_COVERAGE_DIFFERENCE:
            return dict(out,reason='different_population_coverage')
    illumination = [(a.get('context_v2') or {}).get('illumination_context') or {} for a in assessments]
    if signatures[0][1]=='night' and any(illumination):
        sources = {(p.get('source_file'),p.get('coverage_source')) for p in illumination}
        light_coverage = [p.get('proxy_eligible_coverage_pct') for p in illumination]
        if len(sources)!=1 or any(not number(c,0,100) for c in light_coverage) or max(light_coverage)-min(light_coverage)>MAX_COVERAGE_DIFFERENCE:
            return dict(out,reason='different_illumination_coverage')
    eligible = [c for c in out['candidates'] if c['within_detour_limit']]
    if len(eligible)<2:
        return dict(out, reason='no_alternative_within_25_percent_extra_time')
    for metric,key in [('infrastructure_utility','infrastructure_preferred_route_id'),('balanced_utility','balanced_route_id')]:
        ranked=sorted(eligible,key=lambda c:c[metric],reverse=True)
        if ranked[0][metric]-ranked[1][metric]>=MIN_ADVANTAGE:
            out[key]=ranked[0]['route_id']
    if not (out['infrastructure_preferred_route_id'] or out['balanced_route_id']):
        return dict(out,status='no_clear_preference',reason='utility_difference_below_5_points')
    return dict(out,status='compared',reason=None)


def evaluate_candidates(routes, period='auto', now=None):
    """Use one fixed evaluation time for all returned road geometries."""
    now=now or datetime.now(rc.IST)
    enriched=[dict(r,context_assessment=rc.evaluate(r['waypoints'],period,now)) for r in routes]
    return compare(enriched)


def main():
    from backend.services.routing_service import calculate_safe_routes
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('start_lat','start_lon','end_lat','end_lon'):
        p.add_argument(name,type=float)
    p.add_argument('--period',choices=('auto','day','night'),default='auto')
    args=p.parse_args()
    result=calculate_safe_routes((args.start_lat,args.start_lon),(args.end_lat,args.end_lon))
    if not result.get('success'):
        print(json.dumps(result,indent=2));return 1
    print(json.dumps(evaluate_candidates(result['routes'],args.period),indent=2,allow_nan=False));return 0


if __name__=='__main__':
    raise SystemExit(main())
