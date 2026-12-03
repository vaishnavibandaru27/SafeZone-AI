"""Active demonstration region; extracted datasets are not modified.

CHENNAI_BOUNDS defines the broad Chennai study-region extraction rectangle
(12.75–13.35 N, 79.95–80.40 E), which is distinct from official Greater
Chennai Corporation municipal boundaries.
"""
import math

CHENNAI_BOUNDS = (12.75, 13.35, 79.95, 80.4)
CHENNAI_COVERAGE_DESCRIPTION = (
    "Chennai study region (12.75–13.35 N, 79.95–80.40 E extraction rectangle; "
    "not official municipal boundaries)"
)


def in_chennai(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
        s, n, w, e = CHENNAI_BOUNDS
        return math.isfinite(lat) and math.isfinite(lon) and s <= lat <= n and w <= lon <= e
    except (ValueError, TypeError, OverflowError):
        return False


def chennai_locations(locations):
    return [loc for loc in locations if isinstance(loc, dict) and in_chennai(loc.get('latitude'), loc.get('longitude'))]
