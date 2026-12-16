"""Standalone catalog with declarative manifests and inert downloadable archives."""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException, SecurityError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from .db import SCHEMA, close_database, connect, database
from .manifest import validate_manifest, bounded_json, SCOPES
from .security import admin_required, audit, csrf_token, current_admin, digest, limit_login, now, protect_forms
from .bootstrap import initialize, remove_setup_token
from .assets import register as register_assets,release_assets,metadata as asset_metadata,insert as insert_asset,validate as validate_asset,inspect_package

ROOT = Path(__file__).resolve().parent
CATEGORIES = ('Integracje', 'Raporty', 'Sprzedaż', 'Organizacja pracy', 'Narzędzia')


def encoded_manifest(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def parse_manifest(raw):
    def unique_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError('JSON zawiera powtórzone pola.')
            value[key] = item
        return value
    try:
        value = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nieprawidłowy JSON.')))
        return validate_manifest(value)
    except (TypeError, RecursionError, json.JSONDecodeError):
        raise ValueError('Wklej poprawny manifest JSON.') from None


def catalog_item(row, manifest=True):
    definition = json.loads(row['manifest'])
    item = {'id':row['plugin_id'], 'name':definition['name'], 'description':definition.get('description',''),
            'version':row['version'], 'publisher':row['publisher'], 'category':row['category'],
            'website':row['website'], 'scopes':definition['scopes'], 'type':definition['type'],
            'sha256':row['digest'], 'release_notes':row['notes'], 'published_at':row['published_at'],
            'delivery':'package' if definition['type']=='local' else 'remote' if definition['type']=='remote' else 'manifest',
            'manifest_url':url_for('public_manifest', plugin_id=row['plugin_id'], version=row['version'])}
    item['assets']=release_assets(row['id'])
    item['icon_url']=next((asset['url'] for asset in item['assets'] if asset['kind']=='icon'),'')
    if manifest:
        item['manifest'] = definition
    return item


PUBLIC_QUERY = '''SELECT r.*,p.publisher,p.category,p.website FROM plugins p
    JOIN releases r ON r.id=p.current_release AND r.plugin_id=p.id
    WHERE p.active=1 AND r.status='published' '''


def catalog_rows(query='', category='', limit=24, offset=0):
    sql=PUBLIC_QUERY; values=[]
    if category:
        sql+=' AND p.category=?';values.append(category)
    if query:
        term='%'+query.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        sql+=" AND (json_extract(r.manifest,'$.name') LIKE ? ESCAPE '\\' OR json_extract(r.manifest,'$.description') LIKE ? ESCAPE '\\' OR p.publisher LIKE ? ESCAPE '\\')"
        values.extend([term]*3)
    db=database();total=db.execute('SELECT COUNT(*) FROM ('+sql+')',values).fetchone()[0]
    rows=db.execute(sql+' ORDER BY p.id LIMIT ? OFFSET ?',[*values,limit,offset]).fetchall()
    return rows,total


def create_app(overrides=None):
    app = Flask(__name__, static_folder='static', template_folder='templates')
    app.config.update(
        SECRET_KEY=os.environ.get('STORE_SECRET_KEY',''),
        DATABASE_PATH=os.environ.get('STORE_DATABASE_PATH','/data/store.db'),
        STORE_PUBLIC_URL=os.environ.get('STORE_PUBLIC_URL','https://plugins.zencrm.pl').rstrip('/'),
        SEED_BUNDLED=os.environ.get('STORE_SEED_BUNDLED','true').lower() == 'true',
        TRUSTED_PROXY_HOPS=int(os.environ.get('STORE_TRUSTED_PROXY_HOPS','0')),
        MAX_CONTENT_LENGTH=5*1024*1024+131072, MAX_FORM_MEMORY_SIZE=131072,
        SESSION_COOKIE_NAME='zencrm_store_session', SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax', PERMANENT_SESSION_LIFETIME=timedelta(hours=4),
    )
    if overrides:
        app.config.update(overrides)
    if not isinstance(app.config['SECRET_KEY'], str) or (app.config['SECRET_KEY'] and len(app.config['SECRET_KEY']) < 32):
        raise RuntimeError('Ustaw STORE_SECRET_KEY: minimum 32 losowe znaki.')
    public = urlsplit(app.config['STORE_PUBLIC_URL'])
    if not public.hostname or public.username or public.password or public.path not in ('','/') or public.query or public.fragment:
        raise RuntimeError('STORE_PUBLIC_URL musi wskazywać główny adres sklepu.')
    if public.scheme != 'https' and not (public.scheme == 'http' and public.hostname in ('127.0.0.1','localhost','::1')):
        raise RuntimeError('Publiczny sklep wymaga HTTPS; HTTP jest dozwolone lokalnie.')
    app.config['SESSION_COOKIE_SECURE'] = public.scheme == 'https'
    app.config['TRUSTED_HOSTS'] = [public.hostname, 'localhost', '127.0.0.1', '[::1]']
    hops = app.config['TRUSTED_PROXY_HOPS']
    if not 0 <= hops <= 2:
        raise RuntimeError('Nieprawidłowa liczba zaufanych proxy.')
    if hops:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=0, x_port=0, x_prefix=0)
    Path(app.config['DATABASE_PATH']).parent.mkdir(parents=True, exist_ok=True)
    connection = connect(app.config['DATABASE_PATH'])
    try:
        connection.execute('PRAGMA journal_mode=WAL')
        connection.executescript(SCHEMA)
        connection.execute('BEGIN IMMEDIATE')
        app.config['SECRET_KEY'], setup_token = initialize(connection, app.config['DATABASE_PATH'], app.config['SECRET_KEY'])
        if app.config['SEED_BUNDLED']:
            for item in json.loads((ROOT/'bundled.json').read_text(encoding='utf-8')):
                manifest = item['manifest']; plugin_id=manifest['id']; raw=encoded_manifest(manifest)
                inserted = connection.execute('''INSERT OR IGNORE INTO plugins(id,publisher,category,created_at,updated_at)
                    VALUES(?,?,?,?,?)''',(plugin_id,'ZenCRM',item['category'],now(),now())).rowcount
                if inserted:
                    release=connection.execute('''INSERT INTO releases(plugin_id,version,manifest,digest,status,created_at,published_at)
                        VALUES(?,?,?,?,'published',?,?)''',(plugin_id,manifest['version'],raw,digest(raw),now(),now()))
                    connection.execute('UPDATE plugins SET current_release=? WHERE id=?',(release.lastrowid,plugin_id))
                    package=ROOT/'packages'/(plugin_id+'.zip')
                    if package.is_file():
                        content=package.read_bytes()
                        with app.app_context(): mime=validate_asset(content,package.name,'package',manifest)
                        insert_asset(connection,plugin_id,release.lastrowid,package.name,'package',mime,content)
        connection.commit()
    finally:
        connection.close()
    if setup_token:
        app.logger.warning('ZenPLUGINS — utwórz konto administratora: %s/setup#%s', app.config['STORE_PUBLIC_URL'], setup_token)
    # Used for constant-cost invalid account checks, generated once per worker.
    dummy_hash = generate_password_hash(secrets.token_urlsafe(32))
    app.teardown_appcontext(close_database)
    register_assets(app)
    @app.post('/admin/publish-bundled')
    @admin_required
    def publish_bundled_updates():
        from .bundled_releases import publish_bundled
        count = publish_bundled()
        flash('Opublikowano '+str(count)+' lokalnych paczek pluginów. Konto administratora i starsze wersje pozostają zachowane.', 'success')
        return redirect(url_for('admin_index'))
    @app.before_request
    def enforce_https():
        if app.config['SESSION_COOKIE_SECURE'] and not request.is_secure and request.path!='/health':
            if request.method not in ('GET','HEAD'):abort(400,description='Panel wymaga połączenia HTTPS.')
            target=app.config['STORE_PUBLIC_URL']+request.path
            if request.query_string:target+='?'+request.query_string.decode('ascii',errors='replace')
            return redirect(target,code=308)
    app.before_request(protect_forms)
    app.jinja_env.globals.update(csrf_token=csrf_token, current_admin=current_admin, categories=CATEGORIES, scope_labels=SCOPES)

    @app.after_request
    def headers(response):
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Referrer-Policy']='strict-origin-when-cross-origin'
        response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()'
        if app.config['SESSION_COOKIE_SECURE']:
            response.headers['Strict-Transport-Security']='max-age=31536000'
        if request.path.startswith('/admin') or request.path == '/setup':
            response.headers['Cache-Control']='no-store'
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        if isinstance(error,SecurityError):
            return jsonify(error='Nieprawidłowy host.'),400
        if request.path.startswith('/api/') or request.path == '/health':
            return jsonify(error=error.description), error.code
        return render_template('error.html', error=error), error.code

    @app.errorhandler(sqlite3.OperationalError)
    def db_busy(error):
        database().rollback()
        app.logger.error('Plugin store database unavailable', exc_info=True)
        return 'Sklep jest chwilowo niedostępny. Spróbuj ponownie.', 503

    @app.errorhandler(ValueError)
    def invalid_definition(error):
        database().rollback()
        return render_template('error.html',error=type('Error',(),{'code':400,'description':str(error)})()),400

    @app.get('/health')
    def health():
        database().execute('SELECT 1').fetchone()
        return jsonify(status='ok')

    @app.get('/')
    def index():
        if not database().execute('SELECT completed FROM installation WHERE id=1').fetchone()['completed']:
            return redirect(url_for('setup'))
        query, category=request.args.get('q','')[:120].strip(), request.args.get('category','')
        try:page=int(request.args.get('page','1'))
        except ValueError:abort(400)
        if not 1<=page<=10000:abort(400)
        rows,total=catalog_rows(query,category,24,(page-1)*24)
        items=[catalog_item(row,False) for row in rows]
        return render_template('catalog.html',items=items,total=total,page=page,has_more=page*24<total,query=query,selected_category=category)

    @app.get('/plugins/<plugin_id>')
    def details(plugin_id):
        row=database().execute(PUBLIC_QUERY+' AND p.id=?',(plugin_id,)).fetchone()
        if row is None: abort(404)
        return render_template('details.html', item=catalog_item(row))

    @app.get('/api/v1/catalog')
    def public_catalog():
        if set(request.args)-{'q','category','page','limit'} or any(len(request.args.getlist(key)) != 1 for key in request.args): abort(400)
        try:
            page=int(request.args.get('page','1')); limit=int(request.args.get('limit','50'))
        except ValueError: abort(400)
        if not 1 <= page <= 10000 or not 1 <= limit <= 100: abort(400)
        q=request.args.get('q','').strip(); category=request.args.get('category','')
        if len(q)>120 or len(category)>60: abort(400)
        rows,total=catalog_rows(q,category,limit,(page-1)*limit)
        items=[catalog_item(row) for row in rows]
        return jsonify(api_version=1, items=items, total=total, page=page, limit=limit, has_more=page*limit<total)

    @app.get('/api/v1/plugins/<plugin_id>')
    def public_plugin(plugin_id):
        row=database().execute(PUBLIC_QUERY+' AND p.id=?',(plugin_id,)).fetchone()
        if row is None: abort(404)
        return jsonify(catalog_item(row))

    @app.get('/api/v1/plugins/<plugin_id>/versions/<version>/manifest')
    def public_manifest(plugin_id,version):
        row=database().execute('''SELECT r.* FROM releases r JOIN plugins p ON p.id=r.plugin_id
            WHERE p.active=1 AND r.status='published' AND p.id=? AND r.version=?''',(plugin_id,version)).fetchone()
        if row is None: abort(404)
        response=app.response_class(row['manifest'], mimetype='application/json')
        response.headers['Content-Disposition']=f'attachment; filename="{plugin_id}-{version}.json"'
        response.headers['Cache-Control']='no-cache'
        response.set_etag(row['digest'])
        return response.make_conditional(request)

    @app.route('/setup',methods=['GET','POST'])
    def setup():
        db=database()
        state=db.execute('SELECT * FROM installation WHERE id=1').fetchone()
        if state['completed']:
            if request.method == 'POST':abort(409,description='Konto administratora zostało już skonfigurowane.')
            return redirect(url_for('login'))
        if request.method == 'POST':
            token=request.form.get('setup_token','')
            email=request.form.get('email','').strip().lower()
            password=request.form.get('password','')
            confirmation=request.form.get('confirmation','')
            if len(token)>128 or len(email)>254 or len(password)>256 or len(confirmation)>256:abort(400)
            limit_login('setup:'+email)
            if not token or not secrets.compare_digest(digest(token),state['token_hash']):
                flash('Otwórz jednorazowy link instalacyjny z logów aplikacji w Coolify.','error')
                return render_template('setup.html',email=email),403
            if not re.fullmatch(r'[^\s@]{1,100}@[^\s@]{1,150}\.[^\s@]{2,30}',email):
                flash('Podaj poprawny adres e-mail.','error')
                return render_template('setup.html',email=email),400
            if len(password)<12 or password!=confirmation:
                flash('Hasło musi mieć przynajmniej 12 znaków. Wpisz je identycznie w obu polach.','error')
                return render_template('setup.html',email=email),400
            password_hash=generate_password_hash(password)
            db.execute('BEGIN IMMEDIATE')
            state=db.execute('SELECT * FROM installation WHERE id=1').fetchone()
            if state['completed'] or not secrets.compare_digest(digest(token),state['token_hash']):
                db.rollback();abort(409,description='Instalacja została już zakończona. Zaloguj się.')
            # Upgrade old environment-created accounts in place, keeping all catalog/audit records.
            existing=db.execute('SELECT id FROM admins ORDER BY id LIMIT 1').fetchone()
            try:
                if existing:
                    admin_id=existing['id']
                    db.execute('UPDATE admins SET email=?,password_hash=? WHERE id=?',(email,password_hash,admin_id))
                else:
                    admin_id=db.execute('INSERT INTO admins(email,password_hash) VALUES(?,?)',(email,password_hash)).lastrowid
                db.execute('DELETE FROM sessions')
                db.execute('UPDATE installation SET completed=1,token_hash=NULL WHERE id=1')
                db.execute('INSERT INTO audit(admin_id,action,created_at) VALUES(?,?,?)',(admin_id,'admin.setup',now()))
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback();abort(409,description='Ten adres e-mail należy już do innego administratora.')
            try:remove_setup_token(app.config['DATABASE_PATH'])
            except OSError:app.logger.warning('Nie można usunąć wygasłego pliku instalacji; kod jest już unieważniony.')
            session.clear()
            flash('Konto administratora jest gotowe. Zaloguj się swoim adresem e-mail i hasłem.','success')
            return redirect(url_for('login'))
        return render_template('setup.html',email='')

    @app.route('/admin/login',methods=['GET','POST'])
    def login():
        if not database().execute('SELECT completed FROM installation WHERE id=1').fetchone()['completed']:
            return redirect(url_for('setup'))
        if request.method == 'GET' and current_admin(): return redirect(url_for('admin_index'))
        if request.method == 'POST':
            email=request.form.get('email','').strip().lower(); password=request.form.get('password','')
            if len(email)>254 or len(password)>256: abort(400)
            limit_login(email)
            admin=database().execute('SELECT * FROM admins WHERE email=?',(email,)).fetchone()
            valid=check_password_hash(admin['password_hash'] if admin else dummy_hash,password)
            if valid and admin:
                db=database(); old=session.get('sid')
                if old: db.execute('DELETE FROM sessions WHERE token_hash=?',(digest(old),))
                session.clear(); session.permanent=True; token=secrets.token_urlsafe(48)
                session['sid']=token; csrf_token()
                db.execute('INSERT INTO sessions(token_hash,admin_id,expires_at) VALUES(?,?,?)',(digest(token),admin['id'],int(time.time())+14400))
                db.commit()
                return redirect(url_for('admin_index'))
            flash('Nieprawidłowy e-mail lub hasło.','error')
            return render_template('login.html'),401
        return render_template('login.html')

    @app.post('/admin/logout')
    @admin_required
    def logout():
        db=database(); db.execute('DELETE FROM sessions WHERE token_hash=?',(digest(session.get('sid','')),)); db.commit()
        session.clear()
        return redirect(url_for('index'))

    @app.get('/admin')
    @admin_required
    def admin_index():
        rows=database().execute('''SELECT p.*,r.manifest,r.version FROM plugins p LEFT JOIN releases r ON r.id=p.current_release ORDER BY p.updated_at DESC,p.id''').fetchall()
        items=[]
        for row in rows:
            item=dict(row); item['name']=json.loads(row['manifest'])['name'] if row['manifest'] else row['id'];items.append(item)
        stats={key:database().execute(sql).fetchone()[0] for key,sql in {
            'plugins':'SELECT COUNT(*) FROM plugins', 'published':"SELECT COUNT(*) FROM plugins WHERE active=1 AND current_release IS NOT NULL",
            'drafts':"SELECT COUNT(*) FROM releases WHERE status='draft'"}.items()}
        return render_template('admin.html',items=items,stats=stats)

    @app.route('/admin/new',methods=['GET','POST'])
    @admin_required
    def new_plugin():
        initial=json.dumps({'manifest_version':1,'api_version':1,'id':'moja-aplikacja','name':'Moja aplikacja','description':'Opis aplikacji',
            'version':'1.0.0','type':'declarative','scopes':['reports.read'],
            'placements':[{'id':'main','slot':'app.page','label':'Raporty','operation':'reports.summary'}],
            'views':[{'id':'main','label':'Raporty','placement':'main'}],'redirect_uris':[]},ensure_ascii=False,indent=2)
        form=dict(request.form) if request.method=='POST' else {'publisher':'ZenCRM','category':'Integracje','manifest':initial}
        if request.method=='POST':
            try:
                manifest=parse_manifest(form.get('manifest','')); metadata=validate_metadata(form)
                db=database(); stamp=now(); raw=encoded_manifest(manifest)
                db.execute('INSERT INTO plugins(id,publisher,category,website,created_at,updated_at) VALUES(?,?,?,?,?,?)',
                           (manifest['id'],*metadata,stamp,stamp))
                db.execute('INSERT INTO releases(plugin_id,version,manifest,digest,notes,created_at) VALUES(?,?,?,?,?,?)',
                           (manifest['id'],manifest['version'],raw,digest(raw),notes(form),stamp))
                audit('plugin.create',manifest['id'],manifest['version']);db.commit()
                flash('Szkic zapisany. Sprawdź uprawnienia i opublikuj wersję.','success')
                return redirect(url_for('admin_plugin',plugin_id=manifest['id']))
            except (ValueError,sqlite3.IntegrityError) as error:
                database().rollback();flash(str(error) if isinstance(error,ValueError) else 'Aplikacja o tym identyfikatorze już istnieje. Dodaj nową wersję w jej ustawieniach.','error')
        return render_template('editor.html',form=form,plugin=None,release=None)

    @app.get('/admin/plugins/<plugin_id>')
    @admin_required
    def admin_plugin(plugin_id):
        plugin=database().execute('SELECT * FROM plugins WHERE id=?',(plugin_id,)).fetchone()
        if plugin is None: abort(404)
        releases=[dict(row) for row in database().execute('SELECT * FROM releases WHERE plugin_id=? ORDER BY id DESC',(plugin_id,))]
        for release in releases: release['definition']=json.loads(release['manifest'])
        assets=[]
        for row in database().execute('SELECT a.id,a.release_id,a.name,a.kind,a.size,a.sha256,r.version FROM assets a JOIN releases r ON r.id=a.release_id WHERE a.plugin_id=? ORDER BY a.created_at DESC,a.id',(plugin_id,)):
            assets.append({**asset_metadata(row,admin=True),'version':row['version']})
        return render_template('plugin_admin.html',plugin=plugin,releases=releases,assets=assets)

    @app.post('/admin/plugins/<plugin_id>/metadata')
    @admin_required
    def metadata(plugin_id):
        try:
            values=validate_metadata(request.form); revision=integer_revision(request.form)
            changed=database().execute('''UPDATE plugins SET publisher=?,category=?,website=?,updated_at=?,revision=revision+1 WHERE id=? AND revision=?''',
                (*values,now(),plugin_id,revision)).rowcount
            if not changed: abort(409,description='Dane zmieniły się w innym oknie. Odśwież stronę.')
            audit('plugin.metadata',plugin_id); database().commit();flash('Dane aplikacji zapisane.','success')
        except ValueError as error:
            database().rollback();flash(str(error),'error')
        return redirect(url_for('admin_plugin',plugin_id=plugin_id))

    @app.post('/admin/plugins/<plugin_id>/visibility')
    @admin_required
    def visibility(plugin_id):
        revision=integer_revision(request.form); active=request.form.get('active')
        if active not in ('0','1'): abort(400)
        changed=database().execute('UPDATE plugins SET active=?,revision=revision+1,updated_at=? WHERE id=? AND revision=?',
            (int(active),now(),plugin_id,revision)).rowcount
        if not changed: abort(409)
        audit('plugin.show' if active=='1' else 'plugin.hide',plugin_id); database().commit()
        flash('Widoczność aplikacji zmieniona.','success');return redirect(url_for('admin_plugin',plugin_id=plugin_id))

    @app.route('/admin/plugins/<plugin_id>/release',methods=['GET','POST'])
    @admin_required
    def release_editor(plugin_id):
        db=database();plugin=db.execute('SELECT * FROM plugins WHERE id=?',(plugin_id,)).fetchone()
        if plugin is None:abort(404)
        rid=request.args.get('release_id') if request.method=='GET' else request.form.get('release_id')
        release=db.execute('SELECT * FROM releases WHERE plugin_id=? AND id=?',(plugin_id,rid)).fetchone() if rid else None
        if rid and release is None:abort(404)
        if release and (release['status']!='draft' or release['published_at'] is not None):abort(409,description='Opublikowana wersja jest niezmienna. Utwórz nową wersję.')
        previous=db.execute('SELECT * FROM releases WHERE plugin_id=? ORDER BY id DESC LIMIT 1',(plugin_id,)).fetchone()
        definition=json.loads((release or previous)['manifest']);
        if not release:
            version=[int(part) for part in definition['version'].split('.')];version[2]+=1;definition['version']='.'.join(map(str,version))
        form=dict(request.form) if request.method=='POST' else {'manifest':json.dumps(definition,ensure_ascii=False,indent=2),'notes':release['notes'] if release else ''}
        if request.method=='POST':
            try:
                manifest=parse_manifest(form.get('manifest',''))
                if manifest['id']!=plugin_id:raise ValueError('Identyfikator aplikacji musi pozostać taki sam.')
                raw=encoded_manifest(manifest)
                if release:
                    changed=db.execute('''UPDATE releases SET version=?,manifest=?,digest=?,notes=?,revision=revision+1
                        WHERE id=? AND revision=? AND status='draft' AND published_at IS NULL''',
                        (manifest['version'],raw,digest(raw),notes(form),release['id'],integer_revision(form))).rowcount
                    if not changed:abort(409)
                else:
                    db.execute('INSERT INTO releases(plugin_id,version,manifest,digest,notes,created_at) VALUES(?,?,?,?,?,?)',
                               (plugin_id,manifest['version'],raw,digest(raw),notes(form),now()))
                audit('release.save',plugin_id,manifest['version']);db.commit();flash('Szkic wersji zapisany.','success')
                return redirect(url_for('admin_plugin',plugin_id=plugin_id))
            except (ValueError,sqlite3.IntegrityError) as error:
                db.rollback();flash(str(error) if isinstance(error,ValueError) else 'Ta wersja już istnieje. Zmień numer wersji.','error')
        return render_template('editor.html',form=form,plugin=plugin,release=release)

    @app.post('/admin/plugins/<plugin_id>/releases/<int:release_id>/<action>')
    @admin_required
    def release_state(plugin_id,release_id,action):
        if action not in ('publish','withdraw'):abort(404)
        db=database();row=db.execute('SELECT * FROM releases WHERE id=? AND plugin_id=?',(release_id,plugin_id)).fetchone()
        if row is None:abort(404)
        revision=integer_revision(request.form)
        if action=='publish':
            # Validate again at publication, including immutable snapshots from previous versions.
            definition=validate_manifest(json.loads(row['manifest']))
            if definition['type']=='local' and db.execute("SELECT COUNT(*) FROM assets WHERE release_id=? AND kind='package'",(release_id,)).fetchone()[0]!=1:
                abort(409,description='Lokalny plugin wymaga dokładnie jednej paczki ZIP przed publikacją.')
            for asset in db.execute("SELECT content FROM assets WHERE release_id=? AND kind='package'",(release_id,)):
                try:inspect_package(asset['content'],definition)
                except ValueError as error:abort(409,description=str(error))
            changed=db.execute("UPDATE releases SET status='published',published_at=COALESCE(published_at,?),revision=revision+1 WHERE id=? AND revision=?",
                               (now(),release_id,revision)).rowcount
            if not changed:abort(409)
            db.execute('UPDATE plugins SET current_release=?,updated_at=?,revision=revision+1 WHERE id=?',(release_id,now(),plugin_id))
        else:
            changed=db.execute("UPDATE releases SET status='withdrawn',revision=revision+1 WHERE id=? AND revision=?",(release_id,revision)).rowcount
            if not changed:abort(409)
            # No silent rollback to an older release: administrator chooses what to publish next.
            db.execute('UPDATE plugins SET current_release=NULL,revision=revision+1,updated_at=? WHERE id=? AND current_release=?',(now(),plugin_id,release_id))
        audit('release.'+action,plugin_id,row['version']);db.commit();flash('Wersja opublikowana.' if action=='publish' else 'Wersja wycofana ze sklepu.','success')
        return redirect(url_for('admin_plugin',plugin_id=plugin_id))

    @app.get('/admin/audit')
    @admin_required
    def audit_page():
        rows=database().execute('''SELECT au.*,a.email FROM audit au LEFT JOIN admins a ON a.id=au.admin_id ORDER BY au.id DESC LIMIT 100''').fetchall()
        return render_template('audit.html',rows=rows)

    @app.route('/admin/password',methods=['GET','POST'])
    @admin_required
    def change_password():
        if request.method=='POST':
            admin=current_admin();old=request.form.get('current_password','');new=request.form.get('new_password','')
            limit_login(admin['email'])
            if not 12<=len(new)<=256 or not check_password_hash(admin['password_hash'],old[:256]):
                flash('Sprawdź obecne hasło. Nowe hasło musi mieć 12–256 znaków.','error')
            else:
                db=database();db.execute('UPDATE admins SET password_hash=? WHERE id=?',(generate_password_hash(new),admin['id']))
                db.execute('DELETE FROM sessions WHERE admin_id=?',(admin['id'],));audit('admin.password');db.commit();session.clear()
                return redirect(url_for('login'))
        return render_template('password.html')

    return app


def integer_revision(form):
    try:
        value=int(form.get('revision',''))
        if value<1:raise ValueError
        return value
    except ValueError:abort(400)


def notes(form):
    value=form.get('notes','').strip()
    if len(value)>2000:raise ValueError('Opis zmian może mieć maksymalnie 2000 znaków.')
    return value


def validate_metadata(form):
    publisher=form.get('publisher','').strip(); category=form.get('category',''); website=form.get('website','').strip()
    if not publisher or len(publisher)>120 or any(ord(c)<32 for c in publisher):raise ValueError('Podaj nazwę wydawcy, do 120 znaków.')
    if category not in CATEGORIES:raise ValueError('Wybierz kategorię aplikacji.')
    if website:
        parts=urlsplit(website)
        try:
            if len(website)>2048 or parts.scheme!='https' or not parts.hostname or parts.username or parts.password or parts.port not in (None,443) or re.search(r'[\s\\]',website):raise ValueError
        except ValueError:raise ValueError('Strona wydawcy musi mieć poprawny adres HTTPS.') from None
    return publisher,category,website
