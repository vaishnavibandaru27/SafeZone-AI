import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.services import illumination_service as il, context_scoring_v2 as scoring, route_context as rc, route_comparison_v2 as comparison
from test_route_comparison_v2 import candidate

class IlluminationTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'illumination.db'
        p=patch.object(il,'DB_PATH',self.path); p.start(); self.addCleanup(p.stop)
        meta={'schema':'1','radiance_source':il.SOURCE,'coverage_source':il.COVERAGE_SOURCE,'reference_year':'2024','crs':'EPSG:4326','transform':json.dumps([1/240,0,80,0,-1/240,14]),'width':'240','height':'240','coverage_regions':'[[13,14,80,81]]'}
        with sqlite3.connect(self.path) as c:
            c.executescript('CREATE TABLE metadata(key TEXT,value TEXT); CREATE TABLE illumination(row INTEGER,col INTEGER,radiance REAL,cloud_free_count INTEGER,PRIMARY KEY(row,col));')
            c.executemany('INSERT INTO metadata VALUES (?,?)',meta.items())
            c.executemany('INSERT INTO illumination VALUES (?,?,?,?)',[(0,0,42.79396,87),(0,1,4.8969,98),(0,2,100,2),(0,3,None,90),(0,4,0,90),(0,5,-1,90)])
        c.close()
        self.points=[(14-.5/240,80+(i+.5)/240) for i in range(7)]
    def test_lookup(self):
        src,rows=il.lookup_many(self.points); self.assertEqual(src,il.SOURCE); self.assertEqual(rows[0]['cloud_free_count'],87); self.assertTrue(rows[0]['eligible_for_proxy']); self.assertIsNone(rows[-1]); self.assertFalse(rows[3]['eligible_for_proxy']); self.assertEqual(rows[4]['radiance'],0)
    def test_quality_cap_and_negative(self):
        rows=il.lookup_many(self.points)[1]; self.assertEqual(il.proxy(rows[0]),.5); self.assertAlmostEqual(il.proxy(rows[1]),4.8969/60); self.assertEqual(il.proxy(rows[2]),0); self.assertEqual(il.proxy(rows[5]),0)
    def test_missing_database(self):
        self.path.unlink(); self.assertEqual(il.lookup_many(self.points),(None,[None]*7))
    def test_wrong_metadata(self):
        with sqlite3.connect(self.path) as c: c.execute("UPDATE metadata SET value='bad' WHERE key='coverage_source'")
        c.close(); self.assertEqual(il.lookup_many(self.points),(None,[None]*7))
    def test_outside(self): self.assertEqual(il.lookup_many([(12,80)])[1],[None])
    def test_night_only_and_no_double_count(self):
        s=il.lookup_many(self.points)[1][0]
        for period,nearest,expected in [('day',{},0),('night',{},.5),('night',{'road_lit_no':0},0),('night',{'street_lamps':0},1)]:
            a=scoring.assess_sample(nearest,{},rc.RADII,period,illumination=s); self.assertEqual(a['strengths']['lighting'],expected)
    def test_gate_and_expected_location(self):
        s=il.lookup_many(self.points)[1][0]; pop={'estimated_people_valid_cells':2484.39,'eligible_for_proxy':True}
        a=scoring.assess_sample({'hospitals':(1-.817)*1000/.8},{},rc.RADII,'night',population=pop,illumination=s)
        result=scoring.summarize([(1,a)],'night',True); self.assertEqual(result['dimensions_detected'],3); self.assertEqual(result['infrastructure_deficit'],69.7)
        self.assertIsNone(scoring.summarize([(1,scoring.assess_sample({}, {},rc.RADII,'night',illumination=s))],'night',True)['index'])
    def test_summary(self):
        src,rows=il.lookup_many(self.points[:3]); result=il.summarize(rows,[100]*3,src,False,'night'); self.assertEqual(result['proxy_eligible_coverage_pct'],66.7); self.assertEqual(result['mean_radiance'],23.85)
    def test_comparison_guard(self):
        a,b=candidate('a'),candidate('b',mean=90,tail=80)
        for r,cov in [(a,100),(b,50)]:
            r['context_assessment']['period']='night'; r['context_assessment']['context_v2']['illumination_context']={'source_file':il.SOURCE,'coverage_source':il.COVERAGE_SOURCE,'proxy_eligible_coverage_pct':cov}
        self.assertEqual(comparison.compare([a,b])['reason'],'different_illumination_coverage')
    def test_location_and_route_integration(self):
        lat,lon=self.points[0]; paths=[self.path.parent/n for n in ('infra.db','context.db')]
        for p,table,hours,rows in [(paths[0],'infrastructure','opening_hours',[('hospitals',lat,lon,'')]),(paths[1],'context','hours',[])]:
            with sqlite3.connect(p) as c:
                c.execute('CREATE TABLE metadata(key TEXT,value TEXT)'); c.executemany('INSERT INTO metadata VALUES (?,?)',[('source_file','fixture'),('schema','1'),('coverage_regions','[[12,15,79,82]]')]); c.execute(f'CREATE TABLE {table}(category TEXT,latitude REAL,longitude REAL,{hours} TEXT)'); c.executemany(f'INSERT INTO {table} VALUES (?,?,?,?)',rows)
            c.close()
        with patch.object(rc,'CONTEXT_DB',paths[1]),patch.object(rc.svc,'DB_PATH',paths[0]),patch.object(rc.pop,'lookup_many',side_effect=lambda pts:(None,[None]*len(pts))):
            result=rc.evaluate_location(lat,lon,'night')['context_v2']; route=rc.evaluate([(lat,lon),(lat-.0001,lon)],'night')['context_v2']
        self.assertEqual(result['dimension_strength_pct']['lighting'],50); self.assertEqual(result['illumination_context']['location_sample']['cloud_free_count'],87); self.assertIsNone(result['index']); self.assertEqual(route['illumination_context']['proxy_eligible_coverage_pct'],100)
