"""
Feature Engineering module for Geospatial and Temporal Risk Assessment.
Calculates spatial density, incident severities, temporal indicators, and proximity metrics.
"""
import math
import numpy as np
import pandas as pd
from datetime import datetime

def haversine_distance_km(lat1, lon1, lat2, lon2):
    """
    Computes great-circle distance between two points on Earth in kilometers.
    Supports scalar floats or numpy arrays.
    """
    R = 6371.0  # Earth radius in km
    dlat = np.radians(lat2 - lat1)
    dlon = np.radians(lon2 - lon1)
    a = (np.sin(dlat / 2.0) ** 2 +
         np.cos(np.radians(lat1)) * np.cos(np.radians(lat2)) *
         np.sin(dlon / 2.0) ** 2)
    a = np.clip(a, 0.0, 1.0)
    c = 2.0 * np.arctan2(np.sqrt(a), np.sqrt(1.0 - a))
    return R * c

def extract_temporal_features(dt=None):
    """
    Extracts time-of-day, day-of-week, and night indicator features.
    """
    if dt is None:
        dt = datetime.now()
    elif isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        except Exception:
            dt = datetime.now()

    hour = dt.hour
    day_of_week = dt.weekday()  # 0: Monday, 6: Sunday
    # Night time: 20:00 (8 PM) to 05:59 (6 AM)
    is_night = 1 if (hour >= 20 or hour < 6) else 0
    is_weekend = 1 if day_of_week in (4, 5, 6) else 0  # Fri/Sat/Sun late hours have higher vulnerability

    return {
        "hour_of_day": hour,
        "day_of_week": day_of_week,
        "is_night": is_night,
        "is_weekend": is_weekend
    }

FEATURE_COLUMNS = [
    "nearby_incident_count",
    "incident_density",
    "avg_severity",
    "high_severity_count",
    "immediate_proximity_1km_count",
    "min_distance_km",
    "recent_incident_count",
    "hour_of_day",
    "day_of_week",
    "is_night",
    "is_weekend"
]

def compute_spatiotemporal_features(target_lat, target_lng, target_dt, incidents_df, radius_km=5.0):
    """
    Computes ML features for a target location and time given the historical incidents DataFrame.
    """
    temporal = extract_temporal_features(target_dt)
    
    if incidents_df.empty:
        return {
            "nearby_incident_count": 0,
            "incident_density": 0.0,
            "avg_severity": 1.0,
            "high_severity_count": 0,
            "immediate_proximity_1km_count": 0,
            "min_distance_km": radius_km,
            "recent_incident_count": 0,
            **temporal
        }

    # Vectorized distance calculation
    lats = incidents_df["latitude"].values
    lngs = incidents_df["longitude"].values
    dists = haversine_distance_km(target_lat, target_lng, lats, lngs)

    # Filter incidents within the configurable search radius
    mask_in_radius = dists <= radius_km
    nearby_dists = dists[mask_in_radius]
    nearby_df = incidents_df[mask_in_radius]

    nearby_count = len(nearby_df)
    area_sq_km = math.pi * (radius_km ** 2)
    density = nearby_count / area_sq_km if area_sq_km > 0 else 0.0

    if nearby_count > 0:
        avg_severity = float(nearby_df["severity"].mean())
        high_severity_count = int((nearby_df["severity"] >= 3).sum())
        min_dist = float(np.min(nearby_dists))
        prox_1km = int((nearby_dists <= 1.0).sum())
    else:
        avg_severity = 1.0
        high_severity_count = 0
        min_dist = float(radius_km)
        prox_1km = 0

    # Recent incident count (e.g. within past 90 days of target_dt if dates exist)
    recent_count = 0
    if nearby_count > 0 and "date" in nearby_df.columns:
        try:
            target_date = target_dt.date() if hasattr(target_dt, 'date') else datetime.now().date()
            dates = pd.to_datetime(nearby_df["date"]).dt.date
            day_diffs = (target_date - dates).apply(lambda d: d.days if hasattr(d, 'days') else -1)
            recent_count = int(((day_diffs >= 0) & (day_diffs <= 90)).sum())
        except Exception:
            recent_count = 0

    features = {
        "nearby_incident_count": nearby_count,
        "incident_density": round(density, 4),
        "avg_severity": round(avg_severity, 2),
        "high_severity_count": high_severity_count,
        "immediate_proximity_1km_count": prox_1km,
        "min_distance_km": round(min_dist, 3),
        "recent_incident_count": recent_count,
        **temporal
    }

    return features
