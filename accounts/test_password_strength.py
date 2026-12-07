from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from django.test import TestCase
from django.urls import reverse

from .validators import StrongPasswordValidator


class StrongPasswordValidatorTests(TestCase):
    def errors_for(self, password):
        try:
            validate_password(password)
        except ValidationError as exc:
            return exc.messages
        return []

    def test_strong_password_is_accepted(self):
        self.assertEqual(self.errors_for('Strong-test-password-42!'), [])

    def test_each_missing_character_class_is_reported(self):
        self.assertTrue(any('uppercase' in m for m in self.errors_for('lowercase1!')))
        self.assertTrue(any('lowercase' in m for m in self.errors_for('UPPERCASE1!')))
        self.assertTrue(any('number' in m for m in self.errors_for('NoNumbers!!')))
        self.assertTrue(any('special character' in m for m in self.errors_for('NoSymbols123')))

    def test_short_password_is_still_rejected(self):
        self.assertTrue(self.errors_for('Ab1!xyz'))

    def test_spaces_do_not_count_as_special_characters(self):
        with self.assertRaises(ValidationError):
            StrongPasswordValidator().validate('Strong pass 42')

    def test_registration_rejects_weak_password(self):
        response = self.client.post(reverse('register'), {
            'name': 'Weak Tester',
            'email': 'weak@example.com',
            'password': 'alllowercase',
            'password_confirm': 'alllowercase',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='weak@example.com').exists())
