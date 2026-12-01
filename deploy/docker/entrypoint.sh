#!/bin/sh
set -eu

echo "[entrypoint] Waiting for PostgreSQL at ${DB_HOST:-db}:${DB_PORT:-5432}..."
python - <<'PY'
import os
import sys
import time
import psycopg

host = os.environ.get("DB_HOST", "db")
port = int(os.environ.get("DB_PORT", "5432"))
dbname = os.environ.get("DB_NAME", "hillside_academy")
user = os.environ.get("DB_USER", "hillside_user")
password = os.environ.get("DB_PASSWORD", "")

for attempt in range(1, 31):
    try:
        with psycopg.connect(
            host=host,
            port=port,
            dbname=dbname,
            user=user,
            password=password,
            connect_timeout=3,
        ):
            print("[entrypoint] PostgreSQL is ready.")
            sys.exit(0)
    except Exception as exc:
        print(f"[entrypoint] PostgreSQL unavailable (attempt {attempt}/30): {exc}")
        time.sleep(2)

print("[entrypoint] ERROR: Could not connect to PostgreSQL after 60 seconds.", file=sys.stderr)
sys.exit(1)
PY

echo "[entrypoint] Applying database migrations..."
python manage.py migrate --noinput

echo "[entrypoint] Collecting static files..."
python manage.py collectstatic --noinput

exec "$@"
