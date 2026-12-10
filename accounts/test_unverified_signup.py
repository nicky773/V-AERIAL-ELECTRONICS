from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

PASSWORD = 'Strong-test-password-42!'


class UnverifiedSignUpTests(TestCase):
    def setUp(self):
        # A sign-up whose verification email never went out: inactive, never signed in, no code on record.
        self.user = User.objects.create_user(username='new@example.com', email='new@example.com', password=PASSWORD, first_name='New Customer', is_active=False)

    def sign_in(self, password):
        return self.client.post(reverse('login'), {'identifier': 'new@example.com', 'password': password})

    def test_correct_password_sends_a_code_and_goes_to_verification(self):
        response = self.sign_in(PASSWORD)
        self.assertRedirects(response, reverse('verify_otp'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Verification Code', mail.outbox[0].subject)

    def test_wrong_password_still_says_invalid(self):
        response = self.sign_in('Wrong-password-1!')
        self.assertContains(response, 'Invalid email, phone number, or password.')
        self.assertEqual(len(mail.outbox), 0)

    def test_account_that_has_signed_in_before_is_still_refused(self):
        User.objects.filter(pk=self.user.pk).update(last_login=timezone.now())
        response = self.sign_in(PASSWORD)
        self.assertContains(response, 'Invalid email, phone number, or password.')
        self.assertEqual(len(mail.outbox), 0)

    def test_creating_the_account_again_resumes_it_with_a_code(self):
        response = self.client.post(reverse('register'), {
            'name': 'New Customer', 'email': 'new@example.com', 'phone': '',
            'password': PASSWORD, 'password_confirm': PASSWORD,
        })
        self.assertRedirects(response, reverse('verify_otp'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
