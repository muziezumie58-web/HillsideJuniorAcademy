FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

# Create non-root runtime user
RUN groupadd --system --gid 10001 hillside \
    && useradd --system --uid 10001 --gid hillside --home-dir /app --shell /usr/sbin/nologin hillside

# Install pinned production Python dependencies
COPY backend/requirements /app/backend/requirements
RUN pip install -r /app/backend/requirements/prod.txt

# Copy frontend templates/static and Django backend
COPY --chown=hillside:hillside frontend /app/frontend
COPY --chown=hillside:hillside backend /app/backend
COPY deploy/docker/entrypoint.sh /entrypoint.sh

# Normalize line endings and ensure writable runtime directories exist
RUN sed -i 's/\r$//' /entrypoint.sh \
    && chmod 0755 /entrypoint.sh \
    && install -d -o hillside -g hillside -m 0755 /app/backend/staticfiles /app/backend/media \
    && install -d -o hillside -g hillside -m 0700 /app/backend/private_media

WORKDIR /app/backend
USER hillside

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120", "--access-logfile", "-", "--error-logfile", "-"]
