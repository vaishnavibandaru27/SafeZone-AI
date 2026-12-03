import tempfile
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
from backend.services import route_context as rc
from backend.services import infrastructure_service as svc
from scripts.build_route_context import categories, road_categories, init, in_scope, overlaps


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root=Path(tmp.name); self.base=root/'base.db'; self.extra=root/'context.db'
        for p in (patch.object(svc,'DB_PATH',self.base),patch.object(rc,'CONTEXT_DB',self.extra)):
            p.start(); self.addCleanup(p.stop)
        with closing(sqlite3.connect(self.base)) as c,c:
            c.executescript('CREATE TABLE metadata(key TEXT,value TEXT); CREATE TABLE infrastructure(category TEXT,latitude REAL,longitude REAL,opening_hours TEXT);')
            c.execute('INSERT INTO metadata VALUES (?,?)',('source_file','fixture.pbf'))
            c.executemany('INSERT INTO infrastructure VALUES (?,?,?,?)', [('hospitals',13.0005,80,None),('street_lamps',13.0005,80,None),('bus_stops',13.0005,80,None)])
        with closing(sqlite3.connect(self.extra)) as c,c:
            init(c)
            c.executemany('INSERT INTO metadata VALUES (?,?)',[('source_file','fixture.pbf'),('schema','1')])
            c.executemany('INSERT INTO context VALUES (?,?,?,?,?,?)',[('shops','node',1,13.0005,80,'09:00-18:00'),('residential_buildings','way',2,13.0005,80,None),('crossings','node',3,13.0005,80,None)])
        self.points=[[13,80],[13.001,80]]
        self.now=datetime(2026,11,29,14,0,tzinfo=rc.IST)
    def test_location_day_and_night(self):
        day=rc.evaluate_location(13.0005,80,'day',self.now)
        night=rc.evaluate_location(13.0005,80,'night',self.now)
        self.assertEqual(day['dimensions_detected'],6)
        self.assertEqual(day['infrastructure_deficit'],0)
        self.assertEqual(night['dimensions_detected'],5)
        self.assertEqual(night['infrastructure_deficit'],25)

    def test_location_partial_evidence(self):
        with closing(sqlite3.connect(self.base)) as c,c:
            c.execute("DELETE FROM infrastructure WHERE category != 'hospitals'")
        with closing(sqlite3.connect(self.extra)) as c,c:
            c.execute('DELETE FROM context')
        r=rc.evaluate_location(13.0005,80,'night',self.now)
        self.assertEqual(r['dimensions_detected'],1)
        self.assertEqual(r['infrastructure_deficit'],75)
        self.assertEqual(r['status'],'limited_evidence')
        # Route confidence rules remain unchanged.
        self.assertIsNone(rc.evaluate(self.points,'night',self.now)['index'])

    def test_location_no_evidence(self):
        r=rc.evaluate_location(14,80,'day',self.now)
        self.assertEqual(r['dimensions_detected'],0)
        self.assertIsNone(r['infrastructure_deficit'])

    def test_location_outside_snapshot(self):
        import json
        with closing(sqlite3.connect(self.extra)) as c,c:
            c.execute('INSERT INTO metadata VALUES (?,?)',('coverage_regions',json.dumps([[12.8,13.2,79.8,80.2]])))
        r=rc.evaluate_location(14,80,'day',self.now)
        self.assertEqual(r['reason'],'outside_context_coverage')
        self.assertIsNone(r['infrastructure_deficit'])

    def test_location_missing_database(self):
        self.extra.unlink()
        self.assertEqual(rc.evaluate_location(13,80)['status'],'unavailable')
        self.assertIsNone(rc.evaluate_location(13,80)['infrastructure_deficit'])

    def test_location_invalid_coordinates(self):
        for lat,lon in [(True,80),(float('nan'),80),(100,80)]:
            self.assertIsNone(rc.evaluate_location(lat,lon)['infrastructure_deficit'])

    def test_deficit_values(self):
        for index, expected in ((0,100),(36.9,63.1),(100,0),(75,25),(None,None),(float('nan'),None),(-1,None),(101,None),(True,None)):
            self.assertEqual(rc.evidence_deficit(index),expected)
    def test_samples_and_deficit(self):
        r=rc.evaluate(self.points,'night',self.now)
        self.assertEqual(r['infrastructure_deficit'],25)
        self.assertEqual(len(r['samples']),r['sample_count'])
        self.assertTrue(all('emergency' in p['mapped_dimensions'] for p in r['samples']))
        self.assertTrue(all('activity' not in p['mapped_dimensions'] for p in r['samples']))
        self.assertTrue(all(13 <= p['latitude'] <= 13.001 and p['longitude']==80 for p in r['samples']))
        self.assertIsNone(r['crime_risk'])
    def test_day_index(self):
        r=rc.evaluate(self.points,'day',self.now)
        self.assertEqual(r['status'],'mapped_evidence'); self.assertEqual(r['index'],100)
        self.assertEqual(r['evidence_pct'],100); self.assertIsNone(r['crime_risk'])
    def test_night_closed(self):
        r=rc.evaluate(self.points,'night',self.now)
        self.assertEqual(r['dimensions']['activity'],0); self.assertEqual(r['index'],75)
        self.assertEqual(r['scenario_time_ist'],'22:00')
    def test_unknown_hours(self):
        with closing(sqlite3.connect(self.extra)) as c,c: c.execute('UPDATE context SET hours=NULL')
        r=rc.evaluate(self.points,'night',self.now)
        self.assertEqual(r['scheduled_activity_pct'],0)
        self.assertEqual(r['metrics']['shops'],100)
    def test_conflicting_lighting(self):
        with closing(sqlite3.connect(self.extra)) as c,c: c.execute('INSERT INTO context VALUES (?,?,?,?,?,?)',('road_lit_no','road_sample',4,13.00025,80,None))
        r=rc.evaluate(self.points,'day',self.now)
        self.assertEqual(r['dimensions']['lighting'],50)
    def test_empty_area_no_score(self):
        r=rc.evaluate([[14,80],[14.001,80]],'day',self.now)
        self.assertEqual(r['status'],'limited_evidence'); self.assertIsNone(r['index'])
        self.assertEqual(r['evidence_pct'],0)
        self.assertIsNone(r['infrastructure_deficit']); self.assertIsNone(r['crime_risk'])
        self.assertTrue(all(not p['mapped_dimensions'] for p in r['samples']))
    def test_missing_snapshot(self):
        self.extra.unlink(); r=rc.evaluate(self.points); self.assertEqual(r['status'],'unavailable')
        self.assertIsNone(r['infrastructure_deficit']); self.assertIsNone(r['crime_risk']); self.assertEqual(r['samples'],[])
    def test_mismatched_snapshot(self):
        with closing(sqlite3.connect(self.extra)) as c,c: c.execute("UPDATE metadata SET value='other.pbf' WHERE key='source_file'")
        self.assertEqual(rc.evaluate(self.points)['status'],'unavailable')
    def test_bad_route(self):
        for points in ([[0,0],[0,1]],[[13,80],[13,80]],[[13,80],[float('nan'),80]]):
            self.assertEqual(rc.evaluate(points)['status'],'unavailable')
    def test_comparison(self):
        a=rc.evaluate(self.points,'day',self.now)
        b=dict(a,index=80)
        routes=[dict(route_id='a',context_assessment=a),dict(route_id='b',context_assessment=b)]
        self.assertEqual(rc.preferred_route(routes),'a')
        b['evidence_pct']=70; self.assertIsNone(rc.preferred_route(routes))
        b['evidence_pct']=100; b['index']=98; self.assertIsNone(rc.preferred_route(routes))
        b['index']=None; self.assertIsNone(rc.preferred_route(routes))
        self.assertIsNone(rc.preferred_route(routes[:1]))
    def test_region_guard(self):
        import json
        with closing(sqlite3.connect(self.extra)) as c,c:
            c.execute('INSERT INTO metadata VALUES (?,?)',('coverage_regions',json.dumps([[12.8,13.2,79.8,80.2]])))
        self.assertEqual(rc.evaluate(self.points,'day',self.now)['index'],100)
        r=rc.evaluate([[14,80],[14.001,80]],'day',self.now)
        self.assertEqual(r['reason'],'outside_context_coverage')
        self.assertIsNone(r['index'])
        # Near a boundary the buffered corridor must also be in the region.
        self.assertIsNone(rc.evaluate([[12.801,80],[12.802,80]],'day',self.now)['index'])
    def test_scope_helpers(self):
        boxes=[(12,14,79,81)]
        self.assertTrue(in_scope(13,80,boxes))
        self.assertFalse(in_scope(16,81,boxes))
        self.assertTrue(overlaps((11,80),(15,80),boxes))
        self.assertFalse(overlaps((15,80),(16,80),boxes))
        self.assertTrue(in_scope(16,81,[]))
    def test_hours(self):
        self.assertTrue(rc.scheduled_open('24/7',0))
        self.assertTrue(rc.scheduled_open('22:00-04:00',60))
        self.assertFalse(rc.scheduled_open('22:00-04:00',600))
        self.assertIsNone(rc.scheduled_open('Mo-Fr 09:00-18:00',600))
        self.assertIsNone(rc.scheduled_open('25:00-30:00',600))
    def test_sampling(self):
        pts=list(rc.samples([(0,0),(0,20),(0,201)]))
        self.assertEqual(len(pts),3); self.assertAlmostEqual(sum(x[2] for x in pts),201)
    def test_tags(self):
        self.assertEqual(categories({'shop':'supermarket','building':'retail'}),{'shops','commercial_buildings'})
        self.assertEqual(categories({'shop':'vacant'}),set())
        self.assertEqual(road_categories({'highway':'residential','lit':'yes','sidewalk':'both'}),{'road_lit_yes','sidewalk_evidence'})
        self.assertEqual(road_categories({'highway':'construction','lit':'yes'}),set())

if __name__=='__main__': unittest.main()
