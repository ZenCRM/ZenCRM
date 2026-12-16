"""Google OAuth, Drive storage and uploads run solely in the plugin service."""
import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import urlencode
from flask import abort, current_app
from .context import Context, owner_key
from .http import external, ProviderFailure

APP_ID='zencrm-google-drive'
SCOPE='https://www.googleapis.com/auth/drive.file'
FILES='https://www.googleapis.com/drive/v3/files'
UPLOAD='https://www.googleapis.com/upload/drive/v3/files'
TOKEN='https://oauth2.googleapis.com/token'
REVOKE='https://oauth2.googleapis.com/revoke'
FIELDS='id,name,mimeType,size,modifiedTime'
FOLDER='application/vnd.google-apps.folder'
MAX_UPLOAD=10*1024*1024
KEY='google.connection'


def config_owner(ctx):
    return owner_key(ctx.origin, APP_ID, 0, 0)


def config(ctx):
    value, revision=ctx.vault.get(config_owner(ctx),'google.config')
    return value or {'client_id':'','client_secret':''}, revision


def callback_url(ctx=None):
    return (ctx.base_url if ctx and hasattr(ctx, 'base_url') else current_app.config['PUBLIC_URL'])+'/google/callback'


def settings(ctx):
    ctx.check()
    if ctx.identity['role']!='admin': abort(403)
    value,revision=config(ctx)
    return {'client_id':value['client_id'],'secret_set':bool(value['client_secret']),
            'configured':bool(value['client_id'] and value['client_secret']),
            'revision':str(revision),'redirect_uri':callback_url(ctx),'encryption_ready':True,'source':'settings'}


def save_settings(ctx,payload):
    settings(ctx)
    if set(payload)!={'client_id','client_secret','revision'} or any(not isinstance(value,str) for value in payload.values()): abort(400)
    value,revision=config(ctx)
    if payload['revision']!=str(revision): abort(409)
    client_id=payload['client_id'].strip(); secret=payload['client_secret'].strip()
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,512}\.apps\.googleusercontent\.com',client_id): abort(400)
    if not secret:
        if client_id!=value['client_id'] or not value['client_secret']: abort(400)
        secret=value['client_secret']
    if len(secret)>4096 or any(ord(c)<33 or ord(c)>126 for c in secret): abort(400)
    ctx.vault.put(config_owner(ctx),'google.config',{'client_id':client_id,'client_secret':secret},revision)
    ctx.audit('google.configure')
    return settings(ctx)


def status(ctx):
    ctx.check(); ctx.require('drive.files')
    value,_=ctx.vault.get(ctx.owner,KEY); oauth,revision=config(ctx)
    return {'configured':bool(oauth['client_id'] and oauth['client_secret']),
            'connected':bool(value and value.get('config_revision')==revision),
            'scope':'drive.file','upload_limit':MAX_UPLOAD,'callback_uri':callback_url(ctx)}


def begin(ctx):
    if not status(ctx)['configured']: abort(409,description='Skonfiguruj klienta OAuth Google w ustawieniach pluginu.')
    if status(ctx)['connected']: abort(409,description='Najpierw odłącz obecne konto Google.')
    verifier=secrets.token_urlsafe(48); _,revision=config(ctx)
    state=ctx.vault.new_session(ctx.owner,{'origin':ctx.origin,'app_id':ctx.app_id,'tokens':ctx.tokens,
        'verifier':verifier,'config_revision':revision,'expected':ctx.identity},600)
    # Opening this own-domain URL in a popup establishes the HttpOnly state cookie
    # as a first-party cookie, independently of iframe cookie restrictions.
    return (ctx.base_url if hasattr(ctx, 'base_url') else current_app.config['PUBLIC_URL'])+'/google/start?state='+state


def authorization_url(vault,state):
    value=vault.session(state); ctx=Context(value['origin'],value['app_id'],value['tokens'],value['expected'])
    oauth,revision=config(ctx)
    if revision!=value['config_revision']: abort(409)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(value['verifier'].encode()).digest()).rstrip(b'=').decode()
    return 'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode({'client_id':oauth['client_id'],
        'redirect_uri':callback_url(ctx),'response_type':'code','scope':SCOPE,'access_type':'offline',
        'prompt':'consent select_account','include_granted_scopes':'false','state':state,
        'code_challenge':challenge,'code_challenge_method':'S256'})


def tokens(value,old_refresh=None):
    access=value.get('access_token'); refresh=value.get('refresh_token') or old_refresh; expires=value.get('expires_in')
    if not isinstance(value.get('scope',SCOPE),str) or set(value.get('scope',SCOPE).split())!={SCOPE} or str(value.get('token_type','')).lower()!='bearer': abort(502)
    if not isinstance(access,str) or not 1<=len(access)<=8192 or not isinstance(refresh,str) or not 1<=len(refresh)<=8192 or type(expires) is not int or not 1<=expires<=86400: abort(502)
    if any(ord(c)<33 for c in access+refresh): abort(502)
    return {'access_token':access,'refresh_token':refresh,'expires_at':time.time()+expires}


def request_google(method,url,**kwargs):
    if url not in (TOKEN,REVOKE,FILES,UPLOAD): abort(400)
    try: return external(method,url,**kwargs)
    except ProviderFailure as error:
        abort(409 if error.status in (400,401) else 403 if error.status==403 else 503,
              description='Google odmówił połączenia. Sprawdź konfigurację i autoryzację konta.')


def finish(vault,state,code):
    pending=vault.consume_session(state)
    ctx=Context(pending['origin'],pending['app_id'],pending['tokens'],pending['expected']); ctx.require('drive.files')
    oauth,revision=config(ctx)
    if revision!=pending['config_revision']: abort(409)
    if not isinstance(code,str) or not code or len(code)>4096: abort(400)
    value=request_google('POST',TOKEN,form={'client_id':oauth['client_id'],'client_secret':oauth['client_secret'],
        'code':code,'code_verifier':pending['verifier'],'grant_type':'authorization_code','redirect_uri':callback_url(ctx)})
    ctx.check()
    if config(ctx)[1]!=revision: abort(409)
    _,original=ctx.vault.get(ctx.owner,KEY)
    ctx.vault.put(ctx.owner,KEY,{**tokens(value),'config_revision':revision},original)
    ctx.audit('google.connect')


class Google:
    def __init__(self,ctx):
        self.ctx=ctx; ctx.check(); ctx.require('drive.files')
        self.value,self.revision=ctx.vault.get(ctx.owner,KEY)
        self.oauth,self.config_revision=config(ctx)
        if not self.value or self.value.get('config_revision')!=self.config_revision:
            abort(409,description='Połącz swoje konto Google w pluginie Drive.')

    def check(self):
        self.ctx.check(); self.ctx.require('drive.files')
        if self.ctx.vault.get(self.ctx.owner,KEY)[1]!=self.revision or config(self.ctx)[1]!=self.config_revision: abort(409)

    def access_token(self):
        self.check()
        if self.value['expires_at']<=time.time()+60:
            result=request_google('POST',TOKEN,form={'client_id':self.oauth['client_id'],'client_secret':self.oauth['client_secret'],
                'refresh_token':self.value['refresh_token'],'grant_type':'refresh_token'})
            self.check()
            self.value={**self.value,**tokens(result,self.value['refresh_token'])}
            self.revision=self.ctx.vault.put(self.ctx.owner,KEY,self.value,self.revision)
        return self.value['access_token']

    def fetch(self,method,url,**kwargs):
        token=self.access_token(); self.check()
        value=request_google(method,url,headers={'Authorization':'Bearer '+token,**kwargs.pop('headers',{})},**kwargs)
        self.check()
        return value

    def tag(self):
        value,_=self.ctx.vault.get(self.ctx.owner,'google.tag')
        if not value:
            value=secrets.token_hex(32); self.ctx.vault.put(self.ctx.owner,'google.tag',value,0)
        return value

    def files(self,search='',page=''):
        if not isinstance(search,str) or len(search)>120 or not isinstance(page,str) or len(page)>2048: abort(400)
        query="trashed=false and appProperties has { key='zencrm_scope' and value='"+self.tag()+"' }"
        if search: query+=" and name contains '"+search.replace('\\','\\\\').replace("'","\\'")+"'"
        value=self.fetch('GET',FILES,params={'q':query,'spaces':'drive','pageSize':25,'pageToken':page,'orderBy':'modifiedTime desc','fields':'nextPageToken,files('+FIELDS+')'})
        files=value.get('files',[]); next_page=value.get('nextPageToken','')
        if not isinstance(files,list) or len(files)>100 or any(not isinstance(item,dict) for item in files) or not isinstance(next_page,str) or len(next_page)>2048: abort(502)
        return {'files':[file_data(item) for item in files],'next_page':next_page}

    def upload(self,name,content):
        if not isinstance(name,str) or not 1<=len(name)<=180 or any(ord(c)<32 for c in name) or '/' in name or '\\' in name: abort(400)
        if not content or len(content)>MAX_UPLOAD: abort(413)
        tag=self.tag()
        value=self.fetch('GET',FILES,params={'q':"trashed=false and mimeType='"+FOLDER+"' and appProperties has { key='zencrm_scope' and value='"+tag+"' }",'pageSize':1,'fields':'files(id)'})
        files=value.get('files',[])
        if not isinstance(files,list) or len(files)>1 or any(not isinstance(row,dict) for row in files): abort(502)
        folder=files[0].get('id','') if files else self.fetch('POST',FILES,payload={'name':'ZenCRM','mimeType':FOLDER,'appProperties':{'zencrm_scope':tag}},params={'fields':'id'}).get('id','')
        if not isinstance(folder,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',folder): abort(502)
        boundary='zenplugins_'+secrets.token_hex(24)
        metadata=json.dumps({'name':name,'parents':[folder],'appProperties':{'zencrm_scope':tag}},ensure_ascii=False).encode()
        body=(f'--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'.encode()+metadata+
            f'\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()+content+f'\r\n--{boundary}--\r\n'.encode())
        return file_data(self.fetch('POST',UPLOAD,headers={'Content-Type':'multipart/related; boundary='+boundary},raw_body=body,params={'uploadType':'multipart','fields':FIELDS}))


def file_data(value):
    identifier=value.get('id','')
    if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',identifier): abort(502)
    return {key:str(value.get(key,''))[:500] for key in ('id','name','mimeType','size','modifiedTime')}|{'url':
        ('https://drive.google.com/drive/folders/' if value.get('mimeType')==FOLDER else 'https://drive.google.com/file/d/')+identifier+('' if value.get('mimeType')==FOLDER else '/view')}


def disconnect(ctx):
    ctx.check(); ctx.require('drive.files'); value,_=ctx.vault.get(ctx.owner,KEY)
    ctx.vault.delete(ctx.owner,KEY); revoked=True
    if value:
        try: request_google('POST',REVOKE,form={'token':value['refresh_token']})
        except Exception: revoked=False
    ctx.check(); ctx.audit('google.disconnect')
    return {'connected':False,'revoked_at_google':revoked}
