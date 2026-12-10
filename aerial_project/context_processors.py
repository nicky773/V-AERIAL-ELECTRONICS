from django.conf import settings

from accounts.access import is_admin
from store.features import whatsapp_link
from store.models import SiteSettings


# The floating button opens a chat with the business phone and asks about the business.
WELCOME_MESSAGE = 'Hello AERIAL ELECTRONICS, I visited your website and would like to ask about your business.'


def site_settings(request):
    return {
        'site_settings': SiteSettings.get_settings(),
        'whatsapp_link': whatsapp_link(WELCOME_MESSAGE),
        'analytics_id': settings.GOOGLE_ANALYTICS_ID,
    }


def admin_nav(request):
    """Counts for the admin sidebar and top bar. Only queried on admin pages, for staff users."""
    user = getattr(request, 'user', None)
    if not (is_admin(user) and request.path.startswith('/admin-panel')):
        return {}
    from messaging.models import CustomerMessage
    from orders.models import Order
    return {
        'admin_nav': {
            'pending_orders': Order.objects.filter(status='pending').count(),
            'unread_messages': CustomerMessage.objects.filter(replied=False).count(),
        }
    }
