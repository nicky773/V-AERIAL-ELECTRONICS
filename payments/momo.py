"""MTN MoMo Collections API: asks the customer's phone to approve a payment with their PIN."""
import base64
import os
import re

import requests

REQUEST_TIMEOUT = 20


def _setting(name, default=''):
    return os.getenv(name, default).strip()


def configured():
    return all(_setting(name) for name in ('MOMO_SUBSCRIPTION_KEY', 'MOMO_API_USER', 'MOMO_API_KEY'))


def _base_url():
    return _setting('MOMO_BASE_URL', 'https://sandbox.momodeveloper.mtn.com').rstrip('/')


def _target_environment():
    return _setting('MOMO_TARGET_ENVIRONMENT', 'sandbox')


def _currency():
    return _setting('MOMO_CURRENCY') or ('EUR' if _target_environment() == 'sandbox' else 'RWF')


def normalize_msisdn(phone):
    """Return a Rwanda mobile number as 2507XXXXXXXX, or '' if it does not look valid."""
    digits = re.sub(r'\D', '', phone or '')
    if len(digits) == 10 and digits.startswith('07'):
        digits = '250' + digits[1:]
    elif len(digits) == 9 and digits.startswith('7'):
        digits = '250' + digits
    return digits if len(digits) == 12 and digits.startswith('2507') else ''


def _access_token():
    credentials = base64.b64encode(f"{_setting('MOMO_API_USER')}:{_setting('MOMO_API_KEY')}".encode()).decode()
    response = requests.post(
        f'{_base_url()}/collection/token/',
        headers={'Authorization': f'Basic {credentials}', 'Ocp-Apim-Subscription-Key': _setting('MOMO_SUBSCRIPTION_KEY')},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()['access_token']


def _headers(token):
    return {
        'Authorization': f'Bearer {token}',
        'Ocp-Apim-Subscription-Key': _setting('MOMO_SUBSCRIPTION_KEY'),
        'X-Target-Environment': _target_environment(),
    }


def request_payment(reference, msisdn, amount, note):
    """Ask the customer to approve the payment on their phone. Raises an exception if MTN refuses."""
    headers = {**_headers(_access_token()), 'X-Reference-Id': reference, 'Content-Type': 'application/json'}
    body = {
        'amount': str(int(amount)),
        'currency': _currency(),
        'externalId': reference,
        'payer': {'partyIdType': 'MSISDN', 'partyId': msisdn},
        'payerMessage': note,
        'payeeNote': note,
    }
    response = requests.post(f'{_base_url()}/collection/v1_0/requesttopay', headers=headers, json=body, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()


def payment_status(reference):
    """Return MTN's status for a payment: PENDING, SUCCESSFUL or FAILED."""
    response = requests.get(
        f'{_base_url()}/collection/v1_0/requesttopay/{reference}',
        headers=_headers(_access_token()),
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return str(response.json().get('status', '')).upper()
