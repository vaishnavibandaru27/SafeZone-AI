import unittest
from unittest.mock import patch
from backend.services.project_coverage import in_chennai, chennai_locations
from backend.services import offline_web

class CoverageTests(unittest.TestCase):
    def test_regions(self):
        self.assertTrue(in_chennai(13.0827,80.2707))
        self.assertTrue(in_chennai(12.75,79.95))
        self.assertFalse(in_chennai(16.995,81.783))
        self.assertFalse(in_chennai(float('nan'),80))
        self.assertFalse(in_chennai(None,80))
    def test_demo_filter(self):
        ch={'latitude':13.08,'longitude':80.27,'name':'Chennai'}
        self.assertEqual(chennai_locations([ch,{'latitude':16.995,'longitude':81.783},{}]),[ch])
    def test_research_outside(self):
        with patch.object(offline_web.weighted,'run') as run:
            out,code=offline_web.research_routes([16.995,81.783],[17.01,81.80],'night')
        self.assertEqual(code,400);self.assertIn('Chennai',out['error']);run.assert_not_called()
