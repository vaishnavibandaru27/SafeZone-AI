import unittest
from unittest.mock import patch
from backend.app import create_app
from backend.config import Config

class PublicDemoTests(unittest.TestCase):
    def setUp(self):
        self.mode=patch.object(Config,'PUBLIC_DEMO',True);self.mode.start();self.addCleanup(self.mode.stop)
        self.client=create_app().test_client()
    def test_personal_operations_blocked(self):
        for method,path in [('post','/api/register'),('post','/api/login'),('post','/api/sos'),('post','/api/incidents/report'),('get','/api/trusted-contacts'),('get','/api/admin/statistics'),('get','/admin')]:
            with self.subTest(path=path): self.assertEqual(getattr(self.client,method)(path).status_code,403)
    def test_demo_identity_no_db(self):
        with patch('backend.app.query_db',side_effect=AssertionError('No user database access')):
            r=self.client.get('/api/user'); self.assertTrue(r.json['public_demo']); self.assertFalse(r.json['authenticated'])
    def test_demo_banner(self):
        self.assertIn(b'Academic demonstration',self.client.get('/').data)
    def test_csrf_still_required(self):
        self.assertEqual(self.client.post('/api/routes/facilities',json={'latitude':13,'longitude':80}).status_code,403)
    def test_data_health_failure(self):
        missing={'status':'unavailable','total':None}
        with patch('backend.services.public_analytics.public_summary',return_value={'infrastructure':missing,'route_context':missing}):
            self.assertEqual(self.client.get('/api/health').status_code,503)
