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

case "$(printf '%s' "${SEED_DEMO_DATA:-false}" | tr '[:upper:]' '[:lower:]')" in
    1|true|yes|on)
        python - <<'PY'
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
django.setup()

from django.core.management import call_command
from apps.accounts.models import User
from apps.cms.models import CmsPage
from apps.students.models import Student

portal_emails = [
    "parent@hillsidejunior.ac.zw",
    "teacher@hillsidejunior.ac.zw",
    "admin@hillsidejunior.ac.zw",
    "headmistress@hillsidejunior.ac.zw",
]
missing_accounts = User.objects.filter(email__in=portal_emails).count() < len(portal_emails)
force_reset = os.environ.get("RESET_DEMO_PASSWORDS", "").strip().lower() in {"1", "true", "yes", "on"}

if missing_accounts or force_reset:
    print("[entrypoint] Seeding/syncing 4 portal role accounts & passwords (Phase 0)...")
    call_command("seed_phase0", reset_passwords=True)
else:
    call_command("seed_phase0")

if not CmsPage.objects.exists():
    print("[entrypoint] Seeding public website & CMS content (Phase 1)...")
    call_command("seed_phase1")

if not Student.objects.exists():
    print("[entrypoint] Seeding classes, students, attendance & reports (Phases 2 & 3)...")
    call_command("seed_phase2")
    call_command("seed_phase3")
PY
        ;;
esac

echo "[entrypoint] Collecting static files..."
python manage.py collectstatic --noinput

exec "$@"
