"""Template context processor exposing single-school branding and current term."""

from django.db.utils import OperationalError, ProgrammingError

from .models import SchoolProfile, Term


def school_context(request):
    """Provide `school_profile` and `current_term` safely across templates."""
    profile = None
    current_term = None
    try:
        profile = SchoolProfile.objects.first()
        current_term = Term.objects.select_related("academic_year").filter(is_current=True).first()
    except (OperationalError, ProgrammingError):
        pass

    if profile is None:
        profile = SchoolProfile()

    return {
        "school_profile": profile,
        "current_term": current_term,
    }
