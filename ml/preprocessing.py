"""
Data Preprocessing and Dataset Preparation for Machine Learning.
Cleans raw incident records, validates geospatial boundaries, and prepares
spatiotemporal training samples.
"""
import os
import random
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from ml.feature_engineering import compute_spatiotemporal_features, FEATURE_COLUMNS

def clean_incident_data(csv_path):
    """
    Loads raw incident data, handles missing values, cleans coordinates,
    validates ranges, and normalizes types.
    """
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Incident dataset not found at {csv_path}")

    df = pd.read_csv(csv_path)

    # 1. Drop missing or invalid coordinates
    df = df.dropna(subset=["latitude", "longitude", "severity"])
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df["severity"] = pd.to_numeric(df["severity"], errors="coerce")
    df = df.dropna(subset=["latitude", "longitude", "severity"])
    df = df[df["severity"] % 1 == 0]
    df["severity"] = df["severity"].astype(int)

    # Filter realistic global coordinates
    df = df[(df["latitude"] >= -90.0) & (df["latitude"] <= 90.0)]
    df = df[(df["longitude"] >= -180.0) & (df["longitude"] <= 180.0)]
    df = df[(df["severity"] >= 1) & (df["severity"] <= 4)]

    # 2. Fill missing text columns
    if "description" not in df.columns:
        df["description"] = "No description provided."
    else:
        df["description"] = df["description"].fillna("No description provided.")

    if "source" not in df.columns:
        df["source"] = "Public Dataset"
    else:
        df["source"] = df["source"].fillna("Public Dataset")

    # 3. Standardize dates and times
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df = df.dropna(subset=["date"])

    # Remove duplicates
    df = df.drop_duplicates(subset=["latitude", "longitude", "date", "time", "incident_type"])

    return df

def generate_training_dataset(incidents_df, num_samples=1800, random_seed=42):
    """
    Generates balanced spatiotemporal training instances from historical data.
    Samples locations near known clusters and control points, across varied hours.
    Label 1 = Elevated potential safety risk, Label 0 = Normal / low risk.
    """
    random.seed(random_seed)
    np.random.seed(random_seed)

    min_lat, max_lat = incidents_df["latitude"].min(), incidents_df["latitude"].max()
    min_lng, max_lng = incidents_df["longitude"].min(), incidents_df["longitude"].max()

    rows = []
    base_date = datetime(2026, 3, 15)

    # 1. Positive and elevated risk samples: sampled near incidents and high-density zones, especially evening/night
    incident_coords = incidents_df[["latitude", "longitude", "severity"]].values

    for _ in range(num_samples // 2):
        # Pick an incident point and jitter slightly
        idx = random.randint(0, len(incident_coords) - 1)
        base_lat, base_lng, base_sev = incident_coords[idx]
        
        # Jitter within 0.1km to 2.5km
        lat = base_lat + np.random.normal(0, 0.012)
        lng = base_lng + np.random.normal(0, 0.012)
        
        # Bias time towards evening / late hours
        hour = random.choices(
            population=list(range(24)),
            weights=[3, 2, 2, 1, 1, 1, 2, 3, 4, 4, 4, 4, 5, 5, 6, 6, 8, 9, 12, 14, 15, 15, 14, 10]
        )[0]
        dt = base_date + timedelta(hours=hour, minutes=random.randint(0, 59))
        
        feats = compute_spatiotemporal_features(lat, lng, dt, incidents_df, radius_km=5.0)

        # Ground truth formulation based on ground truth spatial-temporal vulnerability:
        # High count of incidents, high severity nearby, night time, close proximity
        risk_metric = (
            (feats["nearby_incident_count"] * 1.5) +
            (feats["high_severity_count"] * 3.0) +
            (feats["immediate_proximity_1km_count"] * 4.0) +
            (feats["is_night"] * 8.0) +
            (feats["avg_severity"] * 4.0) -
            (feats["min_distance_km"] * 2.0)
        )
        label = 1 if risk_metric >= 22.0 else 0
        rows.append({**feats, "target_risk_class": label})

    # 2. Control / safe samples: sampled further away or during safe daylight hours
    for _ in range(num_samples // 2):
        if random.random() < 0.6:
            # Random coordinate in wider region (often low density)
            lat = random.uniform(min_lat - 0.05, max_lat + 0.05)
            lng = random.uniform(min_lng - 0.05, max_lng + 0.05)
        else:
            # Coordinate near perimeter during bright morning hours
            idx = random.randint(0, len(incident_coords) - 1)
            lat = incident_coords[idx][0] + np.random.normal(0, 0.035)
            lng = incident_coords[idx][1] + np.random.normal(0, 0.035)

        # Daytime hours
        hour = random.randint(7, 17)
        dt = base_date + timedelta(hours=hour, minutes=random.randint(0, 59))

        feats = compute_spatiotemporal_features(lat, lng, dt, incidents_df, radius_km=5.0)

        risk_metric = (
            (feats["nearby_incident_count"] * 1.5) +
            (feats["high_severity_count"] * 3.0) +
            (feats["immediate_proximity_1km_count"] * 4.0) +
            (feats["is_night"] * 8.0) +
            (feats["avg_severity"] * 4.0) -
            (feats["min_distance_km"] * 2.0)
        )
        label = 1 if risk_metric >= 22.0 else 0
        rows.append({**feats, "target_risk_class": label})

    dataset_df = pd.DataFrame(rows)
    return dataset_df
