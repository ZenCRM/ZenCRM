import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone
from functools import wraps
from flask import abort, g, request, session, redirect, url_for
from .db import database


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def csrf_token():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(32)
    return session['csrf']


def protect_forms():
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        supplied = request.form.get('csrf_token', '')
        expected = session.get('csrf', '')
        if not supplied or not expected or not hmac.compare_digest(supplied, expected):
            abort(400, description='Sesja formularza wygasła. Odśwież stronę i spróbuj ponownie.')


def current_admin():
    if 'store_admin' not in g:
        token = session.get('sid', '')
        g.store_admin = database().execute('''SELECT a.* FROM admins a JOIN sessions s ON s.admin_id=a.id
            WHERE s.token_hash=? AND s.expires_at>?''', (digest(token), int(time.time()))).fetchone() if token else None
    return g.store_admin


def admin_required(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if current_admin() is None:
            if request.method != 'GET':
                abort(401)
            return redirect(url_for('login'))
        return function(*args, **kwargs)
    return wrapped


def limit_login(email):
    db = database(); timestamp = int(time.time())
    # Atomic counters are shared by all Gunicorn workers and survive restarts.
    for scope, value, maximum in [('ip', request.remote_addr or '', 20), ('email', email, 8)]:
        key = digest(scope + ':' + value)
        db.execute('''INSERT INTO attempts(key,started,count) VALUES(?,?,1)
            ON CONFLICT(key) DO UPDATE SET
              started=CASE WHEN attempts.started<=? THEN excluded.started ELSE attempts.started END,
              count=CASE WHEN attempts.started<=? THEN 1 ELSE attempts.count+1 END''',
            (key, timestamp, timestamp-600, timestamp-600))
        count = db.execute('SELECT count FROM attempts WHERE key=?', (key,)).fetchone()['count']
        db.commit()
        if count > maximum:
            abort(429, description='Zbyt wiele prób logowania. Spróbuj ponownie za 10 minut.')
    db.execute('DELETE FROM attempts WHERE started<?', (timestamp-86400,))
    db.execute('DELETE FROM sessions WHERE expires_at<=?', (timestamp,))
    db.commit()


def audit(action, plugin_id=None, version=None):
    admin = current_admin()
    database().execute('INSERT INTO audit(admin_id,action,plugin_id,version,created_at) VALUES(?,?,?,?,?)',
                       (admin['id'] if admin else None, action, plugin_id, version, now()))
