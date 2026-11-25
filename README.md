# Test suite ES backend

Backend for the test-suite dashboard. It is a small Flask app that
answers the dashboard's queries from the ReFrame results stored in
Elasticsearch. It works with the EESSI (Elasticsearch 8) and SURF
(Elasticsearch 9) instances. [api-description.md](api-description.md)
documents the endpoints and response formats.

## Configuration

All configuration is done through environment variables. Copy
[.env-example](.env-example) to `.env` and set at least `ES_URL` and
`ES_API_KEY`. The example file describes the other variables.

## Running

With Docker:

```sh
docker build -t test-suite-es-backend .
docker run --env-file .env -p 5151:5151 test-suite-es-backend
```

Without Docker, install the dependencies (Python 3.10 or newer) first:

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

./run_production .env   # Gunicorn, see gunicorn.conf.py
# or
./run_esproxy .env      # Flask development server
```

Both listen on port 5151 and log to stdout.

### Behind a reverse proxy

By default the API is served at the root path and clients connect to it
directly. When it runs behind a reverse proxy, for example the dashboard
frontend's nginx, which forwards `/reframe-api/` to the API:

- Keep `PROXY_PREFIX=/` if the proxy strips its path prefix, as the
  frontend's nginx does. Otherwise set it to the path the proxy forwards
  unchanged.
- Set `TRUSTED_PROXIES` to the number of proxies in front of the API, so
  the real client IP shows up in the logs. Leave it at `0` when clients
  connect directly, or they could fake their IP with an `X-Forwarded-For`
  header.

## Inspecting the index

To write the index mapping and settings to `mapping.<version>.json` and
`settings.<version>.json`:

```sh
flask --app esproxy dump-mapping
```
