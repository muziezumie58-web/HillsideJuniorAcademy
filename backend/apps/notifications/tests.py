import json
from urllib.error import HTTPError
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User

from .models import Notification
from .services import send_notification


class Phase6NotificationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="notifications.admin@example.com",
            password="AdminPass#2026",
            full_name="Notifications Admin",
            role=User.Role.ADMIN,
            email_verified=True,
            totp_enabled=True,
        )
        self.parent = User.objects.create_user(
            email="notifications.parent@example.com",
            password="ParentPass#2026",
            full_name="Notifications Parent",
            role=User.Role.PARENT,
            email_verified=True,
            phone="+263771234567",
        )

    def login_admin(self):
        self.client.force_login(self.admin)
        session = self.client.session
        session["totp_verified"] = True
        session.save()

    def test_admin_can_open_notification_history(self):
        self.login_admin()
        response = self.client.get(reverse("notifications:list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Notifications")

    def test_notification_history_uses_staff_login_and_requires_2fa(self):
        login_response = self.client.get(reverse("notifications:list"))
        self.assertEqual(login_response.status_code, 302)
        self.assertIn(reverse("admin_login"), login_response.url)

        self.client.force_login(self.admin)
        response = self.client.get(reverse("notifications:list"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:two_factor_verify')}?next={reverse('notifications:list')}",
            fetch_redirect_response=False,
        )

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_custom_email_notification_is_sent_in_the_test_backend(self):
        self.login_admin()
        response = self.client.post(
            reverse("notifications:compose"),
            {
                "channel": "email",
                "audience": "custom",
                "recipient_email": "parent@example.com",
                "recipient_phone": "",
                "subject": "School update",
                "message": "Please review the latest notice.",
            },
        )
        self.assertEqual(response.status_code, 302)
        notification = Notification.objects.get(
            recipient_email="parent@example.com",
            channel=Notification.Channel.EMAIL,
        )
        self.assertEqual(notification.status, Notification.Status.SENT)

    @override_settings(SMS_API_URL="https://sms.example.test/send", SMS_API_KEY="test-key")
    @patch("apps.notifications.services.urlopen")
    def test_sms_delivery_uses_configured_api_and_records_provider_id(self, mock_urlopen):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"message_id":"sms-123"}'
        mock_urlopen.return_value = response
        notification = Notification.objects.create(
            recipient=self.parent,
            recipient_phone="077 123 4567",
            channel=Notification.Channel.SMS,
            message="A school notice",
        )

        result = send_notification(notification)

        self.assertEqual(result.status, Notification.Status.SENT)
        self.assertEqual(result.provider, "sms_api")
        self.assertEqual(result.provider_message_id, "sms-123")
        request = mock_urlopen.call_args.args[0]
        self.assertEqual(request.get_header("X-api-key"), "test-key")
        self.assertEqual(
            json.loads(request.data),
            {
                "to": "+263771234567",
                "message": "A school notice",
                "subject": "",
                "notification_id": str(notification.public_id),
            },
        )

    @override_settings(WHATSAPP_API_URL="https://whatsapp.example.test/send", WHATSAPP_API_TOKEN="test-token")
    @patch("apps.notifications.services.urlopen")
    def test_whatsapp_delivery_uses_bearer_authentication(self, mock_urlopen):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b""
        mock_urlopen.return_value = response
        notification = Notification.objects.create(
            recipient=self.parent,
            recipient_phone=self.parent.phone,
            channel=Notification.Channel.WHATSAPP,
            message="A school notice",
        )

        result = send_notification(notification)

        self.assertEqual(result.status, Notification.Status.SENT)
        self.assertEqual(result.provider, "whatsapp_api")
        request = mock_urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")

    @override_settings(SMS_API_URL="https://sms.example.test/send", SMS_API_KEY="test-key")
    @patch("apps.notifications.services.urlopen")
    def test_bulk_sms_targets_only_verified_parents_with_phone(self, mock_urlopen):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b"{}"
        mock_urlopen.return_value = response
        User.objects.create_user(
            email="no-phone@example.com",
            password="ParentPass#2026",
            full_name="Parent Without Phone",
            role=User.Role.PARENT,
            email_verified=True,
        )
        self.login_admin()

        result = self.client.post(
            reverse("notifications:compose"),
            {
                "channel": "sms",
                "audience": "parents",
                "recipient_email": "",
                "recipient_phone": "",
                "subject": "School update",
                "message": "Please review the latest notice.",
            },
        )

        self.assertEqual(result.status_code, 302)
        notifications = Notification.objects.filter(
            channel=Notification.Channel.SMS
        )
        self.assertEqual(notifications.count(), 1)
        self.assertEqual(notifications.get().recipient, self.parent)
        self.assertEqual(notifications.get().status, Notification.Status.SENT)

    @override_settings(SMS_API_URL="", SMS_API_KEY="")
    def test_unconfigured_sms_is_skipped_with_reason(self):
        notification = Notification.objects.create(
            recipient=self.parent,
            recipient_phone=self.parent.phone,
            channel=Notification.Channel.SMS,
            message="A school notice",
        )

        result = send_notification(notification)

        self.assertEqual(result.status, Notification.Status.SKIPPED)
        self.assertIn("provider URL and credential are required", result.error_message)
        self.assertEqual(result.attempts, 1)

    @override_settings(SMS_API_URL="https://sms.example.test/send", SMS_API_KEY="test-key")
    @patch(
        "apps.notifications.services.urlopen",
        side_effect=HTTPError("https://sms.example.test/send", 503, "Unavailable", {}, None),
    )
    def test_provider_http_error_is_recorded_as_failed(self, mock_urlopen):
        notification = Notification.objects.create(
            recipient=self.parent,
            recipient_phone=self.parent.phone,
            channel=Notification.Channel.SMS,
            message="A school notice",
        )

        result = send_notification(notification)

        self.assertEqual(result.status, Notification.Status.FAILED)
        self.assertIn("HTTP 503", result.error_message)
        mock_urlopen.assert_called_once()

    def test_retry_requires_post(self):
        self.login_admin()
        notification = Notification.objects.create(
            recipient=self.parent,
            recipient_email=self.parent.email,
            channel=Notification.Channel.EMAIL,
            message="A failed notice",
            status=Notification.Status.FAILED,
        )

        response = self.client.get(
            reverse("notifications:retry", args=[notification.pk])
        )

        self.assertEqual(response.status_code, 405)
