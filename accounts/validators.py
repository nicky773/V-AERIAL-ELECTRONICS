import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class StrongPasswordValidator:
    """Require an uppercase letter, a lowercase letter, a number and a special character.

    Length is checked by Django's MinimumLengthValidator, and common or numeric-only
    passwords by the other validators in AUTH_PASSWORD_VALIDATORS.
    """

    RULES = (
        (re.compile(r'[A-Z]'), 'Password must include at least one uppercase letter (A–Z).'),
        (re.compile(r'[a-z]'), 'Password must include at least one lowercase letter (a–z).'),
        (re.compile(r'[0-9]'), 'Password must include at least one number (0–9).'),
        (re.compile(r'[^A-Za-z0-9\s]'), 'Password must include at least one special character (for example ! @ # $ % &).'),
    )

    def validate(self, password, user=None):
        errors = [_(message) for pattern, message in self.RULES if not pattern.search(password)]
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return _(
            'Your password must include an uppercase letter, a lowercase letter, '
            'a number and a special character.'
        )
