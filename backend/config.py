import os
import secrets
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

class Config:
    # Flask settings
    PRODUCTION = os.getenv("APP_ENV", "development") == "production"
    PUBLIC_DEMO = os.getenv("PUBLIC_DEMO", "False").lower() in ("true", "1")
    SECRET_KEY = os.getenv("SECRET_KEY") or (None if PRODUCTION else secrets.token_hex(32))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = PRODUCTION
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    MAX_CONTENT_LENGTH = 32 * 1024
    TRUSTED_ORIGINS = tuple(x.strip() for x in os.getenv("TRUSTED_ORIGINS", "").split(",") if x.strip())
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    DB_ENGINE = os.getenv("DB_ENGINE", "sqlite")
    ROUTING_URL = os.getenv("ROUTING_URL", "")
    ROUTING_MODE = os.getenv("ROUTING_MODE", "driving")
    GEOCODING_URL = os.getenv("GEOCODING_URL", "")
    PROVIDER_USER_AGENT = os.getenv("PROVIDER_USER_AGENT", "WomenSafetyResearch/1.0")
    JSON_SORT_KEYS = False

    # Database settings (MySQL primary, SQLite seamless fallback)
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER", "")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "womens_safety_db")
    DB_FALLBACK_SQLITE = os.getenv("DB_FALLBACK_SQLITE", "False").lower() in ("true", "1", "t")
    SQLITE_PATH = os.getenv("SQLITE_PATH", str(BASE_DIR / "database" / "womens_safety.db"))

    # Geospatial and Risk Thresholds
    DEFAULT_SEARCH_RADIUS_KM = float(os.getenv("DEFAULT_SEARCH_RADIUS_KM", 5.0))
    MIN_SEARCH_RADIUS_KM = 0.5
    MAX_SEARCH_RADIUS_KM = 25.0
    
    # 0 - 39: LOW, 40 - 69: MEDIUM, 70 - 100: HIGH
    RISK_THRESHOLD_LOW = int(os.getenv("RISK_THRESHOLD_LOW", 40))
    RISK_THRESHOLD_HIGH = int(os.getenv("RISK_THRESHOLD_HIGH", 70))

    # ML Model Artifact Paths
    MODEL_PATH = str(BASE_DIR / "ml" / "saved_model" / "best_model.joblib")
    SCALER_PATH = str(BASE_DIR / "ml" / "saved_model" / "scaler.joblib")
    METRICS_PATH = str(BASE_DIR / "ml" / "saved_model" / "metrics.json")
    INCIDENTS_CSV_PATH = str(BASE_DIR / "data" / "incidents.csv")

    # Alert / Notification Configuration
    ALERT_EMAIL_SENDER = os.getenv("ALERT_EMAIL_SENDER", "noreply@womensafetyalert.org")
    ALERT_EMAIL_PASSWORD = os.getenv("ALERT_EMAIL_PASSWORD", "")
    ALERT_SMTP_SERVER = os.getenv("ALERT_SMTP_SERVER", "smtp.gmail.com")
    ALERT_SMTP_PORT = int(os.getenv("ALERT_SMTP_PORT", 587))
    SIMULATE_NOTIFICATIONS = os.getenv("SIMULATE_NOTIFICATIONS", "True").lower() in ("true", "1", "t")
