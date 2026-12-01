"""
Public website views, SEO endpoints (sitemap.xml, robots.txt), .ics calendar export,
and Admin CMS management views for Hillside Junior Academy.
"""

import calendar
from datetime import date, datetime
import json

from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.newsletter.forms import NewsletterSubscribeForm
from apps.newsletter.models import NewsletterIssue
from apps.school.models import GradeLevel, SchoolProfile, Subject, Term

from .forms import (
    CmsPageForm,
    ContactForm,
    DownloadDocumentForm,
    FAQItemForm,
    FacilityForm,
    GalleryAlbumForm,
    GalleryPhotoBulkUploadForm,
    HighSchoolInterestForm,
    JobVacancyForm,
    NewsPostForm,
    PageBlockForm,
    SchoolEventForm,
    StaffProfilePublicForm,
    TestimonialForm,
    TourBookingForm,
)
from .models import (
    CmsPage,
    ContactMessage,
    DailyPageMetric,
    DownloadDocument,
    FAQItem,
    Facility,
    GalleryAlbum,
    GalleryPhoto,
    HighSchoolInterest,
    JobVacancy,
    NewsPost,
    PageBlock,
    PageRevision,
    SchoolEvent,
    StaffProfilePublic,
    Testimonial,
    TourBooking,
)
from .utils import check_rate_limit


def _record_visit(request) -> None:
    """Privacy-friendly aggregate visit counter (no PII, no IP, no cookies)."""
    if request.method != "GET" or request.path.startswith(("/portal/", "/accounts/", "/static/", "/media/")):
        return
    today = timezone.localdate()
    path = request.path[:255]
    obj, created = DailyPageMetric.objects.get_or_create(
        date=today,
        path=path,
        defaults={"view_count": 1},
    )
    if not created:
        DailyPageMetric.objects.filter(pk=obj.pk).update(view_count=F("view_count") + 1)


def _school_schema_jsonld(request) -> str:
    profile = SchoolProfile.objects.first() or SchoolProfile()
    data = {
        "@context": "https://schema.org",
        "@type": "School",
        "name": profile.school_name,
        "description": profile.tagline,
        "url": f"{settings.SITE_BASE_URL}/",
        "telephone": profile.phone_primary,
        "email": profile.email,
        "address": {
            "@type": "PostalAddress",
            "streetAddress": profile.address,
            "addressLocality": profile.city,
            "addressCountry": "ZW",
        },
    }
    return json.dumps(data)


# ---------------------------------------------------------------------------
# Public Website Views
# ---------------------------------------------------------------------------

def home_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="home", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    upcoming_events = SchoolEvent.objects.filter(
        status=SchoolEvent.Status.PUBLISHED,
        is_public=True,
        end_datetime__gte=timezone.now(),
    )[:4]
    latest_news = NewsPost.objects.filter(status=NewsPost.Status.PUBLISHED)[:3]
    gallery_preview = GalleryAlbum.objects.filter(
        status=GalleryAlbum.Status.PUBLISHED,
        visibility=GalleryAlbum.Visibility.PUBLIC,
    ).prefetch_related("photos")[:3]
    testimonials = Testimonial.objects.filter(is_published=True)[:3]
    active_grades = GradeLevel.objects.filter(is_active=True)
    upcoming_high_school = GradeLevel.objects.filter(stage=GradeLevel.Stage.HIGH_SCHOOL, is_active=False)

    return render(
        request,
        "public/home.html",
        {
            "cms_page": cms_page,
            "upcoming_events": upcoming_events,
            "latest_news": latest_news,
            "gallery_preview": gallery_preview,
            "testimonials": testimonials,
            "active_grades": active_grades,
            "upcoming_high_school": upcoming_high_school,
            "newsletter_form": NewsletterSubscribeForm(),
            "schema_jsonld": _school_schema_jsonld(request),
            "active_nav": "home",
        },
    )


def about_overview_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="about-overview", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    leadership = StaffProfilePublic.objects.filter(is_published=True)[:4]
    facilities = Facility.objects.filter(is_published=True)[:4]
    return render(
        request,
        "public/about_overview.html",
        {
            "cms_page": cms_page,
            "leadership": leadership,
            "facilities": facilities,
            "schema_jsonld": _school_schema_jsonld(request),
            "active_nav": "about",
        },
    )


def about_story_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="about-story", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    return render(
        request,
        "public/about_story.html",
        {"cms_page": cms_page, "active_nav": "about"},
    )


def about_headmistress_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="about-headmistress", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    return render(
        request,
        "public/about_headmistress.html",
        {"cms_page": cms_page, "active_nav": "about"},
    )


def about_team_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="about-team", status=CmsPage.Status.PUBLISHED).first()
    team_members = StaffProfilePublic.objects.filter(is_published=True)
    return render(
        request,
        "public/about_team.html",
        {
            "cms_page": cms_page,
            "leadership": team_members.filter(department=StaffProfilePublic.Department.LEADERSHIP),
            "teaching": team_members.filter(department=StaffProfilePublic.Department.TEACHING),
            "support": team_members.filter(department=StaffProfilePublic.Department.SUPPORT),
            "governing": team_members.filter(department=StaffProfilePublic.Department.GOVERNING),
            "active_nav": "about",
        },
    )


def about_ethos_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="about-ethos", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    governing = StaffProfilePublic.objects.filter(
        is_published=True,
        department=StaffProfilePublic.Department.GOVERNING,
    )
    return render(
        request,
        "public/about_ethos.html",
        {"cms_page": cms_page, "governing": governing, "active_nav": "about"},
    )


def about_facilities_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="about-facilities", status=CmsPage.Status.PUBLISHED).first()
    facilities = Facility.objects.filter(is_published=True)
    return render(
        request,
        "public/about_facilities.html",
        {"cms_page": cms_page, "facilities": facilities, "active_nav": "about"},
    )


def academics_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="academics", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    active_grades = GradeLevel.objects.filter(is_active=True)
    subjects = Subject.objects.filter(is_active=True)
    return render(
        request,
        "public/academics.html",
        {
            "cms_page": cms_page,
            "active_grades": active_grades,
            "subjects": subjects,
            "active_nav": "academics",
        },
    )


def high_school_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="high-school", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    form = HighSchoolInterestForm(request.POST or None)

    if request.method == "POST":
        if not check_rate_limit(request, "high_school_interest", limit=5, window_seconds=300):
            messages.error(request, "Too many submissions from your connection. Please try again in a few minutes.")
        elif form.is_valid():
            entry = form.save()
            log_audit_event(
                action=AuditLog.Action.RECORD_CREATED,
                summary=f"High School interest registered: {entry.child_name} ({entry.target_form})",
                request=request,
                target_model="cms.HighSchoolInterest",
                target_id=str(entry.public_id),
            )
            messages.success(
                request,
                "Thank you. Your family has been added to the Hillside High School priority waitlist.",
            )
            return redirect("cms:high_school")

    return render(
        request,
        "public/high_school.html",
        {
            "cms_page": cms_page,
            "form": form,
            "planned_forms": GradeLevel.objects.filter(stage=GradeLevel.Stage.HIGH_SCHOOL),
            "active_nav": "academics",
        },
    )


def admissions_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="admissions", status=CmsPage.Status.PUBLISHED).prefetch_related("blocks").first()
    tour_form = TourBookingForm(request.POST or None)

    if request.method == "POST":
        if not check_rate_limit(request, "tour_booking", limit=5, window_seconds=300):
            messages.error(request, "Too many tour requests. Please try again shortly.")
        elif tour_form.is_valid():
            booking = tour_form.save()
            profile = SchoolProfile.objects.first() or SchoolProfile()
            send_mail(
                subject=f"New School Tour Request — {booking.parent_name}",
                message=(
                    f"Parent: {booking.parent_name}\n"
                    f"Email: {booking.email}\n"
                    f"Phone: {booking.phone}\n"
                    f"Child: {booking.child_name} ({booking.target_grade})\n"
                    f"Preferred: {booking.preferred_date} at {booking.preferred_time}\n"
                    f"Notes: {booking.notes}\n"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[profile.email],
                fail_silently=True,
            )
            messages.success(
                request,
                "Your school tour request has been received. Our admissions office will confirm your visit shortly.",
            )
            return redirect("cms:admissions")

    terms = Term.objects.select_related("academic_year").filter(academic_year__is_current=True)
    faqs = FAQItem.objects.filter(is_published=True, category__in=[FAQItem.Category.ADMISSIONS, FAQItem.Category.FEES])
    downloads = DownloadDocument.objects.filter(
        is_published=True,
        category__in=[
            DownloadDocument.Category.APPLICATION_FORMS,
            DownloadDocument.Category.UNIFORM_LIST,
            DownloadDocument.Category.STATIONERY_LIST,
            DownloadDocument.Category.FEE_STRUCTURE,
        ],
    )
    return render(
        request,
        "public/admissions.html",
        {
            "cms_page": cms_page,
            "tour_form": tour_form,
            "terms": terms,
            "faqs": faqs,
            "downloads": downloads,
            "active_grades": GradeLevel.objects.filter(is_active=True),
            "active_nav": "admissions",
        },
    )


def admission_form_view(request):
    return redirect("cms:admissions")


@require_POST
def admission_form_submit(request):
    return redirect("cms:admissions")


def admission_detail_view(request, public_id):
    return redirect("cms:admissions")


def admission_status_view(request, public_id):
    return redirect("cms:admissions")


def news_list_view(request):
    _record_visit(request)
    category = request.GET.get("category", "").strip()
    posts = NewsPost.objects.filter(status=NewsPost.Status.PUBLISHED)
    if category:
        posts = posts.filter(category=category)

    paginator = Paginator(posts, 9)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "public/news_list.html",
        {
            "page_obj": page_obj,
            "categories": NewsPost.Category.choices,
            "selected_category": category,
            "active_nav": "news",
        },
    )


def news_detail_view(request, slug: str):
    _record_visit(request)
    post = get_object_or_404(NewsPost, slug=slug, status=NewsPost.Status.PUBLISHED)
    related_posts = NewsPost.objects.filter(status=NewsPost.Status.PUBLISHED).exclude(pk=post.pk)[:3]
    share_url = f"{settings.SITE_BASE_URL}{post.get_absolute_url()}"
    return render(
        request,
        "public/news_detail.html",
        {
            "post": post,
            "related_posts": related_posts,
            "share_url": share_url,
            "active_nav": "news",
        },
    )


def events_calendar_view(request):
    _record_visit(request)
    view_mode = request.GET.get("view", "list")
    today = timezone.localdate()
    try:
        year = int(request.GET.get("year", today.year))
        month = int(request.GET.get("month", today.month))
        if not (1 <= month <= 12):
            month = today.month
    except ValueError:
        year, month = today.year, today.month

    events = SchoolEvent.objects.filter(status=SchoolEvent.Status.PUBLISHED, is_public=True)
    terms = Term.objects.select_related("academic_year").order_by("-academic_year__year", "number")

    month_events = events.filter(start_datetime__year=year, start_datetime__month=month)
    events_by_day: dict[int, list[SchoolEvent]] = {}
    for ev in month_events:
        day_num = timezone.localtime(ev.start_datetime).day
        events_by_day.setdefault(day_num, []).append(ev)

    cal = calendar.Calendar(firstweekday=0)
    month_weeks = []
    for week in cal.monthdayscalendar(year, month):
        month_weeks.append(
            [{"day": d, "events": events_by_day.get(d, []) if d else []} for d in week]
        )

    prev_month = 12 if month == 1 else month - 1
    prev_year = year - 1 if month == 1 else year
    next_month = 1 if month == 12 else month + 1
    next_year = year + 1 if month == 12 else year

    event_schemas = [
        {
            "@context": "https://schema.org",
            "@type": "Event",
            "name": ev.title,
            "startDate": ev.start_datetime.isoformat(),
            "endDate": ev.end_datetime.isoformat(),
            "location": {"@type": "Place", "name": ev.location},
            "description": ev.description,
        }
        for ev in events[:5]
    ]

    return render(
        request,
        "public/events_calendar.html",
        {
            "events": events,
            "terms": terms,
            "view_mode": view_mode,
            "year": year,
            "month": month,
            "month_name": date(year, month, 1).strftime("%B %Y"),
            "month_weeks": month_weeks,
            "prev_year": prev_year,
            "prev_month": prev_month,
            "next_year": next_year,
            "next_month": next_month,
            "event_schemas_json": json.dumps(event_schemas),
            "active_nav": "news",
        },
    )


def event_ics_view(request, slug: str):
    """Download a standard .ics calendar invite for an event."""
    event = get_object_or_404(SchoolEvent, slug=slug, status=SchoolEvent.Status.PUBLISHED, is_public=True)
    dt_start = event.start_datetime.strftime("%Y%m%dT%H%M%SZ")
    dt_end = event.end_datetime.strftime("%Y%m%dT%H%M%SZ")
    ics_content = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//Hillside Junior Academy//Calendar//EN\r\n"
        "BEGIN:VEVENT\r\n"
        f"UID:{event.public_id}@hillsidejunior.ac.zw\r\n"
        f"DTSTAMP:{timezone.now().strftime('%Y%m%dT%H%M%SZ')}\r\n"
        f"DTSTART:{dt_start}\r\n"
        f"DTEND:{dt_end}\r\n"
        f"SUMMARY:{event.title}\r\n"
        f"LOCATION:{event.location}\r\n"
        f"DESCRIPTION:{event.description.replace(chr(10), ' ')}\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    response = HttpResponse(ics_content, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{event.slug}.ics"'
    return response


def gallery_list_view(request):
    _record_visit(request)
    can_see_private = request.user.is_authenticated and (
        request.user.email_verified or request.user.is_superuser
    )
    albums = GalleryAlbum.objects.filter(status=GalleryAlbum.Status.PUBLISHED).prefetch_related("photos")
    if not can_see_private:
        public_albums = albums.filter(visibility=GalleryAlbum.Visibility.PUBLIC)
        private_count = albums.filter(visibility=GalleryAlbum.Visibility.PARENTS_ONLY).count()
    else:
        public_albums = albums
        private_count = 0

    return render(
        request,
        "public/gallery_list.html",
        {
            "albums": public_albums,
            "private_count": private_count,
            "can_see_private": can_see_private,
            "active_nav": "gallery",
        },
    )


def gallery_detail_view(request, slug: str):
    _record_visit(request)
    album = get_object_or_404(GalleryAlbum, slug=slug, status=GalleryAlbum.Status.PUBLISHED)
    if album.visibility == GalleryAlbum.Visibility.PARENTS_ONLY:
        if not request.user.is_authenticated:
            messages.info(request, "Please sign in to view parents-only gallery albums.")
            return redirect(f"{reverse('accounts:login')}?next={request.path}")
    photos = album.photos.all()
    return render(
        request,
        "public/gallery_detail.html",
        {
            "album": album,
            "photos": photos,
            "active_nav": "gallery",
        },
    )


def contact_view(request):
    _record_visit(request)
    cms_page = CmsPage.objects.filter(slug="contact", status=CmsPage.Status.PUBLISHED).first()
    form = ContactForm(request.POST or None)

    if request.method == "POST":
        if not check_rate_limit(request, "contact_form", limit=5, window_seconds=300):
            messages.error(request, "Too many messages sent recently. Please try again in a few minutes.")
        elif form.is_valid():
            msg = form.save()
            profile = SchoolProfile.objects.first() or SchoolProfile()
            send_mail(
                subject=f"[Website Contact] {msg.subject}",
                message=(
                    f"From: {msg.sender_name} <{msg.sender_email}>\n"
                    f"Phone: {msg.sender_phone}\n\n{msg.message}"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[profile.email],
                fail_silently=True,
            )
            messages.success(request, "Thank you for contacting Hillside Junior Academy. Our school office will respond shortly.")
            return redirect("cms:contact")

    return render(
        request,
        "public/contact.html",
        {
            "cms_page": cms_page,
            "form": form,
            "schema_jsonld": _school_schema_jsonld(request),
            "active_nav": "contact",
        },
    )


def downloads_view(request):
    _record_visit(request)
    category = request.GET.get("category", "").strip()
    docs = DownloadDocument.objects.filter(is_published=True)
    if category:
        docs = docs.filter(category=category)
    newsletters = NewsletterIssue.objects.filter(status=NewsletterIssue.Status.PUBLISHED)[:6]
    return render(
        request,
        "public/downloads.html",
        {
            "documents": docs,
            "categories": DownloadDocument.Category.choices,
            "selected_category": category,
            "newsletters": newsletters,
            "active_nav": "news",
        },
    )


def careers_view(request):
    _record_visit(request)
    vacancies = JobVacancy.objects.filter(status=JobVacancy.Status.OPEN)
    return render(request, "public/careers.html", {"vacancies": vacancies})


def testimonials_view(request):
    _record_visit(request)
    items = Testimonial.objects.filter(is_published=True)
    return render(request, "public/testimonials.html", {"testimonials": items})


def faqs_view(request):
    _record_visit(request)
    items = FAQItem.objects.filter(is_published=True)
    return render(
        request,
        "public/faqs.html",
        {"faqs": items, "categories": FAQItem.Category.choices},
    )


def legal_page_view(request, slug: str):
    _record_visit(request)
    page = get_object_or_404(CmsPage, slug=slug, status=CmsPage.Status.PUBLISHED)
    return render(request, "public/cms_page.html", {"cms_page": page})


def cms_page_preview_view(request, public_id):
    """Allow Admin/Headmistress to preview draft CMS pages safely."""
    if not request.user.is_authenticated or request.user.role not in {User.Role.ADMIN, User.Role.HEADMISTRESS}:
        return redirect("accounts:login")
    page = get_object_or_404(CmsPage, public_id=public_id)
    return render(request, "public/cms_page.html", {"cms_page": page, "is_preview": True})


# ---------------------------------------------------------------------------
# SEO: sitemap.xml and robots.txt
# ---------------------------------------------------------------------------

def sitemap_xml_view(request):
    base = settings.SITE_BASE_URL
    urls = [
        f"{base}/",
        f"{base}{reverse('cms:about')}",
        f"{base}{reverse('cms:about_story')}",
        f"{base}{reverse('cms:about_headmistress')}",
        f"{base}{reverse('cms:about_team')}",
        f"{base}{reverse('cms:about_ethos')}",
        f"{base}{reverse('cms:about_facilities')}",
        f"{base}{reverse('cms:academics')}",
        f"{base}{reverse('cms:high_school')}",
        f"{base}{reverse('cms:admissions')}",
        f"{base}{reverse('cms:news_list')}",
        f"{base}{reverse('cms:events_calendar')}",
        f"{base}{reverse('cms:gallery_list')}",
        f"{base}{reverse('newsletter:archive')}",
        f"{base}{reverse('cms:downloads')}",
        f"{base}{reverse('cms:contact')}",
        f"{base}{reverse('cms:careers')}",
        f"{base}{reverse('cms:testimonials')}",
        f"{base}{reverse('cms:faqs')}",
        f"{base}{reverse('cms:privacy_policy')}",
        f"{base}{reverse('cms:terms_of_use')}",
        f"{base}{reverse('cms:cookie_notice')}",
    ]
    for post in NewsPost.objects.filter(status=NewsPost.Status.PUBLISHED):
        urls.append(f"{base}{post.get_absolute_url()}")
    for album in GalleryAlbum.objects.filter(status=GalleryAlbum.Status.PUBLISHED, visibility=GalleryAlbum.Visibility.PUBLIC):
        urls.append(f"{base}{album.get_absolute_url()}")

    xml_items = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{xml_items}"
        "</urlset>"
    )
    return HttpResponse(xml, content_type="application/xml; charset=utf-8")


def robots_txt_view(request):
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /portal/",
        "Disallow: /accounts/",
        "Disallow: /audit/",
        f"Disallow: /{settings.ADMIN_URL_PATH}",
        f"Sitemap: {settings.SITE_BASE_URL}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


# ---------------------------------------------------------------------------
# Admin CMS Management Portal
# ---------------------------------------------------------------------------

@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def cms_admin_overview_view(request):
    context = {
        "portal_title": "Website & CMS Management",
        "pages": CmsPage.objects.all(),
        "unread_messages": ContactMessage.objects.filter(is_read=False).count(),
        "pending_tours": TourBooking.objects.filter(status=TourBooking.Status.PENDING).count(),
        "high_school_waitlist": HighSchoolInterest.objects.count(),
        "news_count": NewsPost.objects.count(),
        "events_count": SchoolEvent.objects.count(),
        "albums_count": GalleryAlbum.objects.count(),
        "recent_metrics": DailyPageMetric.objects.all()[:10],
    }
    return render(request, "portals/cms/overview.html", context)


@role_required(User.Role.ADMIN)
def cms_page_edit_view(request, public_id):
    page = get_object_or_404(CmsPage, public_id=public_id)
    form = CmsPageForm(request.POST or None, instance=page)
    block_form = PageBlockForm()

    if request.method == "POST" and "save_page" in request.POST and form.is_valid():
        before = {"title": page.title, "status": page.status}
        updated = form.save(commit=False)
        updated.updated_by = request.user
        updated.save()
        updated.create_revision(user=request.user, note="Edited page settings")
        log_audit_event(
            action=AuditLog.Action.RECORD_UPDATED,
            summary=f"Updated CMS page: {updated.slug} ({updated.status})",
            actor=request.user,
            request=request,
            target_model="cms.CmsPage",
            target_id=str(updated.public_id),
            before_data=before,
            after_data={"title": updated.title, "status": updated.status},
        )
        messages.success(request, f"Saved page '{updated.title}'.")
        return redirect("cms:admin_page_edit", public_id=page.public_id)

    if request.method == "POST" and "add_block" in request.POST:
        block_form = PageBlockForm(request.POST, request.FILES)
        if block_form.is_valid():
            blk = block_form.save(commit=False)
            blk.page = page
            blk.save()
            page.create_revision(user=request.user, note=f"Added block: {blk.heading or blk.block_type}")
            messages.success(request, "Content block added.")
            return redirect("cms:admin_page_edit", public_id=page.public_id)

    return render(
        request,
        "portals/cms/page_edit.html",
        {
            "portal_title": f"Edit Page: {page.title}",
            "page": page,
            "form": form,
            "block_form": block_form,
            "blocks": page.blocks.all(),
            "revisions": page.revisions.select_related("created_by")[:10],
        },
    )


@role_required(User.Role.ADMIN)
@require_POST
def cms_page_restore_revision_view(request, public_id, rev_id):
    page = get_object_or_404(CmsPage, public_id=public_id)
    rev = get_object_or_404(PageRevision, public_id=rev_id, page=page)
    snap = rev.snapshot_json
    page.title = snap.get("title", page.title)
    page.subtitle = snap.get("subtitle", "")
    page.meta_title = snap.get("meta_title", "")
    page.meta_description = snap.get("meta_description", "")
    page.status = snap.get("status", page.status)
    page.updated_by = request.user
    page.save()

    page.blocks.all().delete()
    for blk_data in snap.get("blocks", []):
        PageBlock.objects.create(page=page, **blk_data)
    page.create_revision(user=request.user, note=f"Restored revision #{rev.revision_number}")
    messages.success(request, f"Restored revision #{rev.revision_number}.")
    return redirect("cms:admin_page_edit", public_id=page.public_id)


@role_required(User.Role.ADMIN)
@require_POST
def cms_block_delete_view(request, block_id):
    block = get_object_or_404(PageBlock, public_id=block_id)
    page = block.page
    block.delete()
    page.create_revision(user=request.user, note="Removed content block")
    messages.success(request, "Content block removed.")
    return redirect("cms:admin_page_edit", public_id=page.public_id)


@role_required(User.Role.ADMIN)
def cms_news_manage_view(request):
    form = NewsPostForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        messages.success(request, f"News post '{post.title}' saved.")
        return redirect("cms:admin_news_manage")
    posts = NewsPost.objects.all()
    return render(
        request,
        "portals/cms/news_manage.html",
        {"portal_title": "Manage News & Notices", "form": form, "posts": posts},
    )


@role_required(User.Role.ADMIN)
def cms_events_manage_view(request):
    form = SchoolEventForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ev = form.save()
        messages.success(request, f"Event '{ev.title}' saved.")
        return redirect("cms:admin_events_manage")
    events = SchoolEvent.objects.all()
    return render(
        request,
        "portals/cms/events_manage.html",
        {"portal_title": "Manage Events Calendar", "form": form, "events": events},
    )


@role_required(User.Role.ADMIN)
def cms_gallery_manage_view(request):
    album_form = GalleryAlbumForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and album_form.is_valid():
        album = album_form.save()
        messages.success(request, f"Album '{album.title}' created.")
        return redirect("cms:admin_gallery_album_photos", public_id=album.public_id)
    albums = GalleryAlbum.objects.prefetch_related("photos").all()
    return render(
        request,
        "portals/cms/gallery_manage.html",
        {"portal_title": "Manage Photo Gallery", "form": album_form, "albums": albums},
    )


@role_required(User.Role.ADMIN)
def cms_gallery_album_photos_view(request, public_id):
    album = get_object_or_404(GalleryAlbum, public_id=public_id)
    upload_form = GalleryPhotoBulkUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and upload_form.is_valid():
        caption = upload_form.cleaned_data.get("caption", "")
        files = upload_form.cleaned_data.get("photos", [])
        next_order = (album.photos.order_by("-sort_order").first().sort_order + 10) if album.photos.exists() else 10
        for idx, webp_file in enumerate(files):
            GalleryPhoto.objects.create(
                album=album,
                image=webp_file,
                caption=caption,
                sort_order=next_order + (idx * 10),
            )
        messages.success(request, f"Uploaded and compressed {len(files)} WebP photo(s) to '{album.title}'.")
        return redirect("cms:admin_gallery_album_photos", public_id=album.public_id)

    return render(
        request,
        "portals/cms/gallery_photos.html",
        {
            "portal_title": f"Album Photos: {album.title}",
            "album": album,
            "upload_form": upload_form,
            "photos": album.photos.all(),
        },
    )


@role_required(User.Role.ADMIN)
def cms_downloads_manage_view(request):
    form = DownloadDocumentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        doc = form.save()
        messages.success(request, f"Document '{doc.title}' uploaded.")
        return redirect("cms:admin_downloads_manage")
    docs = DownloadDocument.objects.all()
    return render(
        request,
        "portals/cms/downloads_manage.html",
        {"portal_title": "Manage Downloads", "form": form, "documents": docs},
    )


@role_required(User.Role.ADMIN)
def cms_directory_manage_view(request):
    """Manage Team, Facilities, Testimonials, FAQs, and Vacancies from one clean workspace."""
    section = request.GET.get("section", "team")
    team_form = StaffProfilePublicForm(prefix="team")
    facility_form = FacilityForm(prefix="facility")
    testimonial_form = TestimonialForm(prefix="testimonial")
    faq_form = FAQItemForm(prefix="faq")
    vacancy_form = JobVacancyForm(prefix="vacancy")

    if request.method == "POST":
        action = request.POST.get("form_kind", "")
        if action == "team":
            team_form = StaffProfilePublicForm(request.POST, request.FILES, prefix="team")
            if team_form.is_valid():
                team_form.save()
                messages.success(request, "Team profile added.")
                return redirect(f"{reverse('cms:admin_directory_manage')}?section=team")
            section = "team"
        elif action == "facility":
            facility_form = FacilityForm(request.POST, request.FILES, prefix="facility")
            if facility_form.is_valid():
                facility_form.save()
                messages.success(request, "Facility added.")
                return redirect(f"{reverse('cms:admin_directory_manage')}?section=facilities")
            section = "facilities"
        elif action == "testimonial":
            testimonial_form = TestimonialForm(request.POST, prefix="testimonial")
            if testimonial_form.is_valid():
                testimonial_form.save()
                messages.success(request, "Testimonial added.")
                return redirect(f"{reverse('cms:admin_directory_manage')}?section=testimonials")
            section = "testimonials"
        elif action == "faq":
            faq_form = FAQItemForm(request.POST, prefix="faq")
            if faq_form.is_valid():
                faq_form.save()
                messages.success(request, "FAQ item added.")
                return redirect(f"{reverse('cms:admin_directory_manage')}?section=faqs")
            section = "faqs"
        elif action == "vacancy":
            vacancy_form = JobVacancyForm(request.POST, prefix="vacancy")
            if vacancy_form.is_valid():
                vacancy_form.save()
                messages.success(request, "Job vacancy saved.")
                return redirect(f"{reverse('cms:admin_directory_manage')}?section=vacancies")
            section = "vacancies"

    return render(
        request,
        "portals/cms/directory_manage.html",
        {
            "portal_title": "Manage Team, Facilities & Pages",
            "section": section,
            "team_form": team_form,
            "facility_form": facility_form,
            "testimonial_form": testimonial_form,
            "faq_form": faq_form,
            "vacancy_form": vacancy_form,
            "team_list": StaffProfilePublic.objects.all(),
            "facilities_list": Facility.objects.all(),
            "testimonials_list": Testimonial.objects.all(),
            "faqs_list": FAQItem.objects.all(),
            "vacancies_list": JobVacancy.objects.all(),
        },
    )


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def cms_inbox_view(request):
    """View Contact Messages, Tour Bookings, and Hillside High School Waitlist entries."""
    if request.method == "POST":
        if "mark_read_id" in request.POST:
            ContactMessage.objects.filter(public_id=request.POST["mark_read_id"]).update(is_read=True)
            messages.success(request, "Message marked as read.")
        elif "tour_id" in request.POST and "tour_status" in request.POST:
            TourBooking.objects.filter(public_id=request.POST["tour_id"]).update(
                status=request.POST["tour_status"]
            )
            messages.success(request, "Tour booking status updated.")
        return redirect("cms:admin_inbox")

    return render(
        request,
        "portals/cms/inbox.html",
        {
            "portal_title": "Inquiries, Tours & High School Waitlist",
            "contact_messages": ContactMessage.objects.all()[:50],
            "tour_bookings": TourBooking.objects.all()[:50],
            "high_school_entries": HighSchoolInterest.objects.all()[:50],
            "tour_statuses": TourBooking.Status.choices,
        },
    )
