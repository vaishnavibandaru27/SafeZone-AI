import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from backend.services import offline_routing as r


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/'road_network.db'
        self.c=sqlite3.connect(self.db); self.addCleanup(self.c.close)
        self.c.executescript('''CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE nodes(id INTEGER PRIMARY KEY,latitude REAL,longitude REAL,region_mask INTEGER,tags_json TEXT);
        CREATE TABLE ways(id INTEGER PRIMARY KEY,highway TEXT,car_direction TEXT,tags_json TEXT);
        CREATE TABLE segments(way_id INTEGER,sequence INTEGER,from_node INTEGER,to_node INTEGER,length_m REAL,region_mask INTEGER);
        CREATE TABLE restrictions(id INTEGER PRIMARY KEY,tags_json TEXT,members_json TEXT);''')
        self.c.executemany('INSERT INTO metadata VALUES (?,?)',[('schema','1'),('source_file',r.SOURCE),('coverage_regions',json.dumps([[12.75,13.35,79.95,80.4]]))])
        self.points={1:(13.0,80.0),2:(13.0,80.001),3:(13.0,80.002),4:(13.001,80.001),5:(13.001,80.002),6:(13.002,80.002)}
        self.c.executemany('INSERT INTO nodes VALUES (?,?,?,?,?)',[(i,*pt,1,'{}') for i,pt in self.points.items()])
        self.way(10,1,2); self.way(11,2,3); self.way(12,2,4); self.way(13,4,5); self.way(14,5,3)
        self.c.commit()
    def way(self,w,a,b,d='both',h='residential'):
        self.c.execute('INSERT INTO ways VALUES (?,?,?,?)',(w,h,d,'{}'))
        self.c.execute('INSERT INTO segments VALUES (?,?,?,?,?,?)',(w,0,a,b,r.distance(self.points[a],self.points[b]),1))
    def restriction(self,t,m):
        self.c.execute('INSERT INTO restrictions VALUES (?,?,?)',(1,json.dumps(t),json.dumps(m))); self.c.commit()
    def graph(self):
        return r.load_graph(self.db,self.points[1],self.points[3])
    def path(self,a=1,b=3):
        coords,adj,_,rules,_=self.graph(); return r.search(coords,adj,rules,a,b)['nodes']
    def test_equal_cost_and_geometry(self):
        path=Path(self.temp.name)/'path.geojson'; res=r.run(self.points[1],self.points[3],self.db,geometry=path)
        self.assertTrue(res['equal_cost']); self.assertEqual(res['algorithms']['astar']['path_nodes'],3)
        self.assertEqual(json.loads(path.read_text())['geometry']['coordinates'][0],[80,13])
    def test_oneway(self):
        self.c.execute("UPDATE ways SET car_direction='forward' WHERE id=10"); self.c.commit()
        self.assertEqual(self.path(),[1,2,3]); self.assertRaises(ValueError,self.path,3,1)
    def test_reverse(self):
        self.c.execute("UPDATE ways SET car_direction='reverse' WHERE id=10"); self.c.commit()
        self.assertEqual(self.path(3,1),[3,2,1]); self.assertRaises(ValueError,self.path)
    def test_no_turn(self):
        self.restriction({'type':'restriction','restriction':'no_right_turn'},[['way',10,'from'],['node',2,'via'],['way',11,'to']])
        self.assertEqual(self.path(),[1,2,4,5,3])
    def test_only_turn(self):
        self.restriction({'type':'restriction','restriction':'only_left_turn'},[['way',10,'from'],['node',2,'via'],['way',12,'to']])
        self.assertEqual(self.path(),[1,2,4,5,3])
    def test_no_u_turn(self):
        rules,_,_,_=r.restriction_rules([(json.dumps({'type':'restriction','restriction':'no_u_turn'}),json.dumps([['way',10,'from'],['node',2,'via'],['way',10,'to']]))])
        self.assertFalse(r.allowed_turn(rules,2,10,1,10,1)); self.assertTrue(r.allowed_turn(rules,2,10,1,10,3))
    def test_via_way_restriction(self):
        self.restriction({'type':'restriction','restriction':'no_right_turn'},[['way',10,'from'],['way',12,'via'],['way',13,'to']])
        self.assertEqual(self.path(),[1,2,3])
        self.c.execute("UPDATE ways SET car_direction='excluded' WHERE id=11"); self.c.commit()
        self.assertRaises(ValueError,self.path)
    def test_unsupported(self):
        self.restriction({'type':'restriction','restriction':'no_right_turn','except':'motorcar'},[['way',10,'from'],['node',2,'via'],['way',11,'to']])
        self.assertRaises(ValueError,self.path)
    def test_barrier(self):
        self.c.execute('UPDATE nodes SET tags_json=? WHERE id=2',(json.dumps({'barrier':'gate'}),)); self.c.commit()
        self.assertRaises(ValueError,self.path)
    def test_excluded_access(self):
        self.c.execute("UPDATE ways SET car_direction='excluded' WHERE id=11"); self.c.commit(); self.assertEqual(self.path(),[1,2,4,5,3])
    def test_disconnected(self):
        self.assertRaises(ValueError,self.path,1,6)
    def test_outside_and_snap(self):
        self.assertRaises(ValueError,r.load_graph,self.db,self.points[1],(17,81))
        self.assertRaises(ValueError,r.nearest,(14,81),self.points,[1])
    def test_budget(self):
        coords,adj,_,rules,_=self.graph(); self.assertRaises(ValueError,r.search,coords,adj,rules,1,3,'astar',1)

if __name__=='__main__': unittest.main()
