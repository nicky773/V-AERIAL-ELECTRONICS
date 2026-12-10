from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from accounts.access import is_admin
from accounts.views import _signed_in_destination
from orders.models import Order

PASSWORD = 'Strong-test-password-42!'


class OnlySuperuserIsAdminTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(username='owner@example.com', email='owner@example.com', password=PASSWORD, first_name='Byiringiro Joseph')
        self.staff = User.objects.create_user(username='staff@example.com', email='staff@example.com', password=PASSWORD, first_name='Staff Person', is_staff=True)
        self.customer = User.objects.create_user(username='customer@example.com', email='customer@example.com', password=PASSWORD, first_name='Customer')

    def test_only_superusers_are_admins(self):
        self.assertTrue(is_admin(self.owner))
        self.assertFalse(is_admin(self.staff))
        self.assertFalse(is_admin(self.customer))
        self.assertFalse(is_admin(None))

    def test_signed_in_destination(self):
        self.assertEqual(_signed_in_destination(self.owner), reverse('admin_dashboard'))
        self.assertEqual(_signed_in_destination(self.staff), reverse('account'))
        self.assertEqual(_signed_in_destination(self.customer), reverse('account'))

    def test_sign_in_sends_only_the_superuser_down_the_admin_code_path(self):
        self.client.post(reverse('login'), {'identifier': 'staff@example.com', 'password': PASSWORD})
        self.assertEqual(self.client.session.get('otp_purpose'), 'login')
        self.client.logout()
        self.client.post(reverse('login'), {'identifier': 'owner@example.com', 'password': PASSWORD})
        self.assertEqual(self.client.session.get('otp_purpose'), 'admin-login')

    def test_staff_and_customers_are_sent_to_their_account_from_the_admin_panel(self):
        for user in (self.staff, self.customer):
            self.client.force_login(user)
            response = self.client.get(reverse('admin_dashboard'))
            self.assertRedirects(response, reverse('account'), fetch_redirect_response=False)
            self.client.logout()

    def test_anonymous_visitors_go_to_sign_in(self):
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_superuser_reaches_the_admin_panel(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 200)

    def test_django_admin_is_closed_to_staff_but_open_to_the_superuser(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get('/django-admin/').status_code, 302)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get('/django-admin/').status_code, 200)


class KeepOneAdminTests(TestCase):
    def setUp(self):
        self.keeper = User.objects.create_user(username='joseph@example.com', email='joseph@example.com', password=PASSWORD, first_name='Byiringiro Joseph', is_staff=True)
        self.old_admin = User.objects.create_user(username='old@example.com', email='old@example.com', password=PASSWORD, first_name='Old Admin', is_staff=True)
        self.super_admin = User.objects.create_superuser(username='second@example.com', email='second@example.com', password=PASSWORD, first_name='Second Super')
        Order.objects.create(user=self.super_admin, customer_name='Second Super', phone='0788000000', address='Kigali', total=1000)
        self.customer = User.objects.create_user(username='customer@example.com', email='customer@example.com', password=PASSWORD, first_name='Customer')

    def run_command(self, *args):
        out = StringIO()
        call_command('keep_one_admin', '--keep', 'Byiringiro Joseph', *args, stdout=out)
        return out.getvalue()

    def test_dry_run_lists_the_plan_and_changes_nothing(self):
        output = self.run_command()
        self.assertIn('Nothing changed', output)
        self.assertIn('Make customer', output)
        self.assertNotIn('Delete account', output)
        self.assertTrue(User.objects.filter(pk=self.old_admin.pk, is_staff=True).exists())
        self.assertTrue(User.objects.filter(pk=self.super_admin.pk, is_superuser=True).exists())

    def test_apply_makes_other_admins_customers_and_keeps_all_accounts(self):
        self.run_command('--apply')
        self.keeper.refresh_from_db()
        self.assertTrue(self.keeper.is_superuser and self.keeper.is_staff and self.keeper.is_active)
        for user in (self.old_admin, self.super_admin):
            user.refresh_from_db()
            self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(Order.objects.filter(user=self.super_admin).count(), 1)
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_staff)

    def test_delete_flag_deletes_only_admins_without_history(self):
        self.run_command('--delete-without-history', '--apply')
        self.assertFalse(User.objects.filter(pk=self.old_admin.pk).exists())
        self.super_admin.refresh_from_db()
        self.assertFalse(self.super_admin.is_superuser)
        self.assertEqual(Order.objects.filter(user=self.super_admin).count(), 1)

    def test_wrong_or_duplicate_name_stops_before_any_change(self):
        with self.assertRaises(CommandError):
            call_command('keep_one_admin', '--keep', 'Nobody Here', '--apply', stdout=StringIO())
        User.objects.create_user(username='twin@example.com', email='twin@example.com', password=PASSWORD, first_name='Byiringiro Joseph')
        with self.assertRaises(CommandError):
            call_command('keep_one_admin', '--keep', 'Byiringiro Joseph', '--apply', stdout=StringIO())
        self.assertTrue(User.objects.filter(pk=self.old_admin.pk, is_staff=True).exists())
