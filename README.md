# Hillside Junior Academy — School Website & Management System

A school website, content management system, parent/teacher/admin/headmistress portals, academic reporting, finance (USD & ZiG + Paynow Zimbabwe), admissions, and payroll platform configured for **Hillside Junior Academy**, architected to scale across multiple campuses and school levels.

---

## Project Structure

```text
/frontend
    /templates      # Base layout, public pages, role portals, PDF & email templates
    /static
        /css        # Mobile-first CSS using --white, --grey-*, --black design tokens
        /js         # Lightweight vanilla JavaScript (no heavy frameworks)
        /images     # Hillside logo (logo bg.png), official stamp, campus imagery
        /fonts      # Optional self-hosted webfont fallbacks
/backend
    /config         # Django settings split into base.py, dev.py, prod.py, urls.py, wsgi.py
    /apps
        /accounts       # Custom User (UUID public_id), roles, 2FA (TOTP), email verification
        /school         # SchoolProfile singleton, AcademicYear, Term, GradeLevel, Subject, GradingScale
        /students       # Student records, guardians, admissions conversion
        /academics      # Assessments, marks, comments, report card PDFs
        /attendance     # Daily class attendance register
        /finance        # USD/ZiG fee structures, invoices, receipts, Paynow integration
        /staff          # Staff records, configurable payroll & payslip PDFs
        /cms            # Public pages, news, events, gallery, downloads, vacancies
        /newsletter     # Newsletter PDF archive, double opt-in subscribers, consent records
        /notifications  # Email & SMS/WhatsApp dispatch hooks
        /audit          # Append-only AuditLog with before/after JSON diffs & IP capture
    /requirements   # Pinned base.txt, dev.txt, prod.txt
    manage.py
    .env.example
```

---

## Running Locally

1. **Create & activate Python virtual environment**
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements/dev.txt
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env and set DJANGO_SECRET_KEY and FIELD_ENCRYPTION_KEY
   ```

3. **Run database migrations & seed demo data**
   ```bash
   python manage.py migrate
   python manage.py seed_phase0
   python manage.py seed_phase1
   python manage.py seed_phase2
   python manage.py seed_phase3
   ```
   These idempotent development-only commands create sample public pages, role accounts,
   classes, students, attendance, marks, and report cards for portal demonstrations.

4. **Start the development server**
   ```bash
   python manage.py runserver 0.0.0.0:3000
   ```
   Open `http://localhost:3000` in your browser.

   Staff portals use separate host-only browser sessions. Open each staff portal in
   its own tab at `http://teacher.localhost:3000/teacher/`,
   `http://admin.localhost:3000/admin/`, or
   `http://headmistress.localhost:3000/headmistress/`; the `*.localhost` names resolve
   to this computer and keep each role signed in independently.

---

## Security & Data Protection Architecture

Hillside Junior Academy stores children's personal records, medical notes, academic history, and staff payroll data. The system enforces defence-in-depth controls aligned with **Zimbabwe's Cyber and Data Protection Act [Chapter 12:07]**:

- **Role-Based & Object-Level Access Control**: Roles (`admin`, `headmistress`, `teacher`, `parent`) map to Django Groups and strict object-level ownership checks on every view and file download. Public-facing references use UUIDs (`public_id`) to prevent IDOR.
- **Mandatory Two-Factor Authentication (TOTP)**: `Admin`, `Headmistress`, and superuser accounts cannot access any portal until TOTP 2FA is configured and verified. Teachers and Parents may optionally enable 2FA.
- **Brute-Force Protection & Session Hygiene**: `django-axes` enforces login rate limiting and temporary lockouts. Sessions expire after 30 minutes of inactivity and on browser close.
- **Independent Staff Portal Sessions**: Teacher, Admin, and Headmistress portals use separate subdomains and host-only session cookies, allowing all three roles to stay signed in in one browser profile. Development enables this by default. To enable it in production, set `HILLSIDE_PORTAL_SUBDOMAINS_ENABLED=true`, provide DNS records and TLS coverage for `teacher`, `admin`, and `headmistress` subdomains, and set `HILLSIDE_PORTAL_BASE_DOMAIN` if the base domain differs from `SITE_BASE_URL`.
- **Append-Only Audit Trail**: Sensitive actions (logins, failed logins, mark changes, payments, student updates, payroll, permission changes) are recorded in `audit.AuditLog` with actor, role, IP address, timestamp, and before/after values. Model-level guards block updates or deletions.
- **Encrypted Sensitive Fields & Private Storage**: Medical notes and staff bank details use Fernet symmetric encryption (`FIELD_ENCRYPTION_KEY`). Sensitive uploads (birth certificates, payslips, report cards) are stored in `private_media/` outside public web roots and served only through permission-checked views.
- **Production Hardening (`config.settings.prod`)**: Enforces `DEBUG=False`, `SECURE_SSL_REDIRECT`, HSTS (`1 year`), `HttpOnly` + `Secure` + `SameSite=Lax` cookies, strict `Content-Security-Policy`, `X-Frame-Options: DENY`, `nosniff`, and non-default owner admin path (`ADMIN_URL_PATH`).

### Breach Response & Data Rights Notes
- **Data Subject Requests**: Parents and staff may request data export or deletion via the school office, subject to statutory educational and tax retention obligations.
- **Incident Response**: In the event of a suspected breach: (1) revoke active sessions (`clearsessions`) and rotate `DJANGO_SECRET_KEY` / API credentials, (2) preserve `AuditLog` and server access logs, (3) notify school leadership (Headmistress & Board) and affected parents, and (4) report to POTRAZ within statutory timelines.

---

## Production Deployment Overview

Production deployment targets **Ubuntu LTS + PostgreSQL + Gunicorn + Nginx + Let's Encrypt TLS + Cloudflare**. Phase 7 provides server templates and an operator runbook; encrypted backup and restore must be configured and restore-tested before launch.

## Phase 5 — Staff Records & Payroll

The admin portal provides staff employment records and monthly payroll runs in USD or ZiG. Payroll is prepared as a draft, reviewed and approved, then marked paid. Each payslip snapshots the employee's base salary and records allowances, deductions, gross pay, and net pay. Staff can download their own approved payslips from their portal; only admins can view the full payroll.

Bank account numbers on staff records are encrypted with `FIELD_ENCRYPTION_KEY`. They are not shown in staff-directory pages or payslips. This phase records payroll totals and payment status; it does not initiate bank transfers or calculate statutory tax deductions. Administrators must enter and verify deductions before approval.

## Phase 6 — Notifications & Integrations

The admin portal sends email through Django's configured email backend and can send SMS or WhatsApp messages through optional JSON API endpoints. Configure `SMS_API_URL` and `SMS_API_KEY`, or `WHATSAPP_API_URL` and `WHATSAPP_API_TOKEN`, in `backend/.env`; provider URLs must use HTTPS. The request timeout defaults to 10 seconds and can be changed with `NOTIFICATIONS_REQUEST_TIMEOUT`.

The SMS and WhatsApp adapter sends a JSON `POST` with `to`, `message`, `subject`, and `notification_id`; SMS uses an `X-API-Key` header and WhatsApp uses `Authorization: Bearer`. A successful 2xx response marks the notification sent; an optional JSON `message_id` or `id` is retained. Failed or skipped deliveries can be retried from notification history. Missing provider configuration is reported as skipped, not sent. Bulk parent delivery includes only active, email-verified accounts with a contact address for the selected channel.

## Phase 7 — Production Deployment

The deployment templates target Ubuntu LTS, PostgreSQL, Gunicorn, Nginx, and Let's Encrypt. Replace `example.com` and `/srv/hillside-academy` in the templates with the real domain and install path. Never put production credentials in the repository or send them in chat.

### 1. Prepare the server

- Point the domain's `A`/`AAAA` records at the server. Open inbound ports 80 and 443; keep PostgreSQL (5432) private.
- Install Python 3, Git, venv/build tools, PostgreSQL, Nginx, Certbot, and GPG. For example: `sudo apt update && sudo apt install python3 git python3-venv python3-dev build-essential libpq-dev postgresql nginx certbot gnupg`.
- Create a dedicated non-root `hillside` service user and a PostgreSQL database/user with access only to this application's database. On a local PostgreSQL server, `sudo -u postgres createuser --pwprompt hillside_user` and `sudo -u postgres createdb --owner=hillside_user hillside_academy` are a starting point. Use a unique database password and keep port 5432 firewalled from the public Internet.
- Check out the application at `/srv/hillside-academy`. Create writable `backend/media` and `backend/private_media` directories owned by the service user and Nginx's group. Create a virtual environment and install production dependencies:
  ```bash
  sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin hillside
  sudo -u hillside git clone <REPOSITORY_URL> /srv/hillside-academy
  sudo chown -R hillside:www-data /srv/hillside-academy
  sudo find /srv/hillside-academy -type d -exec chmod 2750 {} +
  cd /srv/hillside-academy/backend
  sudo -u hillside python3 -m venv .venv
  sudo -u hillside .venv/bin/pip install -r requirements/prod.txt
  sudo install -d -o hillside -g www-data -m 2770 media private_media
  ```
- Copy [deploy/hillside-academy.env.example](./deploy/hillside-academy.env.example) to `/etc/hillside-academy.env`, then set ownership to `root:hillside` and mode `0640`. Quote values containing spaces or shell-special characters. Set the real domain, a randomly generated `DJANGO_SECRET_KEY` (at least 50 characters), a valid `FIELD_ENCRYPTION_KEY`, production PostgreSQL credentials, SMTP credentials, and provider credentials. Generate keys on a trusted machine with Django's `get_random_secret_key()` and `cryptography.fernet.Fernet.generate_key()`; back them up securely. Do not copy real values into this repository.
- Configure a real SMTP relay in `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL`. Production settings now fail fast if SMTP, HTTPS `SITE_BASE_URL`, PostgreSQL, or valid encryption keys are missing.
- Apply migrations and collect static files with the production environment loaded:
  ```bash
  sudo -u hillside bash -c 'set -a; . /etc/hillside-academy.env; set +a; cd /srv/hillside-academy/backend; .venv/bin/python manage.py migrate'
  sudo -u hillside bash -c 'set -a; . /etc/hillside-academy.env; set +a; cd /srv/hillside-academy/backend; .venv/bin/python manage.py collectstatic --noinput'
  sudo -u hillside bash -c 'set -a; . /etc/hillside-academy.env; set +a; cd /srv/hillside-academy/backend; .venv/bin/python manage.py check --deploy'
  ```
- Install [deploy/systemd/hillside-academy.service](./deploy/systemd/hillside-academy.service) as `/etc/systemd/system/hillside-academy.service`, run `sudo systemctl daemon-reload`, then `sudo systemctl enable --now hillside-academy`. Check `systemctl status hillside-academy` and `journalctl -u hillside-academy`.

### 2. Configure Nginx and TLS

- Use [deploy/nginx/hillside-academy-http.conf.example](./deploy/nginx/hillside-academy-http.conf.example) for the initial ACME challenge, enable the site, and verify `nginx -t`.
- Create `/var/www/certbot` with read access for Nginx, enable the HTTP example, then issue the certificate with Certbot's webroot plugin, for example: `sudo certbot certonly --webroot -w /var/www/certbot -d example.com -d www.example.com`.
- Install [deploy/nginx/hillside-academy-https.conf.example](./deploy/nginx/hillside-academy-https.conf.example), replace the sample domain and certificate paths, then run `nginx -t` and reload Nginx. Use Cloudflare SSL/TLS mode **Full (strict)**, not Flexible.
- If enabling independent `teacher`, `admin`, and `headmistress` subdomain sessions, set `HILLSIDE_PORTAL_SUBDOMAINS_ENABLED=true`, configure `HILLSIDE_PORTAL_BASE_DOMAIN`, add DNS records, and include all three names in the Nginx `server_name` and TLS certificate. Otherwise leave the feature disabled.
- Keep the Nginx deny rules for `/media/admission_documents/` and `/media/fee_receipts/`. These uploads contain sensitive admission/payment documents and must never be exposed as ordinary public media.

### 3. Configure each external service

- **Email:** verify SMTP delivery, email verification, password reset, and sender-domain SPF/DKIM/DMARC records.
- **SMS:** set `SMS_API_URL` and `SMS_API_KEY`. The vendor endpoint must accept the documented JSON payload and `X-API-Key` header.
- **WhatsApp:** set `WHATSAPP_API_URL` and `WHATSAPP_API_TOKEN`. The vendor endpoint must accept the documented JSON payload and bearer token. A Meta/Twilio account alone is not enough unless an adapter matching that vendor's API is configured.
- **Paynow:** configure live `PAYNOW_INTEGRATION_ID`, `PAYNOW_INTEGRATION_KEY`, `PAYNOW_RESULT_URL`, and `PAYNOW_RETURN_URL`; use the public HTTPS callback URLs and verify a payment end-to-end before launch.
- Test each provider with a controlled recipient first. Empty provider settings intentionally result in skipped SMS/WhatsApp notifications; never treat a skipped result as delivered.

### 4. Launch and operate safely

- Create the first production administrator with `python manage.py createsuperuser`, sign in, and complete mandatory 2FA. Do not run `seed_phase0`, `seed_phase1`, `seed_phase2`, or `seed_phase3` in production: these commands create demo accounts and sample school data.
- Verify `https://example.com/health/`, static assets, portal sign-in/2FA, password-reset email, one notification per enabled channel, and a Paynow test transaction.
- Back up PostgreSQL and uploaded media daily, encrypt backups, store them off-server, and regularly test a full restore. Keep recoverable backups of both production encryption keys separately; losing `FIELD_ENCRYPTION_KEY` makes encrypted fields unreadable.
- For each release: take a backup, deploy the code, install updated production requirements, run migrations and `collectstatic`, restart the systemd service, then verify the health check and logs. Monitor disk space, TLS renewal, SMTP/provider failures, and database backups.

**Pre-launch privacy check:** Admission documents and payment proofs must remain blocked from public Nginx media serving. Before storing real documents, confirm the application has permission-checked staff download paths and a tested private-file backup/restore procedure; do not remove the Nginx deny rules to work around missing downloads.
