import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from .features import site_url

logger = logging.getLogger(__name__)


def send_restock_alerts(product):
    """Email each person who asked to hear when this product is back. Each alert is sent once."""
    alerts = list(product.stock_alerts.filter(notified_at__isnull=True))
    if not alerts:
        return
    link = site_url(reverse('product_detail', args=[product.slug]))
    body = f'Good news: {product.name} is back in stock.\n\nSee it here: {link}\n'
    for alert in alerts:
        try:
            send_mail(f'{product.name} is back in stock', body, settings.DEFAULT_FROM_EMAIL, [alert.email])
        except Exception:
            logger.exception('Could not send a restock alert for product %s', product.id)
            continue
        alert.notified_at = timezone.now()
        alert.save(update_fields=['notified_at'])
