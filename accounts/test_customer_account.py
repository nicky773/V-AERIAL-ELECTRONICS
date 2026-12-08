from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.views import _order_progress
from orders.models import Order, OrderItem
from store.models import Cart, Category, Product


def done_flags(steps):
    return [step['done'] for step in steps]


def current_index(steps):
    return next((index for index, step in enumerate(steps) if step['current']), None)


class OrderProgressTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('progress_customer')

    def make_order(self, status, payment_status):
        return Order.objects.create(
            user=self.user, phone='0780000000', address='Kigali', total=Decimal('1000'),
            status=status, payment_status=payment_status,
        )

    def test_unpaid_pending_order_is_waiting_for_payment(self):
        steps = _order_progress(self.make_order('pending', 'pending'))
        self.assertEqual(done_flags(steps), [True, False, False, False])
        self.assertEqual(current_index(steps), 1)

    def test_paid_confirmed_order_is_being_prepared(self):
        steps = _order_progress(self.make_order('confirmed', 'paid'))
        self.assertEqual(done_flags(steps), [True, True, True, False])
        self.assertEqual(current_index(steps), 3)

    def test_delivered_order_has_every_step_done(self):
        steps = _order_progress(self.make_order('delivered', 'paid'))
        self.assertEqual(done_flags(steps), [True, True, True, True])
        self.assertIsNone(current_index(steps))

    def test_cancelled_order_has_no_tracker(self):
        self.assertIsNone(_order_progress(self.make_order('cancelled', 'pending')))


class CustomerAccountPageTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user('account_customer', first_name='Test')
        category = Category.objects.create(name='Laptops', slug='laptops')
        self.laptop = Product.objects.create(
            category=category, name='Test Laptop', slug='test-laptop', description='Test product',
            price=Decimal('500000'), stock=5,
        )
        self.phone = Product.objects.create(
            category=category, name='Test Phone', slug='test-phone', description='Test product',
            price=Decimal('300000'), stock=5,
        )

    def make_order(self, user, total, payment_status, status):
        return Order.objects.create(
            user=user, phone='0780000000', address='Kigali', total=Decimal(total),
            payment_status=payment_status, status=status,
        )

    def test_account_page_needs_sign_in(self):
        response = self.client.get(reverse('account'))
        self.assertEqual(response.status_code, 302)

    def test_summary_uses_only_the_customers_own_orders(self):
        self.client.force_login(self.customer)
        paid = self.make_order(self.customer, '500000', 'paid', 'confirmed')
        OrderItem.objects.create(order=paid, product=self.laptop, quantity=1, price=Decimal('500000'))
        unpaid = self.make_order(self.customer, '300000', 'pending', 'pending')
        OrderItem.objects.create(order=unpaid, product=self.phone, quantity=1, price=Decimal('300000'))
        someone_else = User.objects.create_user('someone_else')
        other_order = self.make_order(someone_else, '900000', 'paid', 'delivered')
        OrderItem.objects.create(order=other_order, product=self.phone, quantity=1, price=Decimal('300000'))
        Cart.objects.create(user=self.customer, product=self.phone, quantity=2)

        response = self.client.get(reverse('account'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['active_orders'], 2)
        self.assertEqual(response.context['total_spent'], Decimal('500000'))
        self.assertEqual(response.context['device_count'], 1)
        self.assertEqual(list(response.context['device_products']), [self.laptop])
        self.assertEqual(response.context['cart_count'], 2)
        self.assertEqual(response.context['latest_order'], unpaid)
        self.assertNotContains(response, 'maps.google.com')
