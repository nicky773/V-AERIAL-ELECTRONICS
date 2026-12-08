from django.db import migrations

LAPTOP_PHOTO_ID = 'photo-1496181133206'
LAPTOP_PHOTO_URL = 'https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=900&q=85'
LOGO_PICTURE = '/static/img/hero-logo.jpg'


def use_logo_picture(apps, schema_editor):
    """Show the logo picture for the Dell Latitude 5420 product and the Laptops & Computers category, only while they still use the laptop photo."""
    Category = apps.get_model('store', 'Category')
    Product = apps.get_model('store', 'Product')
    Product.objects.filter(slug='dell-latitude-5420', image_url__contains=LAPTOP_PHOTO_ID).update(image_url=LOGO_PICTURE)
    Category.objects.filter(slug='laptops-computers', image_url__contains=LAPTOP_PHOTO_ID).update(image_url=LOGO_PICTURE)


def restore_laptop_photo(apps, schema_editor):
    Category = apps.get_model('store', 'Category')
    Product = apps.get_model('store', 'Product')
    Product.objects.filter(slug='dell-latitude-5420', image_url=LOGO_PICTURE).update(image_url=LAPTOP_PHOTO_URL)
    Category.objects.filter(slug='laptops-computers', image_url=LOGO_PICTURE).update(image_url=LAPTOP_PHOTO_URL)


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0006_clear_stale_hero_url'),
    ]

    operations = [
        migrations.RunPython(use_logo_picture, restore_laptop_photo),
    ]
