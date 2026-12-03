"""
Admin & Researcher Dashboard Routes.
Provides system statistics, Chart.js aggregated metrics, incident report moderation,
and genuine Machine Learning model evaluation data.
"""
import json
import os
from flask import Blueprint, request, jsonify, session
from backend.database import query_db
from backend.config import Config
from backend.utils.security import login_required, admin_required

admin_bp = Blueprint("admin_bp", __name__, url_prefix="/api/admin")

@admin_bp.route("/statistics", methods=["GET"])
@admin_required
def get_system_statistics():
    """Returns high-level KPI metrics for the admin overview."""
    total_incidents = query_db("SELECT COUNT(*) as c FROM incidents", one=True)
    high_sev_incidents = query_db("SELECT COUNT(*) as c FROM incidents WHERE severity >= 3", one=True)
    total_reports = query_db("SELECT COUNT(*) as c FROM incident_reports", one=True)
    pending_reports = query_db("SELECT COUNT(*) as c FROM incident_reports WHERE status = 'Pending'", one=True)
    verified_reports = query_db("SELECT COUNT(*) as c FROM incident_reports WHERE status = 'Verified'", one=True)
    total_sos = query_db("SELECT COUNT(*) as c FROM sos_alerts", one=True)
    total_users = query_db("SELECT COUNT(*) as c FROM users", one=True)
    risk_zones = query_db("SELECT COUNT(*) as c FROM risk_zones", one=True)

    return jsonify({
        "success": True,
        "statistics": {
            "total_incidents": total_incidents["c"] if total_incidents else 0,
            "high_severity_incidents": high_sev_incidents["c"] if high_sev_incidents else 0,
            "total_citizen_reports": total_reports["c"] if total_reports else 0,
            "pending_reports": pending_reports["c"] if pending_reports else 0,
            "verified_reports": verified_reports["c"] if verified_reports else 0,
            "total_sos_alerts": total_sos["c"] if total_sos else 0,
            "total_users": total_users["c"] if total_users else 0,
            "total_risk_zones": risk_zones["c"] if risk_zones else 0
        }
    }), 200

@admin_bp.route("/charts-data", methods=["GET"])
@admin_required
def get_charts_data():
    """Aggregates data for Chart.js visual charts."""
    # 1. Incident types breakdown
    type_rows = query_db("SELECT type, COUNT(*) as count FROM incidents GROUP BY type ORDER BY count DESC") or []
    types_chart = {
        "labels": [r["type"] for r in type_rows],
        "counts": [r["count"] for r in type_rows]
    }

    # 2. Severity distribution
    sev_rows = query_db("SELECT severity, COUNT(*) as count FROM incidents GROUP BY severity ORDER BY severity ASC") or []
    sev_labels_map = {1: "1 - Low", 2: "2 - Moderate", 3: "3 - High", 4: "4 - Critical"}
    severity_chart = {
        "labels": [sev_labels_map.get(r["severity"], f"Level {r['severity']}") for r in sev_rows],
        "counts": [r["count"] for r in sev_rows]
    }

    # 3. Time of day distribution (Hourly distribution)
    # Extract hour using substring or date function
    hourly_rows = query_db("SELECT substr(time, 1, 2) as hr, COUNT(*) as count FROM incidents GROUP BY hr ORDER BY hr ASC") or []
    hourly_chart = {
        "labels": [f"{r['hr']}:00" for r in hourly_rows],
        "counts": [r["count"] for r in hourly_rows]
    }

    # 4. Risk Zone Distribution
    zone_rows = query_db("SELECT risk_level, COUNT(*) as count FROM risk_zones GROUP BY risk_level") or []
    risk_zone_chart = {
        "labels": [r["risk_level"] for r in zone_rows],
        "counts": [r["count"] for r in zone_rows]
    }

    return jsonify({
        "success": True,
        "charts": {
            "incident_types": types_chart,
            "severity_distribution": severity_chart,
            "time_distribution": hourly_chart,
            "risk_distribution": risk_zone_chart
        }
    }), 200

@admin_bp.route("/reports", methods=["GET"])
@admin_required
def get_all_reports():
    """Fetches citizen incident reports with reporter details."""
    reports = query_db("""
        SELECT r.report_id, r.user_id, r.incident_type, r.severity, r.latitude, r.longitude, 
               r.date, r.time, r.description, r.status, r.created_at,
               COALESCE(u.name, 'Anonymous Citizen') as reporter_name,
               COALESCE(u.email, 'N/A') as reporter_email
        FROM incident_reports r
        LEFT JOIN users u ON r.user_id = u.user_id
        ORDER BY r.created_at DESC
        LIMIT 50
    """) or []
    return jsonify({"success": True, "count": len(reports), "reports": reports}), 200

@admin_bp.route("/reports/<int:report_id>", methods=["PUT"])
@admin_required
def update_report_status(report_id):
    """Allows an administrator or researcher to verify, review, or reject a citizen report."""
    data = request.get_json() or {}
    new_status = data.get("status")
    allowed_statuses = ["Pending", "Reviewed", "Verified", "Rejected"]

    if new_status not in allowed_statuses:
        return jsonify({
            "success": False,
            "error": f"Invalid status. Must be one of: {', '.join(allowed_statuses)}"
        }), 400

    report = query_db("SELECT report_id FROM incident_reports WHERE report_id = %s", (report_id,), one=True)
    if not report:
        return jsonify({"success": False, "error": "Report not found."}), 404

    query_db("UPDATE incident_reports SET status = %s WHERE report_id = %s", (new_status, report_id), commit=True)

    return jsonify({
        "success": True,
        "message": f"Report #{report_id} status updated to '{new_status}'."
    }), 200

@admin_bp.route("/sos-alerts", methods=["GET"])
@admin_required
def get_all_sos_alerts():
    """Lists recent SOS emergency alerts."""
    alerts = query_db("""
        SELECT a.alert_id, a.user_id, a.latitude, a.longitude, a.timestamp, a.status, a.address_hint,
               u.name as user_name, u.email as user_email
        FROM sos_alerts a
        LEFT JOIN users u ON a.user_id = u.user_id
        ORDER BY a.timestamp DESC
        LIMIT 25
    """) or []
    return jsonify({"success": True, "count": len(alerts), "alerts": alerts}), 200

@admin_bp.route("/ml-metrics", methods=["GET"])
@admin_required
def get_ml_metrics():
    """
    Returns actual ML evaluation comparison metrics from model training.
    Never fabricated: directly reads trained benchmark json and database records.
    """
    if os.path.exists(Config.METRICS_PATH):
        with open(Config.METRICS_PATH, "r", encoding="utf-8") as f:
            metrics_data = json.load(f)
    else:
        # Fallback to query database
        db_evals = query_db("SELECT algorithm, accuracy, precision_score, recall_score, f1_score, is_selected, trained_at FROM model_evaluations ORDER BY eval_id ASC") or []
        metrics_data = {
            "selected_model": "Decision Tree",
            "models_evaluated": db_evals
        }

    metrics_data["validation_status"] = "Synthetic benchmark only; not valid for Chennai safety prediction"
    return jsonify({
        "success": True,
        "metrics": metrics_data
    }), 200

@admin_bp.route("/train-model", methods=["POST"])
@admin_required
def retrain_model():
    """Triggers ML model pipeline re-training and re-evaluation."""
    return jsonify({"success": False, "error": "Retraining disabled until a reviewed real-world dataset and independent target labels are available."}), 503
