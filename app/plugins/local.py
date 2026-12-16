"""Local trusted packages. Provider code never registers routes in the CRM app.

Python packages run with the CRM process privileges: this is an administrator
trust boundary, not a Python sandbox. The browser and the public SDK are scoped.
"""
import base64
import contextvars
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from http.cookies import SimpleCookie, CookieError
from urllib.parse import urlsplit
from flask import Blueprint, Flask, Response, abort, current_app, request, has_request_context
from werkzeug.test import EnvironBuilder
from .manifest import validate_manifest, IDENTIFIER
from .models import PluginApp, PluginGrant, PluginSubscription, PluginDelivery
from .policy import principal, require_scope, app_or_404, audit
from .operations import invoke
from ..extensions import db
from .local_vault import Vault

MAX_PACKAGE = 8 * 1024 * 1024
MAX_BODY = 15 * 1024 * 1024
MAX_RESPONSE = 12 * 1024 * 1024
_context = contextvars.ContextVar('zencrm_local_plugin_context', default=None)
local_bp = Blueprint('local_plugins', __name__)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def inspect_package(raw):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_PACKAGE:
        raise ValueError('Paczka ZIP przekracza limit 8 MB.')
    files = {}; names = set(); total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if len(archive.infolist()) > 250: raise ValueError('Za dużo plików w paczce.')
            for entry in archive.infolist():
                path = PurePosixPath(entry.filename)
                parts = entry.filename.rstrip('/').split('/')
                if (not parts or path.is_absolute() or '\\' in entry.filename or len(entry.filename) > 200 or entry.orig_filename != entry.filename or
                    any(not part or part in ('.', '..') or part.endswith(('.', ' ')) or
                        re.search(r'[:\x00-\x1f<>"|?*]', part) or
                        re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?', part) for part in parts) or
                    entry.flag_bits & 1 or stat.S_ISLNK(entry.external_attr >> 16) or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise ValueError('Niebezpieczna ścieżka lub typ pliku w ZIP.')
                name = '/'.join(parts)
                if any(part.startswith('.') or part == '__pycache__' for part in parts):
                    raise ValueError('Ukryte pliki i cache nie należą do paczki.')
                if name.casefold() in names: raise ValueError('Powtórzone ścieżki w ZIP.')
                names.add(name.casefold())
                if entry.is_dir(): continue
                total += entry.file_size
                if entry.file_size > 5 * 1024 * 1024 or total > 25 * 1024 * 1024:
                    raise ValueError('Rozpakowana paczka przekracza limit rozmiaru.')
                files[name] = archive.read(entry)
        def pairs(values):
            result = {}
            for key, value in values:
                if key in result: raise ValueError('Powtórzone pola JSON.')
                result[key] = value
            return result
        if len(files['manifest.json']) > 32768: raise ValueError('Manifest przekracza limit 32 KB.')
        manifest = validate_manifest(json.loads(files['manifest.json'], object_pairs_hook=pairs))
        if manifest['type'] != 'local' or 'plugin/__init__.py' not in files:
            raise ValueError('ZIP wymaga lokalnego manifestu i plugin/__init__.py.')
    except (KeyError, UnicodeError, zipfile.BadZipFile, RuntimeError, RecursionError) as error:
        raise ValueError('Nieprawidłowa paczka pluginu.') from error
    # Disallow file/directory prefix collisions before creating any files.
    for name in files:
        if any('/'.join(name.split('/')[:index]).casefold() in {n.casefold() for n in files}
               for index in range(1, len(name.split('/')))):
            raise ValueError('Konflikt ścieżek w paczce.')
    return manifest, files, hashlib.sha256(raw).hexdigest()


class LocalContext:
    def __init__(self, manager, app_id, grant_id, expected=None):
        self.manager, self.app_id = manager, app_id
        self.origin = 'local'
        self.tokens = {'grant_id': grant_id}
        self.identity = expected
        self.check()

    @property
    def vault(self): return self.manager.vault

    @property
    def owner(self):
        return json.dumps([self.origin, self.app_id, self.identity['user_id'], self.identity['grant_id']], separators=(',', ':'))

    @property
    def base_url(self):
        base = self.manager.core.config.get('PUBLIC_BASE_URL', '').rstrip('/')
        if not base and has_request_context(): base = request.host_url.rstrip('/')
        return base + '/plugins-local/' + self.app_id

    def call(self, operation, params=None):
        with self.manager.core.app_context():
            # Every SDK call rechecks consent, installation, password and revisions.
            expected = self.identity or {}
            app, grant, user = principal(self.tokens['grant_id'], app_revision=expected.get('app_revision'),
                grant_revision=expected.get('grant_revision'), version=expected.get('password_version'))
            if app.id != self.app_id: abort(403)
            result = invoke(app, grant, user, operation, params or {})
            db.session.commit()
            return result

    def check(self):
        self.identity = self.call('session.describe')
        return self.identity

    def require(self, scope):
        self.check()
        if scope not in self.identity['scopes']: abort(403)

    def client(self, client_id):
        self.require('clients.read')
        value = self.call('events.client', {'delivery_id': self.delivery_id}) if hasattr(self, 'delivery_id') else self.call('clients.get', {'id': client_id})
        if value['id'] != client_id: abort(403)
        return SimpleNamespace(**value)

    def sibling(self, app_id):
        self.check()
        with self.manager.core.app_context():
            grant = PluginGrant.query.filter_by(app_id=app_id, user_id=self.identity['user_id'], active=True).first()
            if not grant: abort(409, description='Zainstaluj i otwórz wymaganą aplikację oraz udziel jej zgody.')
            grant_id = grant.id
        return LocalContext(self.manager, app_id, grant_id)

    def subscription(self, event, enabled):
        self.require('events.clients'); self.require('clients.read')
        with self.manager.core.app_context():
            app, grant, _ = principal(self.tokens['grant_id'], app_revision=self.identity['app_revision'], grant_revision=self.identity['grant_revision'])
            if event not in app.manifest.get('events', []): abort(400)
            row = PluginSubscription.query.filter_by(grant_id=grant.id, kind=event).first()
            if enabled and not row: db.session.add(PluginSubscription(grant_id=grant.id, kind=event))
            elif not enabled and row:
                db.session.delete(row)
                # Existing leases are invalidated when the subscription disappears.
            db.session.commit()
        return {'ok': True}

    def audit(self, action):
        self.check()
        with self.manager.core.app_context():
            audit(self.app_id, self.identity['user_id'], str(action)[:80]); db.session.commit()


class Host:
    api_version = 1

    def __init__(self, manager, record):
        self.manager, self.app_id, self.manifest = manager, record.id, record.manifest
        self.base_path = '/plugins-local/' + self.app_id
        self.vault = manager.vault

    @property
    def base_url(self):
        base = self.manager.core.config.get('PUBLIC_BASE_URL', '').rstrip('/')
        if not base and has_request_context(): base = request.host_url.rstrip('/')
        return base + self.base_path

    def current(self):
        ctx = _context.get()
        if not ctx or ctx.app_id != self.app_id: abort(401)
        ctx.check()
        return ctx

    def restore(self, origin, app_id, tokens, expected=None):
        if origin != 'local' or app_id != self.app_id or not isinstance(tokens, dict): abort(403)
        return LocalContext(self.manager, app_id, tokens.get('grant_id'), expected)


class Manager:
    def __init__(self, core):
        self.core = core
        self.root = Path(core.config.get('PLUGINS_DIRECTORY') or Path(core.instance_path) / 'plugins').resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.vault = Vault(str(self.root / 'private.db'), hashlib.sha256(('local-plugins-v1:' + core.config['SECRET_KEY']).encode()).hexdigest())
        self.cache = {}; self.lock = threading.RLock()

    def app_dir(self, app_id):
        if not isinstance(app_id, str) or not IDENTIFIER.fullmatch(app_id): abort(400)
        path = (self.root / app_id).resolve()
        if path.parent != self.root: abort(400)
        return path

    def stage(self, raw, expected_manifest=None):
        manifest, files, digest = inspect_package(raw)
        if expected_manifest is not None and canonical(manifest) != canonical(expected_manifest):
            abort(409, description='Manifest ZIP różni się od zaakceptowanego wpisu sklepu.')
        parent = self.app_dir(manifest['id']) / 'versions'; parent.mkdir(parents=True, exist_ok=True)
        target = parent / digest
        if not target.exists():
            staging = Path(tempfile.mkdtemp(prefix='.stage-', dir=parent))
            try:
                for name, value in files.items():
                    path = staging / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(value)
                (staging / '.integrity.json').write_bytes(canonical({name: hashlib.sha256(value).hexdigest() for name, value in files.items()}))
                for attempt in range(8):
                    try:
                        staging.rename(target); break
                    except OSError:
                        if target.is_dir(): break  # Concurrent installation of the exact same archive.
                        if attempt == 7: raise
                        # Windows scanners can briefly hold a newly written directory.
                        time.sleep(.05 * (attempt + 1))
            finally:
                if staging.exists(): shutil.rmtree(staging)
        return manifest, digest

    def version(self, app_id, digest):
        if not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest): abort(400)
        folder = self.app_dir(app_id) / 'versions' / digest
        if not folder.is_dir() or folder.resolve() != folder: abort(409, description='Brak zainstalowanej paczki pluginu.')
        manifest = validate_manifest(json.loads((folder / 'manifest.json').read_text(encoding='utf-8')))
        if manifest['id'] != app_id or manifest['type'] != 'local': abort(409)
        integrity = json.loads((folder / '.integrity.json').read_text(encoding='utf-8'))
        actual = {path.relative_to(folder).as_posix() for path in folder.rglob('*') if path.is_file() and '__pycache__' not in path.parts and path.name != '.integrity.json'}
        if actual != set(integrity): abort(409, description='Zmieniono pliki zainstalowanej paczki.')
        for name, digest_file in integrity.items():
            path = folder / name
            if not path.resolve().is_relative_to(folder) or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest_file:
                abort(409, description='Niezgodna suma kontrolna plików pluginu.')
        return folder, manifest

    def ready(self, record):
        try:
            digest = record.configuration.get('_local_package_sha256')
            if not digest: raise ValueError
            folder, manifest = self.version(record.id, digest)
        except (OSError, ValueError, KeyError):
            abort(409, description='Najpierw pobierz paczkę ZIP pluginu ze sklepu lub wgraj ją ręcznie.')
        if canonical(manifest) != canonical(record.manifest): abort(409, description='Zainstalowana paczka nie odpowiada manifestowi.')
        return digest, folder

    def load(self, record):
        digest, folder = self.ready(record)
        key = (record.id, digest)
        with self.lock:
            if key not in self.cache:
                installation = hashlib.sha256(str(self.root).encode()).hexdigest()[:12]
                name = '_zenplugin_' + installation + '_' + record.id.replace('-', '_') + '_' + digest
                spec = importlib.util.spec_from_file_location(name, folder / 'plugin/__init__.py', submodule_search_locations=[str(folder / 'plugin')])
                module = importlib.util.module_from_spec(spec); sys.modules[name] = module
                try:
                    spec.loader.exec_module(module)
                    app = module.create_plugin(Host(self, record))
                    if not isinstance(app, Flask): raise ValueError('create_plugin(host) musi zwrócić aplikację Flask.')
                    self.cache[key] = app
                except Exception:
                    sys.modules.pop(name, None); raise
            return self.cache[key]

    def dispatch(self, record, path, *, ctx=None, method='GET', body=None, upload=None, query='', cookies=None):
        plugin = self.load(record)
        data = body
        if upload:
            try: raw = base64.b64decode(upload['data'], validate=True)
            except (ValueError, KeyError): abort(400)
            if len(raw) > 10 * 1024 * 1024 or not isinstance(upload.get('name'), str) or len(upload['name']) > 200: abort(413)
            data = {'file': (io.BytesIO(raw), upload['name'])}
        base = self.core.config.get('PUBLIC_BASE_URL') or request.host_url.rstrip('/')
        builder = EnvironBuilder(path=path, method=method, base_url=base, query_string=query,
            json=body if not upload else None, data=data if upload else None,
            headers={'Cookie': cookies} if cookies else None, environ_overrides={'SCRIPT_NAME': '/plugins-local/' + record.id})
        token = _context.set(ctx)
        response = None
        try:
            with plugin.request_context(builder.get_environ()):
                response = plugin.full_dispatch_request()
                # Flask static files and send_file use direct passthrough. Consume
                # their iterable explicitly, applying the limit while reading.
                raw = bytearray()
                for chunk in response.iter_encoded():
                    if len(raw) + len(chunk) > MAX_RESPONSE: abort(413)
                    raw.extend(chunk)
                if ctx: ctx.check()
                # Never forward arbitrary plugin headers or CRM cookies to the browser.
                result = Response(bytes(raw), status=response.status_code, content_type=response.content_type)
                for name in ('Location', 'Set-Cookie', 'Content-Disposition'):
                    for value in response.headers.getlist(name): result.headers.add(name, value)
                return result
        finally:
            if response is not None: response.close()
            _context.reset(token); builder.close()

    def event(self, record, grant_id, body):
        ctx = LocalContext(self, record.id, grant_id); ctx.delivery_id = body['delivery_id']
        plugin = self.load(record)
        handler = plugin.extensions.get('zencrm.on_event')
        if not callable(handler): raise LookupError
        token = _context.set(ctx)
        try:
            with plugin.app_context(): handler(body)
            ctx.check()
        finally: _context.reset(token)


_manager_lock = threading.RLock()


def manager():
    with _manager_lock:
        if 'local_plugins' not in current_app.extensions:
            current_app.extensions['local_plugins'] = Manager(current_app._get_current_object())
        return current_app.extensions['local_plugins']


@local_bp.get('/plugins-local/<app_id>/<path:path>')
def public_file(app_id, path):
    record = app_or_404(app_id)
    if not record.enabled or not record.installed or record.manifest['type'] != 'local': abort(404)
    path = '/' + path
    allowed = {p['path'] for p in record.manifest['placements']} | set(record.manifest.get('public_routes', []))
    if path not in allowed and not path.startswith(('/static/', '/bootstrap/')): abort(404)
    service = manager()
    cookies = SimpleCookie()
    if path in record.manifest.get('public_routes', []):
        service.vault.quota('public:'+app_id+':'+(request.remote_addr or ''), 60)
        for name, value in request.cookies.items():
            if name.startswith('zenplugins_') or name.startswith('zenplugin_'+app_id+'_'):
                cookies[name] = value
    response = service.dispatch(record, path, query=request.query_string.decode('ascii'), cookies=cookies.output(header='',sep=';') if cookies else None)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; font-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
    if response.mimetype == 'text/html' and path not in record.manifest.get('public_routes', []):
        response.headers['Content-Security-Policy'] += '; sandbox allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox allow-downloads'
    return response


def install_record(raw, user, *, revision=None, expected_manifest=None):
    from .api import revoke_app
    manifest, _, _ = inspect_package(raw)
    record = db.session.get(PluginApp, manifest['id'])
    if record:
        if record.enabled or type(revision) is not int or revision != record.revision:
            abort(409, description='Wyłącz plugin i odśwież jego wersję przed aktualizacją paczki.')
    else:
        if PluginApp.query.count() >= 100: abort(409)
        record = PluginApp(id=manifest['id'], manifest=manifest, created_by_id=user.id); db.session.add(record)
    _, digest = manager().stage(raw, expected_manifest)
    if record.revision is not None:
        revoke_app(record); record.revision += 1
    record.manifest = manifest; record.installed = False; record.approved_scopes = []
    # Active code and manifest change in the same optimistic DB transaction.
    # No mutable filesystem pointer can win a race against the winning manifest.
    record.configuration = {**(record.configuration or {}), '_local_package_sha256': digest}
    audit(record.id, user.id, 'package.install'); db.session.commit()
    return record
