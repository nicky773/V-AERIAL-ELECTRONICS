from django.conf import settings

from store.features import whatsapp_link
from store.models import SiteSettings


def site_settings(request):
    return {
        'site_settings': SiteSettings.get_settings(),
        'whatsapp_link': whatsapp_link(),
        'analytics_id': settings.GOOGLE_ANALYTICS_ID,
    }


def admin_nav(request):
    """Counts for the admin sidebar and top bar. Only queried on admin pages, for staff users."""
    user = getattr(request, 'user', None)
    if not (user and user.is_authenticated and user.is_staff and request.path.startswith('/admin-panel')):
        return {}
    from messaging.models import CustomerMessage
    from orders.models import Order
    return {
        'admin_nav': {
            'pending_orders': Order.objects.filter(status='pending').count(),
            'unread_messages': CustomerMessage.objects.filter(replied=False).count(),
        }
    }
