"""Custom password complexity validator for Hillside Junior Academy."""

import re
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class ComplexityPasswordValidator:
    """Require uppercase, lowercase, numeric digit, and special character."""

    def validate(self, password: str, user=None) -> None:
        errors = []
        if not re.search(r"[A-Z]", password):
            errors.append(_("at least one uppercase letter"))
        if not re.search(r"[a-z]", password):
            errors.append(_("at least one lowercase letter"))
        if not re.search(r"\d", password):
            errors.append(_("at least one number"))
        if not re.search(r"[^A-Za-z0-9]", password):
            errors.append(_("at least one symbol (e.g. !@#$%)"))
        if errors:
            raise ValidationError(
                _("Your password must contain %(requirements)s.")
                % {"requirements": ", ".join(errors)},
                code="password_too_weak",
            )

    def get_help_text(self) -> str:
        return _(
            "Your password must include an uppercase letter, a lowercase letter, "
            "a number, and a symbol."
        )
