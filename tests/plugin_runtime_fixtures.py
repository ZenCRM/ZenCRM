"""In-process HTTPS replacement connecting two genuinely separate Flask apps."""
import hashlib
import hmac
import json
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch
from tests import test_plugins as core
from app.extensions import db
from app.plugins.models import PluginApp,PluginGrant
from app.plugins.tokens import issue

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'plugin-source'))
from zenplugins import create_app as create_runtime
from zenplugins.catalog import definitions
from zenplugins.context import owner_key
from zenplugins.http import ProviderFailure


class CombinedClient:
    def __init__(self,fixture): self.fixture=fixture
    def request(self,method,path,**kwargs):
        fixture=self.fixture
        if path.startswith('/api/plugins/business/') or path.startswith('/api/plugins/google-drive/'):
            app_id='zencrm-'+path.split('/')[4] if '/business/' in path else 'zencrm-google-drive'
            headers=dict(kwargs.pop('headers',{})); old=headers.get('Authorization')
            user=next((name for name,value in fixture.headers.items() if value['Authorization']==old),None)
            headers['Authorization']='Bearer '+fixture.sessions.get((app_id,user),'invalid')
            return fixture.runtime_client.open(path,method=method,headers=headers,**kwargs)
        return fixture.core_client.open(path,method=method,**kwargs)
    def get(self,path,**kwargs): return self.request('GET',path,**kwargs)
    def post(self,path,**kwargs): return self.request('POST',path,**kwargs)
    def put(self,path,**kwargs): return self.request('PUT',path,**kwargs)
    def delete(self,path,**kwargs): return self.request('DELETE',path,**kwargs)


class RuntimeFixture:
    post=core.PluginTest.post
    def setUp(self):
        core.PluginTest.setUp(self)
        self.app.config['SECRET_KEY']='runtime-core-fixture-key-with-more-than-32-characters'
        self.core_client=self.client
        self.test_root=Path(__file__).resolve().parents[1]/'generated'
        self.test_root.mkdir(exist_ok=True)
        self.folder=tempfile.TemporaryDirectory(dir=self.test_root,prefix='plugin-runtime-tests-')
        self.runtime=create_runtime({'TESTING':True,'SECRET_KEY':'runtime-private-fixture-key-with-more-than-32-characters',
            'PUBLIC_URL':'https://apps.example.com','CRM_ORIGINS':['https://crm.example.com'],
            'DATABASE_PATH':str(Path(self.folder.name)/'plugins.db')})
        self.runtime_client=self.runtime.test_client(); self.vault=self.runtime.extensions['vault']
        self.http_patches=[patch('zenplugins.context.external',side_effect=self.crm_request),patch('zenplugins.external',side_effect=self.crm_request)]
        for value in self.http_patches: value.start()
        self.grants={}; self.sessions={}; self.identities={}; self.tokens={}
        for definition in definitions('https://apps.example.com'):
            manifest=definition['manifest']
            app=PluginApp(id=manifest['id'],manifest=manifest,installed=True,enabled=True,approved_scopes=manifest['scopes'],allowed_users=[core.ALL_USERS])
            if app.id in ('zencrm-slack','zencrm-n8n'):
                from app.utils.secret_storage import seal
                signing='fixture-signing-key-for-'+app.id+'-more-than-32-characters'
                app.signing_secret_encrypted=seal(signing)
                result=self.runtime.test_cli_runner().invoke(args=['configure-webhook','--origin','https://crm.example.com','--app-id',app.id],input=signing+'\n')
                assert result.exit_code==0,result.output
            db.session.add(app); db.session.flush()
            for user_name in ('employee','admin'):
                user=self.users[user_name]
                grant=PluginGrant(app_id=app.id,user_id=user.id,active=True,scopes=manifest['scopes'])
                db.session.add(grant); db.session.flush()
                token=issue(app,grant,user); db.session.commit()
                identity=self.core_client.post('/api/plugin-api/v1/call',json={'operation':'session.describe','params':{}},headers={'Authorization':'Bearer '+token['access_token']}).json
                owner=owner_key('https://crm.example.com',app.id,user.id,grant.id)
                token_key=owner_key('https://crm.example.com',app.id,user.id,0)
                token={**token,'expires_at':time.time()+900,'token_key':token_key}
                self.vault.put(token_key,'oauth',token)
                self.sessions[(app.id,user_name)]=self.vault.new_session(owner,{'kind':'ui','origin':'https://crm.example.com','app_id':app.id,'tokens':token,'expected':identity},3600)
                self.identities[(app.id,user_name)]=identity; self.tokens[(app.id,user_name)]=token
                if user_name=='employee': self.grants[app.id.removeprefix('zencrm-')]=grant.id
        self.client=CombinedClient(self)
        self.own.email='own@example.com'; self.own.nip='123-456-78-90'; self.other.email='other@example.com'; db.session.commit()

    def crm_request(self,method,url,headers=None,payload=None,form=None,**kwargs):
        parts=urlsplit(url)
        if parts.netloc!='crm.example.com': raise AssertionError('Unexpected CRM destination')
        response=self.core_client.open(parts.path,method=method,json=payload if form is None else None,data=form,headers=headers or {})
        if not 200<=response.status_code<300: raise ProviderFailure(response.status_code)
        return response.json

    def runtime_headers(self,app_id,user='employee'):
        return {'Authorization':'Bearer '+self.sessions[(app_id,user)]}

    def connected_drive(self,user='employee'):
        from zenplugins.google import KEY
        config_owner=owner_key('https://crm.example.com','zencrm-google-drive',0,0)
        if self.vault.get(config_owner,'google.config')[0] is None:
            self.vault.put(config_owner,'google.config',{'client_id':'test.apps.googleusercontent.com','client_secret':'private-google-secret'},0)
        identity=self.identities[('zencrm-google-drive',user)]
        owner=owner_key('https://crm.example.com','zencrm-google-drive',identity['user_id'],identity['grant_id'])
        self.vault.put(owner,KEY,{'access_token':'private-token','refresh_token':'private-refresh','expires_at':time.time()+3600,'config_revision':self.vault.get(config_owner,'google.config')[1]})
        return owner

    def deliver_event(self,url,body,delivery_id,secret):
        raw=body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False,separators=(',',':')).encode()
        timestamp=str(int(time.time()))
        signature='sha256='+hmac.new(secret.encode(),timestamp.encode()+b'.'+raw,hashlib.sha256).hexdigest()
        response=self.runtime_client.post(urlsplit(url).path,data=raw,content_type='application/json',headers={'X-ZenCRM-Timestamp':timestamp,'X-ZenCRM-Signature':signature})
        return response.status_code

    def tearDown(self):
        for value in reversed(self.http_patches): value.stop()
        if not Path(self.folder.name).resolve().is_relative_to(self.test_root.resolve()): raise AssertionError('Unexpected test cleanup target')
        self.folder.cleanup(); core.PluginTest.tearDown(self)
