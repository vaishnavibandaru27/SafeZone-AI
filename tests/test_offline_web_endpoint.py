"""Local Flask blueprint checks; requires the existing application environment."""
import os
import unittest
from unittest.mock import patch
from flask import Flask
from backend.routes import route_routes as rr
from backend.services import offline_web as ow

class EndpointTests(unittest.TestCase):
    def setUp(self):
        app=Flask(__name__); app.config['TESTING']=True; app.register_blueprint(rr.route_bp)
        self.client=app.test_client(); self.data={'origin':[13,80],'destination':[13,80.002],'assessment_period':'night','routing_engine':'offline_research'}
    def post(self,**kwargs): return self.client.post('/api/routes/safe-route',json=self.data,**kwargs)
    def test_disabled(self):
        with patch.dict(os.environ,{'SAFEZONE_OFFLINE_RESEARCH':'0'}): self.assertEqual(self.post().status_code,403)
    def test_remote(self):
        with patch.dict(os.environ,{'SAFEZONE_OFFLINE_RESEARCH':'1'}): self.assertEqual(self.post(environ_overrides={'REMOTE_ADDR':'192.0.2.5'}).status_code,403)
    def test_local_enabled(self):
        with patch.dict(os.environ,{'SAFEZONE_OFFLINE_RESEARCH':'1'}),patch.object(ow,'research_routes',return_value=({'success':True},200)) as f:
            self.assertEqual(self.post().status_code,200); f.assert_called_once_with([13.,80.],[13.,80.002],'night')
    def test_invalid_engine(self):
        self.data['routing_engine']='bad';self.assertEqual(self.post().status_code,400)
    def test_provider_default(self):
        del self.data['routing_engine']
        with patch.object(rr,'calculate_safe_routes',return_value={'success':False}) as f:
            self.assertEqual(self.post().status_code,503);f.assert_called_once()

    def test_chennai_only_both_engines(self):
        self.data.update(origin=[16.995,81.783],destination=[17.01,81.80])
        with patch.dict(os.environ,{'SAFEZONE_OFFLINE_RESEARCH':'1'}),patch.object(ow,'research_routes') as f,patch.object(rr,'calculate_safe_routes') as provider:
            for engine in ('provider','offline_research'):
                self.data['routing_engine']=engine
                self.assertEqual(self.post().status_code,400)
            f.assert_not_called(); provider.assert_not_called()
    def test_status(self):
        with patch.dict(os.environ,{'SAFEZONE_OFFLINE_RESEARCH':'1'}):
            data=self.client.get('/api/routes/routing-status').get_json()
            self.assertTrue(data['offline_enabled']); self.assertEqual(data['coverage'],'Chennai study region')
            self.assertFalse(self.client.get('/api/routes/routing-status',environ_overrides={'REMOTE_ADDR':'192.0.2.5'}).get_json()['offline_enabled'])
