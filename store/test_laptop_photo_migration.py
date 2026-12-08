import importlib
from decimal import Decimal

from django.apps import apps as django_apps
from django.test import TestCase

from store.models import Category, Product

migration = importlib.import_module('store.migrations.0007_replace_laptop_photo_with_logo')
LAPTOP_PHOTO_URL = 'https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=900&q=85'
LOGO_PICTURE = '/static/img/hero-logo.jpg'


class ReplaceLaptopPhotoTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Laptops & Computers', slug='laptops-computers', image_url=LAPTOP_PHOTO_URL)
        self.dell = Product.objects.create(
            category=self.category, name='Dell Latitude 5420', slug='dell-latitude-5420',
            description='14-inch business laptop', price=Decimal('500000'), stock=2, image_url=LAPTOP_PHOTO_URL,
        )
        self.other = Product.objects.create(
            category=self.category, name='Other Laptop', slug='other-laptop',
            description='Another laptop', price=Decimal('400000'), stock=1, image_url='https://example.com/other.jpg',
        )

    def test_dell_product_and_laptop_category_show_the_logo(self):
        migration.use_logo_picture(django_apps, None)
        self.dell.refresh_from_db()
        self.category.refresh_from_db()
        self.assertEqual(self.dell.image_url, LOGO_PICTURE)
        self.assertEqual(self.category.image_url, LOGO_PICTURE)

    def test_other_products_keep_their_own_photos(self):
        migration.use_logo_picture(django_apps, None)
        self.other.refresh_from_db()
        self.assertEqual(self.other.image_url, 'https://example.com/other.jpg')

    def test_reversing_restores_the_laptop_photo(self):
        migration.use_logo_picture(django_apps, None)
        migration.restore_laptop_photo(django_apps, None)
        self.dell.refresh_from_db()
        self.category.refresh_from_db()
        self.assertEqual(self.dell.image_url, LAPTOP_PHOTO_URL)
        self.assertEqual(self.category.image_url, LAPTOP_PHOTO_URL)
