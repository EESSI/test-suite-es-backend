"""Gunicorn settings. Gunicorn loads this file from the working directory.

Start the production server with `gunicorn wsgi:app`. Any setting can also be
overridden on the command line or through GUNICORN_CMD_ARGS.
"""
import logging
import os

from esproxy import LOG_FORMAT

bind = os.environ.get('GUNICORN_BIND', '0.0.0.0:5151')
workers = int(os.environ.get('WEB_CONCURRENCY', '4'))
# The _params and _timeseries endpoints page through every matching document,
# which can take longer than Gunicorn's 30s default
timeout = int(os.environ.get('GUNICORN_TIMEOUT', '120'))

# Logging: Gunicorn's own logs, the access log and the app's logs all go to
# stdout in the same format
LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO').upper()
loglevel = LOG_LEVEL.lower()
accesslog = '-'

# Client, request line, status, response size, duration in microseconds, user agent
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(D)sus "%(a)s"'


class RenameGunicornLogger(logging.Filter):
    """Show the 'gunicorn.error' logger as 'gunicorn'.

    Gunicorn sends all its own messages (startup, workers, errors) to a logger
    named 'gunicorn.error', whatever their level. In our log format that makes
    every INFO line look like an error.
    """
    def filter(self, record):
        if record.name == 'gunicorn.error':
            record.name = 'gunicorn'
        return True


logconfig_dict = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'default': {'format': LOG_FORMAT},
    },
    'filters': {
        'rename_gunicorn': {'()': RenameGunicornLogger},
    },
    'handlers': {
        'stdout': {
            'class': 'logging.StreamHandler',
            'formatter': 'default',
            'stream': 'ext://sys.stdout',
            'filters': ['rename_gunicorn'],
        },
    },
    'root': {'level': LOG_LEVEL, 'handlers': ['stdout']},
    'loggers': {
        'gunicorn.error': {'level': LOG_LEVEL, 'handlers': ['stdout'], 'propagate': False},
        'gunicorn.access': {'level': 'INFO', 'handlers': ['stdout'], 'propagate': False},
    },
}
