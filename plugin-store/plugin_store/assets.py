"""Bounded distribution of attachments and code archives; nothing is extracted or run."""
import hashlib
import io
import json
import re
import secrets
import stat
import zipfile
from pathlib import PurePosixPath
from flask import abort,flash,request,redirect,url_for,send_file
from .db import database
from .security import admin_required,audit,now

MAX_FILE=5*1024*1024
KINDS={'icon','screenshot','document','package'}


def inspect_package(raw,manifest):
    from . import parse_manifest,encoded_manifest
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries=archive.infolist()
            if not 1<=len(entries)<=200 or sum(item.file_size for item in entries)>25*1024*1024:raise ValueError()
            names=set()
            for item in entries:
                name=item.orig_filename
                path=PurePosixPath(name)
                if (item.flag_bits&1 or '\\' in name or ':' in name or path.is_absolute() or name!=item.filename or
                    '..' in path.parts or any(ord(c)<32 for c in name) or len(name)>240 or
                    stat.S_ISLNK(item.external_attr>>16) or item.filename.casefold() in names or
                    item.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                    raise ValueError()
                names.add(item.filename.casefold())
            definition=archive.getinfo('manifest.json')
            if definition.file_size>32768:raise ValueError()
            if manifest['type']=='local':
                archive.getinfo('plugin/__init__.py')
                for item in entries:
                    for part in item.filename.rstrip('/').split('/'):
                        if (not part or part in ('.','..') or part.startswith('.') or part.endswith((' ','.')) or
                            part=='__pycache__' or re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?',part)):
                            raise ValueError('Niebezpieczna ścieżka w lokalnej paczce.')
            if encoded_manifest(parse_manifest(archive.read(definition)))!=encoded_manifest(manifest):
                raise ValueError('Manifest w paczce musi być identyczny z wybraną wersją aplikacji.')
            if archive.testzip() is not None:raise ValueError()
    except (zipfile.BadZipFile,KeyError,RuntimeError,NotImplementedError,OSError,UnicodeError,RecursionError):
        raise ValueError('Nieprawidłowa paczka ZIP. W katalogu głównym umieść manifest.json.') from None
    except ValueError as error:
        raise ValueError(str(error) or 'Paczka ZIP zawiera niedozwolone ścieżki lub przekracza limit rozpakowanego rozmiaru.') from None


def validate(raw,name,kind,manifest):
    if not raw or len(raw)>MAX_FILE:raise ValueError('Plik może mieć maksymalnie 5 MB.')
    if kind not in KINDS or not isinstance(name,str) or not re.fullmatch(r'[^/\\:\x00-\x1f\x7f]{1,120}',name) or name in ('.','..'):
        raise ValueError('Nieprawidłowa nazwa lub rodzaj pliku.')
    extension=name.rsplit('.',1)[-1].lower()
    if kind=='package':
        if extension!='zip':raise ValueError('Paczka z kodem musi być plikiem ZIP.')
        inspect_package(raw,manifest);mime='application/zip'
    elif kind in ('icon','screenshot'):
        if extension=='png' and raw.startswith(b'\x89PNG\r\n\x1a\n'):mime='image/png'
        elif extension in ('jpg','jpeg') and raw.startswith(b'\xff\xd8\xff'):mime='image/jpeg'
        elif extension=='webp' and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP':mime='image/webp'
        else:raise ValueError('Grafika musi być plikiem PNG, JPG lub WEBP.')
    elif extension=='pdf' and raw.startswith(b'%PDF-'):mime='application/pdf'
    elif extension in ('txt','md','json'):
        try:
            text=raw.decode('utf-8')
            if '\x00' in text:raise ValueError()
            if extension=='json':json.loads(text)
        except (UnicodeError,ValueError,RecursionError):raise ValueError('Nieprawidłowy plik tekstowy UTF-8.') from None
        mime='text/plain' if extension!='json' else 'application/json'
    else:raise ValueError('Załącz instrukcję PDF, TXT, MD lub JSON.')
    return mime


def insert(db,plugin_id,release_id,name,kind,mime,raw):
    identifier=secrets.token_hex(16)
    db.execute('INSERT INTO assets(id,plugin_id,release_id,name,kind,mime,size,sha256,content,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',
               (identifier,plugin_id,release_id,name,kind,mime,len(raw),hashlib.sha256(raw).hexdigest(),raw,now()))
    return identifier


def metadata(row,admin=False):
    return {key:row[key] for key in ('id','release_id','name','kind','size','sha256')} | {'url':url_for('admin_asset' if admin else 'public_asset',asset_id=row['id'])}


def release_assets(release_id):
    return [metadata(row) for row in database().execute('SELECT id,release_id,name,kind,size,sha256 FROM assets WHERE release_id=? ORDER BY created_at,id',(release_id,))]


def register(app):
    def serve(row):
        response=send_file(io.BytesIO(row['content']),mimetype=row['mime'],download_name=row['name'],
            as_attachment=row['kind'] not in ('icon','screenshot'),etag=row['sha256'],max_age=0)
        # Recheck visibility on every download, including already cached images.
        response.headers['Cache-Control']='no-store'
        return response

    @app.get('/assets/<asset_id>')
    def public_asset(asset_id):
        row=database().execute("""SELECT a.* FROM assets a JOIN releases r ON r.id=a.release_id AND r.plugin_id=a.plugin_id
            JOIN plugins p ON p.id=a.plugin_id WHERE a.id=? AND p.active=1 AND r.status='published' """,(asset_id,)).fetchone()
        if row is None:abort(404)
        return serve(row)

    @app.get('/admin/assets/<asset_id>')
    @admin_required
    def admin_asset(asset_id):
        row=database().execute('SELECT * FROM assets WHERE id=?',(asset_id,)).fetchone()
        if row is None:abort(404)
        return serve(row)

    @app.post('/admin/plugins/<plugin_id>/assets')
    @admin_required
    def upload_asset(plugin_id):
        db=database()
        try:
            if set(request.files)!={'file'} or len(request.files.getlist('file'))!=1:abort(400)
            file=request.files['file'];raw=file.stream.read(MAX_FILE+1);kind=request.form.get('kind')
            db.execute('BEGIN IMMEDIATE')
            release=db.execute('SELECT * FROM releases WHERE id=? AND plugin_id=?',(request.form.get('release_id'),plugin_id)).fetchone()
            if release is None:abort(404)
            if kind=='package' and release['status']!='draft' and json.loads(release['manifest'])['type']=='local':
                abort(409,description='Opublikowana paczka lokalna jest niezmienna. Utwórz nową wersję.')
            mime=validate(raw,file.filename,kind,json.loads(release['manifest']))
            quota=db.execute('SELECT COUNT(*),COALESCE(SUM(size),0) FROM assets WHERE plugin_id=?',(plugin_id,)).fetchone()
            count=db.execute('SELECT COUNT(*) FROM assets WHERE release_id=?',(release['id'],)).fetchone()[0]
            if count>=20 or quota[1]+len(raw)>50*1024*1024:raise ValueError('Limit: 20 plików na wersję i 50 MB na aplikację.')
            insert(db,plugin_id,release['id'],file.filename,kind,mime,raw)
            audit('asset.upload',plugin_id,release['version']);db.commit();flash('Plik został dodany.','success')
        except ValueError as error:
            db.rollback();flash(str(error),'error')
        return redirect(url_for('admin_plugin',plugin_id=plugin_id))

    @app.post('/admin/plugins/<plugin_id>/assets/<asset_id>/delete')
    @admin_required
    def delete_asset(plugin_id,asset_id):
        row=database().execute('SELECT a.id,a.kind,r.status,r.manifest FROM assets a JOIN releases r ON r.id=a.release_id WHERE a.id=? AND a.plugin_id=?',(asset_id,plugin_id)).fetchone()
        if row is None:abort(404)
        if row['kind']=='package' and row['status']!='draft' and json.loads(row['manifest'])['type']=='local':
            abort(409,description='Opublikowana paczka lokalna jest niezmienna. Utwórz nową wersję.')
        database().execute('DELETE FROM assets WHERE id=? AND plugin_id=?',(asset_id,plugin_id))
        audit('asset.delete',plugin_id);database().commit();flash('Plik został usunięty.','success')
        return redirect(url_for('admin_plugin',plugin_id=plugin_id))
