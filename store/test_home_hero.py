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

    def test_built_in_hero_picture_is_used_when_nothing_is_uploaded(self):
        self.set_images()
        self.assertIn('hero-logo.jpg', self.hero_src())

    def test_missing_saved_picture_falls_back_to_the_logo_picture(self):
        # If the saved upload cannot be loaded, the browser switches to the logo picture, not the old laptop photo.
        self.set_images(hero='site/missing-photo.jpg')
        html = self.client.get(reverse('home')).content.decode()
        self.assertRegex(html, r'data-fallback="[^"]*hero-logo\.jpg"')

    def test_a_custom_hero_photo_url_is_used_when_one_is_set(self):
        self.set_images()
        settings = SiteSettings.get_settings()
        settings.hero_image_url = 'https://example.com/custom-hero.jpg'
        settings.save()
        self.assertEqual(self.hero_src(), 'https://example.com/custom-hero.jpg')
