import hashlib
import json
import unittest
from unittest.mock import Mock,patch
from tests import test_plugins as fixtures
from app.extensions import db
from app.plugins.bundled import seed_bundled
from app.plugins.manifest import validate_manifest
from app.plugins.models import PluginApp,PluginGrant
from app.plugins import marketplace


class MarketplaceTests(unittest.TestCase):
    setUp=fixtures.PluginTest.setUp
    tearDown=fixtures.PluginTest.tearDown
    remote=fixtures.PluginTest.remote

    def config(self,user='admin'):
        return self.client.get('/api/plugins/store-settings',headers=self.headers[user])

    def configure(self,url='https://plugins.zencrm.pl',revision=None):
        revision=self.config().json['revision'] if revision is None else revision
        return self.client.put('/api/plugins/store-settings',json={'url':url,'revision':revision},headers=self.headers['admin'])

    def entry(self):
        definition=validate_manifest(self.remote('marketplace-tools'))
        raw=json.dumps(definition,ensure_ascii=False,sort_keys=True,separators=(',',':'))
        return {'id':definition['id'],'version':definition['version'],'manifest':definition,'sha256':hashlib.sha256(raw.encode()).hexdigest(),
                'publisher':'Reviewed publisher','category':'Integracje'}

    def import_payload(self):
        entry=self.entry()
        return {'id':entry['id'],'version':entry['version'],'sha256':entry['sha256'],'store_revision':self.config().json['revision']}

    def test_store_config_available_while_platform_off_admin_only_and_compare_revision(self):
        self.app.config['PLUGINS_ENABLED']=False
        self.assertEqual(self.config('employee').status_code,403)
        result=self.configure();self.assertEqual(result.status_code,200)
        self.assertEqual(result.json['url'],'https://plugins.zencrm.pl')
        old=result.json['revision'];self.configure('https://another.example.com')
        stale=self.configure('https://stale.example.com',old)
        self.assertEqual(stale.status_code,409);self.assertIn('Odśwież ustawienia',stale.json['error'])
        self.assertEqual(self.client.get('/api/plugins/marketplace',headers=self.headers['admin']).status_code,503)

    def test_store_url_rejects_private_literals_credentials_and_paths(self):
        for url in ['http://plugins.zencrm.pl','https://localhost','https://127.0.0.1','https://[::1]','https://user:secret@example.com','https://example.com/path','https://example.com?token=secret','https://example.com:8443','https://example.com#fragment']:
            with self.subTest(url=url):self.assertEqual(self.configure(url).status_code,400)
        self.assertEqual(self.configure('https://Plugins.Zencrm.pl/').json['url'],'https://plugins.zencrm.pl')

    def test_catalog_import_is_separate_from_install_and_user_consent(self):
        self.configure();entry=self.entry()
        with patch.object(marketplace,'get_document',return_value={'api_version':1,'page':1,'has_more':False,'items':[entry]}):
            catalog=self.client.get('/api/plugins/marketplace',headers=self.headers['admin'])
        self.assertEqual(catalog.status_code,200,catalog.json)
        self.assertEqual(catalog.json['apps'][0]['manifest'],entry['manifest'])
        with patch.object(marketplace,'get_document',return_value=entry):
            result=self.client.post('/api/plugins/marketplace/import',json=self.import_payload(),headers=self.headers['admin'])
        self.assertEqual(result.status_code,201,result.json)
        app=db.session.get(PluginApp,entry['id'])
        self.assertFalse(app.enabled);self.assertFalse(app.installed)
        self.assertEqual(app.approved_scopes,[]);self.assertEqual(app.allowed_users,[])
        self.assertEqual(PluginGrant.query.filter_by(app_id=app.id).count(),0)

    def test_incompatible_legacy_item_does_not_block_valid_catalog_or_allow_import(self):
        self.configure();good=self.entry();old=json.loads(json.dumps(good))
        old['id']=old['manifest']['id']='old-provider'
        old['manifest']['type']='declarative';old['manifest'].pop('event_url',None)
        old['manifest']['placements']=[{'id':'main','slot':'app.page','label':'Legacy','operation':'business.test'}]
        old['manifest']['redirect_uris']=[]
        old['sha256']=hashlib.sha256(json.dumps(old['manifest'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with patch.object(marketplace,'get_document',return_value={'api_version':1,'page':1,'has_more':False,'items':[old,good]}):
            result=self.client.get('/api/plugins/marketplace?page=1',headers=self.headers['admin'])
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual([item['id'] for item in result.json['apps']],[good['id']])
        self.assertEqual(result.json['incompatible'],[{'id':'old-provider','error':'Nieprawidłowa operacja widżetu.'}])
        payload={'id':old['id'],'version':old['version'],'sha256':old['sha256'],'store_revision':self.config().json['revision']}
        with patch.object(marketplace,'get_document',return_value=old):
            self.assertEqual(self.client.post('/api/plugins/marketplace/import',json=payload,headers=self.headers['admin']).status_code,400)
        self.assertIsNone(db.session.get(PluginApp,'old-provider'))

    def test_corrupt_manifest_is_reported_without_exposing_it_or_disabling_validation(self):
        self.configure();bad=self.entry();bad['sha256']='0'*64
        with patch.object(marketplace,'get_document',return_value={'api_version':1,'page':1,'has_more':False,'items':[bad,None]}):
            result=self.client.get('/api/plugins/marketplace',headers=self.headers['admin'])
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual(result.json['apps'],[])
        self.assertEqual(len(result.json['incompatible']),2)
        self.assertNotIn('manifest',str(result.json['incompatible']))

    def test_changed_manifest_or_store_requires_fresh_review(self):
        self.configure();payload=self.import_payload();changed=self.entry();changed['sha256']='0'*64
        with patch.object(marketplace,'get_document',return_value=changed):
            result=self.client.post('/api/plugins/marketplace/import',json=payload,headers=self.headers['admin'])
        self.assertEqual(result.status_code,400)
        changed=self.entry();changed['version']='1.0.1';changed['manifest']['version']='1.0.1'
        changed['sha256']=hashlib.sha256(json.dumps(changed['manifest'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with patch.object(marketplace,'get_document',return_value=changed):
            self.assertEqual(self.client.post('/api/plugins/marketplace/import',json=payload,headers=self.headers['admin']).status_code,409)
        self.configure('https://another.example.com')
        with patch.object(marketplace,'get_document') as fetch:
            self.assertEqual(self.client.post('/api/plugins/marketplace/import',json=payload,headers=self.headers['admin']).status_code,409);fetch.assert_not_called()
        self.assertIsNone(db.session.get(PluginApp,'marketplace-tools'))

    def test_catalog_never_overwrites_bundled_or_registered_ids(self):
        self.configure();entry=self.entry()
        self.assertEqual(self.client.post('/api/plugins/apps',json=entry['manifest'],headers=self.headers['admin']).status_code,201)
        with patch.object(marketplace,'get_document',return_value={'api_version':1,'page':1,'has_more':False,'items':[entry]}):
            self.assertEqual(self.client.get('/api/plugins/marketplace',headers=self.headers['admin']).json['apps'],[])
        payload={'id':entry['id'],'version':entry['version'],'sha256':entry['sha256'],'store_revision':self.config().json['revision']}
        with patch.object(marketplace,'get_document') as fetch:
            duplicate=self.client.post('/api/plugins/marketplace/import',json=payload,headers=self.headers['admin'])
            self.assertEqual(duplicate.status_code,409);self.assertIn('już zarejestrowana',duplicate.json['error']);fetch.assert_not_called()
        duplicate=self.client.post('/api/plugins/apps',json=entry['manifest'],headers=self.headers['admin'])
        self.assertEqual(duplicate.status_code,409);self.assertIn('Wyłącz ją',duplicate.json['error'])

    def test_generic_settings_cannot_overwrite_managed_store_config(self):
        self.configure()
        result=self.client.put('/api/settings',json={'plugin_store_url':'https://malicious.example.com'},headers=self.headers['admin'])
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.config().json['url'],'https://plugins.zencrm.pl')
        self.assertNotIn('plugin_store_url',self.client.get('/api/settings',headers=self.headers['admin']).json)

    def test_provider_transport_sends_no_crm_token_and_bounds_response(self):
        self.configure();conn=Mock();conn.sock=None;response=conn.getresponse.return_value
        response.status=200;response.getheader.return_value='application/json';response.read1.side_effect=[b'{"items":[]}',b'']
        with patch.object(marketplace,'PublicHTTPS',return_value=conn):
            result=marketplace.get_document('/api/v1/catalog?page=1&limit=20')
        self.assertEqual(result,{'items':[]})
        self.assertNotIn('Authorization',conn.request.call_args.kwargs['headers'])
        self.assertNotIn('Cookie',conn.request.call_args.kwargs['headers'])
        conn.close.assert_called_once()
        for status,chunks in [(302,[b'{}',b'']),(200,[b'x'*(1024*1024+1)])]:
            conn=Mock();conn.sock=None;response=conn.getresponse.return_value;response.status=status;response.getheader.return_value='application/json';response.read1.side_effect=chunks
            with patch.object(marketplace,'PublicHTTPS',return_value=conn),self.assertRaises(Exception) as error:
                marketplace.get_document('/api/v1/catalog')
            self.assertEqual(error.exception.code,502)

    def test_dns_private_addresses_are_rejected_before_connecting(self):
        self.configure()
        with patch('app.services.mailbox_transport.socket.getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]),patch('app.services.mailbox_transport.socket.socket') as sock,self.assertRaises(Exception) as error:
            marketplace.get_document('/api/v1/catalog')
        self.assertEqual(error.exception.code,502);sock.assert_not_called()

    def test_unconfigured_and_non_admin_and_invalid_page_are_rejected(self):
        self.assertEqual(self.client.get('/api/plugins/marketplace',headers=self.headers['admin']).status_code,409)
        self.assertEqual(self.client.get('/api/plugins/marketplace',headers=self.headers['employee']).status_code,403)
        for query in ['page=0','page=6','page=1&page=2','unexpected=true']:
            self.assertEqual(self.client.get('/api/plugins/marketplace?'+query,headers=self.headers['admin']).status_code,400)
