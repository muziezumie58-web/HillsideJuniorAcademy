"""Authentication, email verification, and TOTP 2FA views."""

import base64
import io
from urllib.parse import urlsplit, urlunsplit

import pyotp
import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.http import Http404
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.audit.models import AuditLog
from apps.audit.services import get_client_ip, log_audit_event

from .decorators import role_required
from .forms import (
    LoginForm,
    ParentRegistrationForm,
    ProfileUpdateForm,
    TeacherAccountCreateForm,
    TOTPVerifyForm,
)
from .models import User

EMAIL_SIGNER_SALT = "hillside-email-verification-v1"
EMAIL_TOKEN_MAX_AGE = 60 * 60 * 24  # 24 hours

DEVELOPMENT_DEMO_ACCOUNTS = {
    User.Role.ADMIN: "admin@hillsidejunior.ac.zw",
    User.Role.HEADMISTRESS: "headmistress@hillsidejunior.ac.zw",
    User.Role.TEACHER: "teacher@hillsidejunior.ac.zw",
    User.Role.PARENT: "parent@hillsidejunior.ac.zw",
}


@role_required(User.Role.ADMIN)
def admin_teacher_create_view(request):
    form = TeacherAccountCreateForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        teacher = form.save(commit=False)
        teacher.role = User.Role.TEACHER
        teacher.email_verified = True
        teacher.email_verified_at = timezone.now()
        teacher.set_password(form.cleaned_data["password1"])
        teacher.save()
        log_audit_event(
            action=AuditLog.Action.RECORD_CREATED,
            summary=f"Teacher account created for {teacher.email}",
            actor=request.user,
            request=request,
            target_model="accounts.User",
            target_id=str(teacher.public_id),
            after_data={"role": teacher.role, "profile_picture_added": bool(teacher.profile_picture)},
        )
        messages.success(request, f"Teacher account created for {teacher.full_name}.")
        return redirect("school:admin_dashboard")
    return render(request, "portals/teacher_account_form.html", {"form": form})


def _send_verification_email(request, user: User) -> str:
    """Sign a verification token and dispatch the verification email."""
    signer = TimestampSigner(salt=EMAIL_SIGNER_SALT)
    token = signer.sign(str(user.public_id))
    verify_path = reverse("accounts:verify_email", kwargs={"token": token})
    verify_url = f"{settings.SITE_BASE_URL}{verify_path}"

    subject = "Verify your email — Hillside Junior Academy"
    body = render_to_string(
        "emails/verify_email.txt",
        {"user": user, "verify_url": verify_url},
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    return verify_url


def _qr_code_data_uri(provisioning_uri: str) -> str:
    """Render a TOTP provisioning URI as a base64 PNG data URI locally."""
    qr = qrcode.QRCode(version=1, box_size=6, border=2)
    qr.add_data(provisioning_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111111", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _development_quick_login_enabled(request) -> bool:
    host = (urlsplit(f"//{request.get_host()}").hostname or "").lower()
    return settings.DEBUG and (
        host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")
    )


STAFF_PORTAL_META = {
    User.Role.TEACHER: {
        "kicker": "Staff Portal Access — Teaching Staff",
        "heading": "Teacher Portal Sign In",
        "lead": "Sign in with your school staff email and password to manage class rosters, daily attendance, and learner marks.",
        "placeholder": "teacher@example.org",
        "role_label": "Teacher",
        "requires_2fa_note": False,
    },
    User.Role.ADMIN: {
        "kicker": "Staff Portal Access — School Office",
        "heading": "School Office Admin Sign In",
        "lead": "Authorized School Office Administrators only. Two-factor authentication (TOTP) is mandatory.",
        "placeholder": "admin@example.org",
        "role_label": "School Office Admin",
        "requires_2fa_note": True,
    },
    User.Role.HEADMISTRESS: {
        "kicker": "Leadership Portal Access",
        "heading": "Headmistress Portal Sign In",
        "lead": "Authorized Headmistress oversight access only. Two-factor authentication (TOTP) is mandatory.",
        "placeholder": "headmistress@example.org",
        "role_label": "Headmistress",
        "requires_2fa_note": True,
    },
}


def _complete_login_flow(
    request,
    user: User,
    next_url: str,
    development_quick_login: bool = False,
):
    """Shared post-authentication session setup, audit logging, and 2FA gating."""
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    user.last_login_ip = get_client_ip(request)
    user.save(update_fields=["last_login_ip"])

    request.session["totp_verified"] = development_quick_login
    if development_quick_login:
        request.session["development_quick_login"] = True
    else:
        request.session.pop("development_quick_login", None)

    log_audit_event(
        action=AuditLog.Action.AUTH_LOGIN,
        summary=(
            f"Development quick sign-in for {user.email}"
            if development_quick_login
            else f"Successful password sign-in for {user.email}"
        ),
        actor=user,
        request=request,
        target_model="accounts.User",
        target_id=str(user.public_id),
    )

    if not user.email_verified and not user.is_superuser:
        return redirect("accounts:verify_email_sent")

    if development_quick_login:
        if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}):
            return redirect(next_url)
        return redirect("accounts:dashboard_redirect")

    if user.requires_2fa and not user.totp_enabled:
        messages.info(
            request,
            "Two-factor authentication is mandatory for your role. Please set it up now.",
        )
        return redirect("accounts:two_factor_setup")

    if user.requires_2fa or user.totp_enabled:
        verify_url = reverse("accounts:two_factor_verify")
        if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}):
            return redirect(f"{verify_url}?next={next_url}")
        return redirect(verify_url)

    if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}):
        return redirect(next_url)
    return redirect("accounts:dashboard_redirect")


def login_view(request):
    """Public Parent & Guardian Portal sign-in (staff use dedicated /teacher, /admin, /headmistress links)."""
    if request.user.is_authenticated:
        return redirect("accounts:dashboard_redirect")

    next_url = request.GET.get("next") or request.POST.get("next") or ""
    form = LoginForm(request=request, data=request.POST or None)

    if request.method == "POST" and form.is_valid():
        user: User = form.get_user()
        if user.role != User.Role.PARENT and not user.is_superuser:
            log_audit_event(
                action=AuditLog.Action.AUTH_LOGIN_FAILED,
                summary=f"Staff account {user.email} blocked on public Parent Login route",
                actor=user,
                actor_email=user.email,
                request=request,
                target_model="accounts.User",
                target_id=str(user.public_id),
            )
            form.add_error(
                None,
                "This page is for Parent & Guardian accounts. Staff members must sign in via their dedicated school portal link.",
            )
        else:
            return _complete_login_flow(request, user, next_url)

    return render(
        request,
        "accounts/login.html",
        {
            "form": form,
            "next": next_url,
            "development_quick_login": _development_quick_login_enabled(request),
        },
    )


def staff_login_view(request, portal_role: str):
    """Dedicated unlisted extension sign-in page for /teacher/, /admin/, and /headmistress/."""
    meta = {
        **STAFF_PORTAL_META[portal_role],
        "requires_2fa_note": (
            STAFF_PORTAL_META[portal_role]["requires_2fa_note"]
            and getattr(settings, "ENFORCE_MANDATORY_2FA", True)
        ),
    }
    base_domain = settings.PORTAL_BASE_DOMAIN
    expected_host = f"{portal_role}.{base_domain}"
    current_host = (urlsplit(f"//{request.get_host()}").hostname or "").lower()
    if settings.PORTAL_SUBDOMAINS_ENABLED and current_host != expected_host and (
        current_host == base_domain
        or current_host == f"www.{base_domain}"
        or current_host.endswith(f".{base_domain}")
        or current_host in {"127.0.0.1", "0.0.0.0"}
    ):
        current_url = urlsplit(request.build_absolute_uri())
        port = current_url.port
        netloc = expected_host
        if port and port != (443 if current_url.scheme == "https" else 80):
            netloc = f"{netloc}:{port}"
        return redirect(
            urlunsplit(
                (
                    current_url.scheme,
                    netloc,
                    current_url.path,
                    current_url.query,
                    "",
                )
            )
        )

    if request.user.is_authenticated:
        if request.user.role == portal_role or request.user.is_superuser:
            return redirect("accounts:dashboard_redirect")
        messages.warning(
            request,
            "You are currently signed in with another role. Sign out first to switch portals.",
        )
        return redirect("accounts:dashboard_redirect")

    next_url = request.GET.get("next") or request.POST.get("next") or ""
    form = LoginForm(request=request, data=request.POST or None)
    form.fields["email"].widget.attrs["placeholder"] = meta["placeholder"]

    if request.method == "POST" and form.is_valid():
        user: User = form.get_user()
        if user.role != portal_role and not user.is_superuser:
            log_audit_event(
                action=AuditLog.Action.AUTH_LOGIN_FAILED,
                summary=f"Role mismatch on /{portal_role}/ login page for {user.email}",
                actor=user,
                actor_email=user.email,
                request=request,
                target_model="accounts.User",
                target_id=str(user.public_id),
            )
            form.add_error(
                None,
                f"Access restricted: this sign-in link is reserved for {meta['role_label']} accounts.",
            )
        else:
            return _complete_login_flow(request, user, next_url)

    return render(
        request,
        "accounts/staff_login.html",
        {
            "form": form,
            "next": next_url,
            "portal_role": portal_role,
            "meta": meta,
            "development_quick_login": _development_quick_login_enabled(request),
        },
    )


@require_POST
def development_quick_login_view(request, portal_role: str):
    """Sign in to a fixed seeded demo account on a local development server only."""
    if not _development_quick_login_enabled(request):
        raise Http404

    demo_email = DEVELOPMENT_DEMO_ACCOUNTS.get(portal_role)
    if demo_email is None:
        raise Http404

    if request.user.is_authenticated:
        if request.user.role != portal_role:
            messages.warning(
                request,
                "You are currently signed in with another role. Sign out first to switch portals.",
            )
        return redirect("accounts:dashboard_redirect")

    user = User.objects.filter(
        email=demo_email,
        role=portal_role,
        is_active=True,
        email_verified=True,
        is_superuser=False,
    ).first()
    if user is None:
        messages.error(
            request,
            "The local demo account is not available. Run the development seed commands first.",
        )
        login_url_name = {
            User.Role.ADMIN: "admin_login",
            User.Role.HEADMISTRESS: "headmistress_login",
            User.Role.TEACHER: "teacher_login",
            User.Role.PARENT: "accounts:login",
        }[portal_role]
        return redirect(login_url_name)

    next_url = request.POST.get("next", "")
    return _complete_login_flow(
        request,
        user,
        next_url,
        development_quick_login=True,
    )


@require_POST
def logout_view(request):
    """Sign out securely via POST only, record audit event, and return to the matching portal login."""
    redirect_target = "accounts:login"
    if request.user.is_authenticated:
        role = request.user.role
        if role == User.Role.TEACHER:
            redirect_target = "teacher_login"
        elif role == User.Role.ADMIN:
            redirect_target = "admin_login"
        elif role == User.Role.HEADMISTRESS:
            redirect_target = "headmistress_login"

        log_audit_event(
            action=AuditLog.Action.AUTH_LOGOUT,
            summary=f"Signed out: {request.user.email}",
            actor=request.user,
            request=request,
            target_model="accounts.User",
            target_id=str(request.user.public_id),
        )
    logout(request)
    messages.success(request, "You have been signed out safely.")
    return redirect(redirect_target)


def register_parent_view(request):
    """Self-service registration for Parent / Guardian accounts."""
    if request.user.is_authenticated:
        return redirect("accounts:dashboard_redirect")

    form = ParentRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user: User = form.save(commit=False)
        user.email = form.cleaned_data["email"]
        user.role = User.Role.PARENT
        user.email_verified = False
        user.data_consent_accepted = True
        user.data_consent_at = timezone.now()
        user.set_password(form.cleaned_data["password1"])
        user.save()

        _send_verification_email(request, user)

        log_audit_event(
            action=AuditLog.Action.AUTH_REGISTER,
            summary=f"Parent account registered: {user.email}",
            actor=user,
            request=request,
            target_model="accounts.User",
            target_id=str(user.public_id),
        )

        request.session["pending_verification_email"] = user.email
        return redirect("accounts:verify_email_sent")

    return render(request, "accounts/register.html", {"form": form})


def verify_email_sent_view(request):
    """Inform the user to check their email for the verification link."""
    email = request.session.get("pending_verification_email") or (
        request.user.email if request.user.is_authenticated else ""
    )
    return render(
        request,
        "accounts/verify_email_sent.html",
        {"pending_email": email},
    )


@require_POST
def resend_verification_view(request):
    """Resend email verification link for unverified accounts."""
    email = ""
    if request.user.is_authenticated:
        email = request.user.email
    else:
        email = request.session.get("pending_verification_email", "")

    if email:
        user = User.objects.filter(email=email, email_verified=False).first()
        if user:
            _send_verification_email(request, user)
    messages.success(
        request,
        "If an unverified account matches that email, a fresh verification link has been sent.",
    )
    return redirect("accounts:verify_email_sent")


def verify_email_view(request, token: str):
    """Validate signed email verification token and activate portal access."""
    signer = TimestampSigner(salt=EMAIL_SIGNER_SALT)
    status = "success"
    error_reason = ""

    try:
        public_id = signer.unsign(token, max_age=EMAIL_TOKEN_MAX_AGE)
        user = User.objects.get(public_id=public_id)
        if not user.email_verified:
            user.email_verified = True
            user.email_verified_at = timezone.now()
            user.save(update_fields=["email_verified", "email_verified_at"])
            log_audit_event(
                action=AuditLog.Action.AUTH_EMAIL_VERIFIED,
                summary=f"Email verified for {user.email}",
                actor=user,
                request=request,
                target_model="accounts.User",
                target_id=str(user.public_id),
            )
    except SignatureExpired:
        status = "expired"
        error_reason = "This verification link has expired. Please request a new one."
    except (BadSignature, User.DoesNotExist, ValueError):
        status = "invalid"
        error_reason = "This verification link is invalid or has already been used."

    return render(
        request,
        "accounts/verify_email.html",
        {"status": status, "error_reason": error_reason},
    )


@login_required
def two_factor_setup_view(request):
    """Set up TOTP 2FA (mandatory for Admin & Headmistress, optional for others)."""
    user: User = request.user
    if user.totp_enabled:
        messages.info(request, "Two-factor authentication is already active on your account.")
        return redirect("accounts:profile")

    # Persist secret in session during setup until confirmed by a valid code
    pending_secret = request.session.get("pending_totp_secret")
    if not pending_secret:
        pending_secret = pyotp.random_base32()
        request.session["pending_totp_secret"] = pending_secret

    provisioning_uri = pyotp.totp.TOTP(pending_secret).provisioning_uri(
        name=user.email,
        issuer_name="Hillside Junior Academy",
    )
    qr_data_uri = _qr_code_data_uri(provisioning_uri)
    form = TOTPVerifyForm(request.POST or None)
    backup_codes = None

    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["code"].strip().replace(" ", "")
        totp = pyotp.TOTP(pending_secret)
        if totp.verify(code, valid_window=1):
            user.totp_secret = pending_secret
            user.totp_enabled = True
            backup_codes = user.generate_backup_codes()
            user.save(
                update_fields=[
                    "totp_secret_encrypted",
                    "totp_enabled",
                    "totp_backup_codes_hash",
                ]
            )
            request.session.pop("pending_totp_secret", None)
            request.session["totp_verified"] = True

            log_audit_event(
                action=AuditLog.Action.AUTH_2FA_ENABLED,
                summary=f"TOTP 2FA enabled for {user.email}",
                actor=user,
                request=request,
                target_model="accounts.User",
                target_id=str(user.public_id),
            )
            messages.success(
                request,
                "Two-factor authentication is now enabled. Store your recovery codes safely.",
            )
            return render(
                request,
                "accounts/two_factor_setup.html",
                {
                    "backup_codes": backup_codes,
                    "setup_complete": True,
                },
            )

        form.add_error("code", "That 6-digit code did not match. Check your device clock and try again.")
        log_audit_event(
            action=AuditLog.Action.AUTH_2FA_FAILED,
            summary=f"2FA setup verification failed for {user.email}",
            actor=user,
            request=request,
            target_model="accounts.User",
            target_id=str(user.public_id),
        )

    return render(
        request,
        "accounts/two_factor_setup.html",
        {
            "form": form,
            "qr_data_uri": qr_data_uri,
            "manual_secret": pending_secret,
            "setup_complete": False,
        },
    )


@login_required
def two_factor_verify_view(request):
    """Verify 6-digit TOTP or single-use recovery code after password sign-in."""
    user: User = request.user
    if not user.totp_enabled:
        if user.requires_2fa:
            return redirect("accounts:two_factor_setup")
        return redirect("accounts:dashboard_redirect")

    if request.session.get("totp_verified"):
        return redirect("accounts:dashboard_redirect")

    next_url = request.GET.get("next") or request.POST.get("next") or ""
    form = TOTPVerifyForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["code"]
        if user.verify_totp_code(code):
            request.session["totp_verified"] = True
            if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}):
                return redirect(next_url)
            return redirect("accounts:dashboard_redirect")

        form.add_error("code", "Invalid authentication or recovery code.")
        log_audit_event(
            action=AuditLog.Action.AUTH_2FA_FAILED,
            summary=f"2FA challenge failed for {user.email}",
            actor=user,
            request=request,
            target_model="accounts.User",
            target_id=str(user.public_id),
        )

    return render(
        request,
        "accounts/two_factor_verify.html",
        {"form": form, "next": next_url},
    )


@login_required
@require_POST
def two_factor_disable_view(request):
    """Allow optional roles (Teacher/Parent) to disable 2FA; block Admin/Headmistress."""
    user: User = request.user
    if user.requires_2fa:
        messages.error(
            request,
            "Two-factor authentication is mandatory for Admin and Headmistress accounts.",
        )
        return redirect("accounts:profile")

    user.totp_enabled = False
    user.totp_secret = ""
    user.totp_backup_codes_hash = []
    user.save(
        update_fields=[
            "totp_enabled",
            "totp_secret_encrypted",
            "totp_backup_codes_hash",
        ]
    )
    request.session["totp_verified"] = False

    log_audit_event(
        action=AuditLog.Action.AUTH_2FA_DISABLED,
        summary=f"TOTP 2FA disabled by {user.email}",
        actor=user,
        request=request,
        target_model="accounts.User",
        target_id=str(user.public_id),
    )
    messages.success(request, "Two-factor authentication has been turned off.")
    return redirect("accounts:profile")


@login_required
def profile_view(request):
    """View and update own profile & 2FA security settings."""
    user: User = request.user
    if (user.requires_2fa or user.totp_enabled) and not request.session.get("totp_verified"):
        if user.requires_2fa and not user.totp_enabled:
            return redirect("accounts:two_factor_setup")
        return redirect("accounts:two_factor_verify")

    form = ProfileUpdateForm(request.POST or None, instance=user)
    if request.method == "POST" and form.is_valid():
        before = {"full_name": user.full_name, "phone": user.phone}
        updated = form.save()
        after = {"full_name": updated.full_name, "phone": updated.phone}
        log_audit_event(
            action=AuditLog.Action.RECORD_UPDATED,
            summary=f"Updated own profile: {updated.email}",
            actor=updated,
            request=request,
            target_model="accounts.User",
            target_id=str(updated.public_id),
            before_data=before,
            after_data=after,
        )
        messages.success(request, "Your profile details have been updated.")
        return redirect("accounts:profile")

    return render(
        request,
        "accounts/profile.html",
        {
            "form": form,
            "remaining_backup_codes": len(user.totp_backup_codes_hash or []),
        },
    )


@login_required
def dashboard_redirect_view(request):
    """Route authenticated user to the portal matching their role."""
    user: User = request.user
    if not user.email_verified and not user.is_superuser:
        return redirect("accounts:verify_email_sent")
    if user.requires_2fa and not user.totp_enabled:
        return redirect("accounts:two_factor_setup")
    if (user.requires_2fa or user.totp_enabled) and not request.session.get("totp_verified"):
        return redirect("accounts:two_factor_verify")
    return redirect(user.get_dashboard_url_name())
