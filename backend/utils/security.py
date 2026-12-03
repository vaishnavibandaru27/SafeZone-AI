"""
Security and validation utilities.
"""
import html
import re
from functools import wraps
from urllib.parse import quote
from flask import session, jsonify, request
from backend.database import query_db
from werkzeug.security import generate_password_hash, check_password_hash

def hash_password(password):
    return generate_password_hash(password)

def verify_password(plain_password, password_hash):
    return check_password_hash(password_hash, plain_password)

def is_valid_email(email):
    if not email or not isinstance(email, str):
        return False
    regex = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    return bool(re.match(regex, email.strip()))

def is_valid_coordinate(lat, lng):
    if isinstance(lat, bool) or isinstance(lng, bool):
        return False
    try:
        lat_f = float(lat)
        lng_f = float(lng)
        return (-90.0 <= lat_f <= 90.0) and (-180.0 <= lng_f <= 180.0)
    except (TypeError, ValueError):
        return False

def _auth_page_response(status_code, title, message, show_login=True):
    """Return JSON for API/non-HTML clients, or a styled HTML prompt for browser page navigation."""
    wants_html = (
        not request.path.startswith("/api/")
        and request.accept_mimetypes.best_match(["text/html", "application/json"]) == "text/html"
    )
    if not wants_html:
        return jsonify({"success": False, "error": message}), status_code
    next_path = request.path if request.path.startswith("/") and not request.path.startswith("//") else "/"
    login_btn = (
        f'<a href="/login?next={quote(next_path)}" class="btn btn-primary rounded-pill px-4 fw-semibold">Sign In to Continue</a>'
        if show_login
        else ""
    )
    html_body = f"""<!DOCTYPE html>
<html lang="en" data-bs-theme="dark">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)} — SafeZone AI</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <link rel="stylesheet" href="/css/styles.css?v=7">
</head>
<body class="d-flex align-items-center justify-content-center min-vh-100 p-3">
  <div class="card-custom p-4 p-md-5 text-center" style="max-width: 480px;">
    <span class="badge bg-warning-subtle text-warning border border-warning-subtle rounded-pill px-3 py-1 mb-3">HTTP {status_code}</span>
    <h4 class="fw-bold text-white mb-2">{html.escape(title)}</h4>
    <p class="small text-secondary mb-4">{html.escape(message)}</p>
    <div class="d-flex flex-wrap justify-content-center gap-2">
      {login_btn}
      <a href="/register" class="btn btn-outline-light rounded-pill px-3">Register</a>
      <a href="/" class="btn btn-outline-secondary rounded-pill px-3">Back to Home</a>
    </div>
  </div>
</body>
</html>"""
    return html_body, status_code, {"Content-Type": "text/html; charset=utf-8"}


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("user_id") or not query_db("SELECT user_id FROM users WHERE user_id = %s", (session.get("user_id"),), one=True):
            return _auth_page_response(
                401,
                "Sign In Required",
                "Authentication required. Please sign in to access your SafeZone dashboard, incident reporting, and trusted contacts.",
                show_login=True,
            )
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return _auth_page_response(
                401,
                "Administrator Sign In Required",
                "Authentication required. Please sign in with an administrator account to open the Admin & ML portal.",
                show_login=True,
            )
        user = query_db("SELECT role FROM users WHERE user_id = %s", (session.get("user_id"),), one=True)
        if not user or user["role"] != "admin":
            return _auth_page_response(
                403,
                "Administrator Privilege Required",
                "This portal is restricted to authorized administrators.",
                show_login=False,
            )
        return f(*args, **kwargs)
    return decorated_function
