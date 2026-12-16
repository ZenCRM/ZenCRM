import sys
import tempfile
import time
import unittest
from pathlib import Path
from werkzeug.security import check_password_hash, generate_password_hash

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from plugin_store import create_app
from plugin_store.db import SCHEMA, connect, database


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.folder=Path(self.temp.name)
        self.config={'TESTING':True,'SECRET_KEY':'','DATABASE_PATH':str(self.folder/'store.db'),
            'STORE_PUBLIC_URL':'http://localhost:8090','TRUSTED_PROXY_HOPS':0,'SEED_BUNDLED':False}

    def tearDown(self):self.temp.cleanup()

    def form(self,client,**changes):
        client.get('/setup')
        with client.session_transaction() as session:csrf=session['csrf']
        return {'csrf_token':csrf,'setup_token':(self.folder/'.setup-token').read_text(),
            'email':'owner@example.com','password':'new-owner-password-123',
            'confirmation':'new-owner-password-123'}|changes

    def test_first_setup_requires_owner_link_and_csrf(self):
        app=create_app(self.config);client=app.test_client()
        self.assertEqual(client.get('/').headers['Location'],'/setup')
        self.assertEqual(client.get('/admin/login').headers['Location'],'/setup')
        data=self.form(client)
        self.assertEqual(client.post('/setup',data=data|{'csrf_token':''}).status_code,400)
        self.assertEqual(client.post('/setup',data=data|{'setup_token':'invalid'}).status_code,403)
        self.assertEqual(client.post('/setup',data=data|{'password':'short','confirmation':'short'}).status_code,400)
        self.assertEqual(client.post('/setup',data=data|{'confirmation':'different'}).status_code,400)
        with app.app_context():self.assertEqual(database().execute('SELECT COUNT(*) FROM admins').fetchone()[0],0)
        self.assertNotIn(data['setup_token'],client.get('/setup').text)
        self.assertEqual(client.get('/setup').headers['Cache-Control'],'no-store')

    def test_setup_once_across_workers_and_new_password_logs_in(self):
        app=create_app(self.config);client=app.test_client();first=self.form(client)
        other=create_app(self.config);second=other.test_client();racing=self.form(second,email='other@example.com')
        self.assertEqual(client.post('/setup',data=first).status_code,302)
        self.assertEqual(second.post('/setup',data=racing).status_code,409)
        self.assertFalse((self.folder/'.setup-token').exists())
        with app.app_context():
            row=database().execute('SELECT * FROM admins').fetchone()
            self.assertEqual(row['email'],'owner@example.com')
            self.assertTrue(check_password_hash(row['password_hash'],first['password']))
            self.assertNotEqual(row['password_hash'],first['password'])
            self.assertEqual(database().execute('SELECT COUNT(*) FROM admins').fetchone()[0],1)
            self.assertIsNone(database().execute('SELECT token_hash FROM installation').fetchone()[0])
        client.get('/admin/login')
        with client.session_transaction() as session:csrf=session['csrf']
        self.assertEqual(client.post('/admin/login',data={'csrf_token':csrf,'email':first['email'],'password':first['password']}).status_code,302)
        self.assertEqual(client.get('/admin').status_code,200)
        restarted=create_app(self.config)
        self.assertEqual(restarted.test_client().get('/setup').headers['Location'],'/admin/login')
        self.assertEqual(restarted.config['SECRET_KEY'],app.config['SECRET_KEY'])
        self.assertGreaterEqual(len(app.config['SECRET_KEY']),32)

    def test_upgrade_retains_legacy_owner_id_catalog_and_revokes_sessions(self):
        db=connect(self.config['DATABASE_PATH']);db.executescript(SCHEMA)
        db.execute('INSERT INTO admins(id,email,password_hash) VALUES(7,?,?)',('old@example.com',generate_password_hash('old-password-123')))
        db.execute('INSERT INTO sessions(token_hash,admin_id,expires_at) VALUES(?,?,?)',('old-session',7,int(time.time())+3600))
        db.execute('INSERT INTO audit(admin_id,action,created_at) VALUES(7,?,?)',('previous.action','2026-10-01T00:00:00Z'))
        db.commit();db.close()
        app=create_app(self.config|{'SEED_BUNDLED':True});client=app.test_client()
        self.assertEqual(client.post('/setup',data=self.form(client)).status_code,302)
        with app.app_context():
            db=database()
            self.assertEqual(db.execute('SELECT id,email FROM admins').fetchone()['id'],7)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM plugins').fetchone()[0],12)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT admin_id FROM audit WHERE action=?',('previous.action',)).fetchone()[0],7)

    def test_branding_uses_requested_icon_and_no_environment_account(self):
        app=create_app(self.config|{'ADMIN_EMAIL':'environment@example.com','ADMIN_PASSWORD_HASH':generate_password_hash('environment-password')})
        client=app.test_client();page=client.get('/setup')
        self.assertIn('Zen<strong>PLUGINS</strong>',page.text)
        self.assertIn('/static/icon.png',page.text)
        self.assertTrue(client.get('/static/icon.png').data.startswith(b'\x89PNG\r\n\x1a\n'))
        with app.app_context():self.assertEqual(database().execute('SELECT COUNT(*) FROM admins').fetchone()[0],0)


if __name__=='__main__':unittest.main()
