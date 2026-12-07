"""Small demo host: one process, bounded streaming request threads."""
bind = '127.0.0.1:8000'
workers = 1
worker_class = 'gthread'
threads = 4
timeout = 180
graceful_timeout = 30
keepalive = 5
accesslog = '-'
errorlog = '-'
capture_output = True
umask = 0o027
