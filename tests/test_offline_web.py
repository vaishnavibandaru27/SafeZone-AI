"""Adapter tests without Flask or live databases."""
import unittest
from unittest.mock import patch
from backend.services import offline_web as web
from backend.services import weighted_routing as w
from backend.services import route_context as rc
from backend.services import offline_routing as g

START=[13,80]; END=[13,80.002]

def fixture():
    return {'routes':[{'route_id':'offline_0','distance_km':.22,'duration_minutes':1.1,'waypoints':[START,END],'context_assessment':{'context_v2':{'index':40}}}], 'route_details':[{'route_id':'offline_0','shared_length_with_fastest_pct':100}], 'comparison':{'status':'single_route','fastest_route_id':'offline_0'},'origin_snap_m':10,'destination_snap_m':20,'grid_warning':None}

class AdapterTests(unittest.TestCase):
    def test_response(self):
        with patch.object(w,'run',return_value=fixture()) as run,patch.object(web,'assess_route',return_value={'status':'unavailable'}):
            out,code=web.research_routes(START,END,'night')
        self.assertEqual(code,200); self.assertTrue(out['success']); self.assertIsNone(out['recommended_route_id']); self.assertEqual(out['comparison_v2']['status'],'single_route'); self.assertFalse(out['routes'][0]['is_safest']); self.assertIsNone(out['routes'][0]['risk_score']); self.assertEqual(out['routes'][0]['waypoints'],[START,END]); self.assertEqual(out['research_context']['origin_snap_m'],10)
        run.assert_called_once_with(START,END,'night',diverse=True,include_routes=True)
    def test_distance_and_period(self):
        for end,period in (([15,80],'night'),(START,'night'),(END,'bad')):
            self.assertEqual(web.research_routes(START,end,period)[1],400)
    def test_busy(self):
        with web._busy:
            self.assertEqual(web.research_routes(START,END,'night')[1],429)
    def test_failure_and_lock_release(self):
        with patch.object(w,'run',side_effect=ValueError('missing')):
            self.assertEqual(web.research_routes(START,END,'night')[1],503)
        self.assertFalse(web._busy.locked())
    def test_invalid_geometry(self):
        f=fixture(); f['routes'][0]['waypoints']=[[91,80],END]
        with patch.object(w,'run',return_value=f): self.assertEqual(web.research_routes(START,END,'night')[1],503)
    def test_grid_limited(self):
        f=fixture(); f['grid_warning']='missing'
        with patch.object(w,'run',return_value=f),patch.object(web,'assess_route',return_value={}):
            self.assertTrue(web.research_routes(START,END,'night')[0]['research_context']['grid_limited'])
    def test_opt_in_geometry(self):
        coords={1:tuple(START),2:tuple(END)}; adj={1:[(2,1,220,60)]}
        with patch.object(g,'load_graph',return_value=(coords,adj,{2},{},{'search_bounds':(12.99,13.01,79.99,80.01)})),patch.object(w,'SupportGrid',side_effect=ValueError('missing')),patch.object(rc,'evaluate',return_value={}):
            a=w.run(START,END,'night'); b=w.run(START,END,'night',include_routes=True)
        self.assertNotIn('routes',a);self.assertEqual(b['routes'][0]['waypoints'],[tuple(START),tuple(END)])

if __name__=='__main__': unittest.main()
