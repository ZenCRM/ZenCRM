import unittest
from io import BytesIO
from urllib.parse import urlsplit,parse_qs
from unittest.mock import patch
from tests.plugin_runtime_fixtures import RuntimeFixture
from zenplugins import google as drive
from zenplugins.context import owner_key
from zenplugins.http import ProviderFailure
from app.extensions import db
from app.plugins.models import PluginGrant


class GoogleDriveTests(RuntimeFixture,unittest.TestCase):
    def settings(self,user='admin'):
        return self.client.get('/api/plugins/google-drive/settings',headers=self.headers[user])

    def save_settings(self,client_id='panel.apps.googleusercontent.com',secret='panel-private-secret',revision=None):
        if revision is None: revision=self.settings().json['revision']
        return self.client.put('/api/plugins/google-drive/settings',headers=self.headers['admin'],json={'client_id':client_id,'client_secret':secret,'revision':revision})

    def config(self):
        return self.vault.get(owner_key('https://crm.example.com',drive.APP_ID,0,0),'google.config')[0]

    def connect(self):
        if not self.config(): self.assertEqual(self.save_settings().status_code,200)
        response=self.post('/google-drive/connect',{},'employee')
        self.assertEqual(response.status_code,200,response.json)
        state=parse_qs(urlsplit(response.json['authorization_url']).query)['state'][0]
        start=self.runtime_client.get('/google/start',query_string={'state':state})
        self.assertEqual(start.status_code,302,start.json)
        query=parse_qs(urlsplit(start.location).query)
        self.assertEqual(query['scope'],[drive.SCOPE]);self.assertEqual(query['code_challenge_method'],['S256'])
        self.assertIn('HttpOnly',start.headers['Set-Cookie']);self.assertIn('Secure',start.headers['Set-Cookie'])
        return state

    def test_oauth_is_private_single_use_and_cookie_bound(self):
        state=self.connect()
        token={'access_token':'private-access','refresh_token':'private-refresh','expires_in':3600,'scope':drive.SCOPE,'token_type':'Bearer'}
        with patch.object(drive,'external',return_value=token) as provider:
            response=self.runtime_client.get('/google/callback',query_string={'state':state,'code':'test-code'})
            self.assertEqual(response.status_code,200,response.json)
            self.assertIn('code_verifier',provider.call_args.kwargs['form'])
        with self.vault.db() as connection:
            raw=connection.execute('SELECT encrypted FROM records WHERE key=?',(drive.KEY,)).fetchone()[0]
        self.assertNotIn('private-access',raw);self.assertNotIn('private-refresh',raw)
        self.assertEqual(self.runtime_client.get('/google/callback',query_string={'state':state,'code':'replay'}).status_code,400)
        status=self.client.get('/api/plugins/google-drive/status',headers=self.headers['employee'])
        self.assertTrue(status.json['connected']);self.assertNotIn('private-',str(status.json))

    def test_state_mismatch_denial_and_missing_cookie_never_exchange(self):
        state=self.connect()
        with patch.object(drive,'external') as provider:
            self.assertEqual(self.runtime.test_client().get('/google/callback',query_string={'state':state,'code':'test'}).status_code,400)
            self.assertEqual(self.runtime_client.get('/google/callback',query_string={'state':'x'*43,'code':'test'}).status_code,400)
            self.assertEqual(self.runtime_client.get('/google/callback',query_string={'state':state,'error':'access_denied'}).status_code,200)
            provider.assert_not_called()
        self.assertFalse(self.client.get('/api/plugins/google-drive/status',headers=self.headers['employee']).json['connected'])

    def test_private_files_query_and_safe_links(self):
        owner=self.connected_drive()
        with patch.object(drive,'external',return_value={'files':[{'id':'safe-file','name':'Report.csv','webViewLink':'https://evil.example'}]}) as provider:
            response=self.client.get('/api/plugins/google-drive/files',query_string={'search':"a'b"},headers=self.headers['employee'])
        self.assertEqual(response.status_code,200,response.json)
        self.assertEqual(response.json['files'][0]['url'],'https://drive.google.com/file/d/safe-file/view')
        self.assertIn(self.vault.get(owner,'google.tag')[0],provider.call_args.kwargs['params']['q'])
        self.assertIn("a\\'b",provider.call_args.kwargs['params']['q'])
        self.assertEqual(self.client.get('/api/plugins/google-drive/files',headers=self.headers['other']).status_code,401)

    def test_upload_creates_folder_and_tagged_file(self):
        owner=self.connected_drive()
        with patch.object(drive,'external',side_effect=[{'files':[]},{'id':'folder-id'},{'id':'report-id','name':'Report.csv'}]) as provider:
            response=self.client.post('/api/plugins/google-drive/files',data={'file':(BytesIO(b'CSV-content'),'Report.csv')},headers=self.headers['employee'])
        self.assertEqual(response.status_code,201,response.json)
        self.assertIn(b'CSV-content',provider.call_args.kwargs['raw_body'])
        self.assertIn(self.vault.get(owner,'google.tag')[0].encode(),provider.call_args.kwargs['raw_body'])
        self.assertEqual(provider.call_args.args[1],drive.UPLOAD)

    def test_disconnect_clears_locally_on_provider_failure(self):
        owner=self.connected_drive()
        with patch.object(drive,'external',side_effect=ProviderFailure(503)):
            response=self.client.delete('/api/plugins/google-drive/connection',headers=self.headers['employee'])
        self.assertEqual(response.status_code,200,response.json)
        self.assertFalse(response.json['revoked_at_google']);self.assertIsNone(self.vault.get(owner,drive.KEY)[0])

    def test_panel_settings_are_encrypted_and_hidden_from_crm(self):
        response=self.save_settings();self.assertEqual(response.status_code,200,response.json)
        self.assertTrue(response.json['secret_set']);self.assertNotIn('panel-private-secret',str(response.json))
        with self.vault.db() as connection:
            raw=connection.execute('SELECT encrypted FROM records WHERE key=?',('google.config',)).fetchone()[0]
        self.assertNotIn('panel-private-secret',raw)
        for path in ['/api/settings','/api/settings/full','/api/settings/public','/api/plugins/catalog']:
            response=self.client.get(path,headers=self.headers['admin'])
            self.assertEqual(response.status_code,200,response.json);self.assertNotIn(raw,str(response.json));self.assertNotIn('panel-private-secret',str(response.json))

    def test_panel_preserves_secret_only_for_matching_client(self):
        self.assertEqual(self.save_settings().status_code,200)
        self.assertEqual(self.save_settings(secret='').status_code,200)
        self.assertEqual(self.config()['client_secret'],'panel-private-secret')
        self.assertEqual(self.save_settings(client_id='new.apps.googleusercontent.com',secret='').status_code,400)
        self.assertEqual(self.save_settings(client_id='new.apps.googleusercontent.com',secret='new-private-secret').status_code,200)

    def test_panel_requires_admin_and_prevents_stale_overwrites(self):
        self.assertEqual(self.settings('employee').status_code,403)
        self.assertEqual(self.client.put('/api/plugins/google-drive/settings',json={},headers=self.headers['employee']).status_code,403)
        revision=self.settings().json['revision']
        self.assertEqual(self.save_settings(revision=revision).status_code,200)
        self.assertEqual(self.save_settings(secret='stale-secret',revision=revision).status_code,409)
        self.assertEqual(self.config()['client_secret'],'panel-private-secret')

    def test_config_change_invalidates_connections(self):
        self.connected_drive();self.assertEqual(self.save_settings().status_code,200)
        self.assertFalse(self.client.get('/api/plugins/google-drive/status',headers=self.headers['employee']).json['connected'])
        with patch.object(drive,'external') as provider:
            self.assertEqual(self.client.get('/api/plugins/google-drive/files',headers=self.headers['employee']).status_code,409)
            provider.assert_not_called()

    def test_revocation_during_google_request_discards_data(self):
        self.connected_drive()
        def revoke(*args,**kwargs):
            with self.app.app_context():
                grant=db.session.get(PluginGrant,self.grants['google-drive']);grant.active=False;db.session.commit()
            return {'files':[{'id':'secret-file','name':'Must not escape'}]}
        with patch.object(drive,'external',side_effect=revoke):
            response=self.client.get('/api/plugins/google-drive/files',headers=self.headers['employee'])
        self.assertEqual(response.status_code,403);self.assertNotIn('Must not escape',str(response.json))

    def test_credentials_validation_and_platform_gate(self):
        for client_id,secret in [('bad-id','secret'),('valid.apps.googleusercontent.com','a b'),('valid.apps.googleusercontent.com','x'*4097)]:
            self.assertEqual(self.save_settings(client_id,secret).status_code,400)
        self.assertEqual(self.post('/google-drive/connect',{},'employee').status_code,409)
        self.app.config['PLUGINS_ENABLED']=False
        self.assertEqual(self.client.get('/api/plugins/google-drive/status',headers=self.headers['employee']).status_code,503)
