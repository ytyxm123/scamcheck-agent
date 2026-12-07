"""Bounded single-process demo service; Docker forwards the private port."""
import os

bind = '0.0.0.0:8000'
workers = 1
worker_class = 'gthread'
threads = int(os.getenv('GUNICORN_THREADS', '4'))
timeout = 180
graceful_timeout = 30
keepalive = 5
accesslog = '-'
errorlog = '-'
capture_output = True
umask = 0o027
