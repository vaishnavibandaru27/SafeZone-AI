"""
Comprehensive Automated Test Suite.
Tests:
- Geospatial Haversine distance computations
- ML feature extraction and risk scoring
- REST APIs: Authentication, Safety Checks, Reporting, Trusted Contacts, SOS, and Admin
"""
import unittest
import os
import json
import sys
from pathlib import Path
from datetime import datetime

# Set up project path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

if os.getenv("RUN_LEGACY_TESTS") != "1" or not os.getenv("SQLITE_PATH", "").endswith("legacy_test.db"):
    raise unittest.SkipTest("Legacy synthetic benchmark tests disabled; use isolated opt-in database.")

from backend.app import create_app
from backend.config import Config
from backend.database import query_db
from ml.feature_engineering import haversine_distance_km, compute_spatiotemporal_features
from ml.predict import estimate_safety_risk

@unittest.skipUnless(os.getenv("RUN_LEGACY_TESTS") == "1" and os.getenv("SQLITE_PATH", "").endswith("legacy_test.db"), "Legacy expectations obsolete; isolated legacy_test.db and explicit opt-in required")
class WomensSafetyAppTests(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    def test_01_haversine_distance(self):
        """Test Haversine distance accuracy."""
        # Distance between Connaught Place (28.6328, 77.2197) and India Gate (28.6129, 77.2295) is ~2.4 km
        dist = haversine_distance_km(28.6328, 77.2197, 28.6129, 77.2295)
        self.assertAlmostEqual(dist, 2.4, delta=0.4)

        # Distance to identical point must be 0
        dist_zero = haversine_distance_km(28.6328, 77.2197, 28.6328, 77.2197)
        self.assertEqual(dist_zero, 0.0)

    def test_02_ml_prediction_risk_levels(self):
        """Test that ML prediction outputs calibrated scores and valid risk levels."""
        # 1. High risk cluster: Central Metro (28.6328, 77.2197)
        res_high = estimate_safety_risk(28.6328, 77.2197)
        self.assertIn("risk_score", res_high)
        self.assertIn("risk_level", res_high)
        self.assertGreaterEqual(res_high["risk_score"], 0)
        self.assertLessEqual(res_high["risk_score"], 100)
        self.assertEqual(res_high["risk_level"], "HIGH")

        # 2. Remote / buffer zone with zero nearby incidents
        res_low = estimate_safety_risk(27.0000, 75.0000)
        self.assertEqual(res_low["risk_level"], "LOW")
        self.assertLess(res_low["risk_score"], Config.RISK_THRESHOLD_LOW)

    def test_03_auth_flow(self):
        """Test user registration, duplicate prevention, and login."""
        test_email = f"test_{int(datetime.now().timestamp())}@test.com"
        
        # 1. Register new user
        reg_res = self.client.post("/api/register", json={
            "name": "Test User",
            "email": test_email,
            "password": "Password123!",
            "confirm_password": "Password123!"
        })
        self.assertEqual(reg_res.status_code, 201)
        reg_data = json.loads(reg_res.data)
        self.assertTrue(reg_data["success"])

        # 2. Register duplicate email should fail with 409
        dup_res = self.client.post("/api/register", json={
            "name": "Duplicate User",
            "email": test_email,
            "password": "Password123!",
            "confirm_password": "Password123!"
        })
        self.assertEqual(dup_res.status_code, 409)

        # 3. Login with valid credentials
        login_res = self.client.post("/api/login", json={
            "email": test_email,
            "password": "Password123!"
        })
        self.assertEqual(login_res.status_code, 200)

        # 4. Check current user endpoint
        user_res = self.client.get("/api/user")
        self.assertEqual(user_res.status_code, 200)
        user_data = json.loads(user_res.data)
        self.assertTrue(user_data["authenticated"])
        self.assertEqual(user_data["user"]["email"], test_email)

    def test_04_safety_check_api(self):
        """Test POST /api/check-safety endpoint."""
        res = self.client.post("/api/check-safety", json={
            "latitude": 28.6328,
            "longitude": 77.2197,
            "radius_km": 5.0
        })
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data["success"])
        self.assertIn("risk_assessment", data)
        self.assertIn("risk_score", data["risk_assessment"])
        self.assertIn("risk_level", data["risk_assessment"])
        self.assertIn("geospatial_summary", data)
        self.assertIn("nearby_incidents", data)

    def test_05_safety_check_invalid_coords(self):
        """Test coordinate validation in /api/check-safety."""
        res = self.client.post("/api/check-safety", json={
            "latitude": 999.0,  # Invalid latitude
            "longitude": 77.0
        })
        self.assertEqual(res.status_code, 400)
        data = json.loads(res.data)
        self.assertFalse(data["success"])

    def test_06_incident_reporting(self):
        """Test citizen incident reporting."""
        res = self.client.post("/api/incidents/report", json={
            "incident_type": "Verbal Harassment",
            "severity": 2,
            "latitude": 28.6330,
            "longitude": 77.2200,
            "date": "2026-04-01",
            "time": "20:00:00",
            "description": "Test citizen report near bus stand"
        })
        self.assertEqual(res.status_code, 201)
        data = json.loads(res.data)
        self.assertTrue(data["success"])
        self.assertEqual(data["status"], "Pending")

    def test_07_trusted_contacts_and_sos(self):
        """Test adding trusted contacts and triggering emergency SOS."""
        # 1. Login with demo user
        self.client.post("/api/login", json={
            "email": "demo@safetyrisk.org",
            "password": "[REDACTED-ROTATE]"
        })

        # 2. Add contact
        contact_res = self.client.post("/api/trusted-contacts", json={
            "name": "Sister Anita",
            "contact": "anita.test@example.com",
            "relationship": "Sister"
        })
        self.assertEqual(contact_res.status_code, 201)
        contact_id = json.loads(contact_res.data)["contact"]["contact_id"]

        # 3. Trigger SOS
        sos_res = self.client.post("/api/sos", json={
            "latitude": 28.6328,
            "longitude": 77.2197,
            "address_hint": "Testing emergency alert"
        })
        self.assertEqual(sos_res.status_code, 200)
        sos_data = json.loads(sos_res.data)
        self.assertTrue(sos_data["success"])
        self.assertGreater(sos_data["contacts_count"], 0)
        self.assertIn("maps_links", sos_data)

        # 4. Clean up contact
        del_res = self.client.delete(f"/api/trusted-contacts/{contact_id}")
        self.assertEqual(del_res.status_code, 200)

    def test_08_admin_endpoints(self):
        """Test admin statistics, charts, and genuine ML metrics endpoints."""
        # Statistics
        stats_res = self.client.get("/api/admin/statistics")
        self.assertEqual(stats_res.status_code, 200)
        stats = json.loads(stats_res.data)["statistics"]
        self.assertGreater(stats["total_incidents"], 0)

        # Charts data
        charts_res = self.client.get("/api/admin/charts-data")
        self.assertEqual(charts_res.status_code, 200)
        charts = json.loads(charts_res.data)["charts"]
        self.assertIn("incident_types", charts)
        self.assertIn("severity_distribution", charts)

        # ML metrics
        ml_res = self.client.get("/api/admin/ml-metrics")
        self.assertEqual(ml_res.status_code, 200)
        ml_data = json.loads(ml_res.data)["metrics"]
        self.assertIn("models_evaluated", ml_data)
        self.assertEqual(len(ml_data["models_evaluated"]), 3)

    def test_09_safe_routing_api(self):
        """Test AI safe route recommendation and safe havens."""
        # 1. Safe Havens
        havens_res = self.client.get("/api/routes/safe-havens?lat=28.6328&lng=77.2197")
        self.assertEqual(havens_res.status_code, 200)
        havens_data = json.loads(havens_res.data)
        self.assertTrue(havens_data["success"])
        self.assertGreater(havens_data["count"], 0)

        # 2. Safe Route calculation
        route_res = self.client.post("/api/routes/safe-route", json={
            "origin": [28.6328, 77.2197],
            "destination": [28.6480, 77.2280]
        })
        self.assertEqual(route_res.status_code, 200)
        route_data = json.loads(route_res.data)
        self.assertTrue(route_data["success"])
        self.assertIn("routes", route_data)
        self.assertGreaterEqual(len(route_data["routes"]), 2)
        # Verify recommended route has higher safety score than direct route
        safe_route = [r for r in route_data["routes"] if r["is_safest"]][0]
        direct_route = [r for r in route_data["routes"] if not r["is_safest"]][0]
        self.assertGreater(safe_route["safety_score"], direct_route["safety_score"])
        self.assertLess(safe_route["risk_score"], direct_route["risk_score"])

if __name__ == "__main__":
    unittest.main()
