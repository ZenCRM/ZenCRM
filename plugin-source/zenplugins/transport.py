"""Pinned, public HTTPS callbacks with bounded responses and no redirects."""
import hashlib
import hmac
import http.client
import ssl
import time
import socket
import threading
from urllib.parse import urlsplit
from .network import public_socket


class PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        deadline = getattr(self, 'request_deadline', time.monotonic() + 10)
        sock = public_socket(self.host, self.port, self.timeout, deadline=deadline)
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Plugin callback time budget exceeded')
            sock.settimeout(min(self.timeout, remaining))
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
            if time.monotonic() >= deadline:
                raise TimeoutError('Plugin callback time budget exceeded')
        except Exception:
            sock.close()
            raise
