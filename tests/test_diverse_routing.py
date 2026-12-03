import unittest
from types import SimpleNamespace
from unittest.mock import patch
from backend.services import weighted_routing as w, offline_routing as g, route_context as rc

class DiversityTests(unittest.TestCase):
    def setUp(self):
        self.coords={1:(13,80),2:(13,80.001),3:(13,80.002),4:(13.0002,80.001)}
        self.adj={1:[(2,10,110,20),(4,12,115,22)],2:[(3,11,110,20)],4:[(3,13,115,22)]}
        self.grid=SimpleNamespace(stats={},cost=lambda weight:lambda a,b,way,m,s:s)
    def run_fixture(self,rules=None,diverse=True):
        with patch.object(g,'load_graph',return_value=(self.coords,self.adj,{2,3,4},rules or {},{'search_bounds':(12.99,13.01,79.99,80.01)})),patch.object(w,'SupportGrid',return_value=self.grid),patch.object(rc,'evaluate',return_value={}) as evaluate:
            out=w.run(self.coords[1],self.coords[3],'night',diverse=diverse)
        self.assertEqual(evaluate.call_count,len(out['route_details']))
        return out
    def test_distinct_path(self):
        out=self.run_fixture()
        self.assertEqual(len(out['route_details']),2)
        self.assertEqual(out['route_details'][1]['generation_strategy'],'overlap_penalty')
        self.assertEqual(out['route_details'][1]['shared_length_with_fastest_pct'],0)
        self.assertIsNone(out['comparison']['infrastructure_preferred_route_id'])
    def test_opt_in(self):
        self.assertEqual(len(self.run_fixture(diverse=False)['route_details']),1)
    def test_detour(self):
        self.adj[1][1]=(4,12,115,30);self.adj[4][0]=(3,13,115,30)
        out=self.run_fixture()
        self.assertEqual(len(out['route_details']),1)
        self.assertIn('exceeds_detour_limit',[x['status'] for x in out['generation_attempts']])
    def test_restriction(self):
        self.assertEqual(len(self.run_fixture({(4,12):[('no_right_turn',13)]})['route_details']),1)
    def test_shared(self):
        self.assertEqual(w.shared_fraction(self.coords,[1,2,3],[3,2,1]),1)
        self.assertEqual(w.shared_fraction(self.coords,[1,2,3],[1,4,3]),0)
        self.assertEqual(w.shared_fraction(self.coords,[1,2],[1,2,3]),1)
    def test_budget(self):
        out=self.run_fixture()
        attempts=[a for a in out['generation_attempts'] if a.get('strategy')=='overlap_penalty']
        self.assertLessEqual(len(attempts),3)
        self.assertLessEqual(sum(a['status']=='accepted' for a in attempts),2)
    def test_single_corridor(self):
        self.adj[1].pop();del self.adj[4]
        out=self.run_fixture()
        self.assertEqual(len(out['route_details']),1)
        self.assertEqual(out['comparison']['status'],'single_route')

if __name__=='__main__': unittest.main()
