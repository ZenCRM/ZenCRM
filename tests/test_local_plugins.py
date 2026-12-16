import base64
import copy
import hashlib
import io
import json
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from tests import test_plugins as core
ROOT = core.ROOT
from app.extensions import db
from app.plugins.local import inspect_package, manager, LocalContext
from app.plugins.models import PluginApp, PluginGrant


class LocalPluginsTests(unittest.TestCase):
    post = core.PluginTest.post

    def setUp(self):
        core.PluginTest.setUp(self)
        self.folder = tempfile.TemporaryDirectory(dir=ROOT/'generated', prefix='local-plugin-tests-')
        self.app.config['PLUGINS_DIRECTORY'] = self.folder.name

    def tearDown(self):
        core.PluginTest.tearDown(self); self.folder.cleanup()

    def package(self, app_id='my-client-summary', version='1.0.0', extras=None):
        files = {p.relative_to(ROOT/'plugins/examples/local').as_posix():p.read_bytes()
                 for p in (ROOT/'plugins/examples/local').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        manifest = json.loads(files['manifest.json']); manifest.update(id=app_id, version=version)
        files['manifest.json'] = json.dumps(manifest).encode(); files.update(extras or {})
        result=io.BytesIO()
        with zipfile.ZipFile(result, 'w') as archive:
            for name, value in files.items(): archive.writestr(name, value)
        return result.getvalue()

    def upload(self, raw=None, **form):
        return self.client.post('/api/plugins/packages', data={'package':(io.BytesIO(raw or self.package()),'plugin.zip'),
            'trusted_code':'true', **form}, headers=self.headers['admin'])

    def enabled(self, raw=None):
        uploaded=self.upload(raw); self.assertEqual(uploaded.status_code,201,uploaded.json)
        record=uploaded.json; app_id=record['id']
        result=self.post('/apps/'+app_id+'/install', {'revision':record['revision'],'scopes':record['manifest']['scopes'],'allowed_users':[self.users['employee'].id,self.users['admin'].id]})
        self.assertEqual(result.status_code,200,result.json)
        result=self.post('/apps/'+app_id+'/enable', {'revision':result.json['revision']}); self.assertEqual(result.status_code,200,result.json)
        for name in ('employee','admin'):
            self.assertEqual(self.post('/apps/'+app_id+'/consent',{'revision':result.json['revision'],'scopes':record['manifest']['scopes']},name).status_code,200)
        return app_id

    def call(self, app_id, path='/api/clients', method='GET', body=None, user='employee', upload=None):
        return self.post('/apps/'+app_id+'/local/request', {'path':path,'method':method,'body':body,**({'upload':upload} if upload else {})},user)

    def decoded(self, result):
        self.assertEqual(result.status_code,200,result.json)
        return json.loads(base64.b64decode(result.json['data']))

    def test_custom_zip_runs_locally_with_scoped_data_and_survives_manager_restart(self):
        app_id=self.enabled()
        self.assertEqual(self.decoded(self.call(app_id))['total'],1)
        self.assertEqual(self.decoded(self.call(app_id,user='admin'))['total'],2)
        view=self.client.get('/plugins-local/'+app_id+'/view')
        self.assertEqual(view.status_code,200)
        self.assertIn('sandbox allow-scripts',view.headers['Content-Security-Policy'])
        self.assertNotIn('allow-same-origin',view.headers['Content-Security-Policy'])
        self.assertEqual(self.client.get('/plugins-local/'+app_id+'/api/clients').status_code,404)
        self.assertEqual(self.call(app_id,user='other').status_code,403)
        self.app.extensions.pop('local_plugins')
        self.assertEqual(self.decoded(self.call(app_id))['items'][0]['id'],self.own.id)

    def test_example_search_and_paging_keep_user_scope(self):
        app_id = self.enabled()
        self.assertEqual(self.decoded(self.call(app_id, '/api/clients?search=Other'))['total'], 0)
        result = self.decoded(self.call(app_id, '/api/clients?search=Other', user='admin'))
        self.assertEqual([row['name'] for row in result['items']], ['Other'])
        self.assertEqual(self.decoded(self.call(app_id, '/api/clients?page=2'))['items'], [])
        for page in ('0', 'abc', '100001'):
            self.assertEqual(self.call(app_id, '/api/clients?page=' + page).json['status'], 400)

    def test_revoke_disable_and_stale_context_block_data(self):
        app_id=self.enabled(); grant=PluginGrant.query.filter_by(app_id=app_id,user_id=self.users['employee'].id).first()
        ctx=LocalContext(manager(),app_id,grant.id)
        self.client.delete('/api/plugins/apps/'+app_id+'/consent',headers=self.headers['employee'])
        self.assertEqual(self.call(app_id).status_code,403)
        with self.assertRaises(Exception): ctx.call('clients.list')
        record=db.session.get(PluginApp,app_id)
        self.post('/apps/'+app_id+'/consent',{'revision':record.revision,'scopes':record.manifest['scopes']},'employee')
        with self.assertRaises(Exception): ctx.check()
        self.assertEqual(self.call(app_id).status_code,200)
        self.assertEqual(self.post('/apps/'+app_id+'/disable',{'revision':record.revision}).status_code,200)
        self.assertEqual(self.call(app_id).status_code,403)
        self.assertEqual(self.client.get('/plugins-local/'+app_id+'/view').status_code,404)

    def test_update_requires_disabled_revision_and_rollback_preserves_private_data(self):
        app_id=self.enabled(); first=manager().ready(db.session.get(PluginApp,app_id))[0]
        manager().vault.put('test-owner','private',{'secret':'preserve'},0)
        self.assertEqual(self.upload(self.package(version='1.0.1'),revision='1').status_code,409)
        record=db.session.get(PluginApp,app_id)
        disabled=self.post('/apps/'+app_id+'/disable',{'revision':record.revision}).json
        update=self.upload(self.package(version='1.0.1'),revision=str(disabled['revision']))
        self.assertEqual(update.status_code,201,update.json)
        self.assertFalse(update.json['installed']);self.assertFalse(update.json['enabled'])
        rollback=self.post('/apps/'+app_id+'/packages/activate',{'revision':update.json['revision'],'sha256':first,'trusted_code':True})
        self.assertEqual(rollback.status_code,200,rollback.json); self.assertEqual(rollback.json['manifest']['version'],'1.0.0')
        self.assertEqual(manager().vault.get('test-owner','private')[0],{'secret':'preserve'})
        raw=(Path(self.folder.name)/'private.db').read_bytes()
        self.assertNotIn(b'preserve',raw)

    def test_unsafe_archives_and_unapproved_code_are_rejected_without_executing(self):
        for name in ('../escape.py','plugin/../../escape.py','C:/escape.py','plugin/CON.py','plugin/.env'):
            with self.subTest(name=name),self.assertRaises(ValueError): inspect_package(self.package(extras={name:b'bad'}))
        # zipfile normalizes native separators when writing on Windows; forge both ZIP headers instead.
        with self.assertRaises(ValueError):
            inspect_package(self.package(extras={'plugin/escape.py':b'bad'}).replace(b'plugin/escape.py', b'plugin\\escape.py'))
        raw=self.package(extras={'plugin/marker.py':b'raise RuntimeError("executed")'})
        self.assertEqual(self.upload(raw,trusted_code='false').status_code,400)
        self.assertFalse((Path(self.folder.name)/'my-client-summary').exists())
        response=self.client.post('/api/plugins/packages',data={'package':(io.BytesIO(raw),'plugin.zip'),'trusted_code':'true'},headers=self.headers['employee'])
        self.assertEqual(response.status_code,403)
        self.assertEqual(self.upload(raw).status_code,201)
        self.assertNotIn('executed',str(self.app.extensions))

    def test_tampered_files_and_missing_package_fail_closed(self):
        app_id=self.enabled(); _,folder=manager().ready(db.session.get(PluginApp,app_id))
        (folder/'plugin/__init__.py').write_text('raise RuntimeError("tampered")')
        self.assertEqual(self.call(app_id).status_code,409)
        record=db.session.get(PluginApp,app_id); self.post('/apps/'+app_id+'/disable',{'revision':record.revision})
        record=db.session.get(PluginApp,app_id)
        self.assertEqual(self.post('/apps/'+app_id+'/enable',{'revision':record.revision}).status_code,409)

    def test_store_checks_reviewed_package_hash_before_local_install(self):
        from app.plugins.marketplace import save_store_config,store_config
        from app.plugins.local import canonical
        save_store_config({'url':'https://plugins.zencrm.pl','revision':''})
        raw=self.package();manifest,_,digest=inspect_package(raw)
        entry={'id':manifest['id'],'version':manifest['version'],'manifest':manifest,'sha256':hashlib.sha256(canonical(manifest)).hexdigest(),
            'publisher':'Example','category':'Integracje','assets':[{'kind':'package','url':'/assets/'+'a'*32,'sha256':digest,'size':len(raw)}]}
        payload={key:entry[key] for key in ('id','version','sha256')};payload.update(store_revision=store_config()['revision'],trusted_code=True,package_sha256=digest)
        with patch('app.plugins.marketplace.get_document',side_effect=[entry,raw+b'changed']):
            self.assertEqual(self.post('/marketplace/import',payload).status_code,409)
        self.assertIsNone(db.session.get(PluginApp,manifest['id']))
        with patch('app.plugins.marketplace.get_document',side_effect=[entry,raw]):
            result=self.post('/marketplace/import',payload)
        self.assertEqual(result.status_code,201,result.json)
        self.assertEqual(manager().ready(db.session.get(PluginApp,manifest['id']))[0],digest)

    def test_fakturownia_drive_and_reports_load_from_delivered_packages(self):
        for identifier in ('zencrm-fakturownia','zencrm-google-drive','zencrm-report-studio','zencrm-sheets'):
            with self.subTest(app=identifier):
                app_id=self.enabled((ROOT/'plugin-store/plugin_store/packages'/(identifier+'.zip')).read_bytes())
                view=self.client.get('/plugins-local/'+app_id+'/apps/'+app_id+'?host_origin=https://crm.example.com')
                self.assertEqual(view.status_code,200,view.get_data(as_text=True)[:250])
                self.assertIn('/plugins-local/'+app_id+'/static/runtime.js',view.get_data(as_text=True))
                self.assertEqual(self.client.get('/plugins-local/'+app_id+'/bootstrap/'+app_id+'.js?host_origin=https://crm.example.com').status_code,200)
                for asset in ('runtime.js','business.js','reports.js','alpine-3.14.9.js','plugins.css','runtime.css'):
                    response=self.client.get('/plugins-local/'+app_id+'/static/'+asset)
                    self.assertEqual(response.status_code,200,asset)
                    self.assertEqual(response.data,(ROOT/'plugin-source/zenplugins/static'/asset).read_bytes())
                if identifier=='zencrm-fakturownia':
                    self.assertFalse(self.decoded(self.call(app_id,'/api/plugins/business/fakturownia/connection'))['connected'])
                    self.assertEqual(self.call(app_id,'/api/plugins/business/brevo/connection').json['status'],403)
                elif identifier=='zencrm-google-drive':
                    self.assertFalse(self.decoded(self.call(app_id,'/api/plugins/google-drive/status'))['configured'])
                    data=self.decoded(self.call(app_id,'/api/plugins/google-drive/settings',user='admin'))
                    self.assertEqual(data['redirect_uri'],'https://crm.example.com/plugins-local/zencrm-google-drive/google/callback')
                elif identifier=='zencrm-report-studio':
                    data=self.decoded(self.call(app_id,'/api/plugins/apps/'+app_id+'/invoke',method='POST',body={'operation':'reports.summary','params':{}}))
                    self.assertEqual(data['clients'],1)

    def test_local_drive_oauth_uses_own_callback_and_cookie_and_binary_upload(self):
        from urllib.parse import urlsplit, parse_qs
        identifier=self.enabled((ROOT/'plugin-store/plugin_store/packages/zencrm-google-drive.zip').read_bytes())
        settings=self.decoded(self.call(identifier,'/api/plugins/google-drive/settings',user='admin'))
        result=self.call(identifier,'/api/plugins/google-drive/settings',method='PUT',user='admin',body={'revision':settings['revision'],'client_id':'test.apps.googleusercontent.com','client_secret':'google-private-test-secret'})
        self.assertEqual(result.json['status'],200)
        start=self.decoded(self.call(identifier,'/api/plugins/google-drive/connect',method='POST',body={}))
        path=start['authorization_url'].removeprefix('https://crm.example.com')
        popup=self.client.get(path,base_url='https://crm.example.com')
        self.assertEqual(popup.status_code,302)
        self.assertIn('Path=/plugins-local/'+identifier+'/google/callback',popup.headers['Set-Cookie'])
        state=parse_qs(urlsplit(path).query)['state'][0]
        callback='/plugins-local/'+identifier+'/google/callback?state='+state+'&code=test'
        module=manager().load(db.session.get(PluginApp,identifier)).import_name
        token={'token_type':'Bearer','access_token':'private-access','refresh_token':'private-refresh','expires_in':3600,'scope':'https://www.googleapis.com/auth/drive.file'}
        with patch(module+'.google.external',return_value=token) as provider:
            response=self.client.get(callback,base_url='https://crm.example.com')
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(provider.call_args.kwargs['form']['redirect_uri'],'https://crm.example.com/plugins-local/'+identifier+'/google/callback')
        self.assertTrue(self.decoded(self.call(identifier,'/api/plugins/google-drive/status'))['connected'])
        with patch(module+'.google.external',side_effect=[{'files':[{'id':'folder123'}]},{'id':'file123','name':'test.txt'}]) as provider:
            result=self.call(identifier,'/api/plugins/google-drive/files',method='POST',upload={'name':'test.txt','data':base64.b64encode(b'example payload').decode()})
            self.assertEqual(result.json['status'],201,result.json)
            self.assertEqual(self.decoded(result)['id'],'file123')
            self.assertIn(b'example payload',provider.call_args.kwargs['raw_body'])
        self.assertEqual(self.client.get(callback,base_url='https://crm.example.com').status_code,400)

    def test_local_fakturownia_enforces_all_invoices_and_rechecks_access_after_network(self):
        from app.models.permission import PermissionRule
        from app.utils.permissions import FAKTUROWNIA_VIEW_ALL
        identifier=self.enabled((ROOT/'plugin-store/plugin_store/packages/zencrm-fakturownia.zip').read_bytes())
        module=manager().load(db.session.get(PluginApp,identifier)).import_name
        body={'revision':0,'fields':{'origin':'https://test.fakturownia.pl','api_token':'private-api'},'events':[]}
        with patch(module+'.business.external',return_value=[]) as provider:
            saved=self.call(identifier,'/api/plugins/business/fakturownia/connection',method='PUT',body=body)
            self.assertEqual(saved.json['status'],200)
            self.assertTrue(self.decoded(saved)['connected'])
            self.assertTrue(self.decoded(saved)['configured'])
            self.assertEqual(self.decoded(saved)['fields']['api_token'],'')
            self.assertEqual(provider.call_args.args,('GET','https://test.fakturownia.pl/clients.json'))
        action={'operation':'invoices','params':{'scope':'all'}}
        with patch(module+'.business.external') as provider:
            self.assertEqual(self.call(identifier,'/api/plugins/business/fakturownia/actions',method='POST',body=action).json['status'],403)
            provider.assert_not_called()
        db.session.add(PermissionRule(role_key='employee',permission=FAKTUROWNIA_VIEW_ALL,allowed=True));db.session.commit()
        with patch(module+'.business.external',return_value=[{'id':21,'number':'FV/21','buyer_name':'Outside CRM'}]):
            result=self.call(identifier,'/api/plugins/business/fakturownia/actions',method='POST',body=action)
            self.assertEqual(result.json['status'],200,result.json);self.assertIn('FV/21',str(self.decoded(result)))
        pdf=b'%PDF-1.4\nexample invoice'
        with patch(module+'.business.external',side_effect=[{'id':21},pdf]):
            result=self.call(identifier,'/api/plugins/business/fakturownia/actions',method='POST',body={
                'operation':'pdf','params':{'scope':'all','invoice_id':21}})
            self.assertEqual(result.json['status'],200,result.json)
            self.assertEqual(result.json['content_type'],'application/pdf')
            self.assertEqual(base64.b64decode(result.json['data']),pdf)
        def revoke(*args,**kwargs):
            with self.app.app_context():
                PermissionRule.query.filter_by(role_key='employee',permission=FAKTUROWNIA_VIEW_ALL).update({'allowed':False});db.session.commit()
            return [{'id':21,'number':'Must not escape'}]
        with patch(module+'.business.external',side_effect=revoke):
            result=self.call(identifier,'/api/plugins/business/fakturownia/actions',method='POST',body=action)
            self.assertEqual(result.json['status'],403);self.assertNotIn('Must not escape',str(self.decoded(result)))

    def test_fakturownia_rejects_bad_credentials_without_reporting_connected(self):
        import importlib
        identifier=self.enabled((ROOT/'plugin-store/plugin_store/packages/zencrm-fakturownia.zip').read_bytes())
        module=manager().load(db.session.get(PluginApp,identifier)).import_name
        failure=importlib.import_module(module+'.http').ProviderFailure
        path='/api/plugins/business/fakturownia/connection'
        body={'revision':0,'fields':{'origin':'https://test.fakturownia.pl','api_token':'invalid'},'events':[]}
        with patch(module+'.business.external',side_effect=failure(401)):
            result=self.call(identifier,path,method='PUT',body=body)
        self.assertEqual(result.json['status'],409)
        status=self.decoded(self.call(identifier,path))
        self.assertFalse(status['connected']);self.assertFalse(status['configured'])
        self.assertFalse(status['secret_set']['api_token'])

    def test_report_studio_aggregate_runs_through_local_request(self):
        identifier=self.enabled((ROOT/'plugin-store/plugin_store/packages/zencrm-report-studio.zip').read_bytes())
        result=self.call(identifier,'/api/plugins/apps/'+identifier+'/invoke',method='POST',body={
            'operation':'reports.aggregate','params':{'entity':'clients','group_by':'status','date_from':None,'date_to':None,'status':'','overdue_only':False}})
        self.assertEqual(result.json['status'],200,result.json)
        self.assertEqual(self.decoded(result)['total'],1)

    def test_local_event_queue_calls_package_without_remote_backend(self):
        from app.plugins.events import emit_client_event
        from app.plugins.worker import run_once
        from app.plugins.models import PluginDelivery
        identifier=self.enabled((ROOT/'plugin-store/plugin_store/packages/zencrm-slack.zip').read_bytes())
        result=self.call(identifier,'/api/plugins/business/slack/connection',method='PUT',body={'revision':0,'fields':{'webhook':'https://hooks.slack.com/services/T/B/SECRET'},'events':['client.created.v1']})
        self.assertEqual(result.json['status'],200,result.json)
        emit_client_event('client.created.v1',self.own.id);db.session.commit()
        module=manager().load(db.session.get(PluginApp,identifier)).import_name
        with patch(module+'.business.external',return_value={'ok':True}) as provider,patch('app.plugins.worker.send_event') as remote:
            self.assertEqual(run_once(),1)
            self.assertEqual(PluginDelivery.query.one().status,'delivered')
            provider.assert_called_once();remote.assert_not_called()

    def test_custom_capabilities_are_namespaced_reviewed_and_enforced(self):
        from app.plugins.manifest import validate_manifest
        manifest=json.loads((ROOT/'plugins/examples/local/manifest.json').read_text())
        scope='plugin.my-client-summary.export';manifest['scopes'].append(scope)
        manifest['scope_descriptions']={scope:'Eksport klientów'}
        code=(ROOT/'plugins/examples/local/plugin/__init__.py').read_text(encoding='utf-8').replace("return jsonify(host.current().call", "host.current().require('"+scope+"')\n        return jsonify(host.current().call")
        identifier=self.enabled(self.package(extras={'manifest.json':json.dumps(manifest).encode(),'plugin/__init__.py':code.encode()}))
        result=self.client.get('/api/plugins/catalog',headers=self.headers['admin'])
        self.assertEqual(result.json['apps'][0]['scope_descriptions'][scope],'Eksport klientów')
        self.assertEqual(self.call(identifier).json['status'],200)
        record=db.session.get(PluginApp,identifier)
        self.post('/apps/'+identifier+'/consent',{'revision':record.revision,'scopes':['app.identity','clients.read']},'employee')
        self.assertEqual(self.call(identifier).json['status'],403)
        for invalid in ('plugin.other-app.export','clients.read'):
            wrong=copy.deepcopy(manifest);wrong['scope_descriptions']={invalid:'Forged label'}
            with self.assertRaises(ValueError):validate_manifest(wrong)
