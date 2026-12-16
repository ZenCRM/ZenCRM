import json
import unittest
from pathlib import Path
import test_store as fixtures
from plugin_store.db import database


class LocalReleaseTests(unittest.TestCase):
    setUp = fixtures.StoreTests.setUp
    tearDown = fixtures.StoreTests.tearDown
    login = fixtures.StoreTests.login
    csrf = fixtures.StoreTests.csrf
    def test_explicit_bundled_publication_preserves_owner_old_versions_and_hidden_metadata(self):
        self.login()
        manifest=json.loads((Path(__file__).resolve().parents[1]/'plugin_store/bundled.json').read_text(encoding='utf-8'))[0]['manifest']
        old={**manifest,'version':'1.0.0','type':'declarative','scopes':['reports.read'],'placements':[],'views':[]}
        for key in ('entrypoint','package_api','public_routes','events'):old.pop(key,None)
        from plugin_store import encoded_manifest
        from plugin_store.security import digest,now
        with self.app.app_context():
            db=database(); owner=dict(db.execute('SELECT * FROM admins').fetchone());raw=encoded_manifest(old)
            db.execute('INSERT INTO plugins(id,publisher,category,active,created_at,updated_at) VALUES(?,?,?,0,?,?)',(manifest['id'],'Private publisher','Integracje',now(),now()))
            release=db.execute("INSERT INTO releases(plugin_id,version,manifest,digest,status,created_at,published_at) VALUES(?, '1.0.0',?,?,'published',?,?)",(manifest['id'],raw,digest(raw),now(),now()))
            db.execute('UPDATE plugins SET current_release=? WHERE id=?',(release.lastrowid,manifest['id']));db.commit()
        result=self.client.post('/admin/publish-bundled',data={'csrf_token':self.token})
        self.assertEqual(result.status_code,302,result.text)
        with self.app.app_context():
            self.assertEqual(dict(database().execute('SELECT * FROM admins').fetchone()),owner)
            self.assertEqual(database().execute('SELECT COUNT(*) FROM releases').fetchone()[0],13)
            plugin=database().execute('SELECT * FROM plugins WHERE id=?',(manifest['id'],)).fetchone()
            self.assertEqual(plugin['publisher'],'Private publisher');self.assertEqual(plugin['active'],0)
        self.assertEqual(self.client.post('/admin/publish-bundled',data={'csrf_token':self.token}).status_code,302)
        item=self.client.get('/api/v1/catalog').json['items'][0]
        self.assertEqual(item['version'],'2.1.4');self.assertEqual(item['delivery'],'package')
        package=next(asset for asset in item['assets'] if asset['kind']=='package')
        self.assertEqual(self.client.get(package['url']).status_code,200)
        response=self.client.post('/admin/plugins/'+item['id']+'/assets/'+package['id']+'/delete',data={'csrf_token':self.token})
        self.assertEqual(response.status_code,409)
        self.assertEqual(self.client.get(package['url']).status_code,200)

    def test_publication_requires_authenticated_admin_and_csrf(self):
        self.assertEqual(self.client.post('/admin/publish-bundled').status_code,400)
        self.login()
        self.assertEqual(self.client.post('/admin/publish-bundled',data={'csrf_token':'forged'}).status_code,400)
