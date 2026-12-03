import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.services import infrastructure_service as svc

class LocalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name)/'infrastructure.db'
        with closing(sqlite3.connect(self.db)) as c, c:
            c.executescript('CREATE TABLE metadata(key TEXT,value TEXT); CREATE TABLE infrastructure(osm_id INTEGER,osm_type TEXT,category TEXT,name TEXT,latitude REAL,longitude REAL,opening_hours TEXT);')
            c.execute('INSERT INTO metadata VALUES (?,?)', ('source_file','test fixture'))
            c.executemany('INSERT INTO infrastructure VALUES (?,?,?,?,?,?,?)', [(1,'node','hospitals',None,13.001,80,None),(2,'way','police_stations','Test police',13.01,80,None),(3,'node','clinics','Far',14,80,None),(4,'node','street_lamps','Lamp',13,80,None)])
        self.p = patch.object(svc,'DB_PATH',self.db); self.p.start(); self.addCleanup(self.p.stop)
    def test_search(self):
        with patch.object(svc,'fetch_elements',side_effect=AssertionError('Network not allowed')):
            r=svc.nearby_facilities(13,80)
        self.assertEqual([f['type'] for f in r['facilities']],['Hospital','Police station'])
        self.assertEqual(r['facilities'][0]['name'],'Unnamed hospital')
        self.assertIsNone(r['risk_score'])
        self.assertEqual(r['source_file'],'test fixture')
    def test_empty(self):
        self.assertEqual(svc.nearby_facilities(0,0)['facilities'],[])
    def test_missing(self):
        with patch.object(svc,'DB_PATH',self.db.with_name('missing.db')):
            with self.assertRaises(RuntimeError): svc.nearby_facilities(13,80)
    def test_invalid(self):
        with self.assertRaises(ValueError): svc.nearby_facilities(91,80)
    def test_corrupt(self):
        self.db.write_text('bad database')
        with self.assertRaises(RuntimeError): svc.nearby_facilities(13,80)

    def test_radius(self):
        with closing(sqlite3.connect(self.db)) as c, c:
            c.execute('INSERT INTO infrastructure VALUES (?,?,?,?,?,?,?)', (5,'node','hospitals','More distant',13.06,80,None))
        self.assertEqual(svc.nearby_facilities(13,80,3)['counts']['Hospital'],1)
        self.assertEqual(svc.nearby_facilities(13,80,10)['counts']['Hospital'],2)
        self.assertEqual(svc.nearby_facilities(13,80)['radius_km'],10)
        for bad in (0, 100, True, '10', None):
            with self.assertRaises(ValueError): svc.nearby_facilities(13,80,bad)
