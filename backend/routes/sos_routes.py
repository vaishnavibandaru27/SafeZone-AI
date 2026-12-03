"""
Emergency SOS Routes.
Handles immediate emergency triggers, location capture, notifications, and alert history.
"""
from flask import Blueprint, request, jsonify, session
from backend.database import query_db
from backend.services.notification_service import dispatch_sos_alert
from backend.utils.security import login_required, is_valid_coordinate

sos_bp = Blueprint("sos_bp", __name__, url_prefix="/api/sos")

@sos_bp.route("", methods=["POST"])
@login_required
def trigger_sos():
    user_id = session["user_id"]
    data = request.get_json() or {}

    lat = data.get("latitude")
    lng = data.get("longitude")
    address_hint = data.get("address_hint") or "Active user web session location"

    if lat is None or lng is None or not is_valid_coordinate(lat, lng):
        return jsonify({
            "success": False,
            "error": "Valid latitude and longitude coordinates are required to trigger an SOS alert."
        }), 400

    if len(address_hint) > 255:
        return jsonify(success=False, error="Location note too long."), 400

    result = dispatch_sos_alert(
        user_id=user_id,
        latitude=float(lat),
        longitude=float(lng),
        address_hint=address_hint
    )

    return jsonify(result), 200

@sos_bp.route("/history", methods=["GET"])
@login_required
def get_sos_history():
    user_id = session["user_id"]
    alerts = query_db(
        "SELECT alert_id, latitude, longitude, timestamp, status, address_hint FROM sos_alerts WHERE user_id = %s ORDER BY timestamp DESC LIMIT 20",
        (user_id,)
    ) or []

    return jsonify({
        "success": True,
        "count": len(alerts),
        "alerts": alerts
    }), 200
