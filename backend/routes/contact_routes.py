"""
Trusted Contacts Management Routes.
Allows users to add, edit, delete, and view emergency contacts used during SOS.
"""
import re
from flask import Blueprint, request, jsonify, session
from backend.database import query_db
from backend.utils.security import login_required

contact_bp = Blueprint("contact_bp", __name__, url_prefix="/api/trusted-contacts")

@contact_bp.route("", methods=["GET"])
@login_required
def list_contacts():
    user_id = session["user_id"]
    contacts = query_db(
        "SELECT contact_id, name, contact, relationship, created_at FROM trusted_contacts WHERE user_id = %s ORDER BY created_at ASC",
        (user_id,)
    ) or []
    return jsonify({
        "success": True,
        "count": len(contacts),
        "contacts": contacts
    }), 200

@contact_bp.route("", methods=["POST"])
@login_required
def add_contact():
    user_id = session["user_id"]
    data = request.get_json() or {}

    name = (data.get("name") or "").strip()
    contact = (data.get("contact") or "").strip()
    relationship = (data.get("relationship") or "").strip()
    if not (1 <= len(name) <= 100 and 1 <= len(relationship) <= 50 and len(contact) <= 100 and re.fullmatch(r"(?:[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\+?[0-9][0-9 -]{6,19})", contact)):
        return jsonify({"success": False, "error": "Invalid contact details."}), 400

    if not name or not contact:
        return jsonify({"success": False, "error": "Contact name and phone/email are required."}), 400

    if not relationship:
        relationship = "Emergency Contact"

    contact_id = query_db(
        "INSERT INTO trusted_contacts (user_id, name, contact, relationship) VALUES (%s, %s, %s, %s)",
        (user_id, name, contact, relationship),
        commit=True
    )

    return jsonify({
        "success": True,
        "message": "Trusted contact added successfully.",
        "contact": {
            "contact_id": contact_id,
            "user_id": user_id,
            "name": name,
            "contact": contact,
            "relationship": relationship
        }
    }), 201

@contact_bp.route("/<int:contact_id>", methods=["PUT"])
@login_required
def update_contact(contact_id):
    user_id = session["user_id"]
    data = request.get_json() or {}

    name = (data.get("name") or "").strip()
    contact = (data.get("contact") or "").strip()
    relationship = (data.get("relationship") or "").strip()
    if not (1 <= len(name) <= 100 and 1 <= len(relationship) <= 50 and len(contact) <= 100 and re.fullmatch(r"(?:[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\+?[0-9][0-9 -]{6,19})", contact)):
        return jsonify({"success": False, "error": "Invalid contact details."}), 400

    # Check ownership
    existing = query_db(
        "SELECT contact_id FROM trusted_contacts WHERE contact_id = %s AND user_id = %s",
        (contact_id, user_id),
        one=True
    )
    if not existing:
        return jsonify({"success": False, "error": "Contact not found or access denied."}), 404

    query_db(
        "UPDATE trusted_contacts SET name = %s, contact = %s, relationship = %s WHERE contact_id = %s AND user_id = %s",
        (name, contact, relationship, contact_id, user_id),
        commit=True
    )

    return jsonify({
        "success": True,
        "message": "Trusted contact updated successfully."
    }), 200

@contact_bp.route("/<int:contact_id>", methods=["DELETE"])
@login_required
def delete_contact(contact_id):
    user_id = session["user_id"]

    existing = query_db(
        "SELECT contact_id FROM trusted_contacts WHERE contact_id = %s AND user_id = %s",
        (contact_id, user_id),
        one=True
    )
    if not existing:
        return jsonify({"success": False, "error": "Contact not found or access denied."}), 404

    query_db("DELETE FROM trusted_contacts WHERE contact_id = %s AND user_id = %s", (contact_id, user_id), commit=True)

    return jsonify({
        "success": True,
        "message": "Trusted contact deleted successfully."
    }), 200
