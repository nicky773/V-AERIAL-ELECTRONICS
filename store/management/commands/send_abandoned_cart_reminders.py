from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from store.features import site_url
from store.models import Cart


class Command(BaseCommand):
    help = 'Email signed-in customers about items left in their cart. Each cart is reminded once.'

    def add_arguments(self, parser):
        parser.add_argument('--hours', type=int, default=24, help='How long a cart must be idle before a reminder is sent.')

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(hours=options['hours'])
        customers = (
            User.objects.filter(carts__reminded_at__isnull=True, carts__updated_at__lt=cutoff)
            .exclude(email='')
            .distinct()
        )
        sent = 0
        for user in customers:
            carts = Cart.objects.filter(user=user, reminded_at__isnull=True)
            if carts.filter(updated_at__gte=cutoff).exists():
                continue
            names = ', '.join(cart.product.name for cart in carts.select_related('product'))
            body = (
                f"Hello {user.first_name or 'there'},\n\n"
                f'You left these items in your AERIAL ELECTRONICS cart: {names}.\n\n'
                f"Complete your order here: {site_url('/cart/')}\n"
            )
            try:
                send_mail('Your cart is waiting', body, settings.DEFAULT_FROM_EMAIL, [user.email])
            except Exception as exc:
                self.stderr.write(f'Could not email customer {user.id}: {exc}')
                continue
            carts.update(reminded_at=timezone.now())
            sent += 1
        self.stdout.write(f'Sent {sent} cart reminder(s).')
