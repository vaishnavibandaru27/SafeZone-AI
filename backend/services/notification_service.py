"""
Emergency Notification and SOS Dispatch Service.
Handles SOS alerts, formats emergency location coordinates and maps links,
and dispatches notifications via Email (SMTP / Simulated) and SMS gateway interface.
"""
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from backend.config import Config
from backend.database import query_db

def dispatch_sos_alert(user_id, latitude, longitude, address_hint=None):
    """
    Core SOS event processor.
    1. Records SOS event into sos_alerts table.
    2. Fetches user details and trusted contacts.
    3. Formats emergency dispatch message with GPS links.
    4. Sends notifications to trusted contacts.
    5. Returns delivery summary.
    """
    # 1. Fetch user details
    user = query_db("SELECT user_id, name, email FROM users WHERE user_id = %s", (user_id,), one=True)
    user_name = user["name"] if user else "Safety System User"
    user_email = user["email"] if user else "Not provided"

    # 2. Record in database
    alert_id = query_db(
        "INSERT INTO sos_alerts (user_id, latitude, longitude, address_hint, status) VALUES (%s, %s, %s, %s, %s)",
        (user_id, latitude, longitude, address_hint or "GPS Coordinates Captured", "TRIGGERED"),
        commit=True
    )

    # 3. Retrieve user's trusted contacts
    contacts = query_db(
        "SELECT contact_id, name, contact, relationship FROM trusted_contacts WHERE user_id = %s",
        (user_id,)
    ) or []

    # Map URLs
    gmaps_url = f"https://www.google.com/maps?q={latitude},{longitude}"
    osm_url = f"https://www.openstreetmap.org/?mlat={latitude}&mlon={longitude}#map=16/{latitude}/{longitude}"
    current_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    emergency_body = f"""EMERGENCY SAFETY ALERT!
-----------------------------------------------------------
From: {user_name} ({user_email})
Time: {current_time_str}
Status: IMMEDIATE ASSISTANCE REQUESTED

Current GPS Location:
Latitude: {latitude}
Longitude: {longitude}
{f'Location Note: {address_hint}' if address_hint else ''}

Map of the location at the time of this alert:
Google Maps: {gmaps_url}
OpenStreetMap: {osm_url}

Please check on {user_name} immediately or contact local emergency services (112 / Police).
-----------------------------------------------------------
Sent via AI-Based Women's Safety Risk Prediction and Alert System
"""

    dispatch_log = []

    # If no contacts configured, report warning
    if not contacts:
        query_db("UPDATE sos_alerts SET status = %s WHERE alert_id = %s", ("NO_CONTACTS", alert_id), commit=True)
        return {
            "success": True,
            "alert_id": alert_id,
            "contacts_count": 0,
            "dispatched_to": [],
            "message": "SOS recorded in database, but no trusted contacts were found on your profile.",
            "emergency_text": emergency_body,
            "maps_links": {"google": gmaps_url, "osm": osm_url}
        }

    for c in contacts:
        contact_dest = c["contact"].strip()
        contact_name = c["name"]
        rel = c["relationship"]

        # Check if email or phone number
        is_email = "@" in contact_dest
        delivered = False
        delivery_mode = "Email" if is_email else "SMS"

        if is_email and not Config.SIMULATE_NOTIFICATIONS and Config.ALERT_EMAIL_PASSWORD:
            # Real SMTP email dispatch
            try:
                msg = MIMEMultipart()
                msg["From"] = Config.ALERT_EMAIL_SENDER
                msg["To"] = contact_dest
                msg["Subject"] = f"URGENT: Emergency Safety Alert from {user_name}"
                msg.attach(MIMEText(emergency_body, "plain"))

                with smtplib.SMTP(Config.ALERT_SMTP_SERVER, Config.ALERT_SMTP_PORT, timeout=5) as server:
                    server.starttls(context=ssl.create_default_context())
                    server.login(Config.ALERT_EMAIL_SENDER, Config.ALERT_EMAIL_PASSWORD)
                    delivered = not server.send_message(msg)
            except Exception:
                delivered = False
        # Simulations and unsupported SMS are never treated as delivery.

        dispatch_log.append({
            "name": contact_name,
            "contact": contact_dest,
            "relationship": rel,
            "channel": delivery_mode,
            "status": "SMTP accepted (delivery unconfirmed)" if delivered else ("Simulated (not sent)" if Config.SIMULATE_NOTIFICATIONS else "Not sent"),
            "simulated": Config.SIMULATE_NOTIFICATIONS
        })

    query_db("UPDATE sos_alerts SET status = %s WHERE alert_id = %s", ("DELIVERY_UNCONFIRMED", alert_id), commit=True)
    return {
        "success": True,
        "alert_id": alert_id,
        "contacts_count": len(contacts),
        "dispatched_to": dispatch_log,
        "timestamp": current_time_str,
        "message": "SOS recorded. Recipient delivery is not confirmed. Call 112 if in immediate danger.",
        "emergency_text": emergency_body,
        "maps_links": {
            "google": gmaps_url,
            "osm": osm_url
        }
    }
