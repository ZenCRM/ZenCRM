"""Independent business adapters. Only the runtime owns provider code and keys."""
import base64
import json
import ipaddress
import re
import secrets
from types import SimpleNamespace
from urllib.parse import urlsplit
from flask import abort
from .context import current
from .registry import BUSINESS, app_id, provider_for
from .http import external, ProviderFailure

EVENTS = {'client.created.v1','client.updated.v1','client.archived.v1'}
KEY = 'business.connection'


def can_view_all_invoices(user):
    return current().identity['permissions'].get('fakturownia.view_all_invoices', False)


def business_principal(grant_id, provider=None):
    ctx = current(); identity = ctx.check()
    actual = next((name for name in BUSINESS if app_id(name) == ctx.app_id), None)
    if not actual or (provider and actual != provider): abort(403)
    ctx.require(BUSINESS[actual]['scope'])
    app = SimpleNamespace(id=ctx.app_id, revision=identity['app_revision'])
    grant = SimpleNamespace(id=identity['grant_id'], user_id=identity['user_id'], revision=identity['grant_revision'])
    user = SimpleNamespace(id=identity['user_id'], role=identity['role'])
    return app, grant, user, actual


def binding(grant_id):
    identity = current().check()
    return {key:identity[key] for key in ('app_revision','grant_revision','password_version')}


def connection(grant_id):
    value, revision = current().vault.get(current().owner, KEY)
    return (SimpleNamespace(id=current().owner, revision=revision) if value else None), value


def status(grant_id):
    _, grant, user, provider = business_principal(grant_id)
    row, value = connection(grant_id); item = BUSINESS[provider]
    result = {'provider':provider,'name':item['name'],'connected':bool(value),'revision':row.revision if row else 0,
              'fields':{key:value['fields'].get(key,'') if value and kind=='text' else '' for key,kind in item['fields'].items()},
              'secret_set':{key:bool(value and value['fields'].get(key)) for key,kind in item['fields'].items() if kind=='secret'},
              'events':value.get('events',[]) if value else [],'supports_events':provider in ('slack','n8n')}
    if provider=='fakturownia':
        result['configured'] = bool(value and all(value.get('fields', {}).get(key) for key in item['fields']))
        result['connected'] = result['configured'] and value.get('verified') is True
        result['can_view_all_invoices']=can_view_all_invoices(user)
    if provider=='sheets':
        from .google import status as google_status
        from werkzeug.exceptions import HTTPException
        try: result['connected']=google_status(current().sibling('zencrm-google-drive'))['connected']
        except HTTPException: result['connected']=False
        result['uses_google_drive']=True
        result['report_sources']=current().call('reports.capabilities')
    return result


def normalize_url(value):
    if not isinstance(value,str) or len(value)>2048 or re.search(r'[\s\\]',value): abort(400)
    try: parts=urlsplit(value)
    except ValueError: abort(400)
    try: valid=parts.scheme=='https' and parts.hostname and not parts.username and not parts.password and parts.port in (None,443) and not parts.fragment
    except ValueError: valid=False
    if not valid or '%' in parts.netloc or parts.hostname.endswith('.'): abort(400)
    if parts.hostname=='localhost' or parts.hostname.endswith('.local'): abort(400)
    try: address=ipaddress.ip_address(parts.hostname)
    except ValueError: address=None
    if address and (not address.is_global or address.is_multicast): abort(400)
    return value


def origin(value, provider):
    value=normalize_url(value.rstrip('/')); parts=urlsplit(value)
    if parts.path or parts.query: abort(400)
    if provider=='fakturownia' and not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}\.fakturownia\.pl',parts.hostname.lower()):
        abort(400,description='Podaj adres konta w domenie fakturownia.pl.')
    return value


def webhook(value, provider):
    value=normalize_url(value); parts=urlsplit(value)
    if parts.query: abort(400)
    if provider=='slack' and (parts.hostname!='hooks.slack.com' or not re.fullmatch(r'/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+',parts.path)):
        abort(400,description='Podaj poprawny webhook Slack.')
    return value


def save(grant_id, payload):
    app,grant,user,provider=business_principal(grant_id)
    if provider=='sheets': abort(400)
    if set(payload)!={'revision','fields','events'} or type(payload['revision']) is not int or not isinstance(payload['fields'],dict): abort(400)
    definitions=BUSINESS[provider]['fields']; fields=payload['fields']
    if set(fields)!=set(definitions) or any(not isinstance(value,str) or len(value)>4096 for value in fields.values()): abort(400)
    fields={key:value.strip() for key,value in fields.items()}; old_row,old=connection(grant_id)
    if payload['revision']!=(old_row.revision if old_row else 0): abort(409)
    if 'origin' in fields: fields['origin']=origin(fields['origin'],provider)
    for key,kind in definitions.items():
        if kind!='secret': continue
        if not fields[key]:
            if not old or not old['fields'].get(key) or ('origin' in fields and fields['origin']!=old['fields'].get('origin')) or (key=='header_token' and fields.get('webhook')!=old['fields'].get('webhook')):
                if key=='header_token': continue
                abort(400,description='Podaj klucz dla tej usługi.')
            fields[key]=old['fields'][key]
        if fields[key] and any(ord(char)<33 or ord(char)>126 for char in fields[key]): abort(400)
    if 'webhook' in fields: fields['webhook']=webhook(fields['webhook'],provider)
    events=payload['events']
    if not isinstance(events,list) or len(events)>3 or any(not isinstance(event,str) or event not in EVENTS for event in events) or len(set(events))!=len(events): abort(400)
    if events and provider not in ('slack','n8n'): abort(400)
    if events: current().require('events.clients'); current().require('clients.read')
    if provider == 'fakturownia':
        expected = binding(grant_id)
        try:
            response = external('GET', fields['origin']+'/clients.json', params={'page':1,'per_page':1,'api_token':fields['api_token']})
        except ProviderFailure as error:
            if binding(grant_id) != expected: abort(403)
            abort(409 if error.status in (400,401,403) else 503,
                  description='Nie udało się połączyć z Fakturownią. Sprawdź adres konta i token API. Ustawienia nie zostały zmienione.')
        if binding(grant_id) != expected: abort(403)
        fresh_row, _ = connection(grant_id)
        if (fresh_row.revision if fresh_row else 0) != payload['revision']: abort(409)
        rows(response)
    # Subscribe before committing settings. The host must already be provisioned
    # with the remote application's webhook signing key (configure-webhook).
    old_events=old.get('events',[]) if old else []
    for event in old_events:
        if event not in events or old['fields']!=fields: current().subscription(event,False)
    for event in events: current().subscription(event,True)
    current().vault.put(current().owner,KEY,{'fields':fields,'events':events,**({'verified':True} if provider=='fakturownia' else {})},payload['revision'])
    current().audit('connection.save')
    return status(grant_id)


def disconnect(grant_id):
    _,_,_,provider=business_principal(grant_id)
    if provider=='sheets': abort(400)
    _,value=connection(grant_id)
    for event in value.get('events',[]) if value else []: current().subscription(event,False)
    current().vault.delete(current().owner,KEY)
    current().audit('connection.delete')
    return status(grant_id)


class Adapter:
    def __init__(self, grant_id):
        self.app,self.grant,self.user,self.provider=business_principal(grant_id)
        self.grant_id=grant_id; self.expected=binding(grant_id)
        row,value=connection(grant_id)
        if not value: abort(409,description='Zapisz połączenie w ustawieniach pluginu.')
        self.revision=row.revision; self.fields=value['fields']

    def check(self):
        if binding(self.grant_id)!=self.expected: abort(403)
        row,_=connection(self.grant_id)
        if not row or row.revision!=self.revision: abort(409)
        if hasattr(self,'client_id'): current().client(self.client_id)
        if getattr(self,'invoice_account_wide',False) and not can_view_all_invoices(self.user): abort(403)

    def fetch(self, method, path='', **kwargs):
        self.check(); headers={}
        if self.provider=='fakturownia':
            url=self.fields['origin']+path
            kwargs['params']={**kwargs.get('params',{}),'api_token':self.fields['api_token']}
        elif self.provider=='woocommerce':
            url=self.fields['origin']+'/wp-json/wc/v3'+path
            headers['Authorization']='Basic '+base64.b64encode((self.fields['consumer_key']+':'+self.fields['consumer_secret']).encode()).decode()
        elif self.provider=='brevo': url='https://api.brevo.com/v3'+path; headers['api-key']=self.fields['api_token']
        elif self.provider=='baselinker': url='https://api.baselinker.com/connector.php'; headers['X-BLToken']=self.fields['api_token']
        elif self.provider in ('slack','n8n'):
            url=self.fields['webhook']
            if self.provider=='n8n' and self.fields.get('header_token'): headers['Authorization']='Bearer '+self.fields['header_token']
        else: abort(400)
        try: result=external(method,url,headers=headers,**kwargs)
        except ProviderFailure as error:
            self.check()
            abort(409 if error.status in (400,401,403) else 503 if error.status==429 or error.status>=500 else 502,
                  description='Usługa odmówiła połączenia lub jest niedostępna. Sprawdź ustawienia integracji.')
        self.check()
        return result

    def base(self, method, params=None):
        value=self.fetch('POST',form={'method':method,'parameters':json.dumps(params or {})})
        if not isinstance(value,dict) or value.get('status')!='SUCCESS': abort(502)
        return value

def rows(value,maximum=100):
    if not isinstance(value,list) or len(value)>maximum or any(not isinstance(item,dict) for item in value):abort(502)
    return value


def label(value,maximum=200):
    return str(value if value is not None else '')[:maximum]


def stocks(value):
    if not isinstance(value,dict) or len(value)>100:abort(502)
    result={}
    for key,amount in value.items():
        if not isinstance(amount,(str,int,float)) or isinstance(amount,bool) or len(str(amount))>40:abort(502)
        result[label(key,80)]=label(amount,40)
    return result


def positive(value,default=None):
    if value is None and default is not None:return default
    if type(value) is not int or not 1<=value<=2**53-1:abort(400)
    return value


def client_for(adapter,value):
    client=current().client(positive(value))
    adapter.client_id=client.id
    return client


def notify(adapter,client,event='manual',delivery_id=None):
    adapter.check()
    current().require('clients.read')
    client=current().client(client.id)
    data={'event':event,'delivery_id':delivery_id or secrets.token_urlsafe(24),'client':{
        'id':client.id,'name':client.name,'company':client.company,'email':client.email,'status':client.status}}
    if adapter.provider=='slack':
        title={'client.created.v1':'Nowy klient','client.updated.v1':'Zmiana klienta','client.archived.v1':'Archiwizacja klienta'}.get(event,'Klient ZenCRM')
        # plain_text prevents provider markup or mentions from CRM names.
        payload={'blocks':[{'type':'section','text':{'type':'plain_text','text':title+': '+label(client.name)+' · '+label(client.company)}}]}
    else:payload=data
    adapter.fetch('POST',payload=payload,plain=True)
    return {'ok':True,'message':'Wiadomość przekazana do usługi.'}


def external_client(adapter,client):
    nip=re.sub(r'[^A-Za-z0-9]','',client.nip or '').upper()
    email=(client.email or '').strip().lower()
    if not nip and not email:abort(400,description='Uzupełnij NIP lub e-mail klienta CRM.')
    matches=rows(adapter.fetch('GET','/clients.json',params={'tax_no':nip} if nip else {'email':email}))
    exact=[item for item in matches if (re.sub(r'[^A-Za-z0-9]','',label(item.get('tax_no'))).upper()==nip if nip else label(item.get('email')).lower()==email)]
    if len(exact)>1:abort(409,description='W Fakturowni są duplikaty klienta. Uporządkuj dopasowanie NIP lub e-mail.')
    if not exact:return None
    value=exact[0].get('id')
    if type(value) is not int or value<1:abort(502)
    return value


def invoice_matches(invoice,client,external_id):
    # Provider-side filtering is repeated on every returned row/download.
    return str(invoice.get('client_id',''))==str(external_id)


def run(grant_id,operation,params):
    app,grant,user,provider=business_principal(grant_id)
    if not isinstance(params,dict) or not isinstance(operation,str):abort(400)
    if provider=='sheets':
        from .sheets import run as sheets_run
        return sheets_run(grant_id,operation,params)
    adapter=Adapter(grant_id)
    if operation=='test':
        if params:abort(400)
        if provider in ('slack','n8n'):
            adapter.fetch('POST',payload={'text':'ZenCRM: test połączenia'} if provider=='slack' else {'event':'zencrm.connection.test','delivery_id':secrets.token_urlsafe(24)},plain=True)
        elif provider=='fakturownia':
            from werkzeug.exceptions import HTTPException
            try:
                rows(adapter.fetch('GET','/clients.json',params={'page':1,'per_page':1}))
            except HTTPException:
                adapter.check()
                row, value = connection(grant_id)
                current().vault.put(current().owner, KEY, {**value, 'verified':False}, row.revision)
                raise
            row, value = connection(grant_id)
            current().vault.put(current().owner, KEY, {**value, 'verified':True}, row.revision)
        elif provider=='woocommerce':adapter.fetch('GET','/orders',params={'per_page':1,'_fields':'id'})
        elif provider=='brevo':adapter.fetch('GET','/account')
        else:adapter.base('getInventories')
        return {'ok':True,'message':'Połączenie działa.'}
    allowed={
        'slack':{'send':{'client_id'}},'n8n':{'send':{'client_id'}},
        'fakturownia':{'invoices':{'scope','client_id','page','number','status','date_from','date_to'},'pdf':{'scope','client_id','invoice_id'},'invoice':{'scope','client_id','invoice_id'}},
        'brevo':{'lists':set(),'sync':{'client_id','list_id'}},
        'woocommerce':{'orders':{'client_id','page'}},
        'baselinker':{'orders':{'client_id','after'},'inventories':set(),'products':{'inventory_id','page','search'},'stock':{'inventory_id','product_ids'}},
    }
    if operation not in allowed[provider] or set(params)-allowed[provider][operation]:abort(400)
    if provider=='fakturownia' and params.get('scope','client')=='all':
        if not can_view_all_invoices(user):abort(403)
        if 'client_id' in params:abort(400)
        current().require('clients.read')
        adapter.invoice_account_wide=True
        client=None
    elif 'client_id' in allowed[provider][operation]:client=client_for(adapter,params.get('client_id'))
    if provider in ('slack','n8n'):
        return notify(adapter,client)
    if provider=='fakturownia':
        from .invoices import run as invoices_run
        return invoices_run(adapter,client,operation,params)
    if provider=='brevo':
        if operation=='lists':
            value=adapter.fetch('GET','/contacts/lists',params={'limit':50,'offset':0})
            return {'items':[{'id':positive(item.get('id')),'name':label(item.get('name'))} for item in rows(value.get('lists',[]) if isinstance(value,dict) else None)]}
        email=(client.email or '').strip()
        if not email or '@' not in email:abort(400,description='Uzupełnij poprawny e-mail klienta CRM.')
        adapter.fetch('POST','/contacts',payload={'email':email,'listIds':[positive(params.get('list_id'))],'updateEnabled':True})
        current().audit('business.brevo.sync')
        return {'ok':True,'message':'Kontakt zapisany w wybranej liście Brevo.'}
    if provider=='woocommerce':
        email=(client.email or '').strip().lower()
        if not email:abort(400,description='Uzupełnij e-mail klienta CRM.')
        page=positive(params.get('page'),1)
        if page>100:abort(400)
        orders=rows(adapter.fetch('GET','/orders',params={'search':email,'page':page,'per_page':25,'orderby':'date','order':'desc'}))
        return {'items':[{'id':positive(item.get('id')),'number':label(item.get('number')),'status':label(item.get('status')),
            'total':label(item.get('total')),'currency':label(item.get('currency')),'date':label(item.get('date_created'))} for item in orders if isinstance(item.get('billing'),dict) and label(item['billing'].get('email')).lower()==email],
            'page':page,'has_more':len(orders)>=25}
    if operation=='orders':
        email=(client.email or '').strip().lower()
        if not email:abort(400,description='Uzupełnij e-mail klienta CRM.')
        after=params.get('after',0)
        if type(after) is not int or after<0:abort(400)
        value=adapter.base('getOrders',{'filter_email':email,'id_from':after,'get_unconfirmed_orders':False})
        orders=rows(value.get('orders',[]))
        return {'items':[{'id':positive(item.get('order_id')),'number':label(item.get('order_id')),'status':label(item.get('order_status_id')),
            'paid':label(item.get('payment_done')),'currency':label(item.get('currency')),'date':label(item.get('date_add'))} for item in orders if label(item.get('email')).lower()==email],
            'next_after':max([int(item.get('order_id',0)) for item in orders]+[after])+1 if len(orders)==100 else 0,'has_more':len(orders)==100}
    if operation=='inventories':
        value=adapter.base('getInventories')
        return {'items':[{'id':positive(item.get('inventory_id')),'name':label(item.get('name'))} for item in rows(value.get('inventories',[]))]}
    inventory=positive(params.get('inventory_id'))
    if operation=='products':
        page=positive(params.get('page'),1);search=params.get('search','')
        if page>100 or not isinstance(search,str) or len(search)>120:abort(400)
        value=adapter.base('getInventoryProductsList',{'inventory_id':inventory,'page':page,**({'filter_name':search} if search else {})})
        products=value.get('products',{})
        if not isinstance(products,dict) or len(products)>1000:abort(502)
        items=[{'id':str(key),'name':label(item.get('name')),'sku':label(item.get('sku')),'stock':stocks(item.get('stock',{}))} for key,item in products.items() if isinstance(item,dict)]
        return {'items':items,'page':page,'has_more':len(items)>=1000}
    identifiers=params.get('product_ids')
    if not isinstance(identifiers,list) or len(identifiers)!=1 or any(type(value) is not int or value<1 for value in identifiers):abort(400)
    value=adapter.base('getInventoryProductsStock',{'inventory_id':inventory,'filter_id':identifiers[0]})
    products=value.get('products',{})
    if not isinstance(products,dict) or len(products)>1000:abort(502)
    return {'items':[{'id':str(key),'stock':stocks(item.get('stock',{}))} for key,item in products.items() if isinstance(item,dict) and str(key) in {str(i) for i in identifiers}]}
