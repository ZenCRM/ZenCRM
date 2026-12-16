"""Explicit publication of bundled updates; never reset the store on startup."""
import hashlib
import json
from pathlib import Path
from flask import abort
from .db import database
from .security import audit, now
from .assets import validate, insert


def publish_bundled():
    from . import encoded_manifest, validate_manifest
    root = Path(__file__).parent
    db = database(); count = 0
    db.execute('BEGIN IMMEDIATE')
    try:
        for item in json.loads((root/'bundled.json').read_text(encoding='utf-8')):
            manifest = validate_manifest(item['manifest']); identifier = manifest['id']
            raw = encoded_manifest(manifest); package = (root/'packages'/(identifier+'.zip')).read_bytes()
            mime = validate(package, identifier+'.zip', 'package', manifest)
            row = db.execute('SELECT * FROM releases WHERE plugin_id=? AND version=?', (identifier, manifest['version'])).fetchone()
            if row:
                # Published content, withdrawal decisions and existing attachments remain immutable.
                asset = db.execute("SELECT sha256 FROM assets WHERE release_id=? AND kind='package'", (row['id'],)).fetchall()
                if row['manifest'] != raw or len(asset) != 1 or asset[0]['sha256'] != hashlib.sha256(package).hexdigest():
                    abort(409, description='Wersja '+manifest['version']+' ma już inną zawartość. Opublikuj ją pod nowym numerem.')
                continue
            current = db.execute('SELECT r.version FROM plugins p LEFT JOIN releases r ON r.id=p.current_release WHERE p.id=?', (identifier,)).fetchone()
            if current and current['version'] and tuple(map(int, current['version'].split('.'))) >= tuple(map(int, manifest['version'].split('.'))): continue
            db.execute('INSERT OR IGNORE INTO plugins(id,publisher,category,created_at,updated_at) VALUES(?,?,?,?,?)', (identifier, 'ZenCRM', item['category'], now(), now()))
            release = db.execute("INSERT INTO releases(plugin_id,version,manifest,digest,notes,status,created_at,published_at) VALUES(?,?,?,?,?,'published',?,?)",
                (identifier, manifest['version'], raw, hashlib.sha256(raw.encode()).hexdigest(), 'Lokalna paczka ZIP; backend i widoki działają we własnym CRM.', now(), now()))
            insert(db, identifier, release.lastrowid, identifier+'.zip', 'package', mime, package)
            # Preserve publisher metadata, visibility and administrator accounts.
            db.execute('UPDATE plugins SET current_release=?,revision=revision+1,updated_at=? WHERE id=?', (release.lastrowid, now(), identifier))
            audit('bundled.publish', identifier, manifest['version']); count += 1
        db.commit()
    except Exception:
        db.rollback(); raise
    return count
