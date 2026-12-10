from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

# Throwaway password for the test database only.
TEST_PASSWORD = 'Strong-pass-123!'


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SignInRedirectTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            'sign.in@example.com', email='sign.in@example.com', password=TEST_PASSWORD,
        )
        self.staff = User.objects.create_user(
            'admin.user@example.com', email='admin.user@example.com', password=TEST_PASSWORD, is_staff=True, is_superuser=True,
        )

    def test_signed_in_customer_opening_sign_in_goes_to_their_account(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse('login'))
        self.assertRedirects(response, reverse('account'), fetch_redirect_response=False)

    def test_signed_in_administrator_opening_sign_in_goes_to_the_dashboard(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('login'))
        self.assertRedirects(response, reverse('admin_dashboard'), fetch_redirect_response=False)

    def test_signed_in_visitor_keeps_the_page_they_asked_for(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse('login') + '?next=/cart/')
        self.assertRedirects(response, '/cart/', fetch_redirect_response=False)

    def test_code_page_without_a_sign_in_explains_that_the_session_ended(self):
        response = self.client.get(reverse('verify_otp'), follow=True)
        self.assertRedirects(response, reverse('login'))
        self.assertContains(response, 'Your sign-in session has ended')

    def test_code_page_for_a_signed_in_user_goes_to_their_page(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse('verify_otp'))
        self.assertRedirects(response, reverse('account'), fetch_redirect_response=False)

    @patch('accounts.otp.send_mail', side_effect=OSError('mail unavailable'))
    def test_failed_code_email_keeps_the_user_on_sign_in_with_a_clear_message(self, mocked_send_mail):
        response = self.client.post(reverse('login'), {'identifier': 'sign.in@example.com', 'password': TEST_PASSWORD})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'We could not send your sign-in code')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertFalse(self.client.session.get('otp_purpose'))
