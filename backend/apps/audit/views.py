"""Audit log viewer restricted strictly to Admin and Headmistress roles."""

from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from apps.accounts.decorators import role_required
from apps.accounts.models import User

from .models import AuditLog


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def audit_log_list_view(request):
    """Display paginated, filterable append-only audit logs."""
    queryset = AuditLog.objects.select_related("actor").all()

    action_filter = request.GET.get("action", "").strip()
    search_query = request.GET.get("q", "").strip()

    if action_filter:
        queryset = queryset.filter(action=action_filter)
    if search_query:
        queryset = queryset.filter(
            Q(actor_email__icontains=search_query)
            | Q(summary__icontains=search_query)
            | Q(target_model__icontains=search_query)
            | Q(ip_address__icontains=search_query)
        )

    paginator = Paginator(queryset, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "portals/audit_log_list.html",
        {
            "page_obj": page_obj,
            "action_choices": AuditLog.Action.choices,
            "selected_action": action_filter,
            "search_query": search_query,
        },
    )
