import hashlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from werkzeug.security import generate_password_hash

STORE_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(STORE_ROOT))
from plugin_store import create_app, encoded_manifest
from plugin_store.db import database


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.config={'TESTING':True,'SECRET_KEY':'store-test-key-with-at-least-thirty-two-bytes',
            'DATABASE_PATH':str(Path(self.temp.name)/'store.db'),'STORE_PUBLIC_URL':'http://localhost:8090',
            'ADMIN_EMAIL':'admin@example.com','ADMIN_PASSWORD_HASH':generate_password_hash('test-password-123',method='pbkdf2:sha256:10000'),
            'TRUSTED_PROXY_HOPS':0,'SEED_BUNDLED':False}
        self.app=create_app(self.config);self.client=self.app.test_client()
        self.client.get('/setup')
        with self.client.session_transaction() as session:token=session['csrf']
        response=self.client.post('/setup',data={'csrf_token':token,
            'setup_token':(Path(self.temp.name)/'.setup-token').read_text(),
            'email':'admin@example.com','password':'test-password-123','confirmation':'test-password-123'})
        self.assertEqual(response.status_code,302)
        with self.app.app_context():
            self.config['ADMIN_PASSWORD_HASH']=database().execute('SELECT password_hash FROM admins').fetchone()[0]
        self.client=self.app.test_client()

    def tearDown(self):self.temp.cleanup()

    def csrf(self):
        self.client.get('/admin/login')
        with self.client.session_transaction() as session:return session['csrf']

    def login(self):
        result=self.client.post('/admin/login',data={'csrf_token':self.csrf(),'email':'admin@example.com','password':'test-password-123'})
        self.assertEqual(result.status_code,302)
        with self.client.session_transaction() as session:self.token=session['csrf']

    def manifest(self,version='1.0.0',name='Moja aplikacja'):
        return {'manifest_version':1,'api_version':1,'id':'example-reports','name':name,'description':'Raporty dla zespołu',
            'version':version,'type':'declarative','scopes':['reports.read'],'placements':[{'id':'main','slot':'app.page','label':'Raporty','operation':'reports.summary'}],
            'views':[{'id':'main','label':'Raporty','placement':'main'}],'redirect_uris':[]}

    def row(self,table):
        with self.app.app_context():return dict(database().execute('SELECT * FROM '+table+' ORDER BY id DESC LIMIT 1').fetchone())

    def create(self):
        self.login()
        result=self.client.post('/admin/new',data={'csrf_token':self.token,'publisher':'Wydawca','category':'Raporty','manifest':json.dumps(self.manifest()),'notes':'Pierwsza wersja'})
        self.assertEqual(result.status_code,302)
        return self.row('releases')

    def publish(self,release):
        return self.client.post(f"/admin/plugins/example-reports/releases/{release['id']}/publish",data={'csrf_token':self.token,'revision':release['revision']})

    def test_drafts_are_private_and_publication_exposes_valid_digest(self):
        release=self.create()
        self.assertEqual(self.client.get('/api/v1/catalog').json['total'],0)
        self.assertEqual(self.client.get('/api/v1/plugins/example-reports').status_code,404)
        self.assertEqual(self.publish(release).status_code,302)
        item=self.client.get('/api/v1/plugins/example-reports').json
        self.assertEqual(item['manifest'],self.manifest())
        self.assertEqual(item['sha256'],hashlib.sha256(encoded_manifest(item['manifest']).encode()).hexdigest())
        self.assertEqual(self.client.get('/api/v1/catalog?limit=1').json['total'],1)
        download=self.client.get(item['manifest_url']);self.assertEqual(download.json,self.manifest())
        self.assertEqual(self.client.get(item['manifest_url'],headers={'If-None-Match':download.headers['ETag']}).status_code,304)

    def test_published_versions_are_immutable_and_new_versions_start_private(self):
        release=self.create();self.publish(release)
        self.assertEqual(self.client.get(f"/admin/plugins/example-reports/release?release_id={release['id']}").status_code,409)
        result=self.client.post('/admin/plugins/example-reports/release',data={'csrf_token':self.token,'manifest':json.dumps(self.manifest('1.0.1'))})
        self.assertEqual(result.status_code,302)
        self.assertEqual(self.client.get('/api/v1/plugins/example-reports').json['version'],'1.0.0')
        self.assertEqual(self.publish(self.row('releases')).status_code,302)
        self.assertEqual(self.client.get('/api/v1/plugins/example-reports').json['version'],'1.0.1')

    def test_withdraw_and_hide_block_downloads(self):
        release=self.create();self.publish(release);release=self.row('releases')
        result=self.client.post(f"/admin/plugins/example-reports/releases/{release['id']}/withdraw",data={'csrf_token':self.token,'revision':release['revision']})
        self.assertEqual(result.status_code,302)
        self.assertEqual(self.client.get('/api/v1/plugins/example-reports/versions/1.0.0/manifest').status_code,404)
        self.assertEqual(self.client.get('/api/v1/catalog').json['total'],0)
        self.publish(self.row('releases'));plugin=self.row('plugins')
        self.client.post('/admin/plugins/example-reports/visibility',data={'csrf_token':self.token,'active':'0','revision':plugin['revision']})
        self.assertEqual(self.client.get('/api/v1/plugins/example-reports').status_code,404)
        self.assertEqual(self.client.get('/api/v1/plugins/example-reports/versions/1.0.0/manifest').status_code,404)

    def test_authentication_and_csrf_cover_mutations(self):
        token=self.csrf()
        self.assertEqual(self.client.get('/admin').status_code,302)
        self.assertEqual(self.client.post('/admin/new',data={'csrf_token':token}).status_code,401)
        self.login()
        for path in ['/admin/new','/admin/logout','/admin/password','/admin/plugins/example-reports/visibility']:
            self.assertEqual(self.client.post(path,data={}).status_code,400)
        self.assertEqual(self.client.get('/admin/logout').status_code,405)

    def test_logout_invalidates_copied_session_and_session_is_not_plain_database_token(self):
        self.login();cookie=self.client.get_cookie(self.app.config['SESSION_COOKIE_NAME'])
        other=self.app.test_client();other.set_cookie(cookie.key,cookie.value)
        self.assertEqual(other.get('/admin').status_code,200)
        with self.client.session_transaction() as session:sid=session['sid']
        with self.app.app_context():
            self.assertNotIn(sid,str([dict(row) for row in database().execute('SELECT * FROM sessions')]))
        self.client.post('/admin/logout',data={'csrf_token':self.token})
        self.assertEqual(other.get('/admin').status_code,302)

    def test_password_rotation_ends_all_sessions(self):
        self.login();cookie=self.client.get_cookie(self.app.config['SESSION_COOKIE_NAME'])
        other=self.app.test_client();other.set_cookie(cookie.key,cookie.value)
        result=self.client.post('/admin/password',data={'csrf_token':self.token,'current_password':'test-password-123','new_password':'new-test-password-456'})
        self.assertEqual(result.status_code,302)
        self.assertEqual(other.get('/admin').status_code,302)

    def test_login_limit_is_persistent(self):
        token=self.csrf()
        for _ in range(8):self.assertEqual(self.client.post('/admin/login',data={'csrf_token':token,'email':'admin@example.com','password':'bad'}).status_code,401)
        second=create_app(self.config);client=second.test_client();client.get('/admin/login')
        with client.session_transaction() as session:token=session['csrf']
        self.assertEqual(client.post('/admin/login',data={'csrf_token':token,'email':'admin@example.com','password':'bad'}).status_code,429)

    def test_validation_does_not_save_unsafe_or_duplicate_manifest_fields(self):
        self.login()
        for raw in ['{"id":"one","id":"two"}',json.dumps(self.manifest()|{'code':'exec'}),json.dumps(self.manifest()|{'id':'../../evil'})]:
            result=self.client.post('/admin/new',data={'csrf_token':self.token,'publisher':'Wydawca','category':'Raporty','manifest':raw})
            self.assertEqual(result.status_code,200)
        with self.app.app_context():self.assertEqual(database().execute('SELECT COUNT(*) FROM plugins').fetchone()[0],0)

    def test_stale_publication_revision_is_rejected(self):
        release=self.create();self.assertEqual(self.publish(release).status_code,302)
        self.assertEqual(self.publish(release).status_code,409)

    def test_public_text_is_escaped_and_headers_restrict_execution(self):
        release=self.create()
        with self.app.app_context():
            manifest=self.manifest(name='<script>alert(1)</script>');raw=encoded_manifest(manifest)
            database().execute('UPDATE releases SET manifest=?,digest=? WHERE id=?',(raw,hashlib.sha256(raw.encode()).hexdigest(),release['id']));database().commit()
        self.publish(release);page=self.client.get('/')
        self.assertNotIn('<script>alert(1)</script>',page.text)
        self.assertIn('&lt;script&gt;',page.text)
        self.assertIn("frame-ancestors 'none'",page.headers['Content-Security-Policy'])
        self.assertEqual(self.client.get('/admin').headers['Cache-Control'],'no-store')
        self.assertEqual(self.client.get('/',headers={'Host':'evil.example.com'}).status_code,400)

    def test_restart_preserves_hidden_bundled_apps_and_existing_password(self):
        seeded=create_app(self.config|{'SEED_BUNDLED':True})
        with seeded.app_context():
            self.assertEqual(database().execute('SELECT COUNT(*) FROM plugins').fetchone()[0],len(json.loads((STORE_ROOT/'plugin_store/bundled.json').read_text(encoding='utf-8'))))
            database().execute('UPDATE plugins SET active=0 WHERE id=?',('zencrm-report-studio',));database().commit()
        restarted=create_app(self.config|{'SEED_BUNDLED':True,'ADMIN_PASSWORD_HASH':generate_password_hash('replacement-test-password')})
        with restarted.app_context():
            self.assertEqual(database().execute('SELECT active FROM plugins WHERE id=?',('zencrm-report-studio',)).fetchone()[0],0)
            self.assertEqual(database().execute('SELECT password_hash FROM admins').fetchone()[0],self.config['ADMIN_PASSWORD_HASH'])

    def test_boot_configuration_and_catalog_query_validation(self):
        with self.assertRaises(RuntimeError):create_app(self.config|{'SECRET_KEY':'short'})
        with self.assertRaises(RuntimeError):create_app(self.config|{'STORE_PUBLIC_URL':'http://plugins.zencrm.pl'})
        for query in ['page=0','limit=1000','page=1&page=2','unexpected=1']:
            self.assertEqual(self.client.get('/api/v1/catalog?'+query).status_code,400)
        self.assertEqual(self.client.get('/health').json,{'status':'ok'})

    def test_https_behind_trusted_proxy_does_not_redirect_to_itself(self):
        config=self.config|{'STORE_PUBLIC_URL':'https://plugins.zencrm.pl'}
        forwarded={'X-Forwarded-Proto':'https','X-Forwarded-For':'203.0.113.5'}
        client=create_app(config|{'TRUSTED_PROXY_HOPS':1}).test_client()
        page=client.get('/',base_url='http://plugins.zencrm.pl',headers=forwarded)
        self.assertEqual(page.status_code,200)
        self.assertNotIn('Location',page.headers)
        login=client.get('/admin/login',base_url='http://plugins.zencrm.pl',headers=forwarded)
        self.assertEqual(login.status_code,200)
        self.assertIn('Secure',login.headers['Set-Cookie'])
        insecure=client.get('/?page=2',base_url='http://plugins.zencrm.pl')
        self.assertEqual(insecure.status_code,308)
        self.assertEqual(insecure.headers['Location'],'https://plugins.zencrm.pl/?page=2')
        self.assertEqual(client.post('/admin/login',base_url='http://plugins.zencrm.pl').status_code,400)
        direct=create_app(config|{'TRUSTED_PROXY_HOPS':0}).test_client()
        self.assertEqual(direct.get('/',base_url='http://plugins.zencrm.pl',headers=forwarded).status_code,308)

    def test_catalog_filters_and_pagination(self):
        release=self.create();self.publish(release)
        self.assertEqual(self.client.get('/api/v1/catalog?q=aplikacja').json['total'],1)
        self.assertEqual(self.client.get('/api/v1/catalog?category=Integracje').json['total'],0)
        self.assertEqual(self.client.get('/api/v1/catalog?page=2&limit=1').json['items'],[])
        self.assertEqual(self.client.get('/api/v1/catalog?q=%25').json['items'],[])

    def test_manifest_contract_matches_crm_when_checkout_contains_both(self):
        crm=STORE_ROOT.parent/'app/plugins/manifest.py'
        if not crm.exists():self.skipTest('Standalone deployment has no CRM checkout')
        self.assertEqual((STORE_ROOT/'plugin_store/manifest.py').read_text(encoding='utf-8'),crm.read_text(encoding='utf-8'))


if __name__=='__main__':unittest.main()
