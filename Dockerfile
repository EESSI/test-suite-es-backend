FROM python:3.14-slim

# Send logs straight to stdout and keep the image free of .pyc files
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    # Worker heartbeat files in memory instead of on the container's overlay filesystem
    GUNICORN_CMD_ARGS="--worker-tmp-dir /dev/shm"

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY esproxy/ esproxy/
COPY wsgi.py gunicorn.conf.py ./

# Gunicorn puts its control socket in $HOME/.gunicorn, so the user needs a home
RUN useradd --system --create-home esproxy
USER esproxy

EXPOSE 5151
CMD ["gunicorn", "wsgi:app"]
