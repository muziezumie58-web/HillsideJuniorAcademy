"""Automated security, role, 2FA, encryption, and registration tests."""

import io
import tempfile

import pyotp
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.signing import TimestampSigner
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.accounts.crypto import decrypt_value, encrypt_value
from apps.accounts.models import User
from apps.accounts.views import EMAIL_SIGNER_SALT
from apps.audit.models import AuditLog


class Phase0SecurityAndAuthTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.password = "StrongPass#2026"
        self.parent = User.objects.create_user(
            email="parent.test@hillsidejunior.ac.zw",
            full_name="Test Parent",
            phone="+263771112233",
            role=User.Role.PARENT,
            password=self.password,
            email_verified=True,
            email_verified_at=timezone.now(),
        )
        self.teacher = User.objects.create_user(
            email="teacher.test@hillsidejunior.ac.zw",
            full_name="Test Teacher",
            role=User.Role.TEACHER,
            password=self.password,
            email_verified=True,
            email_verified_at=timezone.now(),
        )
        self.admin_user = User.objects.create_user(
            email="admin.test@hillsidejunior.ac.zw",
            full_name="Test Admin",
            role=User.Role.ADMIN,
            password=self.password,
            email_verified=True,
            email_verified_at=timezone.now(),
        )
        self.headmistress = User.objects.create_user(
            email="head.test@hillsidejunior.ac.zw",
            full_name="Test Headmistress",
            role=User.Role.HEADMISTRESS,
            password=self.password,
            email_verified=True,
            email_verified_at=timezone.now(),
        )

    def test_admin_can_create_teacher_account_with_profile_picture(self):
        image_buffer = io.BytesIO()
        Image.new("RGB", (16, 16), color="navy").save(image_buffer, format="PNG")
        image_file = SimpleUploadedFile(
            "teacher.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )
        self.client.force_login(self.admin_user)

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("accounts:admin_teacher_create"),
                    {
                        "full_name": "New Teacher",
                        "email": "new.teacher@hillsidejunior.ac.zw",
                        "phone": "+263771234567",
                        "profile_picture": image_file,
                        "password1": "StrongTeacher#2026",
                        "password2": "StrongTeacher#2026",
                    },
                )

        self.assertEqual(response.status_code, 302)
        teacher = User.objects.get(email="new.teacher@hillsidejunior.ac.zw")
        self.assertEqual(teacher.role, User.Role.TEACHER)
        self.assertTrue(teacher.check_password("StrongTeacher#2026"))
        self.assertTrue(teacher.profile_picture.name.endswith(".png"))

    def test_role_groups_are_synced_automatically(self):
        self.assertTrue(self.parent.groups.filter(name="role_parent").exists())
        self.assertTrue(self.teacher.groups.filter(name="role_teacher").exists())
        self.assertTrue(self.admin_user.groups.filter(name="role_admin").exists())
        self.assertTrue(self.headmistress.groups.filter(name="role_headmistress").exists())

    def test_field_encryption_round_trip(self):
        secret = "JBSWY3DPEHPK3PXP"
        encrypted = encrypt_value(secret)
        self.assertNotEqual(encrypted, secret)
        self.assertEqual(decrypt_value(encrypted), secret)

    def test_parent_cannot_access_other_role_portals_or_audit_logs(self):
        self.client.force_login(self.parent)
        for url_name in [
            "school:teacher_dashboard",
            "school:admin_dashboard",
            "school:headmistress_dashboard",
            "audit:log_list",
        ]:
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 403, f"Expected 403 on {url_name}")
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.PERMISSION_DENIED).exists()
        )

    def test_mandatory_2fa_enforced_for_admin_and_headmistress(self):
        self.client.force_login(self.admin_user)
        resp = self.client.get(reverse("school:admin_dashboard"))
        self.assertRedirects(resp, reverse("accounts:two_factor_setup"))

        # Enable TOTP and verify session enforcement
        secret = pyotp.random_base32()
        self.admin_user.totp_secret = secret
        self.admin_user.totp_enabled = True
        self.admin_user.save()

        resp2 = self.client.get(reverse("school:admin_dashboard"))
        self.assertEqual(resp2.status_code, 302)
        self.assertIn(reverse("accounts:two_factor_verify"), resp2.url)

        # Complete TOTP verification
        code = pyotp.TOTP(secret).now()
        verify_resp = self.client.post(
            reverse("accounts:two_factor_verify"),
            {"code": code},
        )
        self.assertEqual(verify_resp.status_code, 302)

        ok_resp = self.client.get(reverse("school:admin_dashboard"))
        self.assertEqual(ok_resp.status_code, 200)

        # Admin cannot disable mandatory 2FA
        disable_resp = self.client.post(reverse("accounts:two_factor_disable"))
        self.assertEqual(disable_resp.status_code, 302)
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.totp_enabled)

    def test_parent_registration_and_email_verification_flow(self):
        resp = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Chipo Dube",
                "email": "chipo.dube@example.co.zw",
                "phone": "+263 77 999 8877",
                "password1": "ValidParent#2026",
                "password2": "ValidParent#2026",
                "data_consent_accepted": "on",
                "website_url": "",
            },
        )
        self.assertRedirects(resp, reverse("accounts:verify_email_sent"))
        new_user = User.objects.get(email="chipo.dube@example.co.zw")
        self.assertFalse(new_user.email_verified)
        self.assertTrue(new_user.data_consent_accepted)

        token = TimestampSigner(salt=EMAIL_SIGNER_SALT).sign(str(new_user.public_id))
        verify_resp = self.client.get(
            reverse("accounts:verify_email", kwargs={"token": token})
        )
        self.assertEqual(verify_resp.status_code, 200)
        new_user.refresh_from_db()
        self.assertTrue(new_user.email_verified)

    def test_staff_portal_extension_urls_and_security_headers(self):
        # Dedicated unlisted staff sign-in pages render cleanly (and /admin/ is NOT Django admin)
        resp_teacher = self.client.get(reverse("teacher_login"))
        self.assertEqual(resp_teacher.status_code, 200)
        self.assertContains(resp_teacher, "Teacher Portal Sign In")

        resp_admin = self.client.get(reverse("admin_login"))
        self.assertEqual(resp_admin.status_code, 200)
        self.assertContains(resp_admin, "School Office Admin Sign In")
        self.assertNotContains(resp_admin, "Django administration")

        resp_head = self.client.get(reverse("headmistress_login"))
        self.assertEqual(resp_head.status_code, 200)
        self.assertContains(resp_head, "Headmistress Portal Sign In")

        # Public home exposes Parent Login only — never buttons/links to /teacher/, /admin/, /headmistress/
        resp_home = self.client.get(reverse("public_home"))
        self.assertEqual(resp_home.status_code, 200)
        self.assertContains(resp_home, "Parent Login")
        self.assertNotContains(resp_home, 'href="/teacher/"')
        self.assertNotContains(resp_home, 'href="/admin/"')
        self.assertNotContains(resp_home, 'href="/headmistress/"')
        self.assertIn("Content-Security-Policy", resp_home.headers)
        self.assertEqual(resp_home.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("Referrer-Policy", resp_home.headers)

    def test_staff_and_parent_login_portal_isolation(self):
        # Staff user blocked from public Parent Login page
        resp_staff_on_parent = self.client.post(
            reverse("accounts:login"),
            {"email": self.teacher.email, "password": self.password},
        )
        self.assertEqual(resp_staff_on_parent.status_code, 200)
        self.assertContains(resp_staff_on_parent, "Parent &amp; Guardian accounts")
        self.assertFalse(resp_staff_on_parent.wsgi_request.user.is_authenticated)

        # Parent blocked from /teacher/ extension login
        resp_parent_on_teacher = self.client.post(
            reverse("teacher_login"),
            {"email": self.parent.email, "password": self.password},
        )
        self.assertEqual(resp_parent_on_teacher.status_code, 200)
        self.assertContains(resp_parent_on_teacher, "reserved for Teacher accounts")
        self.assertFalse(resp_parent_on_teacher.wsgi_request.user.is_authenticated)

        # Teacher succeeds on /teacher/ extension login
        resp_teacher_ok = self.client.post(
            reverse("teacher_login"),
            {"email": self.teacher.email, "password": self.password},
        )
        self.assertRedirects(
            resp_teacher_ok,
            reverse("accounts:dashboard_redirect"),
            target_status_code=302,
        )
        final_resp = self.client.get(reverse("school:teacher_dashboard"))
        self.assertEqual(final_resp.status_code, 200)

    @override_settings(DEBUG=True)
    def test_local_quick_login_uses_demo_accounts_and_marks_2fa_verified(self):
        demo_accounts = [
            ("parent", "parent@hillsidejunior.ac.zw", User.Role.PARENT),
            ("teacher", "teacher@hillsidejunior.ac.zw", User.Role.TEACHER),
            ("admin", "admin@hillsidejunior.ac.zw", User.Role.ADMIN),
            ("headmistress", "headmistress@hillsidejunior.ac.zw", User.Role.HEADMISTRESS),
        ]

        for portal_role, email, role in demo_accounts:
            with self.subTest(portal_role=portal_role):
                demo_user = User.objects.create_user(
                    email=email,
                    full_name=f"Demo {portal_role}",
                    role=role,
                    email_verified=True,
                )
                response = self.client.post(
                    reverse(
                        "accounts:development_quick_login",
                        kwargs={"portal_role": portal_role},
                    ),
                    HTTP_HOST="localhost",
                )

                self.assertEqual(response.status_code, 302)
                self.assertEqual(
                    self.client.session.get("_auth_user_id"),
                    str(demo_user.pk),
                )
                self.assertTrue(self.client.session.get("totp_verified"))
                self.assertEqual(
                    self.client.get(
                        reverse(demo_user.get_dashboard_url_name()),
                        HTTP_HOST="localhost",
                    ).status_code,
                    200,
                )
                self.client.post(reverse("accounts:logout"), HTTP_HOST="localhost")

    @override_settings(DEBUG=False)
    def test_quick_login_is_unavailable_outside_debug(self):
        response = self.client.post(
            reverse(
                "accounts:development_quick_login",
                kwargs={"portal_role": "teacher"},
            ),
            HTTP_HOST="localhost",
        )

        self.assertEqual(response.status_code, 404)

    @override_settings(
        PORTAL_BASE_DOMAIN="localhost",
        PORTAL_SUBDOMAINS_ENABLED=True,
        ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1", ".localhost"],
    )
    def test_staff_portal_login_uses_isolated_role_hosts_and_sessions(self):
        response = self.client.get(
            reverse("headmistress_login"),
            HTTP_HOST="127.0.0.1:5123",
        )
        self.assertEqual(
            response["Location"],
            "http://headmistress.localhost:5123/headmistress/",
        )

        portals = [
            (self.teacher, "teacher", "school:teacher_dashboard"),
            (self.admin_user, "admin", "school:admin_dashboard"),
            (self.headmistress, "headmistress", "school:headmistress_dashboard"),
        ]
        portal_clients = []
        session_cookies = []
        for user, role, dashboard_name in portals:
            secret = ""
            if user.requires_2fa:
                secret = pyotp.random_base32()
                user.totp_secret = secret
                user.totp_enabled = True
                user.save(update_fields=["totp_secret_encrypted", "totp_enabled"])

            client = Client()
            host = f"{role}.localhost:5123"
            login_response = client.post(
                reverse(f"{role}_login"),
                {"email": user.email, "password": self.password},
                HTTP_HOST=host,
            )
            self.assertEqual(login_response.status_code, 302)
            session_cookies.append(login_response.cookies["sessionid"])

            if user.requires_2fa:
                verify_response = client.post(
                    reverse("accounts:two_factor_verify"),
                    {"code": pyotp.TOTP(secret).now()},
                    HTTP_HOST=host,
                )
                self.assertEqual(verify_response.status_code, 302)

            dashboard_response = client.get(reverse(dashboard_name), HTTP_HOST=host)
            self.assertEqual(dashboard_response.status_code, 200)
            portal_clients.append((client, host, dashboard_name))

        self.assertEqual(len({cookie.value for cookie in session_cookies}), 3)
        self.assertTrue(all(not cookie["domain"] for cookie in session_cookies))
        for client, host, dashboard_name in portal_clients:
            self.assertEqual(
                client.get(reverse(dashboard_name), HTTP_HOST=host).status_code,
                200,
            )

    @override_settings(
        ENFORCE_MANDATORY_2FA=False,
        PORTAL_SUBDOMAINS_ENABLED=False,
    )
    def test_seeded_portal_credentials_login_without_mandatory_2fa(self):
        """All 4 seeded portal accounts sign directly into their dashboards when ENFORCE_MANDATORY_2FA=False."""
        call_command("seed_phase0", reset_passwords=True)

        seeded_portals = [
            ("accounts:login", "parent@hillsidejunior.ac.zw", "HillsideParent#2026", "school:parent_dashboard"),
            ("teacher_login", "teacher@hillsidejunior.ac.zw", "HillsideTeach#2026", "school:teacher_dashboard"),
            ("admin_login", "admin@hillsidejunior.ac.zw", "HillsideAdmin#2026", "school:admin_dashboard"),
            ("headmistress_login", "headmistress@hillsidejunior.ac.zw", "HillsideHead#2026", "school:headmistress_dashboard"),
        ]
        for login_url_name, email, password, dashboard_url_name in seeded_portals:
            portal_client = Client()
            resp = portal_client.post(
                reverse(login_url_name),
                {"email": email, "password": password},
                follow=True,
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.request["PATH_INFO"], reverse(dashboard_url_name))

