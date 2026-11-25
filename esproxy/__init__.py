"""Elasticsearch-backed API for the ReFrame test-suite dashboard."""
import logging
import sys

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from . import cli, errors, es
from .config import config_from_env, validate_config

# Shared with gunicorn.conf.py, so app and server logs look the same
LOG_FORMAT = '%(asctime)s [%(process)d] [%(levelname)s] %(name)s: %(message)s'


def configure_logging(level, dump_client_communication=False):
    # Does nothing when the root logger already has handlers, e.g. when Gunicorn
    # configured logging from gunicorn.conf.py
    logging.basicConfig(stream=sys.stdout, level=level, format=LOG_FORMAT)

    # elastic_transport logs every request at INFO, which is too noisy by default
    logging.getLogger('elastic_transport').setLevel(
        logging.DEBUG if dump_client_communication else logging.WARNING)


def create_app(test_config=None):
    """Create the app. test_config overrides settings read from the environment."""
    app = Flask(__name__)
    app.config.from_mapping(config_from_env())
    if test_config is not None:
        app.config.from_mapping(test_config)
    validate_config(app.config)

    configure_logging(app.config['LOG_LEVEL'], app.config['DUMP_CLIENT_COMMUNICATION'])

    es.init_app(app)
    errors.init_app(app)
    cli.init_app(app)

    from .routes import bp
    app.register_blueprint(bp, url_prefix='/' + app.config['PROXY_PREFIX'].strip('/'))

    # Behind a reverse proxy, take the client IP and scheme from its
    # X-Forwarded-* headers. This also fixes the IP in Gunicorn's access log.
    proxies = app.config['TRUSTED_PROXIES']
    if proxies > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies)

    return app
