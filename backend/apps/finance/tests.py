from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User


class Phase4FinanceFoundationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="finance.admin@example.com",
            password="AdminPass#2026",
            full_name="Finance Admin",
            role=User.Role.ADMIN,
            email_verified=True,
            totp_enabled=True,
        )
        self.parent = User.objects.create_user(
            email="finance.parent@example.com",
            password="ParentPass#2026",
            full_name="Finance Parent",
            role=User.Role.PARENT,
            email_verified=True,
        )

    def test_admin_can_open_finance_fee_structure_page(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("finance:fee_structure_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Fee Structures")

    def test_paynow_is_disabled_until_credentials_are_configured(self):
        self.client.force_login(self.parent)
        response = self.client.post(
            reverse("finance:paynow_initiate"),
            data={},
        )
        self.assertEqual(response.status_code, 503)
