"""Tests for walking/cycling modes, via-way restrictions, opening hours, Chennai coverage, and web integration."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend.app import create_app
from backend.config import Config
from backend import database
from backend.services import offline_routing as graph, weighted_routing as w, offline_web as ow, route_context as rc
from backend.services.geospatial_service import get_demo_locations
from backend.services.project_coverage import in_chennai
from database.init_db import create_tables


class ModeAndRestrictionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'road_network.db'
        self.c = sqlite3.connect(self.db)
        self.addCleanup(self.c.close)
        self.c.executescript('''
            CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE nodes(id INTEGER PRIMARY KEY, latitude REAL, longitude REAL, region_mask INTEGER, tags_json TEXT);
            CREATE TABLE ways(id INTEGER PRIMARY KEY, highway TEXT, car_direction TEXT, tags_json TEXT);
            CREATE TABLE segments(way_id INTEGER, sequence INTEGER, from_node INTEGER, to_node INTEGER, length_m REAL, region_mask INTEGER);
            CREATE TABLE restrictions(id INTEGER PRIMARY KEY, tags_json TEXT, members_json TEXT);
        ''')
        self.c.executemany('INSERT INTO metadata VALUES (?,?)', [
            ('schema', '1'),
            ('source_file', graph.SOURCE),
            ('coverage_regions', json.dumps([[12.75, 13.35, 79.95, 80.4]])),
        ])
        self.pts = {
            1: (13.000, 80.000),
            2: (13.000, 80.005),
            3: (13.000, 80.010),
            4: (13.005, 80.005),
            5: (13.005, 80.010),
        }
        self.c.executemany('INSERT INTO nodes VALUES (?,?,?,?,?)', [(i, *pt, 1, '{}') for i, pt in self.pts.items()])
        self.c.commit()

    def add_way(self, wid, a, b, highway='residential', car_dir='both', tags=None):
        self.c.execute('INSERT INTO ways VALUES (?,?,?,?)', (wid, highway, car_dir, json.dumps(tags or {'highway': highway})))
        self.c.execute('INSERT INTO segments VALUES (?,?,?,?,?,?)', (wid, 0, a, b, graph.distance(self.pts[a], self.pts[b]), 1))
        self.c.commit()

    def test_walking_allows_steps_and_ignores_car_oneway(self):
        self.add_way(10, 1, 2, highway='residential', car_dir='forward', tags={'highway': 'residential', 'oneway': 'yes'})
        self.add_way(11, 2, 3, highway='steps', car_dir='excluded', tags={'highway': 'steps'})
        # Car cannot traverse steps or reverse oneway
        with self.assertRaises(ValueError):
            graph.run(self.pts[3], self.pts[1], self.db, travel_mode='driving')
        # Walking traverses steps and walks opposite car oneway
        res = graph.run(self.pts[3], self.pts[1], self.db, travel_mode='walking')
        self.assertTrue(res['equal_cost'])
        self.assertEqual(res['travel_mode'], 'walking')

    def test_walking_excludes_motorway_and_trunk_without_sidewalk(self):
        self.add_way(10, 1, 2, highway='motorway', car_dir='forward', tags={'highway': 'motorway', 'oneway': 'yes'})
        self.add_way(11, 2, 3, highway='trunk', car_dir='forward', tags={'highway': 'trunk', 'oneway': 'yes'})
        _, adj, _, _, _ = graph.load_graph(self.db, self.pts[1], self.pts[3], travel_mode='walking')
        self.assertEqual(len(adj), 0)
        with self.assertRaises(ValueError):
            graph.run(self.pts[1], self.pts[3], self.db, travel_mode='walking')

    def test_cycling_excludes_steps_and_honors_contraflow(self):
        self.add_way(10, 1, 2, highway='residential', car_dir='forward', tags={'highway': 'residential', 'oneway': 'yes', 'oneway:bicycle': 'no'})
        self.add_way(11, 2, 3, highway='steps', car_dir='excluded', tags={'highway': 'steps'})
        # Cycling allows contraflow 2->1
        res = graph.run(self.pts[2], self.pts[1], self.db, travel_mode='cycling')
        self.assertTrue(res['equal_cost'])
        # Cycling excludes steps 2->3
        with self.assertRaises(ValueError):
            graph.run(self.pts[1], self.pts[3], self.db, travel_mode='cycling')

    def test_walking_bollard_vs_private_gate(self):
        self.add_way(10, 1, 2, highway='footway', car_dir='excluded', tags={'highway': 'footway'})
        self.add_way(11, 2, 3, highway='footway', car_dir='excluded', tags={'highway': 'footway'})
        self.c.execute('UPDATE nodes SET tags_json=? WHERE id=2', (json.dumps({'barrier': 'bollard'}),))
        self.c.commit()
        res = graph.run(self.pts[1], self.pts[3], self.db, travel_mode='walking')
        self.assertTrue(res['equal_cost'])
        self.c.execute('UPDATE nodes SET tags_json=? WHERE id=2', (json.dumps({'barrier': 'gate', 'access': 'private'}),))
        self.c.commit()
        with self.assertRaises(ValueError):
            graph.run(self.pts[1], self.pts[3], self.db, travel_mode='walking')

    def test_via_way_restriction_blocks_sequence_only(self):
        self.add_way(10, 1, 2, highway='primary', car_dir='forward')
        self.add_way(11, 2, 3, highway='primary', car_dir='forward')
        self.add_way(12, 2, 4, highway='secondary', car_dir='forward')
        self.add_way(13, 4, 5, highway='secondary', car_dir='forward')
        self.add_way(14, 5, 3, highway='secondary', car_dir='forward')
        self.c.execute('INSERT INTO restrictions VALUES (?,?,?)', (
            1,
            json.dumps({'type': 'restriction', 'restriction': 'no_right_turn'}),
            json.dumps([['way', 10, 'from'], ['way', 12, 'via'], ['way', 13, 'to']]),
        ))
        self.c.commit()
        coords, adj, _, rules, _ = graph.load_graph(self.db, self.pts[1], self.pts[3], travel_mode='driving')
        # Straight path 1->2->3 via 10->11 remains open
        self.assertEqual(graph.search(coords, adj, rules, 1, 3)['nodes'], [1, 2, 3])
        # Turning 1->2 (way 10)->4 (way 12)->5 (way 13) is blocked (and 14 is one-way 5->3)
        with self.assertRaises(ValueError):
            graph.search(coords, adj, rules, 1, 5)


class OpeningHoursAndCoverageTests(unittest.TestCase):
    def test_osm_opening_hours_patterns(self):
        self.assertTrue(rc.scheduled_open('Mo-Su 06:00-22:00', 21 * 60, weekday=6))
        self.assertFalse(rc.scheduled_open('Mo-Su 06:00-22:00', 22 * 60 + 30, weekday=6))
        self.assertTrue(rc.scheduled_open('Mo-Su,PH 07:00-23:00', 22 * 60, weekday=2))
        self.assertTrue(rc.scheduled_open('Mo-Sa 09:00-21:00', 14 * 60, weekday=5))
        self.assertFalse(rc.scheduled_open('Mo-Sa 09:00-21:00', 14 * 60, weekday=6))
        self.assertTrue(rc.scheduled_open('Mo-Su 08:00-15:30,18:00-22:00', 20 * 60, weekday=0))
        self.assertFalse(rc.scheduled_open('Mo-Su 08:00-15:30,18:00-22:00', 16 * 60, weekday=0))
        # Backward compatibility when weekday is None for weekday-restricted strings
        self.assertIsNone(rc.scheduled_open('Mo-Fr 09:00-18:00', 10 * 60))

    def test_chennai_demo_locations(self):
        locs = get_demo_locations()
        self.assertGreaterEqual(len(locs), 4)
        for loc in locs:
            self.assertTrue(in_chennai(loc['latitude'], loc['longitude']))
            self.assertNotIn(loc['expected_risk'], ('HIGH', 'MEDIUM', 'LOW'))


class FullAppIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = (Config.SQLITE_PATH, Config.DB_ENGINE, Config.PRODUCTION, Config.PUBLIC_DEMO, database._db_mode)
        Config.SQLITE_PATH = str(Path(self.tmp.name) / 'test.db')
        Config.DB_ENGINE = 'sqlite'
        Config.PRODUCTION = False
        Config.PUBLIC_DEMO = False
        database._db_mode = None
        create_tables()
        self.app = create_app()
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def tearDown(self):
        Config.SQLITE_PATH, Config.DB_ENGINE, Config.PRODUCTION, Config.PUBLIC_DEMO, database._db_mode = self.old

    def test_cache_headers_and_routing_status(self):
        js_res = self.client.get('/js/unified_app.js')
        self.assertEqual(js_res.status_code, 200)
        self.assertIn('no-cache', js_res.headers.get('Cache-Control', ''))
        js_res.close()
        with patch.dict(os.environ, {'SAFEZONE_OFFLINE_RESEARCH': '1'}):
            st = self.client.get('/api/routes/routing-status').get_json()
            self.assertTrue(st['offline_enabled'])
            self.assertEqual(st['supported_modes'], ['driving', 'walking', 'cycling'])

    def test_provider_rejects_walking_and_csrf_enforced(self):
        # Missing CSRF -> 403
        res = self.client.post('/api/routes/safe-route', json={'origin': [13.08, 80.27], 'destination': [13.06, 80.25]})
        self.assertEqual(res.status_code, 403)
        token = self.client.get('/api/csrf').get_json()['csrf_token']
        # Provider mode rejects walking so driving routes are never labeled walking
        res2 = self.client.post(
            '/api/routes/safe-route',
            json={'origin': [13.08, 80.27], 'destination': [13.06, 80.25], 'routing_engine': 'provider', 'travel_mode': 'walking'},
            headers={'X-CSRF-Token': token},
        )
        self.assertEqual(res2.status_code, 400)

    def test_walking_mode_dispatches_to_offline_web(self):
        token = self.client.get('/api/csrf').get_json()['csrf_token']
        with patch.dict(os.environ, {'SAFEZONE_OFFLINE_RESEARCH': '1'}), patch.object(ow, 'research_routes', return_value=({'success': True, 'routes': []}, 200)) as mock_rw:
            res = self.client.post(
                '/api/routes/safe-route',
                json={'origin': [13.08, 80.27], 'destination': [13.06, 80.25], 'routing_engine': 'offline_research', 'travel_mode': 'walking', 'assessment_period': 'night'},
                headers={'X-CSRF-Token': token},
            )
            self.assertEqual(res.status_code, 200)
            mock_rw.assert_called_once_with([13.08, 80.27], [13.06, 80.25], 'night', travel_mode='walking')

    def test_public_demo_disables_offline_research(self):
        with patch.object(Config, 'PUBLIC_DEMO', True), patch.dict(os.environ, {'SAFEZONE_OFFLINE_RESEARCH': '1'}):
            app_demo = create_app()
            client_demo = app_demo.test_client()
            st = client_demo.get('/api/routes/routing-status').get_json()
            self.assertFalse(st['offline_enabled'])

    def test_navigation_hub_routes(self):
        for path in ('/dashboard', '/report', '/contacts', '/admin'):
            r = self.client.get(path, headers={'Accept': 'text/html'})
            self.assertEqual(r.status_code, 401)
            self.assertIn('text/html', r.content_type)
            self.assertIn(b'/login?next=', r.data)
        sl = self.client.get('/safelane')
        self.assertEqual(sl.status_code, 302)
        self.assertIn('/#route-planner', sl.headers.get('Location', ''))


if __name__ == '__main__':
    unittest.main()
