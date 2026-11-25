"""Flask CLI commands, run as `flask --app esproxy <command>`."""
import json

import click
from flask import current_app
from flask.cli import with_appcontext

from .es import get_client


def write_json(filename, data):
    with open(filename, 'wt') as f:
        json.dump(data, f)
    click.echo('Wrote %s' % filename)


@click.command('dump-mapping')
@with_appcontext
def dump_mapping_command():
    """Write the index mapping and settings to JSON files in the current directory."""
    client = get_client()
    index = current_app.config['ES_INDEX']
    api_version = current_app.config['ES_API_VERSION']

    click.echo(json.dumps(client.info().body, indent=2))

    mapping = client.indices.get_mapping(index=index).body
    write_json('mapping.%s.json' % api_version, mapping)

    settings = client.indices.get_settings(index=index).body
    write_json('settings.%s.json' % api_version, settings)


def init_app(app):
    app.cli.add_command(dump_mapping_command)
