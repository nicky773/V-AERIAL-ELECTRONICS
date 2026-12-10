from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile


class CustomerProfileLinkTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='shopper@example.com', email='shopper@example.com',
            password='Strong-test-password-42!', first_name='Shopper',
        )
        self.client.force_login(self.user)

    def test_account_page_offers_a_way_to_add_a_profile_photo(self):
        response = self.client.get(reverse('account'))
        self.assertContains(response, 'Add profile photo')
        self.assertContains(response, reverse('profile'))

    def test_account_page_says_edit_profile_once_a_photo_exists(self):
        UserProfile.objects.create(user=self.user, photo='profiles/shopper.jpg')
        response = self.client.get(reverse('account'))
        self.assertContains(response, 'Edit profile')
        self.assertNotContains(response, 'Add profile photo')
