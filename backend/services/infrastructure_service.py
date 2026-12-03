"""On-demand mapped public facilities; not a crime or safety prediction."""
import json
import math
import os
import sqlite3
from pathlib import Path
import time
from collections import OrderedDict
from datetime import datetime, timezone
from threading import Lock
from urllib.parse import urlencode
from urllib.request import Request, urlopen

RADIUS_KM = 3.0
TYPES = {'police': 'Police station', 'hospital': 'Hospital',
         'clinic': 'Clinic', 'fire_station': 'Fire station'}
_cache = OrderedDict()
_lock = Lock()
_last_request = -float('inf')


def distance_km(lat, lon, other_lat, other_lon):
    a, b = map(math.radians, (lat, other_lat))
    dlat, dlon = b-a, math.radians(other_lon-lon)
    h = math.sin(dlat/2)**2 + math.cos(a)*math.cos(b)*math.sin(dlon/2)**2
    return 6371.0 * 2 * math.asin(math.sqrt(max(0, min(1, h))))


def coordinates(lat, lon):
    if isinstance(lat, bool) or isinstance(lon, bool):
        raise ValueError('Invalid coordinates')
    lat, lon = float(lat), float(lon)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('Invalid coordinates')
    return lat, lon


def fetch_elements(lat, lon):
    url = os.getenv('OVERPASS_URL', '').strip()
    if not url.startswith('https://'):
        raise RuntimeError('Facility provider is not configured.')
    # The rounded search centre is sent externally, not the original GPS fix.
    query = (f'[out:json][timeout:15];nwr["amenity"~"^(police|hospital|clinic|fire_station)$"]'
             f'(around:3200,{lat:.3f},{lon:.3f});out center;')
    req = Request(url, data=urlencode({'data': query}).encode(), headers={
        'User-Agent': os.getenv('PROVIDER_USER_AGENT', 'WomenSafetyResearch/1.0'),
        'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'})
    with urlopen(req, timeout=22) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError('Facility response too large')
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('remark') or not isinstance(data.get('elements'), list):
        raise ValueError('Incomplete facility response')
    return data['elements'], datetime.now(timezone.utc).isoformat(), data.get('osm3s', {}).get('timestamp_osm_base')


def parse_elements(elements, lat, lon):
    result, seen = [], set()
    for item in elements:
        try:
            tags = item['tags']
            kind = tags.get('amenity')
            if kind not in TYPES or item['type'] not in ('node', 'way', 'relation'):
                continue
            identity = (item['type'], int(item['id']))
            if identity in seen:
                continue
            point = item if item['type'] == 'node' else item['center']
            y, x = coordinates(point['lat'], point['lon'])
            dist = distance_km(lat, lon, y, x)
            if dist > RADIUS_KM:
                continue
            name = str(tags.get('name:en') or tags.get('name') or f'Unnamed {TYPES[kind].lower()}')[:200]
            result.append({'osm_id': f'{identity[0]}/{identity[1]}', 'name': name,
                           'type': TYPES[kind], 'latitude': y, 'longitude': x,
                           'distance_km': round(dist, 2), 'distance_kind': 'straight_line',
                           'opening_hours': str(tags.get('opening_hours') or '')[:200] or None})
            seen.add(identity)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue
    return sorted(result, key=lambda item: item['distance_km'])


def nearby_facilities_online(lat, lon):
    global _last_request
    lat, lon = coordinates(lat, lon)
    key = (round(lat, 3), round(lon, 3))
    # One upstream query at a time, bounded cache, no persistent location storage.
    with _lock:
        now = time.monotonic()
        entry = _cache.get(key)
        if entry and now-entry[0] < 900:
            _, payload = entry
            _cache.move_to_end(key)
        else:
            if now-_last_request < 10:
                raise RuntimeError('Facility provider is busy. Try again shortly.')
            _last_request = now
            payload = fetch_elements(*key)
            _cache[key] = (time.monotonic(), payload)
            _cache.move_to_end(key)
            while len(_cache) > 64:
                _cache.popitem(last=False)
    elements, fetched_at, source_timestamp = payload
    facilities = parse_elements(elements, lat, lon)
    counts = {kind: sum(f['type'] == kind for f in facilities) for kind in TYPES.values()}
    # Preserve category diversity: up to five nearest per category.
    shown = [f for kind in TYPES.values() for f in [p for p in facilities if p['type'] == kind][:5]]
    shown.sort(key=lambda f: f['distance_km'])
    return {'success': True, 'facilities': shown, 'counts': counts, 'radius_km': RADIUS_KM,
            'source': 'OpenStreetMap contributors', 'fetched_at': fetched_at,
            'source_timestamp': source_timestamp, 'risk_score': None, 'risk_status': 'data_insufficient'}


# Local snapshot is the default. No external location sharing for this lookup.
DB_PATH = Path(__file__).resolve().parents[2] / "datasets/infrastructure/processed/infrastructure.db"
LOCAL_TYPES = {"police_stations": "Police station", "hospitals": "Hospital",
               "clinics": "Clinic", "fire_stations": "Fire station"}


def validate_radius(radius_km):
    if isinstance(radius_km, bool) or not isinstance(radius_km, (int, float)) or radius_km not in (3, 5, 10, 20):
        raise ValueError('Search radius must be 3, 5, 10 or 20 km.')
    return radius_km


def nearby_facilities(lat, lon, radius_km=10):
    radius_km = validate_radius(radius_km)
    lat, lon = coordinates(lat, lon)
    if not DB_PATH.is_file():
        raise RuntimeError("Offline infrastructure database is missing. Run 'python -m scripts.install_datasets' to install processed geographical databases.")
    # Bounding box followed by exact spherical distance. Handle polar and
    # antimeridian cases without dropping candidates.
    angular = radius_km / 6371.0
    delta_lat = math.degrees(angular)
    low, high = max(-90, lat-delta_lat), min(90, lat+delta_lat)
    if low <= -90 or high >= 90:
        delta_lon = 180.0
    else:
        delta_lon = math.degrees(math.asin(min(1.0, math.sin(angular)/math.cos(math.radians(lat)))))
    results = []
    try:
        from contextlib import closing
        with closing(sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            metadata = dict(conn.execute("SELECT key, value FROM metadata"))
            for category, label in LOCAL_TYPES.items():
                rows = conn.execute("""SELECT osm_id, osm_type, name, latitude, longitude, opening_hours
                    FROM infrastructure WHERE category = ? AND latitude BETWEEN ? AND ?""",
                    (category, low, high))
                for row in rows:
                    y, x = coordinates(row["latitude"], row["longitude"])
                    if abs((x-lon+180)%360-180) > delta_lon:
                        continue
                    dist = distance_km(lat, lon, y, x)
                    if dist > radius_km:
                        continue
                    results.append((dist, {"osm_id": f'{row["osm_type"]}/{row["osm_id"]}',
                        "name": (row["name"] or f"Unnamed {label.lower()}")[:200],
                        "type": label, "latitude": y, "longitude": x,
                        "distance_km": round(dist, 2), "distance_kind": "straight_line",
                        "opening_hours": (row["opening_hours"] or "")[:200] or None}))
    except (sqlite3.Error, OSError, ValueError, TypeError):
        raise RuntimeError("Offline infrastructure data could not be read.") from None
    results.sort(key=lambda item: item[0])
    counts = {label: sum(f["type"] == label for _, f in results) for label in LOCAL_TYPES.values()}
    selected = [item for label in LOCAL_TYPES.values() for item in [p for p in results if p[1]["type"] == label][:5]]
    selected.sort(key=lambda item: item[0])
    return {"success": True, "facilities": [f for _, f in selected], "counts": counts,
            "radius_km": radius_km, "source": "OpenStreetMap contributors / Geofabrik (offline)",
            "source_timestamp": None, "source_file": metadata.get("source_file", "Unknown"),
            "fetched_at": None, "risk_score": None, "risk_status": "data_insufficient"}
