"""
Database initialization and data seeding script.
Can seed into either active MySQL or SQLite.
"""
import os
import csv
import sys
from pathlib import Path
from werkzeug.security import generate_password_hash

# Ensure project root is in python path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.config import Config
from backend.database import get_db_connection, query_db, get_active_db_type

def create_tables():
    db_type = get_active_db_type()
    print(f"[*] Initializing database using engine: {db_type.upper()}")

    if db_type == 'mysql':
        schema_file = ROOT_DIR / "database" / "schema.sql"
        with open(schema_file, "r", encoding="utf-8") as f:
            sql_script = "\n".join(line for line in f if not line.strip().startswith("--"))

        conn = get_db_connection()
        cursor = conn.cursor()
        for statement in sql_script.split(";"):
            stmt = statement.strip()
            if stmt and not stmt.lower().startswith("create database") and not stmt.lower().startswith("use "):
                if stmt.lower().startswith("create index"):
                    parts = stmt.split()
                    index_name, table_name = parts[2], parts[4]
                    cursor.execute("SELECT 1 FROM information_schema.statistics WHERE table_schema = DATABASE() AND table_name = %s AND index_name = %s", (table_name, index_name))
                    if cursor.fetchone():
                        continue
                cursor.execute(stmt)
        conn.commit()
        conn.close()
    else:
        # SQLite table creations
        sqlite_schema = """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS incidents (
            incident_id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            severity INTEGER NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            description TEXT,
            source TEXT DEFAULT 'Historical Public Safety Records (OSINT)',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS risk_zones (
            zone_id INTEGER PRIMARY KEY AUTOINCREMENT,
            zone_name TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            radius REAL NOT NULL,
            risk_score INTEGER NOT NULL,
            risk_level TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS trusted_contacts (
            contact_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            contact TEXT NOT NULL,
            relationship TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS sos_alerts (
            alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'TRIGGERED',
            address_hint TEXT,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS incident_reports (
            report_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NULL,
            incident_type TEXT NOT NULL,
            severity INTEGER NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS model_evaluations (
            eval_id INTEGER PRIMARY KEY AUTOINCREMENT,
            algorithm TEXT NOT NULL,
            accuracy REAL NOT NULL,
            precision_score REAL NOT NULL,
            recall_score REAL NOT NULL,
            f1_score REAL NOT NULL,
            is_selected INTEGER DEFAULT 0,
            trained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.executescript(sqlite_schema)
        conn.commit()
        conn.close()

    print("[+] All tables created successfully.")

def seed_users():
    raise RuntimeError("Demo account seeding disabled; use the explicit administrator provisioning command.")

def seed_risk_zones():
    existing = query_db("SELECT COUNT(*) as cnt FROM risk_zones", one=True)
    count = existing["cnt"] if existing else 0
    if count == 0:
        zones = [
            ("Central Metro Interchange & Transit Corridor", 28.6328, 77.2197, 2.5, 78, "HIGH"),
            ("East Peripheral Industrial & Suburb Ring", 28.6180, 77.3050, 3.0, 84, "HIGH"),
            ("South Market & Commercial Hub", 28.5355, 77.2410, 2.5, 56, "MEDIUM"),
            ("North University & Transit Ring", 28.6900, 77.2100, 2.0, 48, "MEDIUM"),
            ("West Residential & Green Belt Corridor", 28.6400, 77.1200, 2.5, 28, "LOW")
        ]
        for z in zones:
            query_db(
                "INSERT INTO risk_zones (zone_name, latitude, longitude, radius, risk_score, risk_level) VALUES (%s, %s, %s, %s, %s, %s)",
                z,
                commit=True
            )
        print(f"[+] Seeded {len(zones)} predefined risk zones.")

def seed_contacts(user_id):
    existing = query_db("SELECT COUNT(*) as cnt FROM trusted_contacts WHERE user_id = %s", (user_id,), one=True)
    count = existing["cnt"] if existing else 0
    if count == 0:
        contacts = [
            (user_id, "Priya Sharma", "+91 98765 43210", "Sister"),
            (user_id, "Rajesh Sharma", "+91 98111 22334", "Father"),
            (user_id, "Dr. Sneha Patel", "+91 99222 33445", "Guardian / Friend")
        ]
        for c in contacts:
            query_db(
                "INSERT INTO trusted_contacts (user_id, name, contact, relationship) VALUES (%s, %s, %s, %s)",
                c,
                commit=True
            )
        print(f"[+] Seeded {len(contacts)} sample trusted contacts for user.")

def seed_incidents():
    existing = query_db("SELECT COUNT(*) as cnt FROM incidents", one=True)
    count = existing["cnt"] if existing else 0
    if count == 0 and os.path.exists(Config.INCIDENTS_CSV_PATH):
        with open(Config.INCIDENTS_CSV_PATH, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            for row in reader:
                batch.append((
                    row["incident_type"],
                    float(row["latitude"]),
                    float(row["longitude"]),
                    int(row["severity"]),
                    row["date"],
                    row["time"],
                    row["description"],
                    row["source"]
                ))
            
            for item in batch:
                query_db(
                    "INSERT INTO incidents (type, latitude, longitude, severity, date, time, description, source) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    item,
                    commit=True
                )
            print(f"[+] Loaded {len(batch)} historical incidents from {Config.INCIDENTS_CSV_PATH} into database.")

def seed_sample_reports(user_id):
    existing = query_db("SELECT COUNT(*) as cnt FROM incident_reports", one=True)
    count = existing["cnt"] if existing else 0
    if count == 0:
        reports = [
            (user_id, "Unlit Street / Blind Spot Hazard", 2, 28.6340, 77.2210, "2026-03-25", "21:30:00", "Street lights non-functional along 200m lane near bus stand.", "Verified"),
            (user_id, "Eve-teasing / Catcalling", 1, 28.5360, 77.2420, "2026-03-28", "19:45:00", "Group passed verbal comments at auto-rickshaw stand.", "Reviewed"),
            (user_id, "Suspicious Loitering / Intimidation", 2, 28.6190, 77.3060, "2026-04-01", "22:15:00", "Three unidentified men gathered drinking and blocking path.", "Pending")
        ]
        for r in reports:
            query_db(
                "INSERT INTO incident_reports (user_id, incident_type, severity, latitude, longitude, date, time, description, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                r,
                commit=True
            )
        print(f"[+] Seeded {len(reports)} sample citizen reports.")

def init_all():
    create_tables()

if __name__ == "__main__":
    init_all()
