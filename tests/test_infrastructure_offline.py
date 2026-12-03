import unittest
from unittest.mock import patch
from backend.services import infrastructure_service as svc

class FacilityTests(unittest.TestCase):
    def setUp(self):
        svc._cache.clear()
        svc._last_request = -float('inf')
    def fixture(self):
        return [{'type':'node','id':1,'lat':13.01,'lon':80.01,'tags':{'amenity':'police','name':'Test police'}},
                {'type':'way','id':2,'center':{'lat':13.005,'lon':80.005},'tags':{'amenity':'hospital'}},
                {'type':'node','id':3,'lat':14,'lon':81,'tags':{'amenity':'clinic'}},
                {'type':'node','id':4,'lat':13,'lon':80,'tags':{'amenity':'restaurant'}},
                {'type':'node','id':5,'lat':float('nan'),'lon':80,'tags':{'amenity':'police'}}]
    def test_filter_and_sort(self):
        items = svc.parse_elements(self.fixture()+self.fixture(),13,80)
        self.assertEqual([x['type'] for x in items],['Hospital','Police station'])
        self.assertIsNone(items[0]['opening_hours'])
        self.assertEqual(items[0]['distance_kind'],'straight_line')
    def test_cache_and_unknown_risk(self):
        with patch.object(svc,'fetch_elements',return_value=(self.fixture(),'test-time',None)) as f:
            result=svc.nearby_facilities_online(13,80)
            svc.nearby_facilities_online(13,80)
            self.assertEqual(f.call_count,1)
            self.assertEqual(result['counts']['Hospital'],1)
            self.assertIsNone(result['risk_score'])
            self.assertEqual(result['risk_status'],'data_insufficient')
    def test_invalid_coordinates(self):
        for lat,lon in [(91,80),(13,181),(float('nan'),80),(True,80)]:
            with self.assertRaises(ValueError): svc.nearby_facilities_online(lat,lon)
    def test_provider_failure(self):
        with patch.object(svc,'fetch_elements',side_effect=OSError):
            with self.assertRaises(OSError): svc.nearby_facilities_online(13,80)
    def test_empty_result_not_safe(self):
        with patch.object(svc,'fetch_elements',return_value=([],'test-time',None)):
            result=svc.nearby_facilities_online(13,80)
            self.assertEqual(result['facilities'],[])
            self.assertIsNone(result['risk_score'])
    def test_throttle(self):
        with patch.object(svc,'fetch_elements',return_value=([],'test-time',None)):
            svc.nearby_facilities_online(13,80)
            with self.assertRaises(RuntimeError): svc.nearby_facilities_online(14,80)
if __name__=='__main__': unittest.main()
