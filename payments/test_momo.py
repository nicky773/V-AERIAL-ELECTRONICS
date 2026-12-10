import os
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from orders.models import Order
from payments import momo
from payments.models import Payment
from store.models import Cart, Category, Product

MOMO_ENV = {'MOMO_SUBSCRIPTION_KEY': 'sub-key', 'MOMO_API_USER': 'api-user', 'MOMO_API_KEY': 'api-key'}


def ok_response(payload=None):
    response = MagicMock()
    response.json.return_value = payload or {}
    response.raise_for_status.return_value = None
    return response


class MomoClientTests(TestCase):
    def test_local_and_international_numbers_are_normalized(self):
        self.assertEqual(momo.normalize_msisdn('0788 945 021'), '250788945021')
        self.assertEqual(momo.normalize_msisdn('788945021'), '250788945021')
        self.assertEqual(momo.normalize_msisdn('+250 788 945 021'), '250788945021')

    def test_invalid_numbers_are_rejected(self):
        self.assertEqual(momo.normalize_msisdn('12345'), '')
        self.assertEqual(momo.normalize_msisdn('0688945021'), '')

    def test_configured_needs_all_three_settings(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(momo.configured())
        with patch.dict(os.environ, MOMO_ENV, clear=True):
            self.assertTrue(momo.configured())

    @patch.dict(os.environ, MOMO_ENV)
    @patch('payments.momo.requests.post')
    def test_request_sends_the_payment_to_the_customers_phone(self, mocked_post):
        mocked_post.side_effect = [ok_response({'access_token': 'token-1'}), ok_response()]
        momo.request_payment('ref-123', '250788945021', 7000000, 'AERIAL order')
        token_call, pay_call = mocked_post.call_args_list
        self.assertTrue(token_call.args[0].endswith('/collection/token/'))
        self.assertTrue(pay_call.args[0].endswith('/collection/v1_0/requesttopay'))
        headers = pay_call.kwargs['headers']
        self.assertEqual(headers['X-Reference-Id'], 'ref-123')
        self.assertEqual(headers['Authorization'], 'Bearer token-1')
        self.assertEqual(pay_call.kwargs['json']['amount'], '7000000')
        self.assertEqual(pay_call.kwargs['json']['payer'], {'partyIdType': 'MSISDN', 'partyId': '250788945021'})

    @patch.dict(os.environ, MOMO_ENV)
    @patch('payments.momo.requests.get')
    @patch('payments.momo.requests.post')
    def test_status_is_read_from_mtn(self, mocked_post, mocked_get):
        mocked_post.return_value = ok_response({'access_token': 'token-2'})
        mocked_get.return_value = ok_response({'status': 'SUCCESSFUL'})
        self.assertEqual(momo.payment_status('ref-9'), 'SUCCESSFUL')


class CheckoutWithMomoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='momo@example.com', email='momo@example.com', password='Strong-test-password-42!', first_name='Momo')
        self.client.force_login(self.user)
        category = Category.objects.create(name='Phones', slug='phones-momo')
        product = Product.objects.create(category=category, name='Phone', slug='phone-momo', description='Test', price=1000, stock=5)
        Cart.objects.create(user=self.user, product=product, quantity=1)

    @patch.dict(os.environ, MOMO_ENV)
    @patch('payments.momo.request_payment')
    def test_checkout_sends_the_prompt_and_uses_its_reference(self, mocked_request):
        response = self.client.post(reverse('checkout'), {'payment_method': 'mtn', 'phone': '0788945021', 'address': 'Kigali', 'payer_name': 'Momo'})
        order = Order.objects.get(user=self.user)
        payment = Payment.objects.get(order=order)
        mocked_request.assert_called_once()
        self.assertEqual(mocked_request.call_args.args[1], '250788945021')
        self.assertEqual(payment.reference, mocked_request.call_args.args[0])
        self.assertEqual(payment.provider, 'MTN Mobile Money')
        self.assertRedirects(response, reverse('order_detail', args=[order.id]), fetch_redirect_response=False)

    @patch.dict(os.environ, MOMO_ENV)
    @patch('payments.momo.request_payment', side_effect=Exception('MTN unavailable'))
    def test_failed_prompt_creates_no_order(self, mocked_request):
        with self.assertLogs('store.views', level='ERROR'):
            response = self.client.post(reverse('checkout'), {'payment_method': 'mtn', 'phone': '0788945021', 'address': 'Kigali'})
        self.assertFalse(Order.objects.filter(user=self.user).exists())
        self.assertRedirects(response, reverse('checkout'), fetch_redirect_response=False)


class MomoStatusTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='status@example.com', email='status@example.com', password='Strong-test-password-42!')
        self.client.force_login(self.user)
        self.order = Order.objects.create(user=self.user, customer_name='Status', phone='250788945021', address='Kigali', total=7000000)
        Payment.objects.create(order=self.order, provider='MTN Mobile Money', phone='250788945021', reference='ref-status-1', amount=7000000)
        self.url = reverse('mtn_payment_status', args=[self.order.id])

    @patch.dict(os.environ, MOMO_ENV)
    @patch('payments.momo.payment_status', return_value='SUCCESSFUL')
    def test_successful_approval_marks_the_order_paid(self, mocked_status):
        self.assertEqual(self.client.get(self.url).json(), {'status': 'paid'})
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'paid')

    @patch.dict(os.environ, MOMO_ENV)
    @patch('payments.momo.payment_status', return_value='FAILED')
    def test_declined_approval_marks_the_order_failed(self, mocked_status):
        self.assertEqual(self.client.get(self.url).json(), {'status': 'failed'})

    @patch.dict(os.environ, MOMO_ENV)
    @patch('payments.momo.payment_status', return_value='PENDING')
    def test_pending_approval_stays_pending(self, mocked_status):
        self.assertEqual(self.client.get(self.url).json(), {'status': 'pending'})

    def test_other_customers_cannot_check_the_order(self):
        other = User.objects.create_user(username='other@example.com', email='other@example.com', password='Strong-test-password-42!')
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
