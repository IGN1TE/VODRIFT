FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/vodrift
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd -u 10001 -m vodrift
COPY --chown=vodrift:vodrift . /srv/vodrift/backend
USER vodrift
CMD ["sh","-c","exec gunicorn --workers 1 --threads 4 --timeout 90 --bind 0.0.0.0:${PORT:-8000} 'backend.http_api:create_app()'"]
