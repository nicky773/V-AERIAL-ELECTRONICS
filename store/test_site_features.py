import importlib
from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.apps import apps as django_apps
from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from orders.models import Order, OrderItem
from store.models import (
    Cart, Category, NewsletterSubscriber, Product, Review, SiteSettings, StockAlert, StoredFile, WishlistItem,
)

hero_migration = importlib.import_module('store.migrations.0010_clear_missing_hero_uploads')


class FeatureTestBase(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Laptops', slug='laptops')
        self.laptop = Product.objects.create(
            category=self.category, name='Aerial Pro Laptop', slug='aerial-pro-laptop',
            description='14-inch laptop for office work', price=Decimal('650000'), stock=3,
        )
        self.mouse = Product.objects.create(
            category=self.category, name='Wireless Mouse', slug='wireless-mouse',
            description='Quiet mouse', price=Decimal('15000'), stock=10,
        )
        self.sold_out = Product.objects.create(
            category=self.category, name='Old Laptop', slug='old-laptop',
            description='Refurbished laptop', price=Decimal('300000'), stock=0,
        )
        self.customer = User.objects.create_user(
            username='amina', email='amina@example.com', password='not-a-real-password-1', first_name='Amina',
        )

    def paid_order(self, product, phone='+250 788 111 222', status='confirmed'):
        order = Order.objects.create(
            user=self.customer, phone=phone, address='KN 5 Rd, Kigali',
            status=status, payment_status='paid', total=product.price,
        )
        OrderItem.objects.create(order=order, product=product, quantity=1, price=product.price)
        return order


class ProductListTests(FeatureTestBase):
    def test_sold_out_products_are_hidden_until_asked(self):
        names = [p.name for p in self.client.get(reverse('products')).context['products']]
        self.assertNotIn('Old Laptop', names)
        names = [p.name for p in self.client.get(reverse('products'), {'sold_out': '1'}).context['products']]
        self.assertIn('Old Laptop', names)

    def test_sorts_by_price(self):
        response = self.client.get(reverse('products'), {'sort': 'price_asc'})
        self.assertEqual([p.name for p in response.context['products']], ['Wireless Mouse', 'Aerial Pro Laptop'])

    def test_bad_price_filter_is_ignored(self):
        response = self.client.get(reverse('products'), {'min_price': 'abc', 'max_price': 'NaN'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['products']), 2)


class ProductPageTests(FeatureTestBase):
    def test_page_has_structured_data_and_whatsapp_order_link(self):
        response = self.client.get(reverse('product_detail', args=['aerial-pro-laptop']))
        self.assertContains(response, 'application/ld+json')
        self.assertContains(response, '"@type": "Product"')
        self.assertContains(response, 'https://wa.me/250788945021?text=')

    def test_often_bought_together_and_recently_viewed(self):
        order = Order.objects.create(
            user=self.customer, phone='+250788111222', address='Kigali', payment_status='paid', total=Decimal('665000'),
        )
        OrderItem.objects.create(order=order, product=self.laptop, quantity=1, price=self.laptop.price)
        OrderItem.objects.create(order=order, product=self.mouse, quantity=1, price=self.mouse.price)

        response = self.client.get(reverse('product_detail', args=['aerial-pro-laptop']))
        self.assertIn(self.mouse, response.context['bought_together'])

        response = self.client.get(reverse('product_detail', args=['wireless-mouse']))
        self.assertIn(self.laptop, response.context['recently_viewed'])


class WishlistTests(FeatureTestBase):
    def test_wishlist_needs_sign_in(self):
        response = self.client.post(reverse('toggle_wishlist', args=[self.laptop.id]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(WishlistItem.objects.count(), 0)

    def test_signed_in_customer_can_toggle_wishlist(self):
        self.client.force_login(self.customer)
        self.client.post(reverse('toggle_wishlist', args=[self.laptop.id]))
        self.assertEqual(WishlistItem.objects.filter(user=self.customer).count(), 1)
        self.assertEqual(self.client.get(reverse('wishlist')).status_code, 200)
        self.client.post(reverse('toggle_wishlist', args=[self.laptop.id]))
        self.assertEqual(WishlistItem.objects.filter(user=self.customer).count(), 0)


class ReviewTests(FeatureTestBase):
    def test_review_from_a_paid_buyer_is_marked_verified(self):
        self.paid_order(self.laptop)
        self.client.force_login(self.customer)
        self.client.post(reverse('submit_review', args=['aerial-pro-laptop']), {'rating': '5', 'comment': 'Great laptop'})
        review = Review.objects.get(product=self.laptop, user=self.customer)
        self.assertTrue(review.verified_purchase)
        self.assertEqual(review.rating, 5)

    def test_review_without_a_purchase_is_not_verified(self):
        self.client.force_login(self.customer)
        self.client.post(reverse('submit_review', args=['wireless-mouse']), {'rating': '4'})
        self.assertFalse(Review.objects.get(product=self.mouse).verified_purchase)

    def test_rating_must_be_one_to_five(self):
        self.client.force_login(self.customer)
        self.client.post(reverse('submit_review', args=['aerial-pro-laptop']), {'rating': '9'})
        self.assertFalse(Review.objects.exists())

    def test_reviews_appear_on_the_product_page(self):
        Review.objects.create(product=self.laptop, user=self.customer, rating=5, comment='Fast and quiet', verified_purchase=True)
        response = self.client.get(reverse('product_detail', args=['aerial-pro-laptop']))
        self.assertContains(response, 'Fast and quiet')
        self.assertContains(response, 'Verified buyer')


class StockAlertTests(FeatureTestBase):
    def test_customer_is_emailed_once_when_back_in_stock(self):
        alert = StockAlert.objects.create(product=self.sold_out, email='amina@example.com')
        self.sold_out.stock = 2
        self.sold_out.save(update_fields=['stock'])
        alert.refresh_from_db()
        self.assertIsNotNone(alert.notified_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['amina@example.com'])
        self.sold_out.stock = 3
        self.sold_out.save(update_fields=['stock'])
        self.assertEqual(len(mail.outbox), 1)

    def test_request_form_saves_the_email(self):
        self.client.post(reverse('stock_alert', args=['old-laptop']), {'email': 'Buyer@Example.com'})
        self.assertTrue(StockAlert.objects.filter(product=self.sold_out, email='buyer@example.com').exists())

    def test_invalid_email_is_refused(self):
        self.client.post(reverse('stock_alert', args=['old-laptop']), {'email': 'not-an-email'})
        self.assertFalse(StockAlert.objects.exists())


class NewsletterTests(FeatureTestBase):
    def test_signup_is_saved_once_and_welcomed(self):
        self.client.post(reverse('newsletter_subscribe'), {'email': 'news@example.com'})
        self.client.post(reverse('newsletter_subscribe'), {'email': 'news@example.com'})
        self.assertEqual(NewsletterSubscriber.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_invalid_email_is_refused(self):
        self.client.post(reverse('newsletter_subscribe'), {'email': 'nope'})
        self.assertFalse(NewsletterSubscriber.objects.exists())


class OrderTrackingTests(FeatureTestBase):
    def test_order_shows_with_the_matching_phone(self):
        order = self.paid_order(self.laptop, phone='+250 788 111 222')
        response = self.client.post(reverse('track_order'), {'order_number': f'#{order.id}', 'phone': '0788111222'})
        self.assertContains(response, f'Order #{order.id}')
        self.assertContains(response, 'Aerial Pro Laptop')

    def test_wrong_phone_shows_nothing(self):
        order = self.paid_order(self.laptop, phone='+250 788 111 222')
        response = self.client.post(reverse('track_order'), {'order_number': str(order.id), 'phone': '0788999000'})
        self.assertNotContains(response, f'Order #{order.id}')
        self.assertContains(response, 'could not find')


class SiteFilesTests(FeatureTestBase):
    def test_help_page_loads(self):
        self.assertContains(self.client.get(reverse('help')), 'Help and policies')

    def test_robots_and_sitemap(self):
        self.assertContains(self.client.get(reverse('robots_txt')), 'Sitemap:')
        sitemap = self.client.get(reverse('sitemap'))
        self.assertEqual(sitemap.status_code, 200)
        self.assertContains(sitemap, 'aerial-pro-laptop')
        self.assertNotContains(sitemap, 'old-laptop')

    def test_home_page_has_newsletter_and_whatsapp(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Get our offers by email')
        self.assertContains(response, 'aerial-whatsapp')


class CartReminderTests(FeatureTestBase):
    def test_idle_cart_is_reminded_once(self):
        cart = Cart.objects.create(user=self.customer, product=self.laptop, quantity=1)
        Cart.objects.filter(pk=cart.pk).update(updated_at=timezone.now() - timedelta(days=2))
        call_command('send_abandoned_cart_reminders', stdout=StringIO())
        call_command('send_abandoned_cart_reminders', stdout=StringIO())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, 'Your cart is waiting')

    def test_recent_cart_is_left_alone(self):
        Cart.objects.create(user=self.customer, product=self.laptop, quantity=1)
        call_command('send_abandoned_cart_reminders', stdout=StringIO())
        self.assertEqual(len(mail.outbox), 0)


class DailySummaryTests(FeatureTestBase):
    def test_summary_goes_to_the_business_email(self):
        site = SiteSettings.get_settings()
        site.email = 'owner@example.com'
        site.save()
        self.paid_order(self.laptop)
        call_command('send_daily_summary', stdout=StringIO())
        self.assertEqual(mail.outbox[-1].to, ['owner@example.com'])
        self.assertIn('Paid orders: 1', mail.outbox[-1].body)


class MissingHeroUploadTests(TestCase):
    def test_upload_without_a_stored_file_is_cleared_and_a_stored_one_is_kept(self):
        site = SiteSettings.get_settings()
        site.hero_image = 'site/gone-photo.jpg'
        site.logo_image = 'site/logo.png'
        site.save()
        StoredFile.objects.create(path='site/logo.png', content=b'png-bytes', content_type='image/png')
        hero_migration.clear_missing_uploads(django_apps, None)
        site.refresh_from_db()
        self.assertFalse(site.hero_image)
        self.assertEqual(site.logo_image.name, 'site/logo.png')


class WhatsAppWelcomeTests(TestCase):
    def test_floating_button_opens_the_business_chat_with_a_question(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'https://wa.me/250788945021?text=Hello%20AERIAL%20ELECTRONICS')
