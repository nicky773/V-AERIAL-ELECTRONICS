import os
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from store.models import Cart, Category, Product


class CheckoutBankAccountTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='buyer@example.com', email='buyer@example.com', password='Strong-test-password-42!')
        self.client.force_login(self.user)
        category = Category.objects.create(name='Laptops', slug='laptops-bank')
        product = Product.objects.create(category=category, name='Test laptop', slug='test-laptop-bank', description='Test', price=1000, stock=5)
        Cart.objects.create(user=self.user, product=product, quantity=1)

    def test_bank_accounts_from_settings_are_shown(self):
        with patch.dict(os.environ, {'EQUITY_BANK_ACCOUNT': '0012345678901', 'BK_ACCOUNT': '000987654321'}):
            response = self.client.get(reverse('checkout'))
        self.assertContains(response, '0012345678901')
        self.assertContains(response, '000987654321')

    def test_setup_text_is_not_shown_when_accounts_are_missing(self):
        with patch.dict(os.environ):
            os.environ.pop('EQUITY_BANK_ACCOUNT', None)
            os.environ.pop('BK_ACCOUNT', None)
            response = self.client.get(reverse('checkout'))
        self.assertNotContains(response, '.env')
        self.assertContains(response, 'Ask us on WhatsApp for the account number')
