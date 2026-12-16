"""Live, app-scoped CRM access. Remote context is never taken from browser IDs."""
import hashlib
import json
import secrets
import time
from types import SimpleNamespace
from flask import abort, current_app, g
from .http import external, ProviderFailure


def owner_key(origin, app_id, user_id, grant_id):
    return json.dumps([origin, app_id, user_id, grant_id], separators=(',', ':'))


class Context:
    def __new__(cls, origin, app_id, tokens, expected=None):
        host = current_app.extensions.get('local_host')
        if host:
            return host.restore(origin, app_id, tokens, expected)
        return super().__new__(cls)

    def __init__(self, origin, app_id, tokens, expected=None):
        self.origin, self.app_id, self.tokens = origin, app_id, tokens
        self.identity = expected
        self.check()

    @property
    def vault(self):
        return current_app.extensions['vault']

    @property
    def owner(self):
        return owner_key(self.origin, self.app_id, self.identity['user_id'], self.identity['grant_id'])

    def call(self, operation, params=None):
        try:
            value = external('POST', self.origin + '/api/plugin-api/v1/call',
                headers={'Authorization':'Bearer ' + self.tokens['access_token']},
                payload={'operation':operation, 'params':params or {}})
        except ProviderFailure as error:
            abort(error.status if error.status in (400,401,403,404,409,429) else 503,
                  description='CRM odmówił dostępu lub jest niedostępny. Otwórz plugin ponownie.')
        return value

    def check(self):
        # Expired access tokens are renewed under a SQLite write lock. A competing
        # worker reads the rotated token instead of reusing its refresh token.
        if self.tokens.get('expires_at', 0) <= time.time() + 20:
            key = self.tokens.get('token_key')
            if not key:
                abort(401)
            with self.vault.db() as db:
                db.execute('BEGIN IMMEDIATE')
                row = db.execute('SELECT encrypted FROM records WHERE owner=? AND key=?', (key, 'oauth')).fetchone()
                if not row:
                    abort(401)
                tokens = self.vault.decode(row['encrypted'])
                if tokens['expires_at'] <= time.time() + 20:
                    try:
                        result = external('POST', self.origin + '/api/plugin-api/v1/oauth/token',
                            form={'grant_type':'refresh_token','client_id':self.app_id,'refresh_token':tokens['refresh_token']})
                    except ProviderFailure:
                        abort(401, description='Zgoda lub sesja CRM wygasła. Otwórz plugin ponownie.')
                    tokens = {**result, 'expires_at':time.time()+result['expires_in'], 'token_key':key}
                    db.execute('UPDATE records SET encrypted=?,revision=revision+1 WHERE owner=? AND key=?',
                               (self.vault.encode(tokens), key, 'oauth'))
                self.tokens = tokens
        data = self.call('session.describe')
        required = {'app_id','user_id','grant_id','app_revision','grant_revision','password_version','scopes','permissions','role'}
        if not isinstance(data, dict) or not required <= data.keys() or data['app_id'] != self.app_id:
            abort(403)
        if self.identity and any(data[key] != self.identity[key] for key in ('user_id','grant_id','app_revision','grant_revision','password_version')):
            abort(403, description='Zmieniono zgodę lub uprawnienia aplikacji.')
        self.identity = data
        return data

    def require(self, scope):
        if scope not in self.identity['scopes']:
            abort(403)

    def client(self, client_id):
        self.require('clients.read')
        if hasattr(self, 'delivery_id'):
            value=self.call('events.client', {'delivery_id':self.delivery_id})
            if value['id'] != client_id: abort(403)
            return SimpleNamespace(**value)
        return SimpleNamespace(**self.call('clients.get', {'id':client_id}))

    def subscription(self, event, enabled):
        try:
            return external('POST' if enabled else 'DELETE', self.origin+'/api/plugin-api/v1/subscriptions',
                headers={'Authorization':'Bearer '+self.tokens['access_token']}, payload={'event':event})
        except ProviderFailure as error:
            abort(error.status if error.status in (400,401,403,409) else 503,
                  description='Nie można zaktualizować subskrypcji zdarzeń CRM.')

    def audit(self, action):
        # Private runtime audit contains no keys or provider payloads.
        value, revision = self.vault.get(self.owner, 'audit')
        value = (value or [])[-99:] + [{'action':action, 'time':time.time()}]
        self.vault.put(self.owner, 'audit', value, revision)

    def sibling(self, app_id):
        key = owner_key(self.origin, app_id, self.identity['user_id'], 0)
        tokens, _ = self.vault.get(key, 'oauth')
        if not tokens:
            abort(409, description='Otwórz integrację Google Drive i połącz swoje konto.')
        sibling = Context(self.origin, app_id, tokens)
        if sibling.identity['user_id'] != self.identity['user_id']:
            abort(403)
        return sibling


def current():
    host = current_app.extensions.get('local_host')
    if host: return host.current()
    return g.plugin_context
