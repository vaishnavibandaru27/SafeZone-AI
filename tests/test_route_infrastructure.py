import unittest
from test_local_facilities import LocalTests
from backend.services.route_infrastructure import assess_route

class RouteTests(LocalTests):
    def test_corridor(self):
        r=assess_route([[13,80],[13.002,80]],.222)
        self.assertEqual(r['counts']['street_lamps'],1)
        self.assertEqual(r['counts']['hospitals'],1)
        self.assertEqual(r['counts']['clinics'],0)
        self.assertEqual(r['nearest_m']['hospitals'],0)
    def test_outside(self):
        self.assertEqual(assess_route([[0,0],[0,1]],100)['status'],'unavailable')
    def test_no_db(self):
        self.db.unlink()
        self.assertEqual(assess_route([[13,80],[13.002,80]],.222)['status'],'unavailable')
