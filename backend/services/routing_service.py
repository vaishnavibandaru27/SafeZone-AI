"""Road network routing. No safety ranking without independently validated evidence."""
import json
import math
from urllib.request import Request, urlopen
from backend.config import Config
from backend.services.infrastructure_service import distance_km as haversine_distance_km, coordinates


def fetch_json(url):
    if not url.startswith('https://'):
        raise ValueError('Provider requires HTTPS')
    with urlopen(Request(url, headers={'User-Agent': Config.PROVIDER_USER_AGENT}), timeout=12) as response:
        raw = response.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError('Provider response too large')
    return json.loads(raw)


def get_nearest_safe_havens(user_lat, user_lng, limit=5):
    # Original hardcoded directory was not verified. Never imply opening hours or safety.
    return []


def calculate_safe_routes(start_coord, end_coord):
    try:
        start_coord = coordinates(*start_coord)
        end_coord = coordinates(*end_coord)
    except (TypeError, ValueError, OverflowError):
        return {'success': False, 'error': 'Invalid start or destination coordinates.'}
    if not Config.ROUTING_URL:
        return {'success': False, 'error': 'Road routing provider is not configured.'}
    if haversine_distance_km(*start_coord, *end_coord) > 100:
        return {'success': False, 'error': 'Route exceeds the 100 km service limit.'}
    if start_coord == end_coord:
        return {'success': False, 'error': 'Choose different start and destination points.'}
    coords = ';'.join(f'{lon:.6f},{lat:.6f}' for lat, lon in (start_coord, end_coord))
    try:
        result = fetch_json(f'{Config.ROUTING_URL.rstrip("/")}/{coords}?alternatives=true&overview=full&geometries=geojson&steps=false&radiuses=500;500')
        if result.get('code') != 'Ok':
            raise ValueError('No route')
        routes = []
        seen = set()
        for route in result.get('routes', [])[:3]:
            try:
                raw = route['geometry']['coordinates']
                if not 2 <= len(raw) <= 50000:
                    continue
                pts = [list(coordinates(lat, lon)) for lon, lat in raw]
                distance, duration = float(route['distance']), float(route['duration'])
                if not all(math.isfinite(x) and x > 0 for x in (distance, duration)):
                    continue
                # Provider already limits snapping to 500 m. Reject inconsistent geometry.
                if any(haversine_distance_km(*a, *b) > .51 for a, b in
                       ((start_coord, pts[0]), (end_coord, pts[-1]))):
                    continue
                signature = tuple((round(lat, 6), round(lon, 6)) for lat, lon in pts)
                if len(set(signature)) < 2 or signature in seen:
                    continue
                seen.add(signature)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                continue
            i = len(routes)
            routes.append({'route_id': f'route_{i}', 'name': f'Road route {i+1}', 'type': 'ROAD', 'is_safest': False, 'tag': 'RISK UNKNOWN', 'path_description': 'Road-network route; not a verified safe route.', 'distance_km': round(distance/1000, 2), 'duration_minutes': round(duration/60, 1), 'travel_mode': Config.ROUTING_MODE, 'risk_score': None, 'safety_score': None, 'risk_level': 'UNKNOWN', 'hazards_avoided': None, 'safety_highlights': ['Insufficient validated incident data to compare safety.'], 'waypoints': pts, 'line_style': {'color': ['#2563eb','#7c3aed','#64748b'][i], 'weight': 5, 'opacity': .85}})
        if not routes:
            raise ValueError('No routes')
        return {'success': True, 'origin': start_coord, 'destination': end_coord, 'routes': routes, 'risk_status': 'data_insufficient', 'recommended_route_id': None}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {'success': False, 'error': 'Road routing is unavailable or no connected route was found. No simulated route was generated.'}
