"""
Idempotent Phase 1 seed command for Hillside Junior Academy public website & CMS.

Seeds editable CMS pages, blocks, initial revisions, team profiles, facilities,
news posts, events, public & parents-only gallery albums, downloadable PDFs,
testimonials, FAQs, vacancies, and newsletter archive issues.
"""

from datetime import date, timedelta

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.cms.models import (
    CmsPage,
    DownloadDocument,
    FAQItem,
    Facility,
    GalleryAlbum,
    GalleryPhoto,
    JobVacancy,
    NewsPost,
    PageBlock,
    SchoolEvent,
    StaffProfilePublic,
    Testimonial,
)
from apps.newsletter.models import NewsletterIssue


def _make_sample_pdf(title: str, subtitle: str) -> ContentFile:
    """Build a valid minimal PDF binary so downloadable documents open cleanly."""
    safe_title = title.replace("(", "").replace(")", "")[:60]
    safe_sub = subtitle.replace("(", "").replace(")", "")[:75]
    stream = (
        f"BT /F1 18 Tf 50 760 Td (Hillside Junior Academy) Tj "
        f"0 -28 Td /F1 14 Tf ({safe_title}) Tj "
        f"0 -22 Td /F1 11 Tf ({safe_sub}) Tj "
        f"0 -24 Td (Demo Campus, Main Road, Harare, Zimbabwe) Tj ET"
    )
    pdf_bytes = (
        "%PDF-1.4\n"
        "1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        "2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        "3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj\n"
        f"4 0 obj<< /Length {len(stream)} >>stream\n{stream}\nendstream endobj\n"
        "5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n"
        "xref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n"
        "0000000115 00000 n \n0000000241 00000 n \n0000000490 00000 n \n"
        "trailer<< /Size 6 /Root 1 0 R >>\nstartxref\n560\n%%EOF\n"
    ).encode("latin-1", errors="ignore")
    filename = f"{title.lower().replace(' ', '-').replace('/', '-')}.pdf"
    return ContentFile(pdf_bytes, name=filename)


class Command(BaseCommand):
    help = "Seed Phase 1 public website, CMS pages, news, events, gallery, downloads, and newsletters."

    def handle(self, *args, **options):
        # Ensure any pre-existing records do not retain HTML-escaped ampersands before idempotent lookups
        for model_cls in (CmsPage, PageBlock, NewsPost, SchoolEvent, GalleryAlbum, NewsletterIssue):
            for obj in model_cls.objects.all():
                obj.save()

        # Scrub any legacy ECD text from previously seeded CMS items
        CmsPage.objects.filter(slug__in=["home", "about-story", "academics"]).delete()
        StaffProfilePublic.objects.filter(full_name="Ms. Ropafadzo Ncube").delete()
        Facility.objects.filter(name="Sports Fields & Shaded Playground").delete()
        NewsPost.objects.filter(title__icontains="ECD").delete()
        NewsPost.objects.filter(body__icontains="ECD").delete()
        SchoolEvent.objects.filter(description__icontains="ECD").delete()
        GalleryAlbum.objects.filter(description__icontains="ECD").delete()
        DownloadDocument.objects.filter(title__icontains="ECD").delete()
        DownloadDocument.objects.filter(description__icontains="ECD").delete()
        Testimonial.objects.filter(relationship__icontains="ECD").delete()
        FAQItem.objects.filter(question__icontains="ECD").delete()
        FAQItem.objects.filter(answer__icontains="ECD").delete()
        JobVacancy.objects.filter(title__icontains="ECD").delete()

        pages_spec = [
            (
                "home",
                "Home",
                CmsPage.NavSection.HOME,
                "A calm, caring foundation from Grade 1 to Grade 7.",
                "Hillside Junior Academy — School Website & Management System",
                "A connected school community with supportive teachers, meaningful learning, and strong family partnerships.",
                [
                    (
                        PageBlock.BlockType.HERO,
                        10,
                        "A calm, caring foundation from Grade 1 to Grade 7.",
                        "Harare, Zimbabwe · Excellence, Character, Curiosity",
                        "A connected school community supporting every learner from early years through secondary education.",
                        "images/hero_campus.webp",
                        "Apply Now",
                        "/admissions/",
                    ),
                    (
                        PageBlock.BlockType.TEXT_IMAGE,
                        20,
                        "Welcome from the Headmistress",
                        "Mrs. Rutendo Chidzonga",
                        "At Hillside Junior Academy, we believe education should build strong academic habits and gentle confidence. Every day begins with curiosity, clear expectations, and close partnership with our families.",
                        "images/demo/headmistress.webp",
                        "Read Full Welcome",
                        "/about/headmistress/",
                    ),
                ],
            ),
            (
                "about-overview",
                "About Hillside Junior Academy",
                CmsPage.NavSection.ABOUT,
                "Our story, leadership, ethos, and learning spaces in Harare.",
                "About Us — Hillside Junior Academy",
                "Learn about Hillside's story, values, leadership team, child safeguarding, and campus facilities.",
                [],
            ),
            (
                "about-story",
                "Our Story, Vision & Mission",
                CmsPage.NavSection.ABOUT,
                "Founded to offer warm, rigorous primary schooling in a calm setting.",
                "Our Story & Values — Hillside Junior Academy",
                "Discover our history, vision, mission, core values, and school motto.",
                [
                    (
                        PageBlock.BlockType.TEXT_IMAGE,
                        10,
                        "Rooted in Harare, Growing with Purpose",
                        "Our History",
                        "Hillside began with a clear promise: keep classes small, hire teachers who genuinely care, and keep families closely involved in each learner's progress. Our school community continues to grow across primary and secondary education.",
                        "images/demo/classroom.webp",
                        "Meet Our Team",
                        "/about/team/",
                    ),
                ],
            ),
            (
                "about-headmistress",
                "Message from the Headmistress",
                CmsPage.NavSection.ABOUT,
                "A personal welcome to families joining our school community.",
                "Headmistress Welcome — Hillside Junior Academy",
                "Read the welcome message from Headmistress Mrs. Rutendo Chidzonga.",
                [
                    (
                        PageBlock.BlockType.TEXT_IMAGE,
                        10,
                        "Partnering with Parents Every Step of the Way",
                        "Mrs. Rutendo Chidzonga, Headmistress",
                        "Primary school shapes how a child views learning for the rest of their life. When a young learner feels safe, known, and gently challenged, curiosity flourishes naturally. Our dedicated teachers keep open communication with every family throughout all three terms.",
                        "images/demo/headmistress.webp",
                        "Book a School Tour",
                        "/admissions/#tour",
                    ),
                ],
            ),
            (
                "about-team",
                "Meet the Team",
                CmsPage.NavSection.ABOUT,
                "Experienced educators and staff committed to every child.",
                "Meet the Team — Hillside Junior Academy",
                "Meet our leadership team, class teachers, and School Development Committee.",
                [],
            ),
            (
                "about-ethos",
                "Ethos, Safeguarding & Governance",
                CmsPage.NavSection.ABOUT,
                "Child safeguarding, positive discipline, and transparent governance.",
                "Ethos & Safeguarding — Hillside Junior Academy",
                "Our child safeguarding commitment, positive discipline policy, and School Development Committee.",
                [],
            ),
            (
                "about-facilities",
                "Campus & Facilities",
                CmsPage.NavSection.ABOUT,
                "Purpose-built spaces for calm study, reading, ICT, and outdoor play.",
                "Facilities — Hillside Junior Academy",
                "Explore our classrooms, library, ICT room, playground, and sports fields.",
                [],
            ),
            (
                "academics",
                "Academics & Curriculum",
                CmsPage.NavSection.ACADEMICS,
                "Structured Grade 1 to Grade 7 learning with balanced co-curricular life.",
                "Academics — Hillside Junior Academy",
                "Explore our Grade 1 to Grade 7 curriculum, subjects, termly reporting, co-curricular clubs, and learning support.",
                [],
            ),
            (
                "high-school",
                "Hillside High School (Coming Soon)",
                CmsPage.NavSection.ACADEMICS,
                "Continuity from Grade 7 into Forms 1–6.",
                "Hillside High School Waitlist — Hillside Junior Academy",
                "Register your child's interest for the upcoming Hillside High School Forms 1–6.",
                [],
            ),
            (
                "admissions",
                "Admissions & Fee Overview",
                CmsPage.NavSection.ADMISSIONS,
                "Clear steps to join Hillside and book a campus tour.",
                "Admissions — Hillside Junior Academy",
                "Step-by-step admissions process, age requirements, USD and ZiG fee overview, term dates, and tour booking.",
                [],
            ),
            (
                "contact",
                "Contact & Directions",
                CmsPage.NavSection.EXTRA,
                "Visit our campus, call the office, or send us a message.",
                "Contact Us — Hillside Junior Academy",
                "Address, phone numbers, WhatsApp, office hours, map, and contact form for Hillside.",
                [],
            ),
            (
                "privacy-policy",
                "Privacy Policy",
                CmsPage.NavSection.EXTRA,
                "Aligned with Zimbabwe's Cyber and Data Protection Act [Chapter 12:07].",
                "Privacy Policy — Hillside Junior Academy",
                "How Hillside collects, secures, and protects learner, parent, and staff data.",
                [
                    (
                        PageBlock.BlockType.TEXT_IMAGE,
                        10,
                        "How We Protect Learner & Family Data",
                        "Cyber and Data Protection Act Compliance",
                        "Hillside collects only the personal, academic, medical, and financial information required to educate and care for learners safely. Medical notes and sensitive records are encrypted at rest, stored outside public web folders, and accessible strictly to authorized school roles. Families may request access, correction, or export of their records via the school office.",
                        "",
                        "Contact School Office",
                        "/contact/",
                    ),
                ],
            ),
            (
                "terms-of-use",
                "Terms of Use",
                CmsPage.NavSection.EXTRA,
                "Guidelines for using the Hillside website and portals.",
                "Terms of Use — Hillside Junior Academy",
                "Terms governing public website usage and parent/staff portal access.",
                [
                    (
                        PageBlock.BlockType.TEXT_IMAGE,
                        10,
                        "Responsible Use of School Portals",
                        "Website & Portal Terms",
                        "Portal accounts are issued to verified parents, guardians, and school staff. Account holders must keep login credentials and two-factor authentication codes confidential and never share student records or private gallery photos outside authorized family members.",
                        "",
                        "Parent Login",
                        "/accounts/login/",
                    ),
                ],
            ),
            (
                "cookie-notice",
                "Cookie Notice",
                CmsPage.NavSection.EXTRA,
                "Strictly essential cookies only — no advertising trackers.",
                "Cookie Notice — Hillside Junior Academy",
                "Details on essential session and CSRF security cookies used on this website.",
                [
                    (
                        PageBlock.BlockType.TEXT_IMAGE,
                        10,
                        "Essential Cookies Only",
                        "Respecting Your Bandwidth & Privacy",
                        "Hillside uses only strictly necessary cookies for secure sign-in sessions, CSRF form protection, and remembering your cookie banner acknowledgement. We do not run third-party advertising trackers or sell browsing data.",
                        "",
                        "Read Privacy Policy",
                        "/privacy-policy/",
                    ),
                ],
            ),
        ]

        for slug, title, nav_sec, subtitle, meta_t, meta_d, blocks in pages_spec:
            page, created = CmsPage.objects.get_or_create(
                slug=slug,
                defaults={
                    "title": title,
                    "nav_section": nav_sec,
                    "subtitle": subtitle,
                    "meta_title": meta_t,
                    "meta_description": meta_d,
                    "status": CmsPage.Status.PUBLISHED,
                },
            )
            if created:
                for btype, order, heading, sub, body, img_path, cta_l, cta_u in blocks:
                    PageBlock.objects.create(
                        page=page,
                        block_type=btype,
                        sort_order=order,
                        heading=heading,
                        subheading=sub,
                        body=body,
                        static_image_path=img_path,
                        cta_label=cta_l,
                        cta_url=cta_u,
                    )
                page.create_revision(note="Initial seeded version")

        staff_spec = [
            ("Mrs. Rutendo Chidzonga", "Headmistress", StaffProfilePublic.Department.LEADERSHIP, "Leads Hillside with 18 years in primary curriculum leadership and child safeguarding.", "images/demo/headmistress.webp", 10),
            ("Mr. Farai Mutsindikwa", "Deputy Head & Academics Lead", StaffProfilePublic.Department.LEADERSHIP, "Oversees assessment standards, Grade 7 ZIMSEC readiness, and teacher mentoring.", "images/demo/classroom.webp", 20),
            ("Mr. Tendai Gumbo", "Grade 5 Class Teacher", StaffProfilePublic.Department.TEACHING, "Specializes in upper-primary Mathematics, Science & Technology, and athletics coaching.", "", 30),
            ("Ms. Ropafadzo Ncube", "Lower Primary Coordinator (Grades 1–2)", StaffProfilePublic.Department.TEACHING, "Guides early literacy, phonics, and foundational numeracy across Grades 1 and 2.", "", 40),
            ("Mrs. Fungai Chikwanda", "Bursar & Admissions Officer", StaffProfilePublic.Department.SUPPORT, "Manages school admissions, parent portal onboarding, and USD/ZiG fee accounts.", "", 50),
            ("Dr. Simba Kanyemba", "Chair, School Development Committee", StaffProfilePublic.Department.GOVERNING, "Parent representative supporting campus development and future school expansion.", "", 60),
        ]
        for name, role_t, dept, bio, img_p, order in staff_spec:
            StaffProfilePublic.objects.get_or_create(
                full_name=name,
                defaults={
                    "role_title": role_t,
                    "department": dept,
                    "bio": bio,
                    "static_image_path": img_p,
                    "sort_order": order,
                    "is_published": True,
                },
            )

        facilities_spec = [
            ("Bright Junior Classrooms", "Well-ventilated classrooms capped at 24 learners with natural daylight and dedicated reading corners.", "images/demo/classroom.webp", 10),
            ("School Reading Library", "A calm timber library stocked with graded readers, African storybooks, and reference encyclopedias.", "images/demo/library.webp", 20),
            ("Sports Fields & Shaded Playground", "Enclosed grass pitches for soccer, netball, athletics, and shaded outdoor play areas for younger grades.", "images/demo/sports.webp", 30),
            ("Science & ICT Learning Room", "Supervised digital literacy stations and hands-on primary science apparatus.", "images/demo/ict_lab.webp", 40),
        ]
        for name, desc, img_p, order in facilities_spec:
            Facility.objects.get_or_create(
                name=name,
                defaults={
                    "description": desc,
                    "static_image_path": img_p,
                    "sort_order": order,
                    "is_published": True,
                },
            )

        news_spec = [
            (
                "Term 1 Opens with Strong Enrollment Across Grades 1 to 7",
                NewsPost.Category.SCHOOL_NEWS,
                "We welcomed returning and new families to a calm, well-prepared start to the 2026 academic year.",
                "Classrooms, the library, and our sports grounds were ready to welcome learners this week. Teachers have shared termly reading targets and weekly timetable notes with every class. Parents are reminded to keep emergency contact details updated with the school office.",
                "images/demo/classroom.webp",
            ),
            (
                "Public Notice: Term 1 Uniform & Morning Drop-Off Times",
                NewsPost.Category.PUBLIC_NOTICE,
                "Gates open at 07:00 and lessons begin promptly at 07:30. Summer uniform applies throughout Term 1.",
                "Please ensure learners arrive before 07:25 so classes begin calmly. All uniform items should be clearly labelled with your child's full name. Lost property is kept at the reception office.",
                "images/hero_campus.webp",
            ),
            (
                "Inter-House Athletics & Family Sports Morning",
                NewsPost.Category.SPORTS,
                "Learners showed wonderful teamwork and house spirit on our newly manicured sports field.",
                "Thank you to every parent and grandparent who cheered from the pavilion. Congratulations to Msasa House on winning the Spirit Trophy and to all Grade 1 learners who completed their first relay races.",
                "images/demo/sports.webp",
            ),
            (
                "Planning Milestone: Hillside High School Forms 1–6",
                NewsPost.Category.ACHIEVEMENTS,
                "Our School Development Committee has approved initial classroom plans for the upcoming secondary wing.",
                "Families currently enrolled in Grades 4–7 can now join the priority waitlist for Form 1 intake. Our secondary pathway will retain small class sizes and strong academic mentoring.",
                "images/demo/ict_lab.webp",
            ),
        ]
        for idx, (title, cat, summary, body, img_p) in enumerate(news_spec):
            NewsPost.objects.get_or_create(
                title=title,
                defaults={
                    "category": cat,
                    "summary": summary,
                    "body": body,
                    "static_image_path": img_p,
                    "status": NewsPost.Status.PUBLISHED,
                    "published_at": timezone.now() - timedelta(days=idx * 4),
                },
            )

        now = timezone.now()
        events_spec = [
            ("Open Morning & Guided Campus Tour", SchoolEvent.EventType.PARENTS, now + timedelta(days=5), 2, "Main Reception & Classrooms", "Prospective parents are welcome to tour our primary classrooms and meet the Headmistress."),
            ("Inter-House Cross Country & Athletics", SchoolEvent.EventType.SPORTS, now + timedelta(days=12), 4, "School Sports Field", "Morning track and field events for Grades 1–7. Parents welcome from 08:30."),
            ("Parent-Teacher Mid-Term Consultation", SchoolEvent.EventType.ACADEMIC, now + timedelta(days=20), 6, "Classrooms", "One-on-one progress check-ins with class teachers between 13:00 and 16:30."),
            ("Term 1 Closing Assembly & Prize Day", SchoolEvent.EventType.CULTURAL, now + timedelta(days=34), 3, "School Courtyard Hall", "Celebrating termly effort, reading milestones, and good citizenship."),
        ]
        for title, etype, start_dt, hours, loc, desc in events_spec:
            SchoolEvent.objects.get_or_create(
                title=title,
                defaults={
                    "event_type": etype,
                    "start_datetime": start_dt.replace(hour=9, minute=0, second=0, microsecond=0),
                    "end_datetime": (start_dt.replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(hours=hours)),
                    "location": loc,
                    "description": desc,
                    "is_public": True,
                    "status": SchoolEvent.Status.PUBLISHED,
                },
            )

        albums_spec = [
            (
                "Classroom Learning & Library Discovery",
                GalleryAlbum.Visibility.PUBLIC,
                "Daily literacy, numeracy, and quiet reading moments across Grades 1 to 7.",
                "images/demo/classroom.webp",
                [
                    ("images/demo/classroom.webp", "Morning numeracy discussion in Grade 4"),
                    ("images/demo/library.webp", "Quiet reading hour in the school library"),
                    ("images/demo/ict_lab.webp", "Guided ICT practice in the learning lab"),
                ],
            ),
            (
                "Sports Field & Outdoor Play",
                GalleryAlbum.Visibility.PUBLIC,
                "Morning athletics, team games, and shaded outdoor activities.",
                "images/demo/sports.webp",
                [
                    ("images/demo/sports.webp", "Inter-house football and relay practice"),
                    ("images/hero_campus.webp", "Morning arrival across the green courtyard"),
                ],
            ),
            (
                "Parents-Only: Term 1 Assembly Highlights",
                GalleryAlbum.Visibility.PARENTS_ONLY,
                "Private album shared exclusively with verified parents and staff.",
                "images/demo/headmistress.webp",
                [
                    ("images/demo/headmistress.webp", "Headmistress welcome address to Term 1 learners"),
                    ("images/demo/classroom.webp", "Certificate recipients celebrating with their class"),
                ],
            ),
        ]
        for idx, (title, vis, desc, cover_p, photos) in enumerate(albums_spec):
            album, created = GalleryAlbum.objects.get_or_create(
                title=title,
                defaults={
                    "visibility": vis,
                    "description": desc,
                    "static_cover_path": cover_p,
                    "event_date": date.today() - timedelta(days=idx * 7),
                    "status": GalleryAlbum.Status.PUBLISHED,
                    "sort_order": (idx + 1) * 10,
                },
            )
            if created:
                for p_idx, (img_p, caption) in enumerate(photos):
                    GalleryPhoto.objects.create(
                        album=album,
                        static_image_path=img_p,
                        caption=caption,
                        sort_order=(p_idx + 1) * 10,
                    )

        docs_spec = [
            ("2026 Student Admission Application Form", DownloadDocument.Category.APPLICATION_FORMS, "Printable PDF admissions form for Grade 1 to Grade 7."),
            ("Hillside Uniform List (Grades 1 – 7)", DownloadDocument.Category.UNIFORM_LIST, "Sample summer and winter school uniform and sports kit requirements."),
            ("2026 Stationery & Textbook List", DownloadDocument.Category.STATIONERY_LIST, "Grade-by-grade stationery checklist for Term 1."),
            ("2026 Term Dates & Public Holidays Calendar", DownloadDocument.Category.TERM_CALENDAR, "Official term opening, mid-term, and closing dates."),
            ("2026 Fee Structure & Payment Options (USD / ZiG)", DownloadDocument.Category.FEE_STRUCTURE, "Tuition, levy, sibling discount, and payment schedule overview."),
            ("Child Safeguarding & Positive Discipline Policy", DownloadDocument.Category.SCHOOL_POLICIES, "Summary of our child protection commitments and code of conduct."),
        ]
        for idx, (title, cat, desc) in enumerate(docs_spec):
            doc, created = DownloadDocument.objects.get_or_create(
                title=title,
                defaults={
                    "category": cat,
                    "description": desc,
                    "is_published": True,
                    "sort_order": (idx + 1) * 10,
                },
            )
            if created or not doc.file:
                doc.file.save(f"doc-{idx + 1}.pdf", _make_sample_pdf(title, desc), save=True)

        testimonials_spec = [
            ("Mrs. Chiedza Mutasa", "Parent, Grade 3 & Grade 6", "We chose Hillside for the small class sizes and stayed because our children genuinely love coming to school every morning."),
            ("Mr. Tawanda Nyathi", "Parent, Grade 2", "The teachers notice everything early—from phonics progress to confidence on the playground—and keep parents informed calmly."),
            ("Dr. Kudzai Makoni", "Parent, Grade 7", "Clear termly reports, transparent fee receipts, and strong preparation for high school gave our family complete peace of mind."),
        ]
        for idx, (author, rel, quote) in enumerate(testimonials_spec):
            Testimonial.objects.get_or_create(
                author_name=author,
                defaults={"relationship": rel, "quote": quote, "sort_order": (idx + 1) * 10},
            )

        faqs_spec = [
            ("What age do you accept for Grade 1?", "Learners entering Grade 1 should turn 6 during the calendar year of entry.", FAQItem.Category.ADMISSIONS),
            ("Which currencies are accepted for school fees?", "We accept USD and ZiG through Paynow (EcoCash, OneMoney, card), bank transfer, or verified office payments, with an official PDF receipt issued for every payment.", FAQItem.Category.FEES),
            ("How many learners are in each class?", "Primary classes across Grades 1 to 7 are capped at 24 learners with a dedicated class teacher.", FAQItem.Category.ACADEMICS),
            ("When will Hillside High School open?", "Planning for Form 1 intake is underway. Families can join the waitlist on our Hillside High School page to receive priority admissions dates.", FAQItem.Category.ADMISSIONS),
            ("How do parents receive report cards and notices?", "Verified parents log into the Parent Portal using a school-issued one-time link code to view attendance, termly marks, teacher comments, and downloadable PDF report cards.", FAQItem.Category.GENERAL),
            ("Do you offer sibling fee discounts?", "Yes. Families with two or more children enrolled concurrently receive a sibling discount applied through the school office.", FAQItem.Category.FEES),
        ]
        for idx, (q, a, cat) in enumerate(faqs_spec):
            FAQItem.objects.get_or_create(
                question=q,
                defaults={"answer": a, "category": cat, "sort_order": (idx + 1) * 10},
            )

        vacancies_spec = [
            ("Primary Class Teacher (Key Stage 2 / Grades 4–6)", "Junior Primary", "Full-Time", date.today() + timedelta(days=25), "Seeking a warm, organized qualified primary teacher with ZIMSEC/Cambridge primary experience.", "Diploma or Degree in Primary Education; strong English and Mathematics instruction; valid police clearance and safeguarding commitment."),
            ("Lower Primary Teaching Assistant (Grades 1–2)", "Lower Primary", "Full-Time", date.today() + timedelta(days=30), "Support phonics, reading groups, and classroom care alongside our Grade 1 and Grade 2 teachers.", "Relevant primary education training, patience, strong communication with young children and parents."),
        ]
        for title, dept, etype, cdate, summ, reqs in vacancies_spec:
            JobVacancy.objects.get_or_create(
                title=title,
                defaults={
                    "department": dept,
                    "employment_type": etype,
                    "closing_date": cdate,
                    "summary": summ,
                    "requirements": reqs,
                    "status": JobVacancy.Status.OPEN,
                },
            )

        issues_spec = [
            ("Term 1 Welcome & Campus Gazette", date.today() - timedelta(days=5), "Opening announcements, uniform reminders, sports calendar dates, and library reading challenge details.", "images/hero_campus.webp"),
            ("End-of-Year Review & High School Update", date.today() - timedelta(days=45), "Highlights from Prize Giving Day, Grade 7 results, and next steps for Hillside High School.", "images/demo/library.webp"),
        ]
        for idx, (title, idate, summ, cov) in enumerate(issues_spec):
            issue, created = NewsletterIssue.objects.get_or_create(
                title=title,
                defaults={
                    "issue_date": idate,
                    "summary": summ,
                    "static_cover_path": cov,
                    "status": NewsletterIssue.Status.PUBLISHED,
                },
            )
            if created or not issue.pdf_file:
                issue.pdf_file.save(f"newsletter-{idx + 1}.pdf", _make_sample_pdf(title, summ), save=True)

        self.stdout.write(self.style.SUCCESS("Phase 1 public website & CMS content seeded successfully."))
