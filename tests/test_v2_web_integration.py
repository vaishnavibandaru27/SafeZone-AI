"""Blueprint tests. No real routing provider or real user data required."""
import unittest
from unittest.mock import patch
from flask import Flask
from backend.routes import route_routes as rr, safety_routes as sr
from backend.services import route_context as rc, route_infrastructure as ri


def route(id, time):
    return {'route_id':id, 'duration_minutes':time, 'distance_km':2,
            'waypoints':[[13,80],[13.01,80]], 'is_safest':False, 'risk_score':None}


def context(mean=60, status='mapped_evidence'):
    return {'source_file':'fixture', 'period':'night', 'scenario_time_ist':'22:00',
            'status':status, 'index':mean, 'dimensions':{'lighting':100}, 'evidence_pct':90,
            'samples':[{'v2_segment_length_m':1000},{'v2_segment_length_m':1000}],
            'context_v2':{'version':'2.0-experimental','status':status,'index':mean,
                          'infrastructure_deficit':100-mean,'low_tail_support_index':mean-10,
                          'longest_sparse_support_m':0,'positive_indicator_coverage_pct':90,'dimensions_detected':4}}


class WebTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config['TESTING'] = True
        app.register_blueprint(rr.route_bp)
        app.register_blueprint(sr.safety_bp)
        self.client = app.test_client()
        self.route_request = {'origin':[13,80], 'destination':[13.01,80], 'assessment_period':'night'}

    def post_routes(self, routes, contexts):
        with patch.object(rr, 'calculate_safe_routes',return_value={'success':True,'routes':routes,'recommended_route_id':None}), \
             patch.object(rc,'evaluate',side_effect=contexts) as evaluate, \
             patch.object(rc,'preferred_route',return_value=None), \
             patch.object(ri,'assess_route',return_value={'status':'unavailable'}):
            response=self.client.post('/api/routes/safe-route',json=self.route_request)
            self.assertEqual(response.status_code,200)
            self.assertEqual(evaluate.call_count,len(routes))
            self.assertTrue(all(c.args[1]=='night' for c in evaluate.call_args_list))
            self.assertTrue(all(c.args[2] is evaluate.call_args_list[0].args[2] for c in evaluate.call_args_list))
            return response.get_json()

    def test_compared(self):
        data=self.post_routes([route('a',10),route('b',11)],[context(40),context(80)])
        self.assertEqual(data['comparison_v2']['balanced_route_id'],'b')
        self.assertEqual(data['comparison_v2']['infrastructure_preferred_route_id'],'b')
        self.assertIsNone(data['recommended_route_id'])
        self.assertTrue(all(r['risk_score'] is None and not r['is_safest'] for r in data['routes']))
        self.assertIn('infrastructure_preferred_route_id',data) # V1 compatibility

    def test_single_route(self):
        data=self.post_routes([route('a',10)],[context()])
        self.assertEqual(data['comparison_v2']['status'],'single_route')
        self.assertIsNone(data['comparison_v2']['balanced_route_id'])

    def test_incomparable(self):
        data=self.post_routes([route('a',10),route('b',11)],[context(),context(status='limited_evidence')])
        self.assertIsNone(data['comparison_v2']['infrastructure_preferred_route_id'])

    def test_invalid_period(self):
        self.assertEqual(self.client.post('/api/routes/safe-route',json={**self.route_request,'assessment_period':'bad'}).status_code,400)
        self.assertEqual(self.client.post('/api/check-safety',json={'latitude':13,'longitude':80,'assessment_period':'bad'}).status_code,400)

    def test_location_period(self):
        ml={'risk_score':None,'risk_level':'UNKNOWN','raw_probability':None,'warning_message':'No prediction','recommendations':[]}
        with patch.object(sr,'find_nearby_incidents',return_value=([],{})), \
             patch.object(sr,'compute_risk_prediction',return_value=ml), \
             patch.object(sr,'evaluate_location',return_value=context()) as loc:
            result=self.client.post('/api/check-safety',json={'latitude':13,'longitude':80,'assessment_period':'night','datetime':'2026-12-02T14:00:00+05:30'})
        self.assertEqual(result.status_code,200)
        self.assertEqual(loc.call_args.kwargs['period'],'night')
        self.assertIn('context_v2',result.get_json()['location_context'])
        self.assertIsNone(result.get_json()['risk_assessment']['risk_score'])

if __name__=='__main__': unittest.main()
