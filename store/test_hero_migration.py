import importlib

from django.apps import apps as django_apps
from django.test import TestCase

from store.models import SiteSettings

migration = importlib.import_module('store.migrations.0006_clear_stale_hero_url')


class ClearStaleHeroUrlTests(TestCase):
    def run_migration(self, url):
        settings = SiteSettings.get_settings()
        settings.hero_image_url = url
        settings.save()
        migration.clear_stale_hero_url(django_apps, None)
        settings.refresh_from_db()
        return settings.hero_image_url

    def test_old_login_hero_photo_url_is_cleared(self):
        self.assertEqual(self.run_migration('/static/img/login-hero.png'), '')

    def test_old_unsplash_default_url_is_cleared(self):
        self.assertEqual(self.run_migration('https://images.unsplash.com/photo-1496181133206-80ce9b88a853'), '')

    def test_a_custom_hero_photo_url_is_kept(self):
        self.assertEqual(self.run_migration('https://example.com/custom-hero.jpg'), 'https://example.com/custom-hero.jpg')
