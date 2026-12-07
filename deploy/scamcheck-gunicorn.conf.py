"""Low-concurrency demo: independent of the existing AIFriends service."""
bind = '127.0.0.1:8006'
workers = 1
worker_class = 'gthread'
threads = 4
timeout = 300
graceful_timeout = 45
keepalive = 5
accesslog = '-'
errorlog = '-'
capture_output = True
umask = 0o027
