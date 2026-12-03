"""
ML Inference Module.
Loads serialized model artifacts, extracts spatiotemporal features,
computes risk probability and calibrated 0-100 risk score, and maps to LOW / MEDIUM / HIGH.
"""
import os
import sys
import joblib
import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import Config
from ml.feature_engineering import compute_spatiotemporal_features, FEATURE_COLUMNS
from ml.preprocessing import clean_incident_data

_cached_model = None
_cached_scaler = None
_cached_incidents_df = None

def get_or_load_artifacts():
    global _cached_model, _cached_scaler, _cached_incidents_df
    if _cached_model is None and os.path.exists(Config.MODEL_PATH):
        _cached_model = joblib.load(Config.MODEL_PATH)
    if _cached_scaler is None and os.path.exists(Config.SCALER_PATH):
        _cached_scaler = joblib.load(Config.SCALER_PATH)
    if _cached_incidents_df is None and os.path.exists(Config.INCIDENTS_CSV_PATH):
        _cached_incidents_df = clean_incident_data(Config.INCIDENTS_CSV_PATH)
    return _cached_model, _cached_scaler, _cached_incidents_df

def reload_incident_cache(new_df=None):
    """Allows refreshing incident cache after new reports or sync."""
    global _cached_incidents_df
    if new_df is not None:
        _cached_incidents_df = new_df
    elif os.path.exists(Config.INCIDENTS_CSV_PATH):
        _cached_incidents_df = clean_incident_data(Config.INCIDENTS_CSV_PATH)

def estimate_safety_risk(latitude, longitude, target_dt=None, radius_km=5.0, incidents_df=None):
    """
    Main prediction function.
    Returns:
        dict containing:
        - risk_score: 0 to 100
        - risk_level: 'LOW' | 'MEDIUM' | 'HIGH'
        - probability: float 0.0 to 1.0
        - confidence: float 0.0 to 1.0
        - features: dict of calculated features
        - warning_message: str or None
        - recommendations: list of actionable safety guidance
    """
    model, scaler, default_incidents_df = get_or_load_artifacts()
    
    if incidents_df is None:
        incidents_df = default_incidents_df

    if target_dt is None:
        target_dt = datetime.now()
    elif isinstance(target_dt, str):
        try:
            target_dt = datetime.fromisoformat(target_dt.replace("Z", "+00:00"))
        except Exception:
            target_dt = datetime.now()

    # 1. Feature Engineering
    features = compute_spatiotemporal_features(
        latitude, longitude, target_dt, incidents_df, radius_km=radius_km
    )

    feat_vector = pd.DataFrame([[features[col] for col in FEATURE_COLUMNS]], columns=FEATURE_COLUMNS)

    # 2. Model Prediction
    raw_probability = 0.15
    if model is not None:
        try:
            # Check if model supports predict_proba
            if hasattr(model, "predict_proba"):
                probs = model.predict_proba(feat_vector)[0]
                # Probability of elevated risk class (index 1)
                raw_probability = float(probs[1]) if len(probs) > 1 else float(probs[0])
            else:
                pred = model.predict(feat_vector)[0]
                raw_probability = 0.85 if pred == 1 else 0.20
        except Exception:
            # Fallback if unscaled mismatch
            try:
                scaled_vector = scaler.transform(feat_vector)
                probs = model.predict_proba(scaled_vector)[0]
                raw_probability = float(probs[1]) if len(probs) > 1 else float(probs[0])
            except Exception:
                raw_probability = 0.35

    # 3. Fine-grained 0-100 Score Calibration
    # Incorporate localized immediate hazards, temporal risk, and density
    # to provide continuous smooth granularity across the 0-100 spectrum
    nearby_cnt = features["nearby_incident_count"]
    high_sev_cnt = features["high_severity_count"]
    density = features["incident_density"]
    prox_1km = features["immediate_proximity_1km_count"]
    is_night = features["is_night"]

    if nearby_cnt == 0:
        risk_score = 15 if is_night == 0 else 25
    elif nearby_cnt <= 2 and high_sev_cnt == 0:
        # Very low incident count in radius -> LOW
        base = 18.0 + (nearby_cnt * 5.0) + (is_night * 8.0)
        risk_score = int(round(np.clip(base, 15.0, 38.0)))
    elif nearby_cnt <= 15 and is_night == 0:
        # Moderate daytime activity -> MEDIUM
        base = 38.0 + (nearby_cnt * 1.4) + (high_sev_cnt * 2.0) + min(10.0, density * 4.0)
        risk_score = int(round(np.clip(base, 40.0, 68.0)))
    else:
        # Elevated density, high severity, or night presence -> HIGH
        base = 50.0 + (raw_probability * 25.0) + min(12.0, density * 6.0) + min(12.0, high_sev_cnt * 2.0) + (is_night * 8.0) + (prox_1km * 1.5)
        risk_score = int(round(np.clip(base, 70.0, 96.0)))

    # 4. Map to LOW / MEDIUM / HIGH using Config thresholds
    if risk_score < Config.RISK_THRESHOLD_LOW:
        risk_level = "LOW"
        warning_message = None
        recommendations = [
            "Current vicinity has a historically low incident density.",
            "Normal safety awareness is recommended.",
            "Keep emergency contacts updated on your profile."
        ]
    elif risk_score < Config.RISK_THRESHOLD_HIGH:
        risk_level = "MEDIUM"
        warning_message = "Moderate historical incident frequency detected within your search radius."
        recommendations = [
            "Stay alert and prefer well-lit main corridors.",
            "Avoid isolated shortcuts and alleys.",
            "Share your journey status with a trusted contact."
        ]
    else:
        risk_level = "HIGH"
        warning_message = "Higher potential safety risk detected in this area based on available incident data."
        recommendations = [
            "Exercise heightened vigilance in this zone.",
            "Move toward well-lit public transit stations or crowded avenues.",
            "Keep trusted contacts accessible and ready for quick check-in.",
            "Use the emergency SOS button immediately if feeling unsafe."
        ]

    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "raw_probability": round(raw_probability, 4),
        "search_radius_km": radius_km,
        "features": features,
        "warning_message": warning_message,
        "recommendations": recommendations,
        "evaluation_basis": "AI estimation based on historical incident patterns and spatiotemporal factors."
    }

if __name__ == "__main__":
    print("Testing ML Safety Prediction Engine...")
    test_lat, test_lng = 28.6328, 77.2197  # Central Delhi
    result = estimate_safety_risk(test_lat, test_lng)
    print(f"Location: ({test_lat}, {test_lng})")
    print(f"Risk Score: {result['risk_score']} / 100")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Warning: {result['warning_message']}")
    print(f"Features: {result['features']}")
