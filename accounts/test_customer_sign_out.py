from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class CustomerSignOutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='signout@example.com', email='signout@example.com',
            password='Strong-test-password-42!', first_name='Shopper',
        )
        self.client.force_login(self.user)

    def test_account_page_has_a_sign_out_button(self):
        response = self.client.get(reverse('account'))
        self.assertContains(response, 'Sign out')
        self.assertContains(response, 'action="' + reverse('logout') + '"')

    def test_sign_out_ends_the_session(self):
        response = self.client.post(reverse('logout'))
        self.assertEqual(response.status_code, 302)
        response = self.client.get(reverse('account'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])
