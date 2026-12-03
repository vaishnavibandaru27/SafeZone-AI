"""Live inference is deliberately disabled: supplied data and labels are synthetic."""
def compute_risk_prediction(latitude, longitude, target_dt=None, radius_km=5.0):
    return {"risk_score": None, "risk_level": "UNKNOWN", "raw_probability": None, "warning_message": "Insufficient independently validated Chennai incident data. No safety prediction is available.", "recommendations": ["Do not interpret missing incident information as safety.", "For an emergency contact 112 directly."]}
