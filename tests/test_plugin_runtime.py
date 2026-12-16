"""Independent host/runtime boundary, real PKCE flow and installation."""
import unittest
from unittest.mock import patch
from tests.plugin_runtime_fixtures import RuntimeFixture
from zenplugins.context import owner_key
from app.extensions import db
from app.plugins.models import PluginApp


class RuntimeTests(RuntimeFixture,unittest.TestCase):
    def launch(self,identifier='zencrm-fakturownia',user='employee'):
        start=self.runtime_client.post('/launch/start',json={'origin':'https://crm.example.com','app_id':identifier})
        self.assertEqual(start.status_code,200,start.json)
        data=start.json.copy();nonce=data.pop('nonce')
        code=self.core_client.post('/api/plugins/apps/'+identifier+'/authorize',json=data,headers=self.headers[user])
        self.assertEqual(code.status_code,200,code.json)
        payload={'nonce':nonce,'state':nonce,'code':code.json['code']}
        complete=self.runtime_client.post('/launch/complete',json=payload)
        self.assertEqual(complete.status_code,200,complete.json)
        self.assertEqual(set(complete.json),{'session','user'})
        self.assertNotIn('zenapp_',str(complete.json));self.assertNotIn('zenrefresh_',str(complete.json))
        return complete.json['session'],payload

    def test_pkce_launch_is_single_use_and_session_is_app_scoped(self):
        session,payload=self.launch()
        self.assertEqual(self.runtime_client.post('/launch/complete',json=payload).status_code,401)
        headers={'Authorization':'Bearer '+session}
        self.assertEqual(self.runtime_client.get('/api/plugins/business/fakturownia/connection',headers=headers).status_code,200)
        self.assertEqual(self.runtime_client.get('/api/plugins/business/brevo/connection',headers=headers).status_code,403)
        self.assertEqual(self.runtime_client.post('/api/plugins/apps/zencrm-brevo/invoke',json={'operation':'clients.list','params':{}},headers=headers).status_code,403)

    def test_unknown_crm_and_forged_state_are_rejected(self):
        self.assertEqual(self.runtime_client.post('/launch/start',json={'origin':'https://evil.example','app_id':'zencrm-fakturownia'}).status_code,403)
        start=self.runtime_client.post('/launch/start',json={'origin':'https://crm.example.com','app_id':'zencrm-fakturownia'}).json
        self.assertEqual(self.runtime_client.post('/launch/complete',json={'nonce':start['nonce'],'state':'forged','code':'fake'}).status_code,400)
        self.assertEqual(self.runtime_client.get('/apps/zencrm-fakturownia?host_origin=https://evil.example').status_code,403)
        page=self.runtime_client.get('/apps/zencrm-fakturownia?host_origin=https://crm.example.com')
        self.assertEqual(page.status_code,200);self.assertIn('frame-ancestors https://crm.example.com',page.headers['Content-Security-Policy'])

    def test_old_session_stays_invalid_after_new_consent(self):
        session,_=self.launch();old_headers={'Authorization':'Bearer '+session}
        app=db.session.get(PluginApp,'zencrm-fakturownia')
        self.core_client.delete('/api/plugins/apps/'+app.id+'/consent',headers=self.headers['employee'])
        self.assertEqual(self.post('/apps/'+app.id+'/consent',{'revision':app.revision,'scopes':app.manifest['scopes']},'employee').status_code,200)
        self.launch()
        # Force renewal from the latest encrypted credentials: identity binding
        # must still reject the UI session established before consent changed.
        with self.runtime.app_context():
            old=self.vault.session(session);old['tokens']['expires_at']=0
            replacement=self.vault.new_session('test',old,3600)
        with patch('zenplugins.business.external') as provider:
            response=self.runtime_client.get('/api/plugins/business/fakturownia/connection',headers={'Authorization':'Bearer '+replacement})
            self.assertEqual(response.status_code,403);provider.assert_not_called()

    def test_obsolete_transfer_endpoints_are_absent(self):
        self.assertEqual(self.core_client.get('/api/plugins/runtime/settings', headers=self.headers['admin']).status_code, 404)
        self.assertEqual(self.post('/runtime/migrate', {}).status_code, 404)
        self.assertEqual(self.runtime_client.post('/internal/import', json={}).status_code, 404)
        self.assertNotIn('MIGRATION_TOKEN', self.runtime.config)

    def test_new_webhook_keys_are_configured_locally_for_trusted_crm_only(self):
        runner = self.runtime.test_cli_runner()
        secret = 'new-webhook-signing-secret-with-more-than-32-characters'
        result = runner.invoke(args=['configure-webhook', '--origin', 'https://crm.example.com', '--app-id', 'zencrm-slack'], input=secret+'\n')
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertNotIn(secret, result.output)
        owner = owner_key('https://crm.example.com', 'zencrm-slack', 0, 0)
        self.assertEqual(self.vault.get(owner, 'signing')[0], secret)
        result = runner.invoke(args=['configure-webhook', '--origin', 'https://evil.example', '--app-id', 'zencrm-slack'], input=secret+'\n')
        self.assertNotEqual(result.exit_code, 0)
        self.assertIsNone(self.vault.get(owner_key('https://evil.example', 'zencrm-slack', 0, 0), 'signing')[0])

    def test_plugin_code_has_no_crm_imports_or_database_connections(self):
        root=Path(__file__).resolve().parents[1]
        for path in (root/'plugin-source/zenplugins').glob('*.py'):
            source=path.read_text(encoding='utf-8')
            self.assertNotIn('from app.',source,str(path));self.assertNotIn('from ..extensions',source,str(path))
        self.assertFalse((root/'app/plugins/business.py').exists())
        self.assertFalse((root/'frontend/js/plugins/business.js').exists())


from pathlib import Path
