"""
Safe Route Recommendation and Safe Havens API Routes.
"""
from flask import Blueprint, request, jsonify
import os
from backend.config import Config
from backend.services.project_coverage import in_chennai, chennai_locations
from backend.services.routing_service import calculate_safe_routes, get_nearest_safe_havens
from backend.utils.security import is_valid_coordinate

route_bp = Blueprint("route_bp", __name__, url_prefix="/api/routes")

LOCAL_ADDRS = ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def _offline_research_available():
    return (
        not Config.PUBLIC_DEMO
        and os.environ.get("SAFEZONE_OFFLINE_RESEARCH") == "1"
        and request.remote_addr in LOCAL_ADDRS
    )


@route_bp.route("/safe-route", methods=["POST"])
def get_safe_route():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(success=False, error="Invalid request body."), 400
    period = data.get("assessment_period", "auto")
    if period not in ("auto", "day", "night"):
        return jsonify(success=False, error="Invalid assessment period."), 400
    travel_mode = data.get("travel_mode", "driving")
    if travel_mode not in ("driving", "walking", "cycling"):
        return jsonify(success=False, error="Invalid travel mode."), 400
    origin = data.get("origin")
    destination = data.get("destination")

    if not origin or not destination:
        return jsonify({"success": False, "error": "Both 'origin' and 'destination' coordinates are required."}), 400

    if not isinstance(origin, list) or not isinstance(destination, list) or len(origin) != 2 or len(destination) != 2 or not is_valid_coordinate(*origin) or not is_valid_coordinate(*destination):
        return jsonify({"success": False, "error": "Invalid coordinate pairs."}), 400
    try:
        lat1, lon1 = float(origin[0]), float(origin[1])
        lat2, lon2 = float(destination[0]), float(destination[1])
    except (ValueError, TypeError, IndexError):
        return jsonify({"success": False, "error": "Origin and destination must be valid [lat, lon] coordinate pairs."}), 400

    if not (is_valid_coordinate(lat1, lon1) and is_valid_coordinate(lat2, lon2)):
        return jsonify({"success": False, "error": "Coordinates out of bounds."}), 400

    if not all(in_chennai(*p) for p in ((lat1, lon1), (lat2, lon2))):
        return jsonify(success=False, error="Route planner coverage is Chennai region only. Select both endpoints within the Chennai study area."), 400

    engine = data.get("routing_engine", "provider")
    if engine not in ("provider", "offline_research"):
        return jsonify(success=False, error="Invalid routing engine."), 400
    if engine == "offline_research":
        if not _offline_research_available():
            return jsonify(success=False, error="Offline research mode is disabled or not local. Select provider routing."), 403
        from backend.services.offline_web import research_routes
        if travel_mode == "driving":
            result, code = research_routes([lat1, lon1], [lat2, lon2], period)
        else:
            result, code = research_routes([lat1, lon1], [lat2, lon2], period, travel_mode=travel_mode)
        return jsonify(result), code
    if travel_mode != "driving":
        return jsonify(success=False, error="Configured external provider supports driving routes only. Select Offline V3 for walking or cycling."), 400
    result = calculate_safe_routes([lat1, lon1], [lat2, lon2])
    if result["success"]:
        from backend.services.route_infrastructure import assess_route
        from backend.services.route_context import evaluate, preferred_route, IST
        from backend.services.route_comparison_v2 import compare
        from datetime import datetime
        now = datetime.now(IST)
        for route in result.get("routes", []):
            route["infrastructure"] = assess_route(route["waypoints"], route["distance_km"])
            route["context_assessment"] = evaluate(route["waypoints"], period, now)
        preferred = preferred_route(result.get("routes", []))
        for route in result.get("routes", []):
            route["higher_mapped_evidence"] = preferred == route["route_id"]
        # Legacy V1 fields are retained for other pages. V2 clients use comparison_v2.
        result["infrastructure_preferred_route_id"] = preferred
        result["comparison_v2"] = compare(result.get("routes", []))
    return jsonify(result), 200 if result["success"] else 503

@route_bp.route('/routing-status', methods=['GET'])
def routing_status():
    from backend.services.offline_routing import DB
    return jsonify(
        success=True,
        coverage='Chennai study region',
        offline_enabled=_offline_research_available(),
        road_database_present=DB.is_file(),
        supported_modes=['driving', 'walking', 'cycling'],
    )

@route_bp.route("/safe-havens", methods=["GET"])
def get_safe_havens():
    lat = request.args.get("lat")
    lng = request.args.get("lng")

    if not is_valid_coordinate(lat, lng):
        return jsonify({"success": False, "error": "Invalid coordinates."}), 400
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except ValueError:
        return jsonify({"success": False, "error": "Invalid coordinates."}), 400

    havens = get_nearest_safe_havens(lat_f, lng_f, limit=5)
    return jsonify({
        "success": True,
        "count": len(havens),
        "safe_havens": havens
    }), 200

@route_bp.route('/facilities', methods=['POST'])
def get_facilities():
    from backend.services.infrastructure_service import nearby_facilities, validate_radius
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not is_valid_coordinate(data.get('latitude'), data.get('longitude')):
        return jsonify(success=False, error='Invalid coordinates.'), 400
    try:
        radius = validate_radius(data.get('radius_km', 10))
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    try:
        return jsonify(nearby_facilities(data['latitude'], data['longitude'], radius))
    except RuntimeError as exc:
        return jsonify(success=False, error=str(exc)), 503
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return jsonify(success=False, error='Facility data unavailable. No facilities have been verified.'), 503

@route_bp.route('/geocode', methods=['POST'])
def geocode():
    from backend.services.geocoding_service import search_places
    query = (request.get_json() or {}).get('query')
    if not isinstance(query, str) or not 3 <= len(query.strip()) <= 120:
        return jsonify(success=False, error='Enter a location name of 3–120 characters.'), 400
    try:
        return jsonify(success=True, places=chennai_locations(search_places(query.strip())))
    except (RuntimeError, OSError, ValueError, KeyError, TypeError):
        return jsonify(success=False, error='Geocoding unavailable. Enter coordinates or select a point on the map.'), 503
