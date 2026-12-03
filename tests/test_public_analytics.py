import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from backend.services import public_analytics as a

class PublicAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
    def test_real_counts_and_no_personal_fields(self):
        db = self.root/'test.db'
        with closing(sqlite3.connect(db)) as c, c:
            c.execute('CREATE TABLE infrastructure(category TEXT, private TEXT)')
            c.executemany('INSERT INTO infrastructure VALUES (?,?)', [('hospitals','private'),('hospitals','private'),('clinics','private')])
        result = a.dataset_summary(db,'infrastructure')
        self.assertEqual(result, {'status':'available','total':3,'categories':{'hospitals':2,'clinics':1}})
    def test_missing_database(self):
        self.assertIsNone(a.dataset_summary(self.root/'missing.db','context')['total'])
        self.assertFalse((self.root/'missing.db').exists())
    def test_corrupt_database(self):
        db = self.root/'bad.db'; db.write_text('not sqlite')
        self.assertEqual(a.dataset_summary(db,'context')['status'],'unavailable')
    def test_benchmark_is_historical_and_inactive(self):
        f = self.root/'metrics.json'; f.write_text(json.dumps({'models_evaluated':[{'algorithm':'Decision Tree','accuracy':1,'precision':1,'recall':1,'f1_score':1,'is_selected':True}]}))
        result = a.historical_benchmark(f)
        self.assertEqual(result['status'],'historical_synthetic')
        self.assertFalse(result['active_for_prediction'])
        self.assertNotIn('is_selected', result['models'][0])
    def test_bad_metrics(self):
        f = self.root/'metrics.json'; f.write_text(json.dumps({'models_evaluated':[{'algorithm':'Random Forest','accuracy':2}]}))
        self.assertEqual(a.historical_benchmark(f)['models'], [])
    def test_public_summary_only_expected_keys(self):
        with patch.object(a,'DB_PATH',self.root/'no.db'), patch.object(a,'CONTEXT_DB',self.root/'no2.db'):
            result = a.public_summary(self.root/'no.json')
        self.assertEqual(set(result),{'infrastructure','route_context','benchmark','method'})

if __name__ == '__main__': unittest.main()
