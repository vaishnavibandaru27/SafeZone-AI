"""
Flask Web Application & REST API Entrypoint.
Coordinates database setup, registers REST blueprints, and serves modern frontend.
"""
import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from flask import Flask, send_from_directory, jsonify, session, request, redirect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from backend.utils.security import admin_required, login_required
from backend.utils.session_store import validate_session
from backend.database import query_db
import secrets
import hmac
from flask_cors import CORS
from backend.config import Config
from backend.database import get_active_db_type
from database.init_db import init_all

# Blueprints
from backend.routes.auth_routes import auth_bp
from backend.routes.safety_routes import safety_bp
from backend.routes.incident_routes import incident_bp
from backend.routes.contact_routes import contact_bp
from backend.routes.sos_routes import sos_bp
from backend.routes.admin_routes import admin_bp
from backend.routes.route_routes import route_bp

def create_app():
    frontend_dir = str(ROOT_DIR / "frontend")
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)

    if Config.PRODUCTION and (not Config.SECRET_KEY or len(Config.SECRET_KEY) < 32 or Config.DB_FALLBACK_SQLITE or (not Config.PUBLIC_DEMO and Config.DB_ENGINE == "sqlite")):
        raise RuntimeError("Production requires a strong secret and persistent external database.")
    if Config.TRUSTED_ORIGINS:
        if "*" in Config.TRUSTED_ORIGINS:
            raise RuntimeError("Wildcard CORS is forbidden")
        CORS(app, origins=Config.TRUSTED_ORIGINS, supports_credentials=True)
    limiter = Limiter(get_remote_address, app=app, default_limits=["120 per minute"], storage_uri=Config.RATELIMIT_STORAGE_URI)

    @app.get("/api/csrf")
    def csrf_token():
        token = session.setdefault("csrf_token", secrets.token_urlsafe(32))
        return jsonify({"csrf_token": token})

    @app.before_request
    def public_demo_boundary():
        if not Config.PUBLIC_DEMO:
            return None
        # Allowlist: no account, contact, report, admin or notification endpoints.
        if request.endpoint == 'auth_bp.get_current_user':
            return jsonify(success=True, authenticated=False, user=None, public_demo=True)
        allowed = {
            'index', 'map_page', 'safelane_page', 'serve_css', 'serve_js',
            'health_check', 'csrf_token', 'safety_bp.check_safety',
            'safety_bp.list_risk_zones', 'safety_bp.sample_locations',
            'safety_bp.app_config', 'safety_bp.public_analytics',
            'route_bp.get_safe_route', 'route_bp.routing_status', 'route_bp.get_facilities',
            'route_bp.get_safe_havens', 'route_bp.geocode',
            'incident_bp.get_nearby_incidents',
        }
        if request.endpoint is not None and request.endpoint not in allowed:
            return jsonify(success=False, error='Public academic demo: account, reporting and SOS delivery features are disabled. In an emergency call 112.'), 403
        if session.get('user_id'):
            session.clear()
        return None

    @app.before_request
    def check_session():
        if not Config.PUBLIC_DEMO:
            validate_session()

    @app.before_request
    def validate_api_request():
        if request.path.startswith("/api/") and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            token = session.get("csrf_token", "")
            supplied = request.headers.get("X-CSRF-Token", "")
            if not token or not hmac.compare_digest(token, supplied):
                return jsonify(success=False, error="Invalid CSRF token."), 403
            if request.content_length or request.method in ("POST", "PUT", "PATCH") and request.path not in ("/api/logout", "/api/admin/train-model"):
                body = request.get_json(silent=True)
                if not isinstance(body, dict):
                    return jsonify(success=False, error="JSON object required."), 400
                if any(isinstance(value, str) and len(value) > 2000 for value in body.values()):
                    return jsonify(success=False, error="Input too long."), 400
                text_fields = {"name", "email", "password", "confirm_password", "contact", "relationship", "incident_type", "description", "date", "time", "address_hint"}
                if any(key in body and not isinstance(body[key], str) for key in text_fields):
                    return jsonify(success=False, error="Invalid text field."), 400

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net; img-src 'self' data: https://tile.openstreetmap.org https://*.tile.openstreetmap.org https://*.basemaps.cartocdn.com https://unpkg.com; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif request.path.startswith(("/js/", "/css/")) or request.path in ("/", "/map", "/dashboard", "/report", "/contacts", "/admin", "/login", "/register"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        if Config.PRODUCTION:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    # Register API Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(safety_bp)
    app.register_blueprint(incident_bp)
    app.register_blueprint(contact_bp)
    app.register_blueprint(sos_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(route_bp)

    for endpoint, limit in {"auth_bp.login": "5 per minute", "auth_bp.register": "3 per minute", "sos_bp.trigger_sos": "1 per 30 seconds", "route_bp.get_safe_route": "10 per minute", "route_bp.geocode": "10 per minute", "route_bp.get_facilities": "4 per minute", "safety_bp.check_safety": "20 per minute", "safety_bp.public_analytics": "10 per minute", "incident_bp.submit_incident_report": "5 per minute"}.items():
        app.view_functions[endpoint] = limiter.limit(limit)(app.view_functions[endpoint])

    # Health Check API
    @app.route("/api/health", methods=["GET"])
    def health_check():
        if Config.PUBLIC_DEMO:
            from backend.services.public_analytics import public_summary
            info = public_summary(Config.METRICS_PATH)
            ready = all(info[k]['status'] == 'available' and info[k]['total'] > 0 for k in ('infrastructure', 'route_context'))
            return jsonify(status='healthy' if ready else 'unavailable', mode='public_academic_demo'), 200 if ready else 503
        try:
            query_db("SELECT 1 AS ok", one=True)
        except Exception:
            return jsonify(status="unavailable"), 503
        db_type = get_active_db_type()
        return jsonify({
            "status": "healthy",
            "app_name": "AI-Based Women's Safety Risk Prediction and Alert System",
            "database_engine": db_type.upper(),
            "model_loaded": False,
            "risk_status": "data_insufficient"
        }), 200

    # Frontend Page Routes
    @app.route("/")
    def index():
        if Config.PUBLIC_DEMO:
            html = (Path(frontend_dir) / 'index.html').read_text(encoding='utf-8')
            return html.replace('<body>', '<body data-public-demo="true"><div role="status" class="alert alert-info rounded-0 mb-0">Academic demonstration: navigation and mapped infrastructure only. Account storage, incident submission and SOS delivery are disabled. Call 112 in an emergency.</div>', 1)
        return send_from_directory(frontend_dir, "index.html")

    @app.route("/login")
    def login_page():
        return send_from_directory(frontend_dir, "login.html")

    @app.route("/register")
    def register_page():
        return send_from_directory(frontend_dir, "register.html")

    @app.route("/dashboard")
    @login_required
    def dashboard_page():
        return send_from_directory(frontend_dir, "dashboard.html")

    @app.route("/map")
    def map_page():
        if Config.PUBLIC_DEMO:
            return redirect("/#safety-map-section")
        return send_from_directory(frontend_dir, "map.html")

    @app.route("/report")
    @login_required
    def report_page():
        return send_from_directory(frontend_dir, "report.html")

    @app.route("/contacts")
    @login_required
    def contacts_page():
        return send_from_directory(frontend_dir, "contacts.html")

    @app.route("/admin")
    @admin_required
    def admin_page():
        return send_from_directory(frontend_dir, "admin.html")

    @app.route("/safelane")
    @app.route("/soc")
    def safelane_page():
        return redirect("/#route-planner")

    # Static CSS and JS assets
    @app.route("/css/<path:filename>")
    def serve_css(filename):
        return send_from_directory(os.path.join(frontend_dir, "css"), filename, max_age=0)

    @app.route("/js/<path:filename>")
    def serve_js(filename):
        return send_from_directory(os.path.join(frontend_dir, "js"), filename, max_age=0)

    @app.errorhandler(429)
    def rate_limit_error(e):
        return jsonify(success=False, error="Request limit exceeded. For emergencies call 112 directly."), 429

    # Error Handlers
    @app.errorhandler(404)
    def handle_404(e):
        return jsonify({
            "success": False,
            "error": "The requested API route or resource was not found."
        }), 404

    @app.errorhandler(500)
    def handle_500(e):
        return jsonify({
            "success": False,
            "error": "An internal server error occurred. Please try again later."
        }), 500

    return app

if __name__ == "__main__":
    # Ensure database tables exist
    if not Config.PUBLIC_DEMO:
        init_all()

    app = create_app()
    import socket
    local_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        local_ip = "127.0.0.1"

    port = int(os.environ.get("PORT", 5000))
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])

    print("\n" + "=" * 65)
    print("   AI WOMEN'S SAFETY RISK PREDICTION & ALERT SYSTEM")
    print(f"   Active Database Engine: {get_active_db_type().upper()}")
    print(f"   Server running on: http://127.0.0.1:{port} (http://localhost:{port})")
    if local_ip != "127.0.0.1":
        print(f"   Network access on: http://{local_ip}:{port}")
    print("=" * 65 + "\n")
    app.run(host="127.0.0.1", port=port, debug=False)
