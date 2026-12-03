import unittest
from unittest.mock import patch
from datetime import datetime
from backend.services import route_comparison_v2 as cv
from backend.services import routing_service as rs


def candidate(id, time=10, mean=50, tail=35, gap=0, cov=90, status='mapped_evidence', source='fixture'):
    return {'route_id':id,'duration_minutes':time,'distance_km':2,'waypoints':[[13,80],[13.01,80]],'context_assessment':{
        'source_file':source,'period':'night','scenario_time_ist':'22:00','samples':[{'v2_segment_length_m':1000},{'v2_segment_length_m':1000}],
        'context_v2':{'version':'2.0-experimental','status':status,'index':mean,'infrastructure_deficit':100-mean,'low_tail_support_index':tail,'longest_sparse_support_m':gap,'positive_indicator_coverage_pct':cov,'dimensions_detected':4}}}

class ComparisonTests(unittest.TestCase):
    def test_clear_preference(self):
        x=cv.compare([candidate('a'),candidate('b',11,75,60)])
        self.assertEqual(x['fastest_route_id'],'a')
        self.assertEqual(x['balanced_route_id'],'b')
        self.assertEqual(x['infrastructure_preferred_route_id'],'b')
    def test_weak_tail_penalty(self):
        x=cv.compare([candidate('a',10,70,0,600),candidate('b',10,60,55)])
        self.assertEqual(x['balanced_route_id'],'b')
    def test_detour_limit(self):
        x=cv.compare([candidate('a'),candidate('b',13,95,90)])
        self.assertIsNone(x['balanced_route_id'])
        self.assertEqual(x['reason'],'no_alternative_within_25_percent_extra_time')
    def test_low_coverage(self):
        x=cv.compare([candidate('a'),candidate('b',cov=59)])
        self.assertIsNone(x['infrastructure_preferred_route_id'])
    def test_coverage_difference(self):
        self.assertEqual(cv.compare([candidate('a',cov=65),candidate('b',cov=90)])['reason'],'different_positive_indicator_coverage')
    def test_source_mismatch(self):
        self.assertEqual(cv.compare([candidate('a'),candidate('b',source='other')])['reason'],'different_snapshot_or_scenario')
    def test_ties(self):
        self.assertEqual(cv.compare([candidate('a'),candidate('b')])['status'],'no_clear_preference')
    def test_single_route(self):
        self.assertEqual(cv.compare([candidate('a')])['status'],'single_route')
    def test_same_time(self):
        a,b=candidate('a'),candidate('b',11,80,70)
        now=datetime(2026,12,2,22,0,tzinfo=cv.rc.IST)
        with patch.object(cv.rc,'evaluate',side_effect=[a['context_assessment'],b['context_assessment']]) as mocked:
            self.assertEqual(cv.evaluate_candidates([a,b],'night',now)['balanced_route_id'],'b')
        self.assertTrue(all(c.args[2] is now for c in mocked.call_args_list))
    def test_invalid_metric(self):
        self.assertEqual(cv.compare([candidate('a',float('nan'))])['reason'],'invalid_travel_metrics')

class RoutingTests(unittest.TestCase):
    def setUp(self):
        for k,v in [('ROUTING_URL','https://example.invalid/route/v1/driving'),('ROUTING_MODE','driving')]:
            p=patch.object(rs.Config,k,v,create=True);p.start();self.addCleanup(p.stop)
        self.good={'geometry':{'coordinates':[[80,13],[80,13.01]]},'distance':1112,'duration':180}
    def test_dedup(self):
        with patch.object(rs,'fetch_json',return_value={'code':'Ok','routes':[self.good,self.good]}):
            r=rs.calculate_safe_routes((13,80),(13.01,80))
        self.assertTrue(r['success']);self.assertEqual(len(r['routes']),1);self.assertFalse(r['routes'][0]['is_safest']);self.assertIsNone(r['recommended_route_id'])
    def test_invalid_candidate_not_discard_all(self):
        with patch.object(rs,'fetch_json',return_value={'code':'Ok','routes':[{},self.good]}):
            self.assertTrue(rs.calculate_safe_routes((13,80),(13.01,80))['success'])
    def test_bad_snap(self):
        with patch.object(rs,'fetch_json',return_value={'code':'Ok','routes':[self.good]}):
            self.assertFalse(rs.calculate_safe_routes((13.02,80),(13.01,80))['success'])
    def test_invalid_input(self):
        with patch.object(rs,'fetch_json') as f:
            self.assertFalse(rs.calculate_safe_routes((float('nan'),80),(13.01,80))['success'])
            f.assert_not_called()
    def test_provider_failure(self):
        with patch.object(rs,'fetch_json',side_effect=OSError('offline')):
            self.assertFalse(rs.calculate_safe_routes((13,80),(13.01,80))['success'])

if __name__=='__main__':unittest.main()
