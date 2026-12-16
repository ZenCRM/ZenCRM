"""Deployable standalone runtime for installable ZenCRM applications."""
import base64
import click
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from functools import wraps
from io import BytesIO
from urllib.parse import urlsplit
from flask import Flask, abort, g, jsonify, redirect, render_template, request, send_file
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from .catalog import definitions
from .context import Context, current, owner_key
from .vault import Vault
from .http import external, ProviderFailure


def secure_origin(value):
    if not isinstance(value,str) or len(value)>512: raise ValueError('Nieprawidłowa domena CRM.')
    parts=urlsplit(value)
    if parts.scheme!='https' or not parts.hostname or parts.username or parts.password or parts.path or parts.query or parts.fragment or parts.port not in (None,443):
        raise ValueError('Domena CRM musi być osobnym adresem HTTPS na porcie 443.')
    return 'https://'+parts.netloc.lower()


def create_app(config=None, host=None):
    app=Flask(__name__)
    app.jinja_env.block_start_string='<%'; app.jinja_env.block_end_string='%>'
    app.jinja_env.variable_start_string='[['; app.jinja_env.variable_end_string=']]'
    app.config.update(SECRET_KEY=os.environ.get('PLUGIN_SECRET_KEY',''), PUBLIC_URL=os.environ.get('PLUGIN_PUBLIC_URL','').rstrip('/'),
        CRM_ORIGINS=os.environ.get('PLUGIN_CRM_ORIGINS','').split(','), DATABASE_PATH=os.environ.get('PLUGIN_DATABASE_PATH','/data/plugins.db'),
        TRUSTED_PROXY_HOPS=int(os.environ.get('PLUGIN_TRUSTED_PROXY_HOPS','0')), MAX_CONTENT_LENGTH=11*1024*1024)
    if config: app.config.update(config)
    hops=app.config['TRUSTED_PROXY_HOPS']
    if type(hops) is not int or not 0<=hops<=2: raise ValueError('PLUGIN_TRUSTED_PROXY_HOPS musi być liczbą 0, 1 lub 2.')
    if hops: app.wsgi_app=ProxyFix(app.wsgi_app,x_for=hops)
    if host:
        app.extensions['local_host'] = host
        app.config['PUBLIC_URL'] = host.base_url
        app.config['CRM_ORIGINS'] = [app.config['PUBLIC_URL'].split('/plugins-local/')[0]]
        vault = host.vault
        catalog = {host.app_id: {'manifest': host.manifest}}
    else:
        app.config['PUBLIC_URL']=secure_origin(app.config['PUBLIC_URL'])
        app.config['CRM_ORIGINS']=[secure_origin(value.strip()) for value in app.config['CRM_ORIGINS'] if value.strip()]
        if not app.config['CRM_ORIGINS'] or app.config['PUBLIC_URL'] in app.config['CRM_ORIGINS']:
            raise ValueError('Ustaw PLUGIN_CRM_ORIGINS. Runtime wymaga domeny innej niż CRM.')
        vault=Vault(app.config['DATABASE_PATH'],app.config['SECRET_KEY'])
        catalog={item['manifest']['id']:item for item in definitions(app.config['PUBLIC_URL'])}
    app.extensions['vault']=vault

    @app.before_request
    def quota():
        if host:
            app.config['PUBLIC_URL'] = host.base_url
            app.config['CRM_ORIGINS'] = [host.base_url.split('/plugins-local/')[0]]
            return
        if request.path.startswith('/static/') or request.path.startswith('/bootstrap/') or request.path in ('/health','/catalog'): return
        vault.quota((request.remote_addr or '')+':'+('launch' if request.path.startswith('/launch/') else 'api'),60 if request.path.startswith('/launch/') else 300)

    @app.errorhandler(HTTPException)
    def http_error(error):
        message=error.description if error.description!=type(error).description else {401:'Otwórz plugin ponownie w CRM.',403:'Brak dostępu.',409:'Dane pluginu zmieniły się. Odśwież widok.'}.get(error.code,'Nieprawidłowe żądanie lub niedostępna usługa.')
        return jsonify(error=message),error.code

    @app.after_request
    def headers(response):
        response.headers['Cache-Control']='no-store'; response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        # Alpine's bundled evaluator requires unsafe-eval; scripts remain local.
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors "+' '.join(app.config['CRM_ORIGINS'])
        return response

    def payload(maximum=32768):
        if request.content_length is None or request.content_length>maximum: abort(413)
        value=request.get_json(silent=True)
        if not isinstance(value,dict): abort(400)
        return value

    def authenticated(func):
        @wraps(func)
        def run(*args,**kwargs):
            if host:
                host.current()
                return func(*args, **kwargs)
            value=request.headers.get('Authorization','')
            if not value.startswith('Bearer '): abort(401)
            session=vault.session(value[7:])
            if session.get('kind')!='ui': abort(401)
            g.plugin_context=Context(session['origin'],session['app_id'],session['tokens'],session['expected'])
            return func(*args,**kwargs)
        return run

    def drive_context():
        ctx=current()
        if ctx.app_id not in ('zencrm-google-drive','zencrm-report-studio','zencrm-sheets'): abort(403)
        return ctx if ctx.app_id=='zencrm-google-drive' else ctx.sibling('zencrm-google-drive')

    @app.get('/')
    def home(): return jsonify(service='ZenPLUGINS runtime',apps=len(catalog),message='Otwórz aplikacje z menu swojego CRM.')

    @app.get('/health')
    def health(): return jsonify(ok=True)

    @app.get('/catalog')
    def catalog_document(): return jsonify(apps=list(catalog.values()))

    @app.get('/apps/<app_id>')
    def view(app_id):
        if app_id not in catalog: abort(404)
        origin=request.args.get('host_origin')
        if origin not in app.config['CRM_ORIGINS']: abort(403,description='CRM nie znajduje się na liście dozwolonych instalacji runtime.')
        item=catalog[app_id]
        return render_template('app.html',app_id=app_id,name=item['manifest']['name'],origin=origin,base=request.script_root)

    @app.get('/bootstrap/<app_id>.js')
    def bootstrap_config(app_id):
        origin=request.args.get('host_origin')
        if app_id not in catalog or origin not in app.config['CRM_ORIGINS']: abort(403)
        return 'window.ZenRuntimeConfig='+json.dumps({'app_id':app_id,'host_origin':origin,'local':bool(host),'base':request.script_root})+';',200,{'Content-Type':'application/javascript'}

    @app.post('/launch/start')
    def launch_start():
        value=payload(); origin=value.get('origin'); app_id=value.get('app_id')
        if set(value)!={'origin','app_id'} or not isinstance(origin,str) or not isinstance(app_id,str) or origin not in app.config['CRM_ORIGINS'] or app_id not in catalog: abort(403)
        verifier=secrets.token_urlsafe(48)
        pending=vault.new_session('launch',{'kind':'launch','origin':origin,'app_id':app_id,'verifier':verifier},120)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        return jsonify(nonce=pending,response_type='code',redirect_uri=app.config['PUBLIC_URL']+'/oauth/callback',
            code_challenge=challenge,code_challenge_method='S256',state=pending)

    @app.post('/launch/complete')
    def launch_complete():
        value=payload()
        if set(value)!={'nonce','code','state'} or not isinstance(value['nonce'],str) or value['state']!=value['nonce'] or not isinstance(value['code'],str) or len(value['code'])>256: abort(400)
        pending=vault.consume_session(value['nonce'])
        if pending.get('kind')!='launch': abort(400)
        try:
            result=external('POST',pending['origin']+'/api/plugin-api/v1/oauth/token',form={
                'grant_type':'authorization_code','client_id':pending['app_id'],'code':value['code'],
                'code_verifier':pending['verifier'],'redirect_uri':app.config['PUBLIC_URL']+'/oauth/callback'})
        except ProviderFailure: abort(401,description='CRM odrzucił połączenie aplikacji. Sprawdź zgodę i wersję manifestu.')
        if not isinstance(result,dict) or not isinstance(result.get('access_token'),str) or not isinstance(result.get('refresh_token'),str) or type(result.get('expires_in')) is not int: abort(502)
        tokens={**result,'expires_at':time.time()+result['expires_in']}
        ctx=Context(pending['origin'],pending['app_id'],tokens)
        token_key=owner_key(ctx.origin,ctx.app_id,ctx.identity['user_id'],0)
        tokens['token_key']=token_key; vault.put(token_key,'oauth',tokens)
        ctx.tokens=tokens
        if ctx.app_id in ('zencrm-slack','zencrm-n8n'):
            saved,_=vault.get(ctx.owner,'business.connection')
            for event in saved.get('events',[]) if saved else []: ctx.subscription(event,True)
        ui=vault.new_session(ctx.owner,{'kind':'ui','origin':ctx.origin,'app_id':ctx.app_id,'tokens':tokens,'expected':ctx.identity},8*3600)
        return jsonify(session=ui,user={'role':ctx.identity['role']})

    @app.get('/oauth/callback')
    def oauth_callback(): abort(400,description='Połączenie pluginu jest uruchamiane przez zatwierdzony widok CRM.')

    @app.post('/api/plugins/apps/<app_id>/invoke')
    @authenticated
    def invoke(app_id):
        if current().app_id!=app_id: abort(403)
        value=payload()
        if set(value)!={'operation','params'} or not isinstance(value['operation'],str) or not isinstance(value['params'],dict): abort(400)
        return jsonify(current().call(value['operation'],value['params']))

    @app.route('/api/plugins/business/<provider>/connection',methods=['GET','PUT','DELETE'])
    @authenticated
    def business_connection(provider):
        from .business import status,save,disconnect,business_principal
        business_principal(None,provider)
        return jsonify(save(None,payload()) if request.method=='PUT' else disconnect(None) if request.method=='DELETE' else status(None))

    @app.post('/api/plugins/business/<provider>/actions')
    @authenticated
    def business_action(provider):
        from .business import run,business_principal
        business_principal(None,provider); value=payload()
        if set(value)!={'operation','params'}: abort(400)
        result=run(None,value['operation'],value['params'])
        return send_file(BytesIO(result),mimetype='application/pdf',as_attachment=True,download_name='faktura.pdf') if isinstance(result,bytes) else jsonify(result)

    @app.get('/api/plugins/google-drive/status')
    @authenticated
    def google_status():
        from .google import status
        return jsonify(status(drive_context()))

    @app.route('/api/plugins/google-drive/settings',methods=['GET','PUT'])
    @authenticated
    def google_settings():
        from .google import settings,save_settings
        if current().app_id!='zencrm-google-drive': abort(403)
        return jsonify(save_settings(current(),payload()) if request.method=='PUT' else settings(current()))

    @app.post('/api/plugins/google-drive/connect')
    @authenticated
    def google_connect():
        from .google import begin
        if payload(): abort(400)
        return jsonify(authorization_url=begin(drive_context()))

    @app.route('/api/plugins/google-drive/files',methods=['GET','POST'])
    @authenticated
    def google_files():
        from .google import Google,MAX_UPLOAD
        drive=Google(drive_context())
        if request.method=='GET':
            if set(request.args)-{'search','page'} or any(len(request.args.getlist(key))!=1 for key in request.args): abort(400)
            return jsonify(drive.files(request.args.get('search',''),request.args.get('page','')))
        if set(request.files)!={'file'} or len(request.files.getlist('file'))!=1 or request.form: abort(400)
        file=request.files['file']
        return jsonify(drive.upload(file.filename,file.stream.read(MAX_UPLOAD+1))),201

    @app.delete('/api/plugins/google-drive/connection')
    @authenticated
    def google_disconnect():
        from .google import disconnect
        if current().app_id!='zencrm-google-drive': abort(403)
        return jsonify(disconnect(current()))

    @app.get('/google/start')
    def google_start():
        from .google import authorization_url
        state=request.args.get('state','')
        if len(request.args.getlist('state'))!=1: abort(400)
        response=redirect(authorization_url(vault,state))
        response.set_cookie('zenplugins_google_state',state,secure=request.is_secure if host else True,httponly=True,samesite='Lax',max_age=600,path=request.script_root+'/google/callback')
        return response

    @app.get('/google/callback')
    def google_callback():
        from .google import finish
        state=request.args.get('state',''); cookie=request.cookies.get('zenplugins_google_state','')
        if any(len(request.args.getlist(key))!=1 for key in request.args) or not state or not cookie or not hmac.compare_digest(state.encode(),cookie.encode()): abort(400)
        if request.args.get('error'): vault.consume_session(state); result='Odmówiono połączenia.'
        else: finish(vault,state,request.args.get('code','')); result='Konto Google połączone. Zamknij to okno i odśwież widok pluginu w CRM.'
        response=app.make_response(result); response.delete_cookie('zenplugins_google_state',path=request.script_root+'/google/callback',secure=request.is_secure if host else True,httponly=True,samesite='Lax')
        return response

    @app.cli.command('configure-webhook')
    @click.option('--origin', required=True, help='Trusted HTTPS CRM origin.')
    @click.option('--app-id', required=True, type=click.Choice(['zencrm-slack', 'zencrm-n8n']))
    @click.option('--secret', prompt='Webhook signing secret from CRM', hide_input=True)
    def configure_webhook(origin, app_id, secret):
        """Configure a new installation's webhook key without importing CRM data."""
        if origin not in app.config['CRM_ORIGINS']:
            raise click.ClickException('CRM is not in PLUGIN_CRM_ORIGINS.')
        if not 32 <= len(secret) <= 256 or any(ord(char) < 33 or ord(char) > 126 for char in secret):
            raise click.ClickException('The signing secret must contain 32–256 printable ASCII characters.')
        vault.put(owner_key(origin, app_id, 0, 0), 'signing', secret)
        click.echo('Webhook key saved. The secret is encrypted and is not displayed.')

    @app.post('/events/<app_id>')
    def events(app_id):
        if app_id not in ('zencrm-slack','zencrm-n8n') or request.content_length is None or request.content_length>8192: abort(400)
        raw=request.get_data(); timestamp=request.headers.get('X-ZenCRM-Timestamp','')
        if not re.fullmatch(r'[0-9]{10,12}',timestamp) or abs(time.time()-int(timestamp))>300: abort(401)
        signature=request.headers.get('X-ZenCRM-Signature',''); origin=None
        if not re.fullmatch(r'sha256=[a-f0-9]{64}',signature): abort(401)
        for candidate in app.config['CRM_ORIGINS']:
            secret,_=vault.get(owner_key(candidate,app_id,0,0),'signing')
            if secret and hmac.compare_digest(signature,'sha256='+hmac.new(secret.encode(),timestamp.encode()+b'.'+raw,hashlib.sha256).hexdigest()): origin=candidate; break
        if not origin: abort(401)
        value=request.get_json(silent=True)
        if not isinstance(value,dict) or value.get('app_id')!=app_id or value.get('event') not in ('client.created.v1','client.updated.v1','client.archived.v1'): abort(400)
        if any(type(value.get(key)) is not int or value[key]<1 for key in ('user_id','grant_id','entity_id')) or not isinstance(value.get('delivery_id'),str) or not re.fullmatch(r'[a-f0-9-]{36}',value['delivery_id']): abort(400)
        tokens,_=vault.get(owner_key(origin,app_id,value['user_id'],0),'oauth')
        if not tokens: abort(409)
        ctx=Context(origin,app_id,tokens); ctx.delivery_id=value.get('delivery_id')
        if ctx.identity['grant_id']!=value.get('grant_id'): abort(403)
        g.plugin_context=ctx
        connection,_=vault.get(ctx.owner,'business.connection')
        if not connection or value['event'] not in connection.get('events',[]): abort(403)
        key=hashlib.sha256((origin+str(ctx.delivery_id)).encode()).hexdigest()
        claim=vault.claim_delivery(key)
        if claim=='delivered': return jsonify(ok=True,duplicate=True)
        if claim!='claimed': abort(503)
        try:
            from .business import Adapter,notify
            client=ctx.client(value.get('entity_id')); adapter=Adapter(None); adapter.client_id=client.id
            notify(adapter,client,value['event'],ctx.delivery_id)
        except Exception:
            vault.finish_delivery(key,False); raise
        vault.finish_delivery(key,True)
        return jsonify(ok=True)

    if host:
        def on_event(value):
            from .business import Adapter, notify
            ctx = host.current()
            if value.get('event') not in host.manifest.get('events', []): abort(403)
            saved, _ = vault.get(ctx.owner, 'business.connection')
            if not saved or value['event'] not in saved.get('events', []): abort(403)
            client = ctx.client(value['entity_id']); adapter = Adapter(None); adapter.client_id = client.id
            notify(adapter, client, value['event'], ctx.delivery_id)
        app.extensions['zencrm.on_event'] = on_event
    return app


def create_plugin(host):
    """Package API v1. No deployment, external service or CRM imports required."""
    return create_app(host=host)
