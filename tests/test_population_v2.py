import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.services import population_service as pop, context_scoring_v2 as scoring, route_context as rc, route_comparison_v2 as comparison
from test_route_comparison_v2 import candidate

class PopulationTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'population.db'
        p=patch.object(pop,'DB_PATH',self.path); p.start();self.addCleanup(p.stop)
        meta={'schema':'1','source_file':pop.SOURCE,'reference_year':'2025','crs':'EPSG:4326','window_pixels':'5','transform':json.dumps([1/1200,0,80,0,-1/1200,14]),'width':'1200','height':'1200','coverage_regions':'[[13,14,80,81]]'}
        with sqlite3.connect(self.path) as c:
            c.executescript('CREATE TABLE metadata(key TEXT,value TEXT); CREATE TABLE population(row INTEGER,col INTEGER,people REAL,valid_pixels INTEGER,PRIMARY KEY(row,col));')
            c.executemany('INSERT INTO metadata VALUES (?,?)',meta.items())
            c.executemany('INSERT INTO population VALUES (?,?,?,?)',[(0,0,2484.3867,25),(0,1,138.47026,18),(0,2,None,0),(0,3,0,25)])
        c.close()
        self.points=[(14-.5/1200,80+(i+.5)/1200) for i in range(5)]
    def test_lookup_and_missing(self):
        src,rows=pop.lookup_many(self.points)
        self.assertEqual(src,pop.SOURCE)
        self.assertAlmostEqual(rows[0]['estimated_people_valid_cells'],2484.3867)
        self.assertTrue(rows[0]['eligible_for_proxy']); self.assertFalse(rows[1]['eligible_for_proxy'])
        self.assertIsNone(rows[2]['estimated_people_valid_cells']); self.assertEqual(rows[3]['estimated_people_valid_cells'],0); self.assertIsNone(rows[4])
    def test_missing_database(self):
        self.path.unlink(); self.assertEqual(pop.lookup_many(self.points),(None,[None]*5))
    def test_outside_coverage(self):
        self.assertEqual(pop.lookup_many([(12,80)])[1],[None])
    def test_wrong_metadata(self):
        with sqlite3.connect(self.path) as c: c.execute("UPDATE metadata SET value='2021' WHERE key='reference_year'")
        c.close(); self.assertEqual(pop.lookup_many(self.points),(None,[None]*5))
    def test_proxy_capped_and_no_double_count(self):
        rows=pop.lookup_many(self.points)[1]
        self.assertEqual(pop.proxy(rows[0]),.6); self.assertEqual(pop.proxy(rows[1]),0)
        a=scoring.assess_sample({'residential_buildings':0},{},rc.RADII,'night',population=rows[0]); self.assertEqual(a['strengths']['settlement'],1)
        b=scoring.assess_sample({'hospitals':0},{},rc.RADII,'night',population=rows[0]); self.assertEqual(b['strengths']['settlement'],.6); self.assertIsNone(scoring.summarize([(1,b)],'night',True)['index'])
    def test_route_summary(self):
        src,rows=pop.lookup_many(self.points[:2]); s=pop.summarize(rows,[100,100],src,False)
        self.assertEqual(s['sample_coverage_pct'],100); self.assertEqual(s['proxy_eligible_coverage_pct'],50); self.assertAlmostEqual(s['mean_neighbourhood_people_valid_cells'],1311.43,places=2)
    def test_comparison_guard(self):
        a,b=candidate('a'),candidate('b',mean=90,tail=80)
        for r,cov in [(a,100),(b,50)]: r['context_assessment']['context_v2']['population_context']={'source_file':pop.SOURCE,'proxy_eligible_coverage_pct':cov}
        self.assertEqual(comparison.compare([a,b])['reason'],'different_population_coverage')
    def test_location_integration(self):
        lat,lon=self.points[0]; paths=[self.path.parent/n for n in ('infra.db','context.db')]
        for p,table,hours,rows in [(paths[0],'infrastructure','opening_hours',[('hospitals',lat,lon,'')]),(paths[1],'context','hours',[])]:
            with sqlite3.connect(p) as c:
                c.execute('CREATE TABLE metadata(key TEXT,value TEXT)'); c.executemany('INSERT INTO metadata VALUES (?,?)',[('source_file','fixture'),('schema','1'),('coverage_regions','[[12,15,79,82]]')]); c.execute(f'CREATE TABLE {table}(category TEXT,latitude REAL,longitude REAL,{hours} TEXT)'); c.executemany(f'INSERT INTO {table} VALUES (?,?,?,?)',rows)
            c.close()
        with patch.object(rc,'CONTEXT_DB',paths[1]),patch.object(rc.svc,'DB_PATH',paths[0]):
            result=rc.evaluate_location(lat,lon,'night')['context_v2']
            route=rc.evaluate([(lat,lon),(lat-.0001,lon)],'night')['context_v2']
        self.assertEqual(result['dimensions_detected'],2); self.assertEqual(result['dimension_strength_pct']['settlement'],60); self.assertIsNone(result['index']); self.assertEqual(result['population_context']['location_sample']['valid_pixels'],25)
        self.assertEqual(route['population_context']['proxy_eligible_coverage_pct'],100)

if __name__=='__main__': unittest.main()
