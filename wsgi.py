"""WSGI entry point for production, e.g. `gunicorn wsgi:app`."""
from esproxy import create_app

app = create_app()
