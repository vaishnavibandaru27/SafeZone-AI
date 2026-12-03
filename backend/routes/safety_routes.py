"""
Safety Check and Geospatial Risk Assessment API Routes.
"""
from datetime import datetime
import math
from zoneinfo import ZoneInfo
from flask import Blueprint, request, jsonify
from backend.config import Config
from backend.services.geospatial_service import find_nearby_incidents, get_risk_zones, get_demo_locations
from backend.services.ml_service import compute_risk_prediction
from backend.services.route_context import evaluate_location
from backend.utils.security import is_valid_coordinate
from backend.services.project_coverage import chennai_locations

safety_bp = Blueprint("safety_bp", __name__, url_prefix="/api")

@safety_bp.route("/check-safety", methods=["POST"])
def check_safety():
    """
    Main endpoint: receives user GPS coordinates and optional radius/time.
    Returns mapped context, alongside the legacy unvalidated crime-assessment fields.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "Expected a JSON object."}), 400
    
    period = data.get("assessment_period", "auto")
    if period not in ("auto", "day", "night"):
        return jsonify(success=False, error="Invalid assessment period."), 400

    # 1. Coordinate Validation
    lat = data.get("latitude")
    lng = data.get("longitude")

    if lat is None or lng is None:
        return jsonify({
            "success": False,
            "error": "Latitude and longitude coordinates are required."
        }), 400

    if not is_valid_coordinate(lat, lng):
        return jsonify({
            "success": False,
            "error": "Invalid coordinates provided. Latitude must be in [-90, 90] and Longitude in [-180, 180]."
        }), 400

    lat_f = float(lat)
    lng_f = float(lng)

    # 2. Radius and Time parameter validation
    radius_km = data.get("radius_km", Config.DEFAULT_SEARCH_RADIUS_KM)
    try:
        radius_km = float(radius_km)
        if not math.isfinite(radius_km):
            raise ValueError("Invalid radius")
        radius_km = max(Config.MIN_SEARCH_RADIUS_KM, min(radius_km, Config.MAX_SEARCH_RADIUS_KM))
    except (ValueError, TypeError):
        radius_km = Config.DEFAULT_SEARCH_RADIUS_KM

    target_dt_str = data.get("datetime")
    target_dt = datetime.now(ZoneInfo("Asia/Kolkata"))
    if target_dt_str:
        try:
            target_dt = datetime.fromisoformat(str(target_dt_str).replace("Z", "+00:00"))
        except Exception:
            target_dt = datetime.now(ZoneInfo("Asia/Kolkata"))

    if target_dt.tzinfo is None:
        target_dt = target_dt.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
    else:
        target_dt = target_dt.astimezone(ZoneInfo("Asia/Kolkata"))

    # 3. Geospatial Processing (Haversine calculations)
    nearby_incidents, geo_stats = find_nearby_incidents(lat_f, lng_f, radius_km=radius_km, limit=75)

    # 4. Machine Learning Risk Estimation
    ml_result = compute_risk_prediction(
        latitude=lat_f,
        longitude=lng_f,
        target_dt=target_dt,
        radius_km=radius_km
    )

    # 5. Assemble unified safety response
    response_payload = {
        "success": True,
        "query_context": {
            "latitude": lat_f,
            "longitude": lng_f,
            "search_radius_km": radius_km,
            "timestamp": target_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "hour": target_dt.hour,
            "day_of_week": target_dt.strftime("%A"),
            "is_night": bool(target_dt.hour >= 18 or target_dt.hour < 6)
        },
        "risk_assessment": {
            "risk_score": ml_result["risk_score"],
            "data_status": "insufficient",
            "risk_level": ml_result["risk_level"],
            "raw_probability": ml_result["raw_probability"],
            "thresholds": {
                "low": f"0 - {Config.RISK_THRESHOLD_LOW - 1}",
                "medium": f"{Config.RISK_THRESHOLD_LOW} - {Config.RISK_THRESHOLD_HIGH - 1}",
                "high": f"{Config.RISK_THRESHOLD_HIGH} - 100"
            },
            "warning": ml_result["warning_message"],
            "recommendations": ml_result["recommendations"],
            "disclaimer": "No validated safety prediction is available. Missing incident data does not establish safety."
        },
        "location_context": evaluate_location(lat_f, lng_f, period=period, now=target_dt),
        "geospatial_summary": geo_stats,
        "nearby_incidents": nearby_incidents
    }

    return jsonify(response_payload), 200

@safety_bp.route("/risk-zones", methods=["GET"])
def list_risk_zones():
    """Returns predefined municipal risk zones."""
    zones = get_risk_zones()
    return jsonify({
        "success": True,
        "count": len(zones),
        "risk_zones": zones
    }), 200

@safety_bp.route("/sample-locations", methods=["GET"])
def sample_locations():
    """Returns pre-configured demonstration coordinates for testing."""
    return jsonify({
        "success": True,
        "locations": chennai_locations(get_demo_locations())
    }), 200

@safety_bp.route("/app-config", methods=["GET"])
def app_config():
    """Returns application thresholds and limits."""
    return jsonify({
        "success": True,
        "default_radius_km": Config.DEFAULT_SEARCH_RADIUS_KM,
        "min_radius_km": Config.MIN_SEARCH_RADIUS_KM,
        "max_radius_km": Config.MAX_SEARCH_RADIUS_KM,
        "thresholds": {
            "low_max": Config.RISK_THRESHOLD_LOW - 1,
            "medium_max": Config.RISK_THRESHOLD_HIGH - 1,
            "high_min": Config.RISK_THRESHOLD_HIGH
        }
    }), 200


@safety_bp.route('/public-analytics', methods=['GET'])
def public_analytics():
    """Only aggregate public mapping data and explicitly historical benchmark metrics."""
    from backend.services.public_analytics import public_summary
    return jsonify({'success': True, **public_summary(Config.METRICS_PATH)}), 200
