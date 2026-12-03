import json
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.services import offline_routing as g, weighted_routing as w
from backend.services import route_context as rc

class WeightedTests(unittest.TestCase):
    def setUp(self):
        self.coords={1:(13,80),2:(13,80.001),3:(13,80.002),4:(13.0002,80.001)}
        self.adj={1:[(2,10,110,20),(4,12,115,22)],2:[(3,11,110,20)],4:[(3,13,115,22)]}
        self.cost=lambda a,b,way,m,s:w.weighted_cost(s,100 if way in (12,13) else 0,1)
    def test_weighted_cost(self):
        self.assertEqual(w.weighted_cost(20,50,3),50)
        for bad in (-1,101,float('nan')): self.assertRaises(ValueError,w.weighted_cost,20,bad,1)
    def test_zero_weight(self):
        self.assertEqual(w.weighted_cost(20,0,0),20)
    def test_weight_changes_path(self):
        base=g.search(self.coords,self.adj,{},1,3)
        alt=g.search(self.coords,self.adj,{},1,3,edge_cost=self.cost)
        self.assertEqual(base['nodes'],[1,2,3]); self.assertEqual(alt['nodes'],[1,4,3]); self.assertEqual(alt['assumed_seconds'],44)
    def test_weighted_algorithms_agree(self):
        a=g.search(self.coords,self.adj,{},1,3,edge_cost=self.cost)
        b=g.search(self.coords,self.adj,{},1,3,'dijkstra',edge_cost=self.cost)
        self.assertEqual(a['objective_seconds'],b['objective_seconds'])
    def test_turn_restriction(self):
        a=g.search(self.coords,self.adj,{(4,12):[('no_right_turn',13)]},1,3,edge_cost=self.cost)
        self.assertEqual(a['nodes'],[1,2,3]); self.assertEqual(a['objective_seconds'],80); self.assertEqual(a['assumed_seconds'],40)
    def test_invalid_heuristic_cost(self):
        self.assertRaises(ValueError,g.search,self.coords,self.adj,{},1,3,edge_cost=lambda *args:0)
    def test_overlap(self):
        self.assertEqual(w.overlap([1,2,3],[1,4,3]),0); self.assertEqual(w.overlap([1,2,3],[1,2,3]),100)
    def test_generation(self):
        from types import SimpleNamespace
        grid=SimpleNamespace(stats={'cells':5},cost=lambda weight:self.cost)
        with patch.object(g,'load_graph',return_value=(self.coords,self.adj,{2,3,4},{},{'search_bounds':(12.99,13.01,79.99,80.01)})),patch.object(w,'SupportGrid',return_value=grid),patch.object(rc,'evaluate',return_value={}):
            result=w.run(self.coords[1],self.coords[3],'night')
        self.assertEqual(len(result['route_details']),2); self.assertEqual(result['generation_attempts'][1]['status'],'duplicate_geometry'); self.assertEqual(result['comparison']['status'],'not_comparable')
    def test_fallback(self):
        with patch.object(g,'load_graph',return_value=(self.coords,self.adj,{2,3,4},{},{'search_bounds':(12.99,13.01,79.99,80.01)})),patch.object(w,'SupportGrid',side_effect=ValueError('missing')),patch.object(rc,'evaluate',return_value={}):
            result=w.run(self.coords[1],self.coords[3],'night')
        self.assertEqual(result['grid_warning'],'missing'); self.assertEqual(result['comparison']['status'],'single_route')
    def test_detour(self):
        self.adj[1][1]=(4,12,115,30); self.adj[4][0]=(3,13,115,30)
        from types import SimpleNamespace
        with patch.object(g,'load_graph',return_value=(self.coords,self.adj,{2,3,4},{},{'search_bounds':(12.99,13.01,79.99,80.01)})),patch.object(w,'SupportGrid',return_value=SimpleNamespace(stats={},cost=lambda weight:self.cost)),patch.object(rc,'evaluate',return_value={}):
            result=w.run(self.coords[1],self.coords[3],'night')
        self.assertEqual(len(result['route_details']),1); self.assertEqual(result['generation_attempts'][0]['status'],'exceeds_detour_limit')
    def test_grid(self):
        with tempfile.TemporaryDirectory() as d:
            files=[Path(d)/'i.db',Path(d)/'c.db']
            for path,table,field in zip(files,('infrastructure','context'),('opening_hours','hours')):
                with closing(sqlite3.connect(path)) as c, c:
                    c.execute('CREATE TABLE metadata(key,value)');c.executemany('INSERT INTO metadata VALUES (?,?)',[('source_file',g.SOURCE),('schema','1'),('coverage_regions',json.dumps([[12.9,13.1,79.9,80.1]]))])
                    c.execute(f'CREATE TABLE {table}(category,latitude,longitude,{field})')
                    c.execute(f'INSERT INTO {table} VALUES (?,?,?,?)',('hospitals' if table=='infrastructure' else 'shops',13,80,'24/7'))
            def population(points): return 'p',[{'eligible_for_proxy':True,'estimated_people_valid_cells':1000} for _ in points]
            def light(points): return 'l',[{'eligible_for_proxy':True,'radiance':30} for _ in points]
            with patch.object(rc.svc,'DB_PATH',files[0]),patch.object(rc,'CONTEXT_DB',files[1]),patch.object(w.pop,'lookup_many',side_effect=population),patch.object(w.illum,'lookup_many',side_effect=light):
                grid=w.SupportGrid(self.coords,self.adj,(12.99,13.01,79.99,80.01),'night',w.datetime.now(rc.IST))
                self.assertGreater(grid.edge_support[(1,2)],0);self.assertGreaterEqual(grid.cost(1)(1,2,10,110,20),20)
                day=w.SupportGrid(self.coords,self.adj,(12.99,13.01,79.99,80.01),'day',w.datetime.now(rc.IST))
                self.assertNotEqual(grid.edge_support[(1,2)],day.edge_support[(1,2)])

if __name__=='__main__':unittest.main()
