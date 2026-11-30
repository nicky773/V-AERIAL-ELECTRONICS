"""Django email backend that sends through Brevo's transactional email API.

Enabled when BREVO_API_KEY is set (see settings.py). Uses only the standard
library, so no extra package is required.
"""
import json
import logging
import urllib.error
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

BREVO_SEND_URL = 'https://api.brevo.com/v3/smtp/email'


def _address(value):
    name, email = parseaddr(value or '')
    entry = {'email': email}
    if name:
        entry['name'] = name
    return entry


def _payload(message):
    payload = {
        'sender': _address(message.from_email or settings.DEFAULT_FROM_EMAIL),
        'to': [_address(addr) for addr in message.to],
        'subject': message.subject,
        'textContent': message.body or '',
    }
    if message.cc:
        payload['cc'] = [_address(addr) for addr in message.cc]
    if message.bcc:
        payload['bcc'] = [_address(addr) for addr in message.bcc]
    if message.reply_to:
        payload['replyTo'] = _address(message.reply_to[0])
    for content, mimetype in getattr(message, 'alternatives', []):
        if mimetype == 'text/html':
            payload['htmlContent'] = content
            break
    return payload


class BrevoApiEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        api_key = settings.BREVO_API_KEY
        if not api_key:
            if self.fail_silently:
                return 0
            raise RuntimeError('BREVO_API_KEY is not set.')

        sent = 0
        for message in email_messages:
            if not message.recipients():
                continue
            body = json.dumps(_payload(message)).encode('utf-8')
            request = urllib.request.Request(
                BREVO_SEND_URL,
                data=body,
                method='POST',
                headers={
                    'api-key': api_key,
                    'accept': 'application/json',
                    'content-type': 'application/json',
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=settings.EMAIL_TIMEOUT) as response:
                    if response.status in (200, 201, 202):
                        sent += 1
                        continue
                    raise RuntimeError(f'Brevo returned HTTP {response.status}.')
            except (urllib.error.URLError, RuntimeError, OSError):
                logger.exception('Brevo could not send email to %s.', message.to)
                if not self.fail_silently:
                    raise
        return sent
