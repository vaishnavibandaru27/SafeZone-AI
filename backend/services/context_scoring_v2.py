"""Experimental proximity-weighted mapped support, not predicted personal safety.
No new dependencies. All distances are approximate straight-line distances.
"""
from math import isfinite
from backend.services.population_service import proxy
from backend.services.illumination_service import proxy as illumination_proxy

VERSION = '2.2-experimental'
WEIGHTS = {
    'day': dict(lighting=10, activity=25, settlement=10, emergency=15, transport=15, pedestrian=25),
    'night': dict(lighting=30, activity=25, settlement=5, emergency=15, transport=10, pedestrian=15),
}
ACTIVITY = {'shops', 'food', 'marketplace', 'bank', 'atm', 'fuel', 'pharmacies'}
GROUPS = {
    'lighting': {'road_lit_yes', 'street_lamps'},
    'activity': ACTIVITY,
    'settlement': {'residential_buildings', 'commercial_buildings'},
    'emergency': {'police_stations', 'hospitals', 'clinics', 'fire_stations'},
    'transport': {'bus_stops', 'railway_stations'},
    'pedestrian': {'sidewalk_evidence', 'crossings', 'pedestrian_way'},
}
NEGATIVE = {'lighting': 'road_lit_no', 'pedestrian': 'sidewalk_no'}


def strength(distance, radius):
    """Heuristic linear decay: 1 at the feature, 0.2 at the search boundary."""
    if not isfinite(distance) or not 0 <= distance <= radius or radius <= 0:
        return 0.0
    return 1 - 0.8 * distance / radius


def assess_sample(nearest, scheduled, radii, period, unknown_hours=None, closed_hours=None, population=None, illumination=None):
    """Nearest distances by category; schedules are map tags, not live status.
    Negative tags describe nearby mapped features, not necessarily the routed road.
    """
    unknown_hours = unknown_hours or {}
    closed_hours = closed_hours or {}
    values, states = {}, {}
    for key, cats in GROUPS.items():
        positive = {c: nearest[c] for c in cats if c in nearest}
        candidates = positive
        if key == 'activity':
            # Unknown-hours establishments are weak daytime context only.
            candidates = {c: scheduled[c] for c in cats if c in scheduled}
            value = max((strength(d, radii[c]) for c, d in candidates.items()), default=0.0)
            if period == 'day':
                value = max(value, max((0.4 * strength(d, radii[c]) for c, d in unknown_hours.items()), default=0.0))
            states[key] = ('scheduled_open_tag' if candidates else
                           'daytime_establishment_proxy' if value else
                           'schedule_unknown' if unknown_hours else
                           'scheduled_closed_tag' if closed_hours else 'unmapped')
        else:
            value = max((strength(d, radii[c]) for c, d in candidates.items()), default=0.0)
            negative = NEGATIVE.get(key) in nearest
            if negative:
                # Spatial proximity alone cannot resolve conflicting parallel-road tags.
                states[key] = 'mixed_nearby_tags' if positive else 'negative_tag_nearby'
                value = 0.0
            else:
                states[key] = 'positive_mapped' if value else 'unmapped'
        values[key] = value
    # Never sum building and population evidence; preserve stronger mapped evidence.
    pop_strength = proxy(population)
    if pop_strength > values['settlement']:
        values['settlement'] = pop_strength
        states['settlement'] = 'population_proxy'
    # Area radiance cannot override an explicitly negative nearby road tag.
    light = illumination_proxy(illumination) if period == 'night' and 'road_lit_no' not in nearest else 0.0
    if light > values['lighting']:
        values['lighting'] = light
        states['lighting'] = 'satellite_area_proxy'
    score = sum(WEIGHTS[period][k] * v for k, v in values.items())
    return {'support_index': score, 'strengths': values, 'states': states,
            'positive_dimensions': sum(v > 0 for v in values.values())}


def summarize(segments, period, point_only=False):
    """Summarize (length, assessment) pairs; no inference from missing map records."""
    if not segments:
        return {'version': VERSION, 'status': 'unavailable', 'index': None, 'infrastructure_deficit': None}
    total = sum(length for length, _ in segments)
    weights = WEIGHTS[period]
    weighted = lambda key: sum(length * a['strengths'][key] for length, a in segments) / total
    support = {k: round(100 * weighted(k), 1) for k in weights}
    presence = {k: 100 * sum(length for length, a in segments if a['strengths'][k] > 0) / total for k in weights}
    coverage = 100 * sum(length for length, a in segments if a['positive_dimensions'] > 0) / total
    breadth = sum(v >= 20 for v in presence.values())
    mean = sum(length * a['support_index'] for length, a in segments) / total
    # Length-weighted tenth percentile: low-support tail, NOT the probability of harm.
    cumulative = 0
    p10 = 0.0
    for length, a in sorted(segments, key=lambda item: item[1]['support_index']):
        cumulative += length
        if cumulative >= total * .1:
            p10 = a['support_index']
            break
    gap = longest = 0.0
    for length, a in segments:
        gap = gap + length if a['positive_dimensions'] < 2 else 0.0
        longest = max(longest, gap)
    # Gate numerical comparisons; no positive-only renormalization.
    enough = coverage >= 60 and breadth >= 3
    index = round(mean, 1) if enough else None
    return {'version': VERSION, 'status': 'mapped_evidence' if enough else 'limited_evidence',
            'index': index, 'infrastructure_deficit': round(100-index, 1) if index is not None else None,
            'weights': dict(weights), 'dimension_strength_pct': support,
            'dimension_presence_pct': {k: round(v, 1) for k,v in presence.items()},
            'positive_indicator_coverage_pct': round(coverage, 1), 'dimensions_detected': breadth,
            'low_tail_support_index': round(p10, 1) if enough and not point_only else None,
            'longest_sparse_support_m': None if point_only else round(longest),
            'crime_risk': None,
            'interpretation': 'Experimental proximity-weighted mapped support and capped residential population and annual area radiance proxies; not crime probability, actual footfall or verified safety.'}
