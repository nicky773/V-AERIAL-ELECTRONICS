import re

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from orders.models import EmailOTP

PASSWORD = 'Strong-test-password-42!'


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SharedSignInTests(TestCase):
    """Customers and administrators use one sign-in page; each gets a code by email and lands in the right area."""

    def setUp(self):
        self.customer = User.objects.create_user(username='shopper@example.com', email='shopper@example.com', password=PASSWORD)
        self.admin = User.objects.create_user(username='boss@example.com', email='boss@example.com', password=PASSWORD, is_staff=True, is_superuser=True)

    def test_customer_signs_in_and_receives_login_code(self):
        response = self.client.post(reverse('login'), {'identifier': self.customer.email, 'password': PASSWORD})
        self.assertRedirects(response, reverse('verify_otp'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(EmailOTP.objects.filter(user=self.customer, purpose='login', used=False).exists())
        response = self.client.post(reverse('verify_otp'), {'code': self.get_code()})
        self.assertRedirects(response, reverse('account'))

    def test_administrator_signs_in_on_same_page_and_receives_admin_code(self):
        response = self.client.post(reverse('login'), {'identifier': self.admin.email, 'password': PASSWORD})
        self.assertRedirects(response, reverse('verify_otp'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[-1].subject, 'Administrator Sign-In Code')
        self.assertTrue(EmailOTP.objects.filter(user=self.admin, purpose='admin-login', used=False).exists())
        response = self.client.post(reverse('verify_otp'), {'code': self.get_code()})
        self.assertRedirects(response, reverse('admin_dashboard'))

    def test_wrong_password_is_rejected_for_administrator(self):
        response = self.client.post(reverse('login'), {'identifier': self.admin.email, 'password': 'wrong-password-123'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid email, phone number, or password.')
        self.assertEqual(len(mail.outbox), 0)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_old_admin_sign_in_address_leads_to_shared_sign_in(self):
        response = self.client.get(reverse('staff_login'))
        self.assertRedirects(response, reverse('login'))

    def get_code(self):
        match = re.search(r'Your six-digit verification code is: (\d{6})', mail.outbox[-1].body)
        self.assertIsNotNone(match)
        return match.group(1)
