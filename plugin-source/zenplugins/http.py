"""Bounded HTTPS for provider adapters. DNS is pinned to public addresses; no redirects."""
import http.client
import json
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit, urlencode
from .transport import PublicHTTPS


class ProviderFailure(Exception):
    def __init__(self,status=502):
        self.status=status
        super().__init__('Provider connection failed')


def external(method,url,*,headers=None,params=None,payload=None,form=None,raw_body=None,binary=False,plain=False):
    try:
        parts=urlsplit(url)
        valid=parts.scheme=='https' and parts.hostname and not parts.username and not parts.password and not parts.fragment and parts.port in (None,443)
    except ValueError:valid=False
    if not valid:
        raise ProviderFailure()
    path=parts.path or '/'
    query=parts.query
    if params:query += ('&' if query else '')+urlencode(params)
    if query:path+='?'+query
    body=raw_body
    request_headers={'Accept':'application/pdf' if binary else 'application/json','Accept-Encoding':'identity','User-Agent':'ZenCRM-Integrations/1'}
    request_headers.update(headers or {})
    if payload is not None:
        body=json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        request_headers['Content-Type']='application/json'
    if form is not None:
        body=urlencode(form).encode();request_headers['Content-Type']='application/x-www-form-urlencoded'
    if body is not None and len(body)>(11*1024*1024 if raw_body is not None else 1024*1024):raise ProviderFailure()
    conn=PublicHTTPS(parts.hostname,443,timeout=4,context=ssl.create_default_context())
    conn.request_deadline=time.monotonic()+12
    def interrupt():
        try:
            if conn.sock is not None:conn.sock.shutdown(socket.SHUT_RDWR)
        except OSError:pass
    timer=threading.Timer(12,interrupt);timer.daemon=True;timer.start()
    try:
        conn.request(method,path,body=body,headers=request_headers)
        response=conn.getresponse();status=response.status
        if not 200<=status<300:raise ProviderFailure(status)
        maximum=8*1024*1024 if binary else 2*1024*1024
        raw=bytearray()
        while True:
            if time.monotonic()>=conn.request_deadline:raise TimeoutError()
            chunk=response.read1(16384)
            if not chunk:break
            raw.extend(chunk)
            if len(raw)>maximum:raise ProviderFailure()
        if binary:
            if not raw.startswith(b'%PDF-'):raise ProviderFailure()
            return bytes(raw)
        if plain:return {'ok':True}
        if not raw:return {}
        value=json.loads(raw,parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if not isinstance(value,(dict,list)):raise ProviderFailure()
        return value
    except ProviderFailure:raise
    except (OSError,ValueError,TypeError,RecursionError,http.client.HTTPException):
        raise ProviderFailure(503) from None
    finally:
        timer.cancel();conn.close()
