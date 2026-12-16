import json
import unittest
from unittest.mock import patch
from tests import test_plugins as fixtures
from app.extensions import db
from app.plugins.bundled import seed_bundled
from tests.plugin_runtime_fixtures import RuntimeFixture
from zenplugins.registry import BUSINESS,app_id
from zenplugins.context import owner_key
from app.plugins.models import PluginApp,PluginGrant,PluginStorage,PluginDelivery
from zenplugins.business import KEY
from app.plugins.events import emit_client_event
from app.plugins.worker import run_once
from zenplugins.http import ProviderFailure
from app.models.permission import PermissionRule
from app.models.team import Team
from app.utils.permissions import FAKTUROWNIA_VIEW_ALL


class BusinessTests(RuntimeFixture,unittest.TestCase):
    def settings(self,provider,**overrides):
        definitions={'slack':{'webhook':'https://hooks.slack.com/services/T/B/SECRET'},
            'n8n':{'webhook':'https://flows.example.com/webhook/test','header_token':'private-header'},
            'fakturownia':{'origin':'https://konto.fakturownia.pl','api_token':'private-api'},
            'brevo':{'api_token':'private-api'},'woocommerce':{'origin':'https://shop.example.com','consumer_key':'private-key','consumer_secret':'private-secret'},
            'baselinker':{'api_token':'private-api'}}
        body={'revision':0,'fields':definitions[provider],'events':[]};body.update(overrides)
        if provider == 'fakturownia':
            with patch('zenplugins.business.external', return_value=[]):
                result=self.client.put('/api/plugins/business/'+provider+'/connection',json=body,headers=self.headers['employee'])
        else:
            result=self.client.put('/api/plugins/business/'+provider+'/connection',json=body,headers=self.headers['employee'])
        return result

    def action(self,provider,operation,params=None):
        return self.post('/business/'+provider+'/actions',{'operation':operation,'params':params or {}},'employee')

    def test_all_seven_are_canonical_and_have_direct_views(self):
        response=self.client.get('/api/plugins/views',headers=self.headers['employee'])
        self.assertEqual(response.status_code,200,response.json)
        entries={row['app_id']:row for row in response.json}
        for provider,definition in BUSINESS.items():
            self.assertEqual(entries[app_id(provider)]['menu'],'main')
            self.assertEqual(entries[app_id(provider)]['icon'],definition['icon'])

    def test_private_credentials_encrypted_and_not_available_to_other_user(self):
        for provider in BUSINESS:
            if provider=='sheets':continue
            response=self.settings(provider);self.assertEqual(response.status_code,200,response.json)
            self.assertNotIn('private-',str(response.json));self.assertNotIn('/SECRET',str(response.json))
            with self.vault.db() as connection:
                encrypted=connection.execute('SELECT encrypted FROM records WHERE owner=? AND key=?',(owner_key('https://crm.example.com',app_id(provider),self.users['employee'].id,self.grants[provider]),KEY)).fetchone()[0]
            self.assertNotIn('private-',encrypted);self.assertNotIn('/SECRET',encrypted)
            other=self.client.get('/api/plugins/business/'+provider+'/connection',headers=self.headers['other'])
            self.assertEqual(other.status_code,401)
        # Reserved connection keys stay unavailable even to a generic storage RPC.
        from app.plugins.operations import invoke
        from werkzeug.exceptions import HTTPException
        app=db.session.get(PluginApp,app_id('brevo'));app.manifest={**app.manifest,'scopes':[*app.manifest['scopes'],'storage']};app.approved_scopes=[*app.approved_scopes,'storage']
        app.allowed_users=[self.users['employee'].id]
        grant=db.session.get(PluginGrant,self.grants['brevo']);grant.scopes=[*grant.scopes,'storage'];db.session.commit()
        from app.plugins.policy import principal
        app,grant,user=principal(grant.id)
        self.assertEqual(invoke(app,grant,user,'storage.get',{'key':KEY}),{'key':KEY,'value':None,'revision':0})

    def test_settings_compare_and_swap_and_secret_retention(self):
        saved=self.settings('brevo');self.assertEqual(saved.status_code,200,saved.json)
        self.assertEqual(self.settings('brevo').status_code,409)
        retained=self.settings('brevo',revision=saved.json['revision'],fields={'api_token':''})
        self.assertEqual(retained.status_code,200,retained.json);self.assertTrue(retained.json['secret_set']['api_token'])
        grant=db.session.get(PluginGrant,self.grants['brevo']);grant.revision+=1;db.session.commit()
        status=self.client.get('/api/plugins/business/brevo/connection',headers=self.headers['employee'])
        self.assertEqual(status.status_code,401)

    def test_private_addresses_and_slack_lookalike_domains_rejected(self):
        for url in ['https://127.0.0.1/webhook','http://flows.example.com/webhook','https://user:password@flows.example.com/webhook','https://flows.example.com:8443/webhook']:
            self.assertEqual(self.settings('n8n',fields={'webhook':url,'header_token':''}).status_code,400,url)
        self.assertEqual(self.settings('slack',fields={'webhook':'https://hooks.slack.com.evil.com/services/T/B/X'}).status_code,400)

    def test_n8n_destination_change_does_not_forward_saved_header_token(self):
        old=self.settings('n8n')
        response=self.settings('n8n',revision=old.json['revision'],fields={'webhook':'https://new.example.com/webhook/new','header_token':''})
        self.assertEqual(response.status_code,200,response.json)
        self.assertFalse(response.json['secret_set']['header_token'])
        with patch('zenplugins.business.external',return_value={'ok':True}) as provider:
            self.assertEqual(self.action('n8n','test').status_code,200)
            self.assertNotIn('Authorization',provider.call_args.kwargs['headers'])

    def test_fakturownia_enforces_client_and_pdf_ownership(self):
        self.assertEqual(self.settings('fakturownia').status_code,200)
        with patch('zenplugins.business.external',side_effect=[[{'id':11,'tax_no':'1234567890'}],[{'id':21,'client_id':11,'number':'FV/1'},{'id':22,'client_id':999}]]) as provider:
            result=self.action('fakturownia','invoices',{'client_id':self.own.id})
            self.assertEqual(result.status_code,200,result.json);self.assertEqual([row['id'] for row in result.json['items']],[21])
            self.assertEqual(provider.call_args.kwargs['params']['client_id'],11)
        with patch('zenplugins.business.external') as provider:
            self.assertEqual(self.action('fakturownia','invoices',{'client_id':self.other.id}).status_code,404)
            provider.assert_not_called()
        with patch('zenplugins.business.external',side_effect=[[{'id':11,'tax_no':'1234567890'}],{'id':22,'client_id':999}]) as provider:
            self.assertEqual(self.action('fakturownia','pdf',{'client_id':self.own.id,'invoice_id':22}).status_code,404)
            self.assertEqual(provider.call_count,2)
        with patch('zenplugins.business.external',side_effect=[[{'id':11,'tax_no':'1234567890'}],{'id':21,'client_id':11},b'%PDF-1.7\nfixture']):
            result=self.action('fakturownia','pdf',{'client_id':self.own.id,'invoice_id':21})
            self.assertEqual(result.status_code,200);self.assertEqual(result.mimetype,'application/pdf')

    def test_invoice_filters_period_paging_and_public_fields(self):
        self.settings('fakturownia')
        invoice={'id':21,'client_id':11,'number':'FV/1','status':'paid','issue_date':'2026-10-07',
                 'payment_to':'2026-10-14','price_net':'100.00','price_gross':'123.00','paid':'123.00',
                 'currency':'PLN','buyer_name':'Own buyer','internal_secret':'do-not-expose'}
        rows=[invoice,{**invoice,'id':22,'client_id':999},{**invoice,'id':23,'status':'issued'},
              {**invoice,'id':24,'number':'FV/2'},{**invoice,'id':25,'issue_date':'2025-10-07'}]
        with patch('zenplugins.business.external',side_effect=[[{'id':11,'tax_no':'1234567890'}],rows]) as provider:
            result=self.action('fakturownia','invoices',{'client_id':self.own.id,'page':2,'number':'FV/1',
                'status':'paid','date_from':'2026-10-01','date_to':'2026-10-31'})
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual([item['id'] for item in result.json['items']],[21]);self.assertEqual(result.json['page'],2)
            self.assertEqual(result.json['items'][0]['due_date'],'2026-10-14')
            self.assertNotIn('internal_secret',str(result.json));self.assertNotIn('private-api',str(result.json))
            self.assertEqual(provider.call_args.kwargs['params'],{'client_id':11,'page':2,'per_page':25,
                'period':'more','order':'issue_date.desc','number':'FV/1','status':'paid',
                'date_from':'2026-10-01','date_to':'2026-10-31','api_token':'private-api'})
        with patch('zenplugins.business.external',side_effect=[[{'id':11,'tax_no':'1234567890'}],[]]) as provider:
            self.assertEqual(self.action('fakturownia','invoices',{'client_id':self.own.id}).status_code,200)
            self.assertEqual(provider.call_args.kwargs['params']['period'],'all')

    def test_invoice_filters_reject_invalid_input_before_provider_io(self):
        self.settings('fakturownia')
        with patch('zenplugins.business.external') as provider:
            for params in [{'date_from':'2026-10-01'}, {'date_from':'2026-02-30','date_to':'2026-10-07'},
                           {'date_from':'2026-10-08','date_to':'2026-10-07'}, {'status':'arbitrary'},
                           {'page':1000001}, {'page':True}, {'number':{'query':'unsafe'}}, {'number':'x'*121}]:
                result=self.action('fakturownia','invoices',{'client_id':self.own.id,**params})
                self.assertEqual(result.status_code,400,(params,result.json))
            provider.assert_not_called()

    def test_invoice_details_positions_are_allowlisted_and_customer_scoped(self):
        self.settings('fakturownia')
        detail={'id':21,'client_id':11,'number':'FV/1','buyer_name':'Own buyer', 'seller_name':'Seller',
                'price_gross':'123.00','currency':'PLN','api_token':'provider-secret',
                'positions':[{'name':'Service','quantity':'1','quantity_unit':'szt','tax':23,
                              'total_price_net':'100.00','total_price_gross':'123.00','secret':'hidden'}]}
        with patch('zenplugins.business.external',side_effect=[[{'id':11,'tax_no':'1234567890'}],detail]):
            result=self.action('fakturownia','invoice',{'client_id':self.own.id,'invoice_id':21})
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual(result.json['invoice']['positions'][0]['name'],'Service')
            self.assertNotIn('secret',str(result.json));self.assertNotIn('client_id',result.json['invoice'])
        for operation in ('invoice','pdf'):
            for bad in [{**detail,'client_id':999},{**detail,'id':22}]:
                with patch('zenplugins.business.external',side_effect=[[{'id':11,'tax_no':'1234567890'}],bad]) as provider:
                    result=self.action('fakturownia',operation,{'client_id':self.own.id,'invoice_id':21})
                    self.assertEqual(result.status_code,404);self.assertEqual(provider.call_count,2)
            with patch('zenplugins.business.external') as provider:
                self.assertEqual(self.action('fakturownia',operation,{'client_id':self.other.id,'invoice_id':21}).status_code,404)
                provider.assert_not_called()

    def admin_fakturownia(self):
        with patch('zenplugins.business.external', return_value=[]):
            result=self.client.put('/api/plugins/business/fakturownia/connection',json={'revision':0,
                'fields':{'origin':'https://admin.fakturownia.pl','api_token':'admin-private-api'},'events':[]},headers=self.headers['admin'])
        self.assertEqual(result.status_code,200,result.json);self.assertTrue(result.json['can_view_all_invoices'])

    def test_admin_all_invoices_does_not_require_or_filter_by_crm_customer(self):
        self.admin_fakturownia()
        records=[{'id':i,'client_id':900+i,'number':'FV/'+str(i),'buyer_name':'Buyer '+str(i)} for i in range(1,26)]
        with patch('zenplugins.business.external',return_value=records) as provider:
            result=self.post('/business/fakturownia/actions',{'operation':'invoices','params':{'scope':'all','page':101}},'admin')
            self.assertEqual(result.status_code,200,result.json);self.assertEqual(len(result.json['items']),25)
            self.assertTrue(result.json['has_more']);self.assertEqual(result.json['page'],101)
            self.assertEqual(provider.call_count,1)
            self.assertEqual(provider.call_args.args[1],'https://admin.fakturownia.pl/invoices.json')
            self.assertNotIn('client_id',provider.call_args.kwargs['params'])
            self.assertNotIn('admin-private-api',str(result.json))
        with patch('zenplugins.business.external',return_value={'id':21,'client_id':999,'positions':[]}) as provider:
            result=self.post('/business/fakturownia/actions',{'operation':'invoice','params':{'scope':'all','invoice_id':21}},'admin')
            self.assertEqual(result.status_code,200,result.json);self.assertEqual(result.json['invoice']['id'],21)
            self.assertEqual(provider.call_count,1)
        with patch('zenplugins.business.external',side_effect=[{'id':21,'client_id':999},b'%PDF-1.7\nfixture']) as provider:
            result=self.post('/business/fakturownia/actions',{'operation':'pdf','params':{'scope':'all','invoice_id':21}},'admin')
            self.assertEqual(result.status_code,200);self.assertEqual(result.mimetype,'application/pdf')
            self.assertEqual(provider.call_count,2)

    def test_all_invoices_denies_employees_and_checks_admin_role_after_io(self):
        response=self.settings('fakturownia');self.assertFalse(response.json['can_view_all_invoices'])
        with patch('zenplugins.business.external') as provider:
            for operation in ('invoices','invoice','pdf'):
                result=self.action('fakturownia',operation,{'scope':'all',**({'invoice_id':21} if operation!='invoices' else {})})
                self.assertEqual(result.status_code,403,(operation,result.json))
            provider.assert_not_called()
        self.admin_fakturownia()
        with patch('zenplugins.business.external') as provider:
            result=self.post('/business/fakturownia/actions',{'operation':'invoices','params':{'scope':'all','client_id':self.own.id}},'admin')
            self.assertEqual(result.status_code,400);provider.assert_not_called()
        def demote(*args,**kwargs):
            with self.app.app_context():
                from app.models.user import User
                user=User.query.filter_by(email='admin@example.com').one();user.role='employee';db.session.commit()
            return [{'id':21,'client_id':999,'buyer_name':'Must not escape'}]
        with patch('zenplugins.business.external',side_effect=demote):
            result=self.post('/business/fakturownia/actions',{'operation':'invoices','params':{'scope':'all'}},'admin')
            self.assertEqual(result.status_code,403);self.assertNotIn('Must not escape',str(result.json))

    def test_employee_permission_allows_full_account_list_details_and_pdf(self):
        self.settings('fakturownia')
        response=self.client.put('/api/permissions/roles/employee/rules',json={'rules':{FAKTUROWNIA_VIEW_ALL:True}},headers=self.headers['admin'])
        self.assertEqual(response.status_code,200,response.json)
        status=self.client.get('/api/plugins/business/fakturownia/connection',headers=self.headers['employee'])
        self.assertTrue(status.json['can_view_all_invoices'])
        record={'id':21,'client_id':999,'number':'Outside CRM','positions':[]}
        with patch('zenplugins.business.external',return_value=[record]) as provider:
            result=self.action('fakturownia','invoices',{'scope':'all'})
            self.assertEqual(result.status_code,200,result.json);self.assertEqual(result.json['items'][0]['id'],21)
            self.assertNotIn('client_id',provider.call_args.kwargs['params'])
        with patch('zenplugins.business.external',return_value=record):
            self.assertEqual(self.action('fakturownia','invoice',{'scope':'all','invoice_id':21}).status_code,200)
        with patch('zenplugins.business.external',side_effect=[record,b'%PDF-1.7\nfixture']):
            self.assertEqual(self.action('fakturownia','pdf',{'scope':'all','invoice_id':21}).status_code,200)
        # Full Fakturownia account access does not grant access to another CRM customer's records.
        with patch('zenplugins.business.external') as provider:
            self.assertEqual(self.action('fakturownia','invoices',{'client_id':self.other.id}).status_code,404)
            provider.assert_not_called()
        response=self.client.put('/api/permissions/roles/employee/rules',json={'rules':{FAKTUROWNIA_VIEW_ALL:None}},headers=self.headers['admin'])
        self.assertEqual(response.status_code,200,response.json)
        self.assertFalse(self.client.get('/api/plugins/business/fakturownia/connection',headers=self.headers['employee']).json['can_view_all_invoices'])
        with patch('zenplugins.business.external') as provider:
            for operation in ('invoices','invoice','pdf'):
                result=self.action('fakturownia',operation,{'scope':'all',**({'invoice_id':21} if operation!='invoices' else {})})
                self.assertEqual(result.status_code,403)
            provider.assert_not_called()

    def test_invoice_permission_revocation_or_team_denial_discards_inflight_data(self):
        self.settings('fakturownia')
        db.session.add(PermissionRule(role_key='employee',permission=FAKTUROWNIA_VIEW_ALL,allowed=True));db.session.commit()
        record={'id':21,'client_id':999,'buyer_name':'Must not escape','positions':[]}
        for operation in ('invoices','invoice','pdf'):
            def revoke(*args,**kwargs):
                with self.app.app_context():
                    PermissionRule.query.filter_by(role_key='employee',permission=FAKTUROWNIA_VIEW_ALL).update({'allowed':False});db.session.commit()
                return [record] if operation=='invoices' else record
            with patch('zenplugins.business.external',side_effect=revoke) as provider:
                result=self.action('fakturownia',operation,{'scope':'all',**({'invoice_id':21} if operation!='invoices' else {})})
                self.assertEqual(result.status_code,403);self.assertNotIn('Must not escape',str(result.json))
                self.assertEqual(provider.call_count,1)
            PermissionRule.query.filter_by(role_key='employee',permission=FAKTUROWNIA_VIEW_ALL).update({'allowed':True});db.session.commit()
        team=Team(name='Restricted accounting',members=[self.users['employee']]);db.session.add(team);db.session.flush()
        db.session.add(PermissionRule(team_id=team.id,permission=FAKTUROWNIA_VIEW_ALL,allowed=False));db.session.commit()
        status=self.client.get('/api/plugins/business/fakturownia/connection',headers=self.headers['employee'])
        self.assertFalse(status.json['can_view_all_invoices'])
        with patch('zenplugins.business.external') as provider:
            self.assertEqual(self.action('fakturownia','invoices',{'scope':'all'}).status_code,403)
            provider.assert_not_called()

    def test_brevo_selected_contact_and_woocommerce_exact_email_filter(self):
        self.settings('brevo');self.settings('woocommerce')
        with patch('zenplugins.business.external',return_value={}) as provider:
            result=self.action('brevo','sync',{'client_id':self.own.id,'list_id':5})
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual(provider.call_args.kwargs['payload'],{'email':'own@example.com','listIds':[5],'updateEnabled':True})
            self.assertEqual(provider.call_args.kwargs['headers']['api-key'],'private-api')
        with patch('zenplugins.business.external',return_value=[{'id':1,'billing':{'email':'own@example.com'}},{'id':2,'billing':{'email':'other@example.com'}}]) as provider:
            result=self.action('woocommerce','orders',{'client_id':self.own.id})
            self.assertEqual(result.status_code,200,result.json);self.assertEqual([i['id'] for i in result.json['items']],[1])
            self.assertTrue(provider.call_args.kwargs['headers']['Authorization'].startswith('Basic '))

    def test_base_catalog_stock_and_order_filter_use_official_parameters(self):
        self.settings('baselinker')
        with patch('zenplugins.business.external',return_value={'status':'SUCCESS','products':{'7':{'stock':{'bl_1':12}},'8':{'stock':{'bl_1':3}}}}) as provider:
            result=self.action('baselinker','stock',{'inventory_id':1,'product_ids':[7]})
            self.assertEqual(result.status_code,200,result.json);self.assertEqual([row['id'] for row in result.json['items']],['7'])
            self.assertEqual(json.loads(provider.call_args.kwargs['form']['parameters']),{'inventory_id':1,'filter_id':7})
        with patch('zenplugins.business.external',return_value={'status':'SUCCESS','orders':[{'order_id':9,'email':'own@example.com','payment_done':'25'},{'order_id':10,'email':'other@example.com'}]}) as provider:
            result=self.action('baselinker','orders',{'client_id':self.own.id})
            self.assertEqual(result.status_code,200,result.json);self.assertEqual(len(result.json['items']),1)
            self.assertEqual(result.json['items'][0]['paid'],'25')
            self.assertEqual(json.loads(provider.call_args.kwargs['form']['parameters'])['filter_email'],'own@example.com')
        with patch('zenplugins.business.external',return_value={'status':'SUCCESS','inventories':[{'inventory_id':1,'name':'Inventory'}]}):
            self.assertEqual(self.action('baselinker','inventories').json['items'][0]['id'],1)
        with patch('zenplugins.business.external',return_value={'status':'SUCCESS','products':{'7':{'name':'Item','sku':'SKU','stock':{'bl_1':5}}}}):
            self.assertEqual(self.action('baselinker','products',{'inventory_id':1}).json['items'][0]['name'],'Item')

    def test_inflight_revocation_drops_response_and_provider_errors_do_not_leak(self):
        self.settings('woocommerce')
        def revoke(*args,**kwargs):
            with self.app.app_context():
                grant=db.session.get(PluginGrant,self.grants['woocommerce']);grant.active=False;db.session.commit()
            return []
        with patch('zenplugins.business.external',side_effect=revoke):
            self.assertEqual(self.action('woocommerce','orders',{'client_id':self.own.id}).status_code,403)
        self.settings('brevo')
        with patch('zenplugins.business.external',side_effect=ProviderFailure(401)):
            result=self.action('brevo','lists');self.assertEqual(result.status_code,409);self.assertNotIn('private-api',result.text)

    def test_slack_and_n8n_outbox_retries_and_disconnect_cancels_queue(self):
        self.settings('slack',events=['client.created.v1']);self.settings('n8n',events=['client.created.v1'])
        emit_client_event('client.created.v1',self.own.id);db.session.commit()
        self.assertEqual(PluginDelivery.query.count(),2)
        with patch('zenplugins.business.external',return_value={'ok':True}) as provider,patch('app.plugins.worker.send_event',side_effect=self.deliver_event):
            self.assertEqual(run_once(),2)
            self.assertEqual({d.status for d in PluginDelivery.query.all()},{'delivered'})
            payloads=[call.kwargs['payload'] for call in provider.call_args_list]
            self.assertTrue(any('blocks' in body and body['blocks'][0]['text']['type']=='plain_text' for body in payloads))
            self.assertTrue(any(body.get('client',{}).get('id')==self.own.id and body.get('delivery_id') for body in payloads))
        emit_client_event('client.created.v1',self.other.id);db.session.commit();self.assertEqual(PluginDelivery.query.count(),2)
        emit_client_event('client.created.v1',self.own.id);db.session.commit()
        with patch('zenplugins.business.external',side_effect=ProviderFailure(503)),patch('app.plugins.worker.send_event',side_effect=self.deliver_event):run_once()
        self.assertEqual(PluginDelivery.query.filter_by(status='pending').count(),2)
        response=self.client.delete('/api/plugins/business/slack/connection',headers=self.headers['employee'])
        self.assertEqual(response.status_code,200);self.assertEqual(PluginDelivery.query.filter_by(status='cancelled').count(),1)

    def test_sheets_requires_drive_consent_and_exports_text_cells(self):
        result=self.action('sheets','export',{'source':'clients','title':'Test','client_ids':[self.own.id]})
        self.assertEqual(result.status_code,409)
        self.connected_drive()
        self.own.name='=IMPORTXML("secret")';db.session.commit()
        with patch('zenplugins.sheets.external',side_effect=[{'spreadsheetId':'safe-id'},{}]) as provider:
            result=self.action('sheets','export',{'source':'clients','title':'Test','client_ids':[self.own.id]})
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual(result.json['url'],'https://docs.google.com/spreadsheets/d/safe-id/edit')
            cells=provider.call_args_list[0].kwargs['payload']['sheets'][0]['data'][0]['rowData'][1]['values']
            self.assertEqual(cells[1]['userEnteredValue'],{'stringValue':self.own.name})
            self.assertNotIn('formulaValue',str(cells))
            result=self.action('sheets','export',{'source':'clients','client_ids':[self.other.id]})
            self.assertEqual(result.status_code,404)
        with patch('zenplugins.sheets.external',side_effect=[{'spreadsheetId':'report-id'},{}]):
            result=self.action('sheets','export',{'source':'report','report':{'entity':'tasks'}})
            self.assertEqual(result.status_code,200,result.json)


if __name__=='__main__':unittest.main()
