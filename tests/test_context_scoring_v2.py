import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
from backend.services import route_context as rc
from backend.services import context_scoring_v2 as v2


class ScoringTests(unittest.TestCase):
    def sample(self, nearest, period='night', scheduled=None, unknown=None, closed=None):
        return v2.assess_sample(nearest, scheduled or {}, rc.RADII, period, unknown, closed)

    def test_weights(self):
        for w in v2.WEIGHTS.values():
            self.assertEqual(sum(w.values()),100)
            self.assertEqual(w['emergency'],15)

    def test_distance_decay(self):
        near=self.sample({'hospitals':100})
        far=self.sample({'hospitals':900})
        self.assertGreater(near['support_index'],far['support_index'])
        self.assertLessEqual(near['support_index'],15)

    def test_hospital_only_not_scored(self):
        s=self.sample({'hospitals':0})
        self.assertIsNone(v2.summarize([(100,s)],'night')['index'])

    def test_missing_and_negative_different(self):
        self.assertEqual(self.sample({})['states']['lighting'],'unmapped')
        self.assertEqual(self.sample({'road_lit_no':2})['states']['lighting'],'negative_tag_nearby')
        s=self.sample({'road_lit_yes':0,'road_lit_no':2})
        self.assertEqual(s['states']['lighting'],'mixed_nearby_tags')
        self.assertEqual(s['strengths']['lighting'],0)

    def test_schedules(self):
        self.assertGreater(self.sample({'shops':0},'day',unknown={'shops':0})['strengths']['activity'],0)
        self.assertEqual(self.sample({'shops':0},unknown={'shops':0})['strengths']['activity'],0)
        self.assertEqual(self.sample({'shops':0},'day',closed={'shops':0})['strengths']['activity'],0)
        self.assertEqual(self.sample({'shops':0},scheduled={'shops':0})['strengths']['activity'],1)

    def test_segment_tail_and_gap(self):
        full=self.sample({'street_lamps':0,'hospitals':0,'bus_stops':0,'crossings':0,'residential_buildings':0})
        empty=self.sample({})
        s=v2.summarize([(400,full),(100,empty),(100,empty),(400,full)],'night')
        self.assertEqual(s['positive_indicator_coverage_pct'],80)
        self.assertEqual(s['low_tail_support_index'],0)
        self.assertEqual(s['longest_sparse_support_m'],200)
        self.assertEqual(s['index'],60)
        self.assertEqual(s['infrastructure_deficit'],40)
        self.assertIsNone(s['crime_risk'])

    def test_location_no_length(self):
        s=self.sample({'street_lamps':0,'hospitals':0,'bus_stops':0})
        result=v2.summarize([(1,s)],'night',True)
        self.assertIsNone(result['longest_sparse_support_m'])
        self.assertIsNone(result['low_tail_support_index'])


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.infra=root/'infrastructure.db'; self.context=root/'route_context.db'
        for path,table,hours,rows in [
            (self.infra,'infrastructure','opening_hours', [('hospitals',13.0,80.0,''),('bus_stops',13.0,80.0,''),('street_lamps',13.0,80.0,'')]),
            (self.context,'context','hours',[('shops',13.0,80.0,'24/7'),('pedestrian_way',13.0,80.0,''),('residential_buildings',13.0,80.0,'')])]:
            with sqlite3.connect(path) as c:
                c.execute('CREATE TABLE metadata(key TEXT,value TEXT)')
                c.executemany('INSERT INTO metadata VALUES (?,?)',[('source_file','fixture.osm.pbf'),('schema','1'),('coverage_regions','[[12,14,79,81]]')])
                c.execute(f'CREATE TABLE {table}(category TEXT,latitude REAL,longitude REAL,{hours} TEXT)')
                c.executemany(f'INSERT INTO {table} VALUES (?,?,?,?)',rows)
            c.close()
        for obj,key,value in [(rc,'CONTEXT_DB',self.context),(rc.svc,'DB_PATH',self.infra)]:
            p=patch.object(obj,key,value);p.start();self.addCleanup(p.stop)
        self.now=datetime(2026,11,29,22,0,tzinfo=rc.IST)

    def test_location(self):
        result=rc.evaluate_location(13,80,'night',self.now)
        self.assertEqual(result['index'],100)
        self.assertEqual(result['context_v2']['index'],100)
        self.assertEqual(result['context_v2']['version'],v2.VERSION)

    def test_route(self):
        result=rc.evaluate([(13,80),(13.0001,80)],'night',self.now)
        self.assertEqual(result['index'],100)
        self.assertLess(result['context_v2']['index'],100)
        self.assertEqual(len(result['samples']),1)
        self.assertIn('v2_states',result['samples'][0])

    def test_outside_coverage(self):
        result=rc.evaluate_location(15,80,'night',self.now)
        self.assertEqual(result['context_v2']['status'],'unavailable')
        self.assertIsNone(result['context_v2']['index'])

    def test_missing_db(self):
        self.context.unlink()
        self.assertIsNone(rc.evaluate_location(13,80,'night',self.now)['context_v2']['index'])

    def test_mismatched_snapshot(self):
        with sqlite3.connect(self.context) as c:
            c.execute("UPDATE metadata SET value='different' WHERE key='source_file'")
        c.close()
        self.assertEqual(rc.evaluate_location(13,80,'night',self.now)['context_v2']['status'],'unavailable')

if __name__=='__main__':
    unittest.main()
