import tempfile
import unittest
from pathlib import Path
from backend.config import Config
from backend import database
from database.init_db import create_tables
from backend.app import create_app

class SecurityIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=(Config.SQLITE_PATH,Config.DB_ENGINE,Config.PRODUCTION,database._db_mode)
        Config.SQLITE_PATH=str(Path(self.tmp.name)/'test.db'); Config.DB_ENGINE='sqlite'; Config.PRODUCTION=False; database._db_mode=None
        create_tables(); self.app=create_app(); self.app.config['TESTING']=True; self.client=self.app.test_client()
    def tearDown(self):
        Config.SQLITE_PATH,Config.DB_ENGINE,Config.PRODUCTION,database._db_mode=self.old; self.tmp.cleanup()
    def post(self,path,payload=None):
        token=self.client.get('/api/csrf').json['csrf_token']
        return self.client.post(path,json=payload,headers={'X-CSRF-Token':token})
    def register(self):
        return self.post('/api/register',{'name':'Test user','email':'test@example.invalid','password':'test-only-password-123','confirm_password':'test-only-password-123'})
    def test_guest_admin_denied(self):
        self.assertEqual(self.client.get('/api/admin/reports').status_code,401)
        self.assertEqual(self.client.get('/admin').status_code,401)
    def test_csrf(self):
        self.assertEqual(self.client.post('/api/register',json={}).status_code,403)
    def test_regular_user_denied(self):
        self.assertEqual(self.register().status_code,201)
        self.assertEqual(self.client.get('/api/admin/reports').status_code,403)
        self.assertEqual(self.post('/api/admin/train-model').status_code,403)
    def test_logout_revocation(self):
        self.assertEqual(self.register().status_code,201)
        cookie=self.client.get_cookie('session').value
        self.assertEqual(self.post('/api/logout').status_code,200)
        self.client.set_cookie('session',cookie)
        self.assertFalse(self.client.get('/api/user').json['authenticated'])
    def test_no_private_static(self):
        for path in ('/.env','/database/womens_safety.db','/admin.html','/.git/config'):
            self.assertEqual(self.client.get(path).status_code,404)
    def test_invalid_input(self):
        self.assertEqual(self.post('/api/check-safety',{'latitude':True,'longitude':80}).status_code,400)
