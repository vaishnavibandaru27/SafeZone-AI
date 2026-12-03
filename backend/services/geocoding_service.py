"""Optional configured geocoder; never use location names as coordinates."""
from functools import lru_cache
from threading import Lock
from time import monotonic
from urllib.parse import urlencode
from backend.config import Config
from backend.services.project_coverage import CHENNAI_BOUNDS
from backend.services.routing_service import fetch_json

_lock = Lock()
_last = -10.0

@lru_cache(maxsize=256)
def search_places(query):
    global _last
    if not Config.GEOCODING_URL:
        raise RuntimeError('Geocoding provider not configured')
    s, n, w, e = CHENNAI_BOUNDS
    with _lock:
        if monotonic() - _last < 1:
            raise RuntimeError('Geocoder busy; try again shortly')
        _last = monotonic()
        response = fetch_json(Config.GEOCODING_URL + '?' + urlencode({
            'q': query,
            'format': 'jsonv2',
            'limit': 5,
            'countrycodes': 'in',
            'viewbox': f'{w},{n},{e},{s}',
            'bounded': 1,
        }))
    results = []
    for item in response[:5]:
        lat, lng = float(item['lat']), float(item['lon'])
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            results.append({'latitude':lat,'longitude':lng,'name':str(item['display_name'])[:400]})
    return results
