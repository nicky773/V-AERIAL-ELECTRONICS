from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Product


class StaticPagesSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.6

    def items(self):
        return ['home', 'products', 'promotions', 'contact', 'help', 'track_order']

    def location(self, item):
        return reverse(item)


class ProductSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return Product.objects.filter(stock__gt=0)

    def lastmod(self, product):
        return product.created_at

    def location(self, product):
        return reverse('product_detail', args=[product.slug])
