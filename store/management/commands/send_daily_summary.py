from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.db.models import Sum
from django.utils import timezone

from orders.models import Order
from store.models import Product, SiteSettings


class Command(BaseCommand):
    help = "Email today's orders, paid sales and low-stock products to the business email in website settings."

    def handle(self, *args, **options):
        site = SiteSettings.get_settings()
        if not site.email:
            self.stdout.write('No business email is set in website settings, so nothing was sent.')
            return
        today = timezone.localdate()
        orders = Order.objects.filter(created_at__date=today)
        paid = orders.filter(payment_status='paid')
        revenue = paid.aggregate(total=Sum('total'))['total'] or 0
        low_stock = Product.objects.filter(stock__lte=3).order_by('stock', 'name')
        lines = [
            f'Daily summary for {today:%d %b %Y}',
            '',
            f'Orders placed: {orders.count()}',
            f'Paid orders: {paid.count()}',
            f'Paid sales: RWF {revenue:,.0f}',
            '',
            'Low stock (3 or fewer):',
        ]
        lines += [f'- {product.name}: {product.stock} left' for product in low_stock] or ['- None']
        send_mail(f'Daily summary {today:%d %b %Y}', '\n'.join(lines), settings.DEFAULT_FROM_EMAIL, [site.email])
        self.stdout.write('Daily summary sent.')
