"""Container defaults for an HTTP service behind the Coolify TLS proxy."""
bind = '0.0.0.0:80'
workers = 2
threads = 4
worker_class = 'gthread'
preload_app = True
timeout = 30
accesslog = '-'
errorlog = '-'

# Docker/Coolify proxies reach the container through the private network.
# Recognize their TLS headers even when the Flask proxy-hop setting is zero.
forwarded_allow_ips = '127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16'
secure_scheme_headers = {'X-FORWARDED-PROTO': 'https'}
