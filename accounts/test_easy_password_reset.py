from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

OLD_PASSWORD = 'Strong-test-password-42!'
NEW_PASSWORD = 'Brand-new-password-77!'


class EasyPasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='reset@example.com', email='reset@example.com', password=OLD_PASSWORD, first_name='Reset')

    def sign_in(self, identifier, password):
        return self.client.post(reverse('login'), {'identifier': identifier, 'password': password})

    def finish_reset(self, password):
        """Simulate a customer who has just entered the reset code by email."""
        session = self.client.session
        session['password_reset_user_id'] = self.user.pk
        session['password_reset_verified'] = True
        session['password_reset_verified_at'] = timezone.now().timestamp()
        session.save()
        return self.client.post(reverse('reset_password'), {'password': password, 'password_confirm': password})

    def test_wrong_password_offers_the_reset_link_and_keeps_the_email(self):
        response = self.sign_in('reset@example.com', 'Wrong-password-1!')
        self.assertContains(response, 'Reset it here')
        self.assertContains(response, f'href="{reverse("forgot_password")}"')
        self.assertContains(response, 'value="reset@example.com"')

    def test_sign_in_page_without_an_error_has_no_reset_box(self):
        response = self.client.get(reverse('login'))
        self.assertNotContains(response, 'Reset it here')

    def test_after_reset_the_sign_in_page_has_the_email_filled_in(self):
        response = self.finish_reset(NEW_PASSWORD)
        self.assertRedirects(response, reverse('login'), fetch_redirect_response=False)
        page = self.client.get(reverse('login'))
        self.assertContains(page, 'value="reset@example.com"')

    def test_new_password_signs_in_and_old_password_does_not(self):
        self.finish_reset(NEW_PASSWORD)
        self.assertContains(self.sign_in('reset@example.com', OLD_PASSWORD), 'Reset it here')
        response = self.sign_in('reset@example.com', NEW_PASSWORD)
        self.assertRedirects(response, reverse('verify_otp'), fetch_redirect_response=False)
