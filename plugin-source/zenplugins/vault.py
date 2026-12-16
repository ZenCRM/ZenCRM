"""Private encrypted runtime data; this database never opens the CRM database."""
import base64
import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from cryptography.fernet import Fernet
from flask import abort


class Vault:
    def __init__(self, path, key):
        if len(key) < 32:
            raise ValueError('PLUGIN_SECRET_KEY musi mieć co najmniej 32 losowe znaki.')
        self.path = path
        self.cipher = Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS records (owner TEXT, key TEXT, encrypted TEXT NOT NULL, revision INTEGER NOT NULL, PRIMARY KEY(owner,key))')
            db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, owner TEXT NOT NULL, encrypted TEXT NOT NULL, expires REAL NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS deliveries (id TEXT PRIMARY KEY, status TEXT NOT NULL, expires REAL NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS limits (key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires REAL NOT NULL)')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA busy_timeout=15000')
        try:
            with db:
                yield db
        finally:
            db.close()

    def encode(self, value):
        return self.cipher.encrypt(json.dumps(value, ensure_ascii=False, allow_nan=False).encode()).decode()

    def decode(self, raw):
        try:
            return json.loads(self.cipher.decrypt(raw.encode()))
        except Exception:
            abort(409, description='Nie można odczytać danych pluginu. Sprawdź trwały klucz szyfrowania.')

    def get(self, owner, key):
        with self.db() as db:
            row = db.execute('SELECT encrypted,revision FROM records WHERE owner=? AND key=?', (owner, key)).fetchone()
        return (self.decode(row['encrypted']), row['revision']) if row else (None, 0)

    def put(self, owner, key, value, revision=None):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT revision FROM records WHERE owner=? AND key=?', (owner, key)).fetchone()
            current = row['revision'] if row else 0
            if revision is not None and current != revision:
                abort(409, description='Połączenie zmieniło się. Odśwież ustawienia.')
            next_revision = current + 1 if row else secrets.randbelow(2**48)+1
            db.execute('INSERT INTO records VALUES(?,?,?,?) ON CONFLICT(owner,key) DO UPDATE SET encrypted=excluded.encrypted, revision=excluded.revision',
                       (owner, key, self.encode(value), next_revision))
        return next_revision

    def delete(self, owner, key):
        with self.db() as db:
            db.execute('DELETE FROM records WHERE owner=? AND key=?', (owner, key))

    def session(self, raw):
        if not isinstance(raw, str) or len(raw) > 256:
            abort(401)
        key = hashlib.sha256(raw.encode()).hexdigest()
        with self.db() as db:
            row = db.execute('SELECT encrypted FROM sessions WHERE id=? AND expires>?', (key, time.time())).fetchone()
        if not row:
            abort(401, description='Sesja pluginu wygasła. Otwórz aplikację ponownie.')
        return self.decode(row['encrypted'])

    def new_session(self, owner, value, duration=600):
        raw = secrets.token_urlsafe(40)
        with self.db() as db:
            db.execute('DELETE FROM sessions WHERE expires<=?', (time.time(),))
            if db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] >= 10000:
                abort(429)
            db.execute('INSERT INTO sessions VALUES(?,?,?,?)',
                       (hashlib.sha256(raw.encode()).hexdigest(), owner, self.encode(value), time.time() + duration))
        return raw

    def consume_session(self, raw):
        value = self.session(raw)
        with self.db() as db:
            if db.execute('DELETE FROM sessions WHERE id=?', (hashlib.sha256(raw.encode()).hexdigest(),)).rowcount != 1:
                abort(400)
        return value

    def claim_delivery(self, key):
        with self.db() as db:
            db.execute('DELETE FROM deliveries WHERE expires<=?', (time.time(),))
            try:
                db.execute('INSERT INTO deliveries VALUES(?,?,?)', (key, 'sending', time.time() + 120))
            except sqlite3.IntegrityError:
                return db.execute('SELECT status FROM deliveries WHERE id=?',(key,)).fetchone()['status']
        return 'claimed'

    def finish_delivery(self, key, success):
        with self.db() as db:
            if success:
                db.execute('UPDATE deliveries SET status=?,expires=? WHERE id=?', ('delivered', time.time()+86400*2,key))
            else:
                db.execute('DELETE FROM deliveries WHERE id=?', (key,))

    def quota(self, key, maximum):
        stamp=int(time.time()); key=hashlib.sha256((key+':'+str(stamp//60)).encode()).hexdigest()
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM limits WHERE expires<=?',(stamp,))
            db.execute('INSERT OR IGNORE INTO limits VALUES(?,0,?)',(key,(stamp//60+1)*60))
            changed=db.execute('UPDATE limits SET count=count+1 WHERE key=? AND count<?',(key,maximum)).rowcount
            if not changed: abort(429)
