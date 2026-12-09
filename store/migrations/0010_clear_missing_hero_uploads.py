from django.db import migrations


def clear_missing_uploads(apps, schema_editor):
    """Forget uploaded hero or logo pictures whose files are not stored, so the built-in logo picture shows."""
    SiteSettings = apps.get_model('store', 'SiteSettings')
    StoredFile = apps.get_model('store', 'StoredFile')
    site = SiteSettings.objects.filter(pk=1).first()
    if site is None:
        return
    cleared = []
    for field in ('hero_image', 'logo_image'):
        name = getattr(site, field).name
        if name and not StoredFile.objects.filter(path=name).exists():
            setattr(site, field, '')
            cleared.append(field)
    if cleared:
        site.save(update_fields=cleared)


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0009_site_features'),
    ]

    operations = [
        migrations.RunPython(clear_missing_uploads, migrations.RunPython.noop),
    ]
