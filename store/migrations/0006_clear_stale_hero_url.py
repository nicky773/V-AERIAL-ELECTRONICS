from django.db import migrations


def clear_stale_hero_url(apps, schema_editor):
    """Empty the saved hero photo URL only when it is an old default photo, so the built-in logo picture shows."""
    SiteSettings = apps.get_model('store', 'SiteSettings')
    SiteSettings.objects.filter(hero_image_url__contains='unsplash').update(hero_image_url='')
    SiteSettings.objects.filter(hero_image_url__endswith='login-hero.png').update(hero_image_url='')


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0005_sitesettings_logo_image'),
    ]

    operations = [
        migrations.RunPython(clear_stale_hero_url, migrations.RunPython.noop),
    ]
