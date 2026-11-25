"""Configuration, read from environment variables."""
import os

ES_API_VERSIONS = ('eessi', 'surf')


def config_from_env(environ=os.environ):
    def optional(name):
        # Treat an empty value (e.g. "GIT_LINK_BASE=" in an env file) as unset
        return environ.get(name) or None

    return {
        'ES_API_KEY': environ.get('ES_API_KEY'),
        'ES_URL': environ.get('ES_URL'),
        'ES_VERIFY_CERTS': environ.get('ES_VERIFY_CERTS', '') == 'YES',
        'ES_INDEX': environ.get('ES_INDEX', 'eessi'),
        # 'eessi' (Elasticsearch 8) or 'surf' (Elasticsearch 9)
        'ES_API_VERSION': environ.get('ES_API_VERSION', 'eessi'),
        # Path the API is served under, e.g. "/" or "/reframe-api/"
        'PROXY_PREFIX': environ.get('PROXY_PREFIX', '/'),
        'GIT_LINK_BASE': optional('GIT_LINK_BASE'),
        'SRC_ROOT': optional('SRC_ROOT'),
        # Number of reverse proxies (e.g. the dashboard's nginx) in front of
        # this app whose X-Forwarded-For/-Proto headers can be trusted
        'TRUSTED_PROXIES': int(environ.get('TRUSTED_PROXIES', '0')),
        'LOG_LEVEL': environ.get('LOG_LEVEL', 'INFO').upper(),
        # Log every request to and response from Elasticsearch
        'DUMP_CLIENT_COMMUNICATION': environ.get('DUMP_CLIENT_COMMUNICATION', '') == 'YES',
    }


def validate_config(config):
    """Fail at startup rather than on the first request."""
    for name in ('ES_URL', 'ES_API_KEY'):
        if not config[name]:
            raise RuntimeError('%s must be set' % name)
    if config['ES_API_VERSION'] not in ES_API_VERSIONS:
        raise RuntimeError('ES_API_VERSION must be one of %s, got %r'
                           % (', '.join(ES_API_VERSIONS), config['ES_API_VERSION']))
