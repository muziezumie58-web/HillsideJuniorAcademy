import io

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.accounts.models import User
from apps.cms.models import (
    CmsPage,
    ContactMessage,
    GalleryAlbum,
    HighSchoolInterest,
    NewsPost,
    PageBlock,
    SchoolEvent,
    TourBooking,
)
from apps.cms.utils import optimize_image_to_webp, parse_safe_video_embed, sanitize_plain_text


class Phase1PublicAndCmsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_phase0")
        call_command("seed_phase1")
        cls.parent = User.objects.create_user(
            email="verified.parent@hillsidejunior.ac.zw",
            password="ParentPass#2026",
            full_name="Verified Parent",
            role=User.Role.PARENT,
            email_verified=True,
        )
        cls.admin = User.objects.create_user(
            email="cms.admin@hillsidejunior.ac.zw",
            password="AdminPass#2026",
            full_name="CMS Admin",
            role=User.Role.ADMIN,
            email_verified=True,
            totp_enabled=True,
        )

    def test_all_public_routes_render_200(self):
        news = NewsPost.objects.first()
        ev = SchoolEvent.objects.first()
        public_album = GalleryAlbum.objects.filter(visibility=GalleryAlbum.Visibility.PUBLIC).first()
        routes = [
            "/",
            reverse("cms:about"),
            reverse("cms:about_story"),
            reverse("cms:about_headmistress"),
            reverse("cms:about_team"),
            reverse("cms:about_ethos"),
            reverse("cms:about_facilities"),
            reverse("cms:academics"),
            reverse("cms:high_school"),
            reverse("cms:admissions"),
            reverse("cms:news_list"),
            news.get_absolute_url(),
            reverse("cms:events_calendar"),
            f"{reverse('cms:events_calendar')}?view=calendar",
            reverse("cms:event_ics", kwargs={"slug": ev.slug}),
            reverse("cms:gallery_list"),
            public_album.get_absolute_url(),
            reverse("cms:downloads"),
            reverse("cms:contact"),
            reverse("cms:careers"),
            reverse("cms:testimonials"),
            reverse("cms:faqs"),
            reverse("cms:privacy_policy"),
            reverse("cms:terms_of_use"),
            reverse("cms:cookie_notice"),
            reverse("sitemap_xml"),
            reverse("robots_txt"),
        ]
        for url in routes:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Expected 200 for {url}, got {resp.status_code}")

    def test_public_pages_show_current_location_and_phone(self):
        for url in ("/", reverse("cms:contact"), reverse("cms:admissions")):
            response = self.client.get(url)
            self.assertContains(response, "Hillside area, Bulawayo, Zimbabwe")
            self.assertContains(response, "+263 78 230 9696")
        self.assertContains(self.client.get("/"), "• Location:")
        self.assertContains(self.client.get("/"), "• Phone:")

    def test_ics_calendar_export_format(self):
        ev = SchoolEvent.objects.first()
        resp = self.client.get(reverse("cms:event_ics", kwargs={"slug": ev.slug}))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/calendar", resp["Content-Type"])
        self.assertIn(b"BEGIN:VCALENDAR", resp.content)
        self.assertIn(ev.title.encode("utf-8"), resp.content)

    def test_parents_only_gallery_privacy_enforced(self):
        private_album = GalleryAlbum.objects.filter(visibility=GalleryAlbum.Visibility.PARENTS_ONLY).first()
        self.assertIsNotNone(private_album)

        list_resp = self.client.get(reverse("cms:gallery_list"))
        self.assertNotContains(list_resp, private_album.title)
        self.assertEqual(list_resp.context["private_count"], 1)

        detail_resp = self.client.get(private_album.get_absolute_url())
        self.assertEqual(detail_resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), detail_resp.url)

        self.client.force_login(self.parent)
        auth_detail_resp = self.client.get(private_album.get_absolute_url())
        self.assertEqual(auth_detail_resp.status_code, 200)
        self.assertContains(auth_detail_resp, private_album.title)

    def test_sanitization_and_video_embed_allowlist(self):
        cleaned = sanitize_plain_text("<script>alert(1)</script>Hello <b>Hillside</b> & Parents")
        self.assertEqual(cleaned, "Hello Hillside & Parents")

        block = PageBlock.objects.create(
            page=CmsPage.objects.get(slug="home"),
            heading="<script>xss()</script>Safe & Heading",
            body="<img src=x onerror=alert(1)>Safe body",
        )
        self.assertEqual(block.heading, "Safe & Heading")
        self.assertEqual(block.body, "Safe body")

        contact_resp = self.client.get(reverse("cms:contact"))
        self.assertContains(contact_resp, "Contact &amp; Directions")
        self.assertNotContains(contact_resp, "&amp;amp;")

        embed = parse_safe_video_embed("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(embed, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ")

        with self.assertRaises(ValidationError):
            parse_safe_video_embed("https://evil.example.com/embed.html")

    def test_webp_image_optimization(self):
        buf = io.BytesIO()
        Image.new("RGB", (1800, 1200), (240, 240, 240)).save(buf, format="PNG")
        uploaded = SimpleUploadedFile("campus-photo.png", buf.getvalue(), content_type="image/png")

        optimized = optimize_image_to_webp(uploaded, max_width=1280)
        self.assertTrue(optimized.name.endswith(".webp"))
        with Image.open(optimized) as out_img:
            self.assertEqual(out_img.format, "WEBP")
            self.assertLessEqual(out_img.width, 1280)

    def test_public_forms_and_honeypot(self):
        # Contact form valid
        resp = self.client.post(
            reverse("cms:contact"),
            {
                "sender_name": "Rudo Moyo",
                "sender_email": "rudo@example.co.zw",
                "sender_phone": "+263 77 200 1000",
                "subject": "Grade 2 Places",
                "message": "Are there places available for Term 2?",
                "website_url": "",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(ContactMessage.objects.filter(sender_email="rudo@example.co.zw").exists())

        # Honeypot rejects spam
        self.client.post(
            reverse("cms:contact"),
            {
                "sender_name": "Bot",
                "sender_email": "bot@spam.example",
                "subject": "Spam",
                "message": "Buy now",
                "website_url": "https://spam.example",
            },
        )
        self.assertFalse(ContactMessage.objects.filter(sender_email="bot@spam.example").exists())

        # High school waitlist valid
        hs_resp = self.client.post(
            reverse("cms:high_school"),
            {
                "parent_name": "Tariro Ndlovu",
                "email": "tariro@example.co.zw",
                "phone": "+263 77 300 4000",
                "child_name": "Kuda Ndlovu",
                "current_grade": "Grade 6",
                "target_form": "Form 1",
                "intended_year": 2028,
                "data_consent": "on",
                "website_url": "",
            },
        )
        self.assertEqual(hs_resp.status_code, 302)
        self.assertTrue(HighSchoolInterest.objects.filter(child_name="Kuda Ndlovu").exists())

        # Tour booking valid
        tour_resp = self.client.post(
            reverse("cms:admissions"),
            {
                "parent_name": "Farai Banda",
                "email": "farai@example.co.zw",
                "phone": "+263 71 555 0001",
                "child_name": "Anesu Banda",
                "target_grade": "Grade 1",
                "preferred_date": "2026-06-15",
                "preferred_time": "08:30",
                "notes": "Interested in music clubs",
                "website_url": "",
            },
        )
        self.assertEqual(tour_resp.status_code, 302)
        self.assertTrue(TourBooking.objects.filter(child_name="Anesu Banda").exists())

    def test_admin_cms_rbac_and_revision_restore(self):
        self.client.force_login(self.parent)
        parent_resp = self.client.get(reverse("cms:admin_cms_overview"))
        self.assertEqual(parent_resp.status_code, 403)

        self.client.force_login(self.admin)
        session = self.client.session
        session["totp_verified"] = True
        session.save()

        overview_resp = self.client.get(reverse("cms:admin_cms_overview"))
        self.assertEqual(overview_resp.status_code, 200)

        story_page = CmsPage.objects.get(slug="about-story")
        initial_title = story_page.title
        initial_rev = story_page.revisions.order_by("revision_number").first()

        edit_url = reverse("cms:admin_page_edit", kwargs={"public_id": story_page.public_id})
        self.client.post(
            edit_url,
            {
                "save_page": "1",
                "title": "Temporary Edited Title",
                "subtitle": "Temp subtitle",
                "meta_title": "Temp meta",
                "meta_description": "Temp desc",
                "status": CmsPage.Status.PUBLISHED,
            },
        )
        story_page.refresh_from_db()
        self.assertEqual(story_page.title, "Temporary Edited Title")

        restore_url = reverse(
            "cms:admin_page_restore_revision",
            kwargs={"public_id": story_page.public_id, "rev_id": initial_rev.public_id},
        )
        self.client.post(restore_url)
        story_page.refresh_from_db()
        self.assertEqual(story_page.title, initial_title)
