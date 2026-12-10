import os
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from orders.models import Order
from payments.models import Payment


class BankPaymentDetailsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='payer@example.com', email='payer@example.com', password='Strong-test-password-42!')
        self.client.force_login(self.user)
        self.order = Order.objects.create(user=self.user, customer_name='Payer', phone='0788000000', address='Kigali', total=7000000)
        Payment.objects.create(order=self.order, provider='Equity Bank Transfer', phone='0788000000', reference='AER-TEST123456', amount=7000000)

    def test_bank_order_shows_the_business_account_and_reference(self):
        with patch.dict(os.environ, {'EQUITY_BANK_ACCOUNT': '0012345678901'}):
            response = self.client.get(reverse('order_detail', args=[self.order.id]))
        self.assertContains(response, '0012345678901')
        self.assertContains(response, 'AER-TEST123456')
        self.assertContains(response, '7000000')

    def test_bank_order_without_setup_asks_customer_to_contact_shop(self):
        with patch.dict(os.environ, {}):
            os.environ.pop('EQUITY_BANK_ACCOUNT', None)
            response = self.client.get(reverse('order_detail', args=[self.order.id]))
        self.assertNotContains(response, '.env')
        self.assertContains(response, 'Ask us on WhatsApp for the account number')
