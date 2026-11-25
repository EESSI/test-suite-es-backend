"""Return every error as JSON instead of Flask's default HTML pages.

Body: {"status": <int>, "error": <reason phrase>, "message": <string>}
"""
import logging

import elastic_transport
from flask import jsonify
from werkzeug.exceptions import HTTPException, InternalServerError

logger = logging.getLogger(__name__)


def _error_response(status, error, message):
    response = jsonify(status=status, error=error, message=message)
    response.status_code = status
    return response


def handle_http_exception(e):
    # 4xx from validation (BadRequest), unknown URLs (NotFound), etc.
    return _error_response(e.code, e.name, e.description)


def handle_es_unavailable(e):
    # Connection refused, timeouts, TLS problems. Both ES client versions
    # raise elastic_transport errors, so this covers either one.
    logger.warning('Elasticsearch unavailable: %s', e)
    return _error_response(503, 'Service Unavailable', 'Elasticsearch is unavailable')


def handle_es_api_error(e):
    # Elasticsearch answered, but with an error (bad query, missing index, ...)
    logger.error('Elasticsearch returned an error: %s', e)
    return _error_response(502, 'Bad Gateway', 'Elasticsearch returned an error')


def handle_unexpected_error(e):
    logger.exception('Unhandled exception')
    return _error_response(500, InternalServerError.name, InternalServerError.description)


def init_app(app):
    app.register_error_handler(HTTPException, handle_http_exception)
    app.register_error_handler(elastic_transport.TransportError, handle_es_unavailable)
    app.register_error_handler(elastic_transport.ApiError, handle_es_api_error)
    app.register_error_handler(Exception, handle_unexpected_error)
