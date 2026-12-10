from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse

PASSWORD = 'Strong-test-password-42!'


class AdminAccountsPageTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(username='owner@example.com', email='owner@example.com', password=PASSWORD, first_name='Byiringiro Joseph')
        self.helper = User.objects.create_superuser(username='helper@example.com', email='helper@example.com', password=PASSWORD, first_name='Helper Admin')
        self.staff = User.objects.create_user(username='staff@example.com', email='staff@example.com', password=PASSWORD, first_name='Staff Only', is_staff=True)
        self.customer = User.objects.create_user(username='customer@example.com', email='customer@example.com', password=PASSWORD, first_name='Shopper')
        LogEntry.objects.create(
            user=self.owner,
            content_type=ContentType.objects.get_for_model(User),
            object_id=str(self.helper.pk),
            object_repr='helper@example.com',
            action_flag=CHANGE,
            change_message='[{"changed": {"fields": ["Staff status", "Superuser status"]}}]',
        )

    def test_administrators_see_the_admin_accounts_and_who_last_changed_them(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse('admin_accounts'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Helper Admin')
        self.assertContains(response, 'Staff Only')
        self.assertContains(response, 'Byiringiro Joseph on ')
        self.assertContains(response, 'Not recorded')
        self.assertNotContains(response, 'customer@example.com')

    def test_customers_and_staff_cannot_open_the_page(self):
        for user in (self.customer, self.staff):
            self.client.force_login(user)
            response = self.client.get(reverse('admin_accounts'))
            self.assertRedirects(response, reverse('account'), fetch_redirect_response=False)
