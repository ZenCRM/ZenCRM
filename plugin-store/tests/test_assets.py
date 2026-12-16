import io
import json
import zipfile
from unittest.mock import patch
import unittest
import test_store as fixtures
from plugin_store.assets import inspect_package
from plugin_store.db import database


class AssetTests(unittest.TestCase):
    setUp=fixtures.StoreTests.setUp
    tearDown=fixtures.StoreTests.tearDown
    manifest=fixtures.StoreTests.manifest
    create=fixtures.StoreTests.create
    row=fixtures.StoreTests.row
    csrf=fixtures.StoreTests.csrf
    login=fixtures.StoreTests.login
    publish=fixtures.StoreTests.publish
    # Use the existing fixture without duplicating the inherited store test suite.
    def package(self,manifest=None,entries=None):
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w',zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('manifest.json',json.dumps(manifest or self.manifest()))
            for name,value in (entries or {'backend.py':'# reviewed source','README.md':'instructions'}).items():
                entry=zipfile.ZipInfo('entry');entry.filename=name;entry.orig_filename=name
                archive.writestr(entry,value)
        return raw.getvalue()

    def upload(self,release,raw,name='plugin.zip',kind='package'):
        return self.client.post('/admin/plugins/example-reports/assets',data={'csrf_token':self.token,'release_id':str(release['id']),'kind':kind,'file':(io.BytesIO(raw),name)},content_type='multipart/form-data')

    def asset_rows(self):
        with self.app.app_context():return [dict(row) for row in database().execute('SELECT * FROM assets')]

    def test_package_is_private_until_release_published_and_hidden_blocks_download(self):
        release=self.create();package=self.package();self.assertEqual(self.upload(release,package).status_code,302)
        asset=self.asset_rows()[0];url='/assets/'+asset['id']
        self.assertEqual(self.client.get(url).status_code,404)
        self.assertEqual(self.client.get('/admin/assets/'+asset['id']).status_code,200)
        self.publish(release)
        item=self.client.get('/api/v1/plugins/example-reports').json
        self.assertEqual(item['assets'][0]['sha256'],asset['sha256'])
        result=self.client.get(url);self.assertEqual(result.status_code,200);self.assertEqual(result.data,package)
        self.assertIn('attachment',result.headers['Content-Disposition'])
        self.assertEqual(result.headers['X-Content-Type-Options'],'nosniff')
        plugin=self.row('plugins')
        self.client.post('/admin/plugins/example-reports/visibility',data={'csrf_token':self.token,'revision':plugin['revision'],'active':'0'})
        self.assertEqual(self.client.get(url).status_code,404)

    def test_traversal_symlinks_duplicates_and_mismatched_manifests_rejected(self):
        release=self.create()
        for name in ['../private.py','/etc/passwd','folder\\private.py','C:/private.py']:
            self.upload(release,self.package(entries={name:'code'}));self.assertEqual(self.asset_rows(),[],name)
        self.upload(release,self.package(manifest=self.manifest('2.0.0')));self.assertEqual(self.asset_rows(),[])
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as archive:
            archive.writestr('manifest.json',json.dumps(self.manifest()))
            link=zipfile.ZipInfo('link');link.create_system=3;link.external_attr=0o120777<<16;archive.writestr(link,'/private')
        with self.assertRaises(ValueError):inspect_package(raw.getvalue(),self.manifest())
        with self.assertRaises(ValueError):inspect_package(self.package(entries={'README.md':'one','readme.md':'two'}),self.manifest())

    def test_images_documents_quota_and_csrf(self):
        release=self.create()
        raw=b'\x89PNG\r\n\x1a\nfixture'
        self.upload(release,raw,'icon.png','icon');self.upload(release,b'%PDF-1.7\nfixture','guide.pdf','document')
        self.upload(release,b'<svg onload="evil()"></svg>','icon.svg','icon');self.assertEqual(len(self.asset_rows()),2)
        self.upload(release,b'a'*(5*1024*1024+1),'large.txt','document');self.assertEqual(len(self.asset_rows()),2)
        self.publish(release)
        item=self.client.get('/api/v1/plugins/example-reports').json;self.assertTrue(item['icon_url'].startswith('/assets/'))
        self.assertEqual(self.client.get(item['icon_url']).mimetype,'image/png')
        document=next(asset for asset in item['assets'] if asset['kind']=='document')
        self.assertIn('attachment',self.client.get(document['url']).headers['Content-Disposition'])
        asset=self.asset_rows()[0]
        self.assertEqual(self.client.post('/admin/plugins/example-reports/assets/'+asset['id']+'/delete').status_code,400)
        result=self.client.post('/admin/plugins/example-reports/assets/'+asset['id']+'/delete',data={'csrf_token':self.token})
        self.assertEqual(result.status_code,302);self.assertEqual(self.client.get('/assets/'+asset['id']).status_code,404)

    def test_draft_manifest_change_blocks_publication_of_old_package(self):
        release=self.create();self.upload(release,self.package())
        self.client.post('/admin/plugins/example-reports/release',data={'csrf_token':self.token,'release_id':release['id'],'revision':release['revision'],'manifest':json.dumps(self.manifest(name='Changed'))})
        self.assertEqual(self.publish(self.row('releases')).status_code,409)
