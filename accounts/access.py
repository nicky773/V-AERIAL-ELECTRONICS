"""Who counts as an administrator.

Only superusers are administrators. Every other account, including staff accounts
that are not superusers, is a customer and goes to the customer account page.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect


def is_admin(user):
    return bool(user and user.is_authenticated and user.is_active and user.is_superuser)


def admin_required(view):
    """Like staff_member_required, but only superusers get in. Everyone else goes to their account."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not is_admin(request.user):
            return redirect('account')
        return view(request, *args, **kwargs)
    return wrapper
