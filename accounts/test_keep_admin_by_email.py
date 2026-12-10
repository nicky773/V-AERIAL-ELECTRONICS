from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

PASSWORD = 'Strong-test-password-42!'


class KeepAdminByEmailTests(TestCase):
    def setUp(self):
        self.business = User.objects.create_user(
            username='aerialelectronics0@gmail.com', email='aerialelectronics0@gmail.com',
            password=PASSWORD, first_name='Aerial Owner', is_staff=True, is_superuser=True,
        )
        self.old_admin = User.objects.create_user(username='old@example.com', email='old@example.com', password=PASSWORD, first_name='Old Admin', is_staff=True)

    def test_dry_run_names_the_keeper_by_email_and_changes_nothing(self):
        out = StringIO()
        call_command('keep_one_admin', '--keep-email', 'AerialElectronics0@gmail.com', stdout=out)
        self.assertIn('Keep as the only administrator: aerialelectronics0@gmail.com', out.getvalue())
        self.assertIn('Nothing changed', out.getvalue())
        self.assertTrue(User.objects.filter(pk=self.old_admin.pk, is_staff=True).exists())

    def test_apply_makes_other_admins_customers_and_keeps_their_accounts(self):
        call_command('keep_one_admin', '--keep-email', 'aerialelectronics0@gmail.com', '--apply', stdout=StringIO())
        self.old_admin.refresh_from_db()
        self.assertFalse(self.old_admin.is_staff or self.old_admin.is_superuser)
        self.assertTrue(User.objects.get(pk=self.business.pk).is_superuser)

    def test_delete_flag_deletes_admins_without_history(self):
        call_command('keep_one_admin', '--keep-email', 'aerialelectronics0@gmail.com', '--delete-without-history', '--apply', stdout=StringIO())
        self.assertFalse(User.objects.filter(pk=self.old_admin.pk).exists())

    def test_unknown_email_stops_before_any_change(self):
        with self.assertRaises(CommandError):
            call_command('keep_one_admin', '--keep-email', 'nobody@example.com', '--apply', stdout=StringIO())
        self.assertTrue(User.objects.filter(pk=self.old_admin.pk, is_staff=True).exists())
