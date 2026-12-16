"""Explicit catalog reads from an administrator-selected, public HTTPS store."""
import hashlib
import http.client
import ipaddress
import json
import re
import secrets
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit
from flask import abort
from ..extensions import db
from ..models.setting import Setting
from .manifest import IDENTIFIER, validate_manifest, text
from .transport import PublicHTTPS
from .bundled import BUNDLED
from .models import PluginApp

STORE_SETTING = 'plugin_store_url'


def normalize_store_url(value):
    if not isinstance(value,str) or len(value)>2048:
        raise ValueError('Podaj poprawny adres sklepu HTTPS.')
    value=value.strip()
    if not value:return ''
    try:
        parts=urlsplit(value)
        if parts.scheme!='https' or not parts.hostname or parts.username or parts.password or parts.port not in (None,443) or parts.path not in ('','/') or parts.query or parts.fragment or '%' in parts.netloc or re.search(r'[\s\\]',value) or parts.hostname.endswith('.'):
            raise ValueError
        host=parts.hostname.lower().encode('idna').decode('ascii')
        if host=='localhost' or host.endswith('.local'):raise ValueError
        try:ip=ipaddress.ip_address(host)
        except ValueError:ip=None
        if ip and (not ip.is_global or ip.is_multicast):raise ValueError
        return 'https://'+('['+host+']' if ':' in host else host)
    except (ValueError,UnicodeError):
        raise ValueError('Podaj główny adres sklepu HTTPS, bez ścieżki i parametrów.') from None


def store_config():
    raw=Setting.get_value(STORE_SETTING,'')
    if not raw:return {'url':'','revision':''}
    try:
        value=json.loads(raw)
        if not isinstance(value,dict) or set(value)!={'url','revision'} or not isinstance(value['revision'],str):raise ValueError
        return {'url':normalize_store_url(value['url']),'revision':value['revision']}
    except (ValueError,TypeError):
        abort(409,description='Odśwież i zapisz poprawny adres sklepu w ustawieniach.')


def save_store_config(payload):
    if set(payload)!={'url','revision'} or not isinstance(payload['revision'],str):abort(400)
    config=store_config()
    if payload['revision']!=config['revision']:abort(409,description='Ustawienia sklepu zmieniły się. Odśwież ustawienia i zapisz adres ponownie.')
    value={'url':normalize_store_url(payload['url']),'revision':secrets.token_urlsafe(24)}
    row=Setting.query.filter_by(key=STORE_SETTING).first()
    raw=json.dumps(value)
    if row:
        if not Setting.query.filter_by(id=row.id,value=row.value).update({'value':raw},synchronize_session=False):abort(409)
    else:db.session.add(Setting(key=STORE_SETTING,value=raw,category='plugins'))
    db.session.commit();db.session.expire_all()
    return value


def get_document(path, binary=False):
    config=store_config()
    if not config['url']:abort(409,description='Ustaw najpierw adres sklepu aplikacji.')
    host=urlsplit(config['url']).hostname
    conn=PublicHTTPS(host,443,timeout=4,context=ssl.create_default_context())
    conn.request_deadline=time.monotonic()+8
    def interrupt():
        try:
            if conn.sock is not None:conn.sock.shutdown(socket.SHUT_RDWR)
        except OSError:pass
    timer=threading.Timer(8,interrupt);timer.daemon=True;timer.start()
    try:
        # No CRM token, cookie or user information leaves this process.
        conn.request('GET',path,headers={'Accept':'application/zip' if binary else 'application/json','Accept-Encoding':'identity','User-Agent':'ZenCRM-PluginCatalog/1'})
        response=conn.getresponse()
        if response.status!=200 or response.getheader('Content-Type','').split(';')[0].strip().lower()!=('application/zip' if binary else 'application/json'):raise ValueError
        raw=bytearray()
        while True:
            if time.monotonic()>=conn.request_deadline:raise TimeoutError
            if conn.sock is not None:conn.sock.settimeout(min(4,max(.01,conn.request_deadline-time.monotonic())))
            chunk=response.read1(16384)
            if not chunk:break
            raw.extend(chunk)
            if len(raw)>(8*1024*1024 if binary else 1024*1024):raise ValueError
        if binary: return bytes(raw)
        def unique_pairs(pairs):
            result={}
            for key,value in pairs:
                if key in result:raise ValueError
                result[key]=value
            return result
        result=json.loads(raw,object_pairs_hook=unique_pairs)
        if not isinstance(result,dict):raise ValueError
        return result
    except (ValueError,TypeError,OSError,TimeoutError,RecursionError,http.client.HTTPException):
        abort(502,description='Nie udało się pobrać bezpiecznego katalogu sklepu. Sprawdź adres, HTTPS i dostępność serwera.')
    finally:
        timer.cancel();conn.close()


def candidate(value, config):
    if not isinstance(value,dict):raise ValueError('Nieprawidłowy wpis katalogu sklepu.')
    manifest=validate_manifest(value.get('manifest'))
    raw=json.dumps(manifest,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    digest=hashlib.sha256(raw.encode()).hexdigest()
    if value.get('id')!=manifest['id'] or value.get('version')!=manifest['version'] or value.get('sha256')!=digest:
        raise ValueError('Manifest sklepu nie zgadza się z sumą kontrolną.')
    package = None
    if manifest['type'] == 'local':
        assets = value.get('assets', [])
        if not isinstance(assets, list): raise ValueError('Nieprawidłowe paczki sklepu.')
        packages = [asset for asset in assets if isinstance(asset, dict) and asset.get('kind') == 'package']
        if len(packages) != 1: raise ValueError('Wersja lokalna musi mieć dokładnie jedną paczkę ZIP.')
        asset = packages[0]; url = asset.get('url', '')
        if (not isinstance(url, str) or not re.fullmatch(r'/assets/[a-f0-9]{32}', url) or
            not isinstance(asset.get('sha256'), str) or not re.fullmatch('[a-f0-9]{64}', asset['sha256']) or
            type(asset.get('size')) is not int or not 0 < asset['size'] <= 8*1024*1024):
            raise ValueError('Nieprawidłowy adres lub suma kontrolna paczki sklepu.')
        package = {'url': url, 'sha256': asset['sha256'], 'size': asset['size']}
    return {'id':manifest['id'],'manifest':manifest,'sha256':digest,'marketplace':True, 'package':package,
            'store_revision':config['revision'],'publisher':text(value.get('publisher'),120),
            'category':text(value.get('category'),60),'badge':'AP','bundled':False,
            'installed':False,'enabled':False,'available':False,'revision':0,'approved_scopes':[],
            'consented_scopes':[]}


def catalog_page(page):
    config=store_config();value=get_document('/api/v1/catalog?page='+str(page)+'&limit=20')
    if value.get('api_version')!=1 or type(value.get('page')) is not int or value['page']!=page or type(value.get('has_more')) is not bool or not isinstance(value.get('items'),list) or len(value['items'])>20:
        raise ValueError('Nieprawidłowa odpowiedź katalogu sklepu.')
    db.session.expire_all()
    if store_config()!=config:abort(409)
    apps=[];seen=set();incompatible=[]
    for index,item in enumerate(value['items'],1):
        identifier=item.get('id') if isinstance(item,dict) else None
        label=identifier if isinstance(identifier,str) and IDENTIFIER.fullmatch(identifier) else 'wpis-'+str(index)
        try:
            app=candidate(item,config)
        except ValueError as error:
            incompatible.append({'id':label,'error':str(error)})
            continue
        if app['id'] in seen:raise ValueError('Powtórzony identyfikator aplikacji w sklepie.')
        seen.add(app['id'])
        existing = db.session.get(PluginApp, app['id'])
        if app['id'] in BUNDLED: continue
        if existing:
            if app['manifest']['type'] != 'local' or existing.manifest == app['manifest']: continue
            app['existing'] = True; app['registered_revision'] = existing.revision
        apps.append(app)
    return {'apps':apps,'incompatible':incompatible,'page':page,'has_more':value['has_more'] and page<5,'url':config['url'],'revision':config['revision']}
