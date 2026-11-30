import json
import urllib.error
from unittest.mock import MagicMock, patch

from django.core import mail
from django.test import SimpleTestCase, override_settings

from aerial_project.brevo_email import BrevoApiEmailBackend


def _response(status):
    response = MagicMock()
    response.status = status
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


@override_settings(
    BREVO_API_KEY='test-key',
    DEFAULT_FROM_EMAIL='AERIAL ELECTRONICS <sender@example.com>',
    EMAIL_TIMEOUT=5,
)
class BrevoApiEmailBackendTests(SimpleTestCase):
    def _message(self):
        message = mail.EmailMultiAlternatives(
            'Your code', 'Your code is 123456', to=['customer@example.com']
        )
        message.attach_alternative('<p>Your code is 123456</p>', 'text/html')
        return message

    @patch('aerial_project.brevo_email.urllib.request.urlopen')
    def test_sends_message_through_brevo_api(self, urlopen):
        urlopen.return_value = _response(201)
        backend = BrevoApiEmailBackend()

        sent = backend.send_messages([self._message()])

        self.assertEqual(sent, 1)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, 'https://api.brevo.com/v3/smtp/email')
        self.assertEqual(request.get_header('Api-key'), 'test-key')
        payload = json.loads(request.data.decode('utf-8'))
        self.assertEqual(payload['sender'], {'email': 'sender@example.com', 'name': 'AERIAL ELECTRONICS'})
        self.assertEqual(payload['to'], [{'email': 'customer@example.com'}])
        self.assertEqual(payload['subject'], 'Your code')
        self.assertEqual(payload['textContent'], 'Your code is 123456')
        self.assertEqual(payload['htmlContent'], '<p>Your code is 123456</p>')

    @patch('aerial_project.brevo_email.urllib.request.urlopen')
    def test_http_error_raises_unless_fail_silently(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError(
            'https://api.brevo.com/v3/smtp/email', 401, 'Unauthorized', {}, None
        )
        with self.assertRaises(urllib.error.HTTPError):
            BrevoApiEmailBackend().send_messages([self._message()])

        self.assertEqual(BrevoApiEmailBackend(fail_silently=True).send_messages([self._message()]), 0)

    @override_settings(BREVO_API_KEY='')
    def test_missing_key_is_an_error(self):
        with self.assertRaises(RuntimeError):
            BrevoApiEmailBackend().send_messages([self._message()])
