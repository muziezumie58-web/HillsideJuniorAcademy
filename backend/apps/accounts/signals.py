"""Signals to synchronize Django Groups and log security events."""

from django.contrib.auth.models import Group
from django.contrib.auth.signals import user_login_failed
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event

from .models import User


@receiver(post_save, sender=User)
def sync_user_role_group(sender, instance: User, created: bool, **kwargs) -> None:
    """Keep Django Group membership aligned with User.role."""
    role_group_names = {f"role_{choice[0]}" for choice in User.Role.choices}
    target_group_name = f"role_{instance.role}"
    target_group, _ = Group.objects.get_or_create(name=target_group_name)

    current_role_groups = instance.groups.filter(name__in=role_group_names)
    for grp in current_role_groups:
        if grp.name != target_group_name:
            instance.groups.remove(grp)
    if not instance.groups.filter(name=target_group_name).exists():
        instance.groups.add(target_group)


@receiver(user_login_failed)
def log_failed_login(sender, credentials, request, **kwargs) -> None:
    """Record failed login attempts in the append-only AuditLog."""
    attempted_email = (credentials or {}).get("username", "") or (credentials or {}).get("email", "")
    log_audit_event(
        action=AuditLog.Action.AUTH_LOGIN_FAILED,
        summary=f"Failed login attempt for {attempted_email or 'unknown account'}",
        actor_email=str(attempted_email)[:254],
        request=request,
        target_model="accounts.User",
    )
