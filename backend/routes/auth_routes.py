"""
Authentication Routes: Register, Login, Logout, and User Session.
"""
from flask import Blueprint, request, jsonify, session
from backend.database import query_db
from backend.utils.session_store import start_session, end_session
from backend.utils.security import hash_password, verify_password, is_valid_email, login_required

auth_bp = Blueprint("auth_bp", __name__, url_prefix="/api")

@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if not name or not email or not password:
        return jsonify({"success": False, "error": "Name, email, and password are required."}), 400

    if not 2 <= len(name) <= 100:
        return jsonify({"success": False, "error": "Name must be at least 2 characters long."}), 400

    if len(email) > 150 or not is_valid_email(email):
        return jsonify({"success": False, "error": "Invalid email address format."}), 400

    if not 12 <= len(password) <= 128:
        return jsonify({"success": False, "error": "Password must be between 12 and 128 characters long."}), 400

    if password != confirm_password:
        return jsonify({"success": False, "error": "Passwords do not match."}), 400

    # Check duplicate email
    existing = query_db("SELECT user_id FROM users WHERE email = %s", (email,), one=True)
    if existing:
        return jsonify({"success": False, "error": "An account with this email already exists."}), 409

    hashed_pw = hash_password(password)
    user_id = query_db(
        "INSERT INTO users (name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
        (name, email, hashed_pw, "user"),
        commit=True
    )

    # Establish session
    start_session(user_id)

    return jsonify({
        "success": True,
        "message": "Registration successful.",
        "user": {
            "user_id": user_id,
            "name": name,
            "email": email,
            "role": "user"
        }
    }), 201

@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password or len(password) > 128 or len(email) > 150:
        return jsonify({"success": False, "error": "Email and password are required."}), 400

    user = query_db("SELECT user_id, name, email, password_hash, role FROM users WHERE email = %s", (email,), one=True)
    if not user or not verify_password(password, user["password_hash"]):
        return jsonify({"success": False, "error": "Invalid email or password."}), 401

    start_session(user["user_id"])

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "user": {
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
    }), 200

@auth_bp.route("/logout", methods=["POST"])
def logout():
    end_session()
    return jsonify({"success": True, "message": "Logged out successfully."}), 200

@auth_bp.route("/user", methods=["GET"])
def get_current_user():
    if "user_id" not in session:
        return jsonify({"success": True, "authenticated": False, "user": None}), 200

    user = query_db("SELECT user_id, name, email, role, created_at FROM users WHERE user_id = %s", (session["user_id"],), one=True)
    if not user:
        session.clear()
        return jsonify({"success": True, "authenticated": False, "user": None}), 200

    # Counts
    contacts_cnt = query_db("SELECT COUNT(*) as c FROM trusted_contacts WHERE user_id = %s", (user["user_id"],), one=True)
    reports_cnt = query_db("SELECT COUNT(*) as c FROM incident_reports WHERE user_id = %s", (user["user_id"],), one=True)

    return jsonify({
        "success": True,
        "authenticated": True,
        "user": {
            **user,
            "contacts_count": contacts_cnt["c"] if contacts_cnt else 0,
            "reports_count": reports_cnt["c"] if reports_cnt else 0
        }
    }), 200
