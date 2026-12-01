from django.core import mail
from django.core.management import call_command
from django.core.signing import TimestampSigner
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.newsletter.models import NewsletterCampaign, NewsletterSubscriber
from apps.newsletter.views import NEWSLETTER_CONFIRM_SALT, NEWSLETTER_UNSUB_SALT


class NewsletterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_phase0")
        call_command("seed_phase1")
        cls.parent = User.objects.create_user(
            email="nl.parent@hillsidejunior.ac.zw",
            password="ParentPass#2026",
            full_name="NL Parent",
            role=User.Role.PARENT,
            email_verified=True,
        )
        cls.admin = User.objects.create_user(
            email="nl.admin@hillsidejunior.ac.zw",
            password="AdminPass#2026",
            full_name="NL Admin",
            role=User.Role.ADMIN,
            email_verified=True,
            totp_enabled=True,
        )

    def test_archive_renders_200(self):
        resp = self.client.get(reverse("newsletter:archive"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Term 1 Welcome")

    def test_double_opt_in_campaign_and_unsubscribe(self):
        mail.outbox.clear()
        sub_resp = self.client.post(
            reverse("newsletter:subscribe"),
            {
                "name": "Nyasha Chikoto",
                "email": "nyasha@example.co.zw",
                "whatsapp_number": "+263 77 111 2222",
                "consent_recorded": "on",
                "website_url": "",
            },
        )
        self.assertEqual(sub_resp.status_code, 302)
        sub = NewsletterSubscriber.objects.get(email="nyasha@example.co.zw")
        self.assertEqual(sub.status, NewsletterSubscriber.Status.PENDING)
        self.assertTrue(sub.consent_recorded)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/newsletter/confirm/", mail.outbox[0].body)

        token = TimestampSigner(salt=NEWSLETTER_CONFIRM_SALT).sign(str(sub.public_id))
        conf_resp = self.client.get(reverse("newsletter:confirm", kwargs={"token": token}))
        self.assertEqual(conf_resp.status_code, 200)
        sub.refresh_from_db()
        self.assertEqual(sub.status, NewsletterSubscriber.Status.CONFIRMED)

        # Admin sends campaign
        self.client.force_login(self.admin)
        session = self.client.session
        session["totp_verified"] = True
        session.save()

        mail.outbox.clear()
        camp_resp = self.client.post(
            reverse("newsletter:admin_manage"),
            {
                "send_campaign": "1",
                "campaign-subject": "Term 2 Mid-Term Dates",
                "campaign-audience": NewsletterCampaign.Audience.SUBSCRIBERS,
                "campaign-body": "Dear families, please note our mid-term break starts Friday.",
            },
        )
        self.assertEqual(camp_resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/newsletter/unsubscribe/", mail.outbox[0].body)

        # Unsubscribe link works
        unsub_token = TimestampSigner(salt=NEWSLETTER_UNSUB_SALT).sign(str(sub.public_id))
        unsub_resp = self.client.get(reverse("newsletter:unsubscribe", kwargs={"token": unsub_token}))
        self.assertEqual(unsub_resp.status_code, 200)
        sub.refresh_from_db()
        self.assertEqual(sub.status, NewsletterSubscriber.Status.UNSUBSCRIBED)

    def test_newsletter_admin_rbac(self):
        self.client.force_login(self.parent)
        resp = self.client.get(reverse("newsletter:admin_manage"))
        self.assertEqual(resp.status_code, 403)
