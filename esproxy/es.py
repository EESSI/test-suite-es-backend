"""Elasticsearch client, one per app instance."""
import logging

from flask import current_app

logger = logging.getLogger(__name__)

EXTENSION_KEY = 'elasticsearch'


def _client_class(api_version):
    # The EESSI ES instance is v8, while the SURF one is v9, and each needs
    # the matching major version of the Python client
    if api_version == 'eessi':
        from elasticsearch8 import Elasticsearch
    else:
        from elasticsearch import Elasticsearch
    return Elasticsearch


def init_app(app):
    config = app.config
    logger.info('Connecting to %s, verify_certs is %s, index is %s',
                config['ES_URL'], config['ES_VERIFY_CERTS'], config['ES_INDEX'])

    # The client connects lazily, on the first query
    app.extensions[EXTENSION_KEY] = _client_class(config['ES_API_VERSION'])(
        config['ES_URL'],
        api_key=config['ES_API_KEY'],
        verify_certs=config['ES_VERIFY_CERTS'])


def get_client():
    return current_app.extensions[EXTENSION_KEY]
