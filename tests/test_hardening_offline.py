import unittest
from unittest.mock import patch
from backend.services.routing_service import calculate_safe_routes, get_nearest_safe_havens
from backend.services.ml_service import compute_risk_prediction
from ml.feature_engineering import haversine_distance_km, FEATURE_COLUMNS
from ml.preprocessing import clean_incident_data
from backend.config import Config

class OfflineHardeningTests(unittest.TestCase):
    def test_geometry_distance(self):
        self.assertAlmostEqual(haversine_distance_km(13,80,13.01,80), 1.112, places=2)
    def test_unknown_risk(self):
        self.assertIsNone(compute_risk_prediction(13,80)['risk_score'])
        self.assertEqual(compute_risk_prediction(13,80)['risk_level'],'UNKNOWN')
    def test_no_fake_havens(self):
        self.assertEqual(get_nearest_safe_havens(13,80),[])
    def test_provider_missing(self):
        with patch.object(Config,'ROUTING_URL',''):
            self.assertFalse(calculate_safe_routes([13,80],[13.01,80])['success'])
    def test_network_failure(self):
        with patch.object(Config,'ROUTING_URL','https://example.invalid/route/v1/driving'), patch('backend.services.routing_service.fetch_json',side_effect=OSError):
            self.assertFalse(calculate_safe_routes([13,80],[13.01,80])['success'])
    def test_road_geometry(self):
        mock = {'code':'Ok','routes':[{'geometry':{'coordinates':[[80,13],[80.01,13.02]]},'distance':3200,'duration':600}]}
        with patch.object(Config,'ROUTING_URL','https://example.invalid/route/v1/driving'), patch('backend.services.routing_service.fetch_json',return_value=mock) as fetch:
            result=calculate_safe_routes([13,80],[13.02,80.01]); self.assertTrue(result['success']); route=result['routes'][0]
            self.assertEqual(route['waypoints'],[[13,80],[13.02,80.01]]); self.assertEqual(route['distance_km'],3.2); self.assertEqual(route['duration_minutes'],10); self.assertIsNone(route['risk_score']); self.assertFalse(route['is_safest']); self.assertIn('80.000000,13.000000',fetch.call_args.args[0])
    def test_data_provenance(self):
        df=clean_incident_data(Config.INCIDENTS_CSV_PATH); self.assertTrue(df.source.str.contains('Synthetic').all()); self.assertEqual(len(FEATURE_COLUMNS),11)
if __name__=='__main__': unittest.main()
