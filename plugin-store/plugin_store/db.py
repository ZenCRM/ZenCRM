"""Small persistent catalog; connections belong to one request, never a worker global."""
import sqlite3
from flask import current_app, g

SCHEMA = '''
CREATE TABLE IF NOT EXISTS installation (
 id INTEGER PRIMARY KEY CHECK(id=1), completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1)),
 token_hash TEXT
);
CREATE TABLE IF NOT EXISTS admins (
 id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, admin_id INTEGER NOT NULL REFERENCES admins(id), expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
 key TEXT PRIMARY KEY, started INTEGER NOT NULL, count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS plugins (
 id TEXT PRIMARY KEY, publisher TEXT NOT NULL, category TEXT NOT NULL, website TEXT NOT NULL DEFAULT '',
 active INTEGER NOT NULL DEFAULT 1, current_release INTEGER, revision INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS releases (
 id INTEGER PRIMARY KEY, plugin_id TEXT NOT NULL REFERENCES plugins(id), version TEXT NOT NULL,
 manifest TEXT NOT NULL, digest TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published','withdrawn')),
 revision INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, published_at TEXT,
 UNIQUE(plugin_id, version)
);
CREATE TABLE IF NOT EXISTS assets (
 id TEXT PRIMARY KEY, plugin_id TEXT NOT NULL REFERENCES plugins(id), release_id INTEGER NOT NULL REFERENCES releases(id),
 name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('icon','screenshot','document','package')), mime TEXT NOT NULL,
 size INTEGER NOT NULL CHECK(size>0 AND size<=5242880), sha256 TEXT NOT NULL, content BLOB NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS assets_release ON assets(release_id);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, admin_id INTEGER REFERENCES admins(id), action TEXT NOT NULL,
 plugin_id TEXT, version TEXT, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS releases_plugin ON releases(plugin_id, status);
CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
'''


def connect(path):
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    connection.execute('PRAGMA busy_timeout=10000')
    return connection


def database():
    if 'store_db' not in g:
        g.store_db = connect(current_app.config['DATABASE_PATH'])
    return g.store_db


def close_database(error=None):
    connection = g.pop('store_db', None)
    if connection is not None:
        connection.close()
