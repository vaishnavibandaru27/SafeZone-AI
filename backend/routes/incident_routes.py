"""
Incident Management and Citizen Reporting Routes.
"""
from datetime import datetime
import math
from flask import Blueprint, request, jsonify, session
from backend.database import query_db
from backend.services.geospatial_service import find_nearby_incidents
from backend.utils.security import is_valid_coordinate, login_required

incident_bp = Blueprint("incident_bp", __name__, url_prefix="/api/incidents")

@incident_bp.route("/nearby", methods=["GET"])
def get_nearby_incidents():
    """Returns historical incidents within a specified radius."""
    lat = request.args.get("lat")
    lng = request.args.get("lng")
    radius = request.args.get("radius", 5.0)

    if not lat or not lng:
        return jsonify({"success": False, "error": "Query parameters 'lat' and 'lng' are required."}), 400

    if not is_valid_coordinate(lat, lng):
        return jsonify({"success": False, "error": "Invalid coordinates provided."}), 400

    try:
        lat_f = float(lat)
        lng_f = float(lng)
        radius_f = float(radius)
    except ValueError:
        return jsonify({"success": False, "error": "Coordinates and radius must be valid numbers."}), 400

    if not math.isfinite(radius_f) or not 0.5 <= radius_f <= 25:
        return jsonify(success=False, error="Radius must be between 0.5 and 25 km."), 400
    records, stats = find_nearby_incidents(lat_f, lng_f, radius_km=radius_f, limit=100)
    return jsonify({
        "success": True,
        "count": len(records),
        "statistics": stats,
        "incidents": records
    }), 200

@incident_bp.route("/report", methods=["POST"])
@login_required
def submit_incident_report():
    """
    User incident reporting.
    Citizen reports are registered as 'Reported Incident' with 'Pending' status.
    """
    data = request.get_json() or {}
    user_id = session.get("user_id")  # Can be None if anonymous citizen report

    incident_type = (data.get("incident_type") or "").strip()
    severity = data.get("severity")
    lat = data.get("latitude")
    lng = data.get("longitude")
    date_str = (data.get("date") or "").strip()
    time_str = (data.get("time") or "").strip()
    description = (data.get("description") or "").strip()

    if not incident_type or len(incident_type) > 100 or len(description) > 2000:
        return jsonify({"success": False, "error": "Incident type is required."}), 400

    if severity is None:
        return jsonify({"success": False, "error": "Severity rating (1-4) is required."}), 400

    try:
        sev_int = int(severity)
        if not (1 <= sev_int <= 4):
            return jsonify({"success": False, "error": "Severity must be an integer between 1 and 4."}), 400
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "Invalid severity format."}), 400

    if lat is None or lng is None or not is_valid_coordinate(lat, lng):
        return jsonify({"success": False, "error": "Valid latitude and longitude are required."}), 400

    if not date_str:
        date_str = datetime.now().strftime("%Y-%m-%d")
    if not time_str:
        time_str = datetime.now().strftime("%H:%M:%S")

    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        datetime.fromisoformat(date_str + "T" + time_str)
    except ValueError:
        return jsonify({"success": False, "error": "Invalid incident date or time."}), 400

    report_id = query_db(
        """
        INSERT INTO incident_reports 
        (user_id, incident_type, severity, latitude, longitude, date, time, description, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (user_id, incident_type, sev_int, float(lat), float(lng), date_str, time_str, description, "Pending"),
        commit=True
    )

    return jsonify({
        "success": True,
        "report_id": report_id,
        "message": "Incident report submitted successfully. It has been recorded as 'Reported Incident (Pending Review)'.",
        "status": "Pending"
    }), 201

@incident_bp.route("/my-reports", methods=["GET"])
@login_required
def get_my_reports():
    """Lists incident reports submitted by current logged-in user."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    reports = query_db(
        "SELECT report_id, incident_type, severity, latitude, longitude, date, time, description, status, created_at FROM incident_reports WHERE user_id = %s ORDER BY created_at DESC",
        (user_id,)
    ) or []

    return jsonify({
        "success": True,
        "count": len(reports),
        "reports": reports
    }), 200
