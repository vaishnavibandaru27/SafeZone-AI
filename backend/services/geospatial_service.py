"""
Geospatial processing service.
Provides Haversine distance calculations, incident filtering within radius,
density computations, risk zones overlap, and pre-set demonstration locations.
"""
import math
from backend.config import Config
from backend.database import query_db

from backend.services.project_coverage import chennai_locations

DEMO_LOCATIONS = [
    {
        "id": "loc-chennai-central",
        "name": "Chennai Central / Park Town",
        "category": "Transit & Rail Interchange",
        "latitude": 13.0827,
        "longitude": 80.2707,
        "expected_risk": "REF",
        "description": "Major Chennai rail and metro transit hub (study-region origin reference)."
    },
    {
        "id": "loc-nungambakkam",
        "name": "Nungambakkam / Valluvar Kottam",
        "category": "Mixed Commercial & Institutional",
        "latitude": 13.06184,
        "longitude": 80.25449,
        "expected_risk": "REF",
        "description": "Central Chennai corridor with verified V2.2 nighttime context reference."
    },
    {
        "id": "loc-t-nagar",
        "name": "T. Nagar / Panagal Park",
        "category": "Dense Commercial District",
        "latitude": 13.0418,
        "longitude": 80.2341,
        "expected_risk": "REF",
        "description": "High-density retail and bus transit area in central Chennai."
    },
    {
        "id": "loc-guindy",
        "name": "Guindy Transit Interchange",
        "category": "Urban Arterial & Metro Hub",
        "latitude": 13.0067,
        "longitude": 80.2206,
        "expected_risk": "REF",
        "description": "Southern arterial junction connecting GST Road, Inner Ring Road and suburban rail."
    },
    {
        "id": "loc-adyar",
        "name": "Adyar / Gandhi Nagar",
        "category": "Residential & Educational Corridor",
        "latitude": 13.0012,
        "longitude": 80.2565,
        "expected_risk": "REF",
        "description": "Southern Chennai neighbourhood near Adyar bus depot and institutional campuses."
    },
    {
        "id": "loc-velachery",
        "name": "Velachery Vijayanagar Junction",
        "category": "Suburban Transit & Commercial",
        "latitude": 12.9756,
        "longitude": 80.2207,
        "expected_risk": "REF",
        "description": "Southern residential and MRTS corridor within the Chennai study area."
    }
]

def get_demo_locations():
    return chennai_locations(DEMO_LOCATIONS)

def get_all_incidents_df():
    """Compatibility helper for offline research only; no validated live incidents."""
    import pandas as pd
    return pd.DataFrame()


def find_nearby_incidents(user_lat, user_lng, radius_km=5.0, limit=100):
    # Do not serve synthetic incidents or private citizen reports. No ML dependency.
    return [], {"total_count": 0, "search_radius_km": radius_km,
                "incident_density": 0.0, "avg_severity": 0.0,
                "high_severity_count": 0, "nearest_incident_km": None,
                "type_breakdown": {}, "severity_breakdown": {1: 0, 2: 0, 3: 0, 4: 0}}


def get_risk_zones():
    return []
