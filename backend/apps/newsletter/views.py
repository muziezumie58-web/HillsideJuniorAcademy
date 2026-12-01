"""Newsletter archive, double opt-in subscriptions, unsubscribe, and Admin campaigns."""

from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import get_client_ip, log_audit_event
from apps.cms.utils import check_rate_limit

from .forms import NewsletterCampaignForm, NewsletterIssueForm, NewsletterSubscribeForm
from .models import NewsletterCampaign, NewsletterIssue, NewsletterSubscriber

NEWSLETTER_CONFIRM_SALT = "hillside-newsletter-confirm-v1"
NEWSLETTER_UNSUB_SALT = "hillside-newsletter-unsub-v1"


def _send_confirmation_email(subscriber: NewsletterSubscriber) -> None:
    token = TimestampSigner(salt=NEWSLETTER_CONFIRM_SALT).sign(str(subscriber.public_id))
    confirm_url = f"{settings.SITE_BASE_URL}{reverse('newsletter:confirm', kwargs={'token': token})}"
    unsub_token = TimestampSigner(salt=NEWSLETTER_UNSUB_SALT).sign(str(subscriber.public_id))
    unsub_url = f"{settings.SITE_BASE_URL}{reverse('newsletter:unsubscribe', kwargs={'token': unsub_token})}"
    send_mail(
        subject="Confirm your newsletter subscription — Hillside Junior Academy",
        message=(
            f"Hello {subscriber.name},\n\n"
            "Please confirm your subscription to the Hillside Junior Academy newsletter:\n"
            f"{confirm_url}\n\n"
            "If you did not request this, you can ignore this email or unsubscribe immediately:\n"
            f"{unsub_url}\n"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[subscriber.email],
        fail_silently=False,
    )


def newsletter_archive_view(request):
    issues = NewsletterIssue.objects.filter(status=NewsletterIssue.Status.PUBLISHED)
    form = NewsletterSubscribeForm()
    return render(
        request,
        "public/newsletter_archive.html",
        {
            "issues": issues,
            "subscribe_form": form,
            "active_nav": "news",
        },
    )


@require_POST
def newsletter_subscribe_view(request):
    if not check_rate_limit(request, "newsletter_subscribe", limit=6, window_seconds=300):
        messages.error(request, "Too many subscription requests. Please try again in a few minutes.")
        return redirect("newsletter:archive")

    form = NewsletterSubscribeForm(request.POST)
    if form.is_valid():
        email = form.cleaned_data["email"]
        subscriber, created = NewsletterSubscriber.objects.get_or_create(
            email=email,
            defaults={
                "name": form.cleaned_data["name"],
                "whatsapp_number": form.cleaned_data.get("whatsapp_number", ""),
                "consent_recorded": True,
                "consent_at": timezone.now(),
                "consent_ip": get_client_ip(request),
                "status": NewsletterSubscriber.Status.PENDING,
            },
        )
        if not created:
            subscriber.name = form.cleaned_data["name"]
            subscriber.whatsapp_number = form.cleaned_data.get("whatsapp_number", "")
            subscriber.consent_recorded = True
            subscriber.consent_at = timezone.now()
            subscriber.consent_ip = get_client_ip(request)
            if subscriber.status == NewsletterSubscriber.Status.UNSUBSCRIBED:
                subscriber.status = NewsletterSubscriber.Status.PENDING
            subscriber.save()

        _send_confirmation_email(subscriber)
        messages.success(
            request,
            "Please check your email inbox and click the confirmation link to complete your subscription.",
        )
    else:
        messages.error(request, "Please check your name, email address, and consent checkbox and try again.")
    return redirect(request.META.get("HTTP_REFERER") or reverse("newsletter:archive"))


def newsletter_confirm_view(request, token: str):
    signer = TimestampSigner(salt=NEWSLETTER_CONFIRM_SALT)
    status = "success"
    try:
        public_id = signer.unsign(token, max_age=60 * 60 * 48)
        sub = get_object_or_404(NewsletterSubscriber, public_id=public_id)
        sub.status = NewsletterSubscriber.Status.CONFIRMED
        sub.confirmed_at = timezone.now()
        sub.save(update_fields=["status", "confirmed_at"])
    except (SignatureExpired, BadSignature, ValueError):
        status = "invalid"

    return render(request, "public/newsletter_status.html", {"mode": "confirm", "status": status})


def newsletter_unsubscribe_view(request, token: str):
    signer = TimestampSigner(salt=NEWSLETTER_UNSUB_SALT)
    status = "success"
    try:
        public_id = signer.unsign(token)
        sub = get_object_or_404(NewsletterSubscriber, public_id=public_id)
        sub.status = NewsletterSubscriber.Status.UNSUBSCRIBED
        sub.unsubscribed_at = timezone.now()
        sub.save(update_fields=["status", "unsubscribed_at"])
    except (BadSignature, ValueError):
        status = "invalid"

    return render(request, "public/newsletter_status.html", {"mode": "unsubscribe", "status": status})


@role_required(User.Role.ADMIN)
def newsletter_admin_manage_view(request):
    issue_form = NewsletterIssueForm(prefix="issue")
    campaign_form = NewsletterCampaignForm(prefix="campaign")

    if request.method == "POST":
        if "upload_issue" in request.POST:
            issue_form = NewsletterIssueForm(request.POST, request.FILES, prefix="issue")
            if issue_form.is_valid():
                issue = issue_form.save()
                messages.success(request, f"Newsletter '{issue.title}' published to archive.")
                return redirect("newsletter:admin_manage")
        elif "send_campaign" in request.POST:
            campaign_form = NewsletterCampaignForm(request.POST, prefix="campaign")
            if campaign_form.is_valid():
                campaign: NewsletterCampaign = campaign_form.save(commit=False)
                recipients: dict[str, str] = {}

                if campaign.audience in {
                    NewsletterCampaign.Audience.SUBSCRIBERS,
                    NewsletterCampaign.Audience.ALL,
                }:
                    for sub in NewsletterSubscriber.objects.filter(status=NewsletterSubscriber.Status.CONFIRMED):
                        unsub_token = TimestampSigner(salt=NEWSLETTER_UNSUB_SALT).sign(str(sub.public_id))
                        unsub_url = f"{settings.SITE_BASE_URL}{reverse('newsletter:unsubscribe', kwargs={'token': unsub_token})}"
                        recipients[sub.email] = (
                            f"{campaign.body}\n\n---\nUnsubscribe: {unsub_url}"
                        )

                if campaign.audience in {
                    NewsletterCampaign.Audience.PARENTS,
                    NewsletterCampaign.Audience.ALL,
                }:
                    for parent in User.objects.filter(role=User.Role.PARENT, is_active=True, email_verified=True):
                        recipients.setdefault(parent.email, campaign.body)

                for recipient_email, msg_body in recipients.items():
                    send_mail(
                        subject=campaign.subject,
                        message=msg_body,
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[recipient_email],
                        fail_silently=True,
                    )

                campaign.sent_count = len(recipients)
                campaign.sent_by = request.user
                campaign.sent_at = timezone.now()
                campaign.save()

                log_audit_event(
                    action=AuditLog.Action.RECORD_CREATED,
                    summary=f"Sent newsletter campaign '{campaign.subject}' to {campaign.sent_count} recipient(s)",
                    actor=request.user,
                    request=request,
                    target_model="newsletter.NewsletterCampaign",
                    target_id=str(campaign.public_id),
                )
                messages.success(
                    request,
                    f"Newsletter campaign '{campaign.subject}' sent to {campaign.sent_count} recipient(s).",
                )
                return redirect("newsletter:admin_manage")

    return render(
        request,
        "portals/cms/newsletter_manage.html",
        {
            "portal_title": "Newsletter Archive & Campaigns",
            "issue_form": issue_form,
            "campaign_form": campaign_form,
            "issues": NewsletterIssue.objects.all(),
            "subscribers": NewsletterSubscriber.objects.all()[:100],
            "confirmed_count": NewsletterSubscriber.objects.filter(status=NewsletterSubscriber.Status.CONFIRMED).count(),
            "campaigns": NewsletterCampaign.objects.all()[:20],
        },
    )
