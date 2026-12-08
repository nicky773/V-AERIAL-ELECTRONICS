import re

from django.test import TestCase
from django.urls import reverse

from store.models import SiteSettings


class HomeHeroImageTests(TestCase):
    def set_images(self, hero='', logo=''):
        settings = SiteSettings.get_settings()
        settings.hero_image = hero
        settings.logo_image = logo
        settings.save()

    def hero_src(self):
        html = self.client.get(reverse('home')).content.decode()
        match = re.search(r'<img src="([^"]*)" alt="[^"]*" class="hero-device-image', html)
        self.assertIsNotNone(match, 'hero image not found on the home page')
        return match.group(1)

    def test_uploaded_hero_photo_is_used_first(self):
        self.set_images(hero='site/hero-photo.jpg', logo='site/aerial-logo.png')
        self.assertIn('hero-photo.jpg', self.hero_src())

    def test_logo_replaces_the_default_photo_when_no_hero_upload(self):
        self.set_images(logo='site/aerial-logo.png')
        html = self.client.get(reverse('home')).content.decode()
        self.assertIn('aerial-logo.png', self.hero_src())
        self.assertIn('class="hero-device-image hero-device-logo"', html)

    def test_default_photo_is_used_when_there_is_no_upload_or_logo(self):
        self.set_images()
        self.assertIn('unsplash', self.hero_src())
