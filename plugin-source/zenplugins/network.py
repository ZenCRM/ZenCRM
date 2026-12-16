"""TLS mail transports pinned to verified public DNS addresses."""
import ipaddress
import socket
import time

TRANSITION_NETWORKS = tuple(ipaddress.ip_network(network) for network in
                            ('64:ff9b::/96', '64:ff9b:1::/48', '2002::/16', '2001::/32'))


def public_socket(host, port, timeout, deadline=None):
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses:
        raise ValueError('Nie znaleziono serwera HTTPS')
    for _, _, _, _, address in addresses:
        ip = ipaddress.ip_address(address[0].split('%')[0])
        ip = getattr(ip, 'ipv4_mapped', None) or ip
        if not ip.is_global or ip.is_multicast or (ip.version == 6 and any(ip in network for network in TRANSITION_NETWORKS)):
            raise ValueError('Serwer HTTPS musi mieć publiczny adres IP')
    # Connect to the already validated numeric address, without resolving DNS again.
    last_error = None
    for family, kind, protocol, _, address in addresses[:4]:
        remaining = deadline - time.monotonic() if deadline is not None else timeout
        if remaining <= 0:
            raise TimeoutError('Mailbox synchronization time budget exceeded')
        sock = socket.socket(family, kind, protocol)
        sock.settimeout(min(timeout, remaining))
        try:
            sock.connect(address)
            return sock
        except OSError as error:
            last_error = error
            sock.close()
    raise last_error
