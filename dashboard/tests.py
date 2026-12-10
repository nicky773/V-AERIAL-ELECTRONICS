import datetime
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from dashboard.views import _change_percent
from orders.models import Order, OrderItem
from store.models import Category, Product


class ChangePercentTests(TestCase):
    def test_no_previous_figure_means_nothing_to_compare(self):
        self.assertIsNone(_change_percent(500, 0))

    def test_percent_change_against_previous_figure(self):
        self.assertEqual(_change_percent(150, 100), 50.0)
        self.assertEqual(_change_percent(50, 100), -50.0)


class DashboardTestCase(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('dashboard_staff', is_staff=True, is_superuser=True)
        self.customer = User.objects.create_user('dashboard_customer')
        self.client.force_login(self.staff)

    def make_order(self, total, when=None, payment_status='paid', status='delivered'):
        order = Order.objects.create(
            user=self.customer, customer_name='Test customer', phone='0780000000', address='Kigali',
            total=Decimal(total), payment_status=payment_status, status=status,
        )
        if when is not None:
            # created_at is set automatically on create, so move the order to the wanted day.
            Order.objects.filter(pk=order.pk).update(
                created_at=timezone.make_aware(datetime.datetime.combine(when, datetime.time(12)))
            )
        return order


class DashboardComparisonTests(DashboardTestCase):
    def test_this_month_so_far_is_compared_with_the_same_days_last_month(self):
        self.make_order(1000, when=datetime.date(2026, 2, 5))   # inside the same days last month
        self.make_order(9000, when=datetime.date(2026, 2, 20))  # after today's day last month: not compared
        self.make_order(3000, when=datetime.date(2026, 3, 2))   # this month so far

        with mock.patch('django.utils.timezone.localdate', return_value=datetime.date(2026, 3, 10)):
            response = self.client.get(reverse('admin_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(float(response.context['revenue_change']), 200.0)
        self.assertEqual(float(response.context['orders_change']), 0.0)


class DashboardCategoryTests(DashboardTestCase):
    def test_categories_past_the_top_four_are_grouped_as_other(self):
        order = self.make_order(12000)
        for index, amount in enumerate([5000, 3000, 2000, 1000, 500, 500]):
            category = Category.objects.create(name=f'Category {index}', slug=f'category-{index}')
            product = Product.objects.create(
                category=category, name=f'Product {index}', slug=f'product-{index}',
                description='Test product', price=Decimal(amount), stock=10,
            )
            OrderItem.objects.create(order=order, product=product, quantity=1, price=Decimal(amount))

        response = self.client.get(reverse('admin_dashboard'))

        rows = response.context['category_rows']
        self.assertEqual(
            [row['name'] for row in rows],
            ['Category 0', 'Category 1', 'Category 2', 'Category 3', 'Other'],
        )
        self.assertEqual([row['percent'] for row in rows], [42, 25, 17, 8, 8])
        self.assertEqual(sum(row['percent'] for row in rows), 100)


class DashboardAttentionTests(DashboardTestCase):
    def test_unpaid_orders_are_counted_but_cancelled_ones_are_not(self):
        self.make_order(1000, payment_status='pending', status='pending')
        self.make_order(2000, payment_status='pending', status='cancelled')
        self.make_order(3000, payment_status='paid', status='confirmed')

        response = self.client.get(reverse('admin_dashboard'))

        self.assertEqual(response.context['unpaid_orders'], 1)
