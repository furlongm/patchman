from django.db import migrations


def strip_mirror_url_trailing_slash(apps, schema_editor):
    """ Mirrors from metalinks were stored with a trailing slash, but are now
        looked up without one. Strip it, or remove the mirror if one without
        the slash already exists, so that they are not duplicated.
    """
    Mirror = apps.get_model('repos', 'Mirror')
    for mirror in Mirror.objects.filter(url__endswith='/'):
        url = mirror.url.rstrip('/')
        if Mirror.objects.filter(url=url).exists():
            mirror.delete()
        else:
            mirror.url = url
            mirror.save(update_fields=['url'])


class Migration(migrations.Migration):

    dependencies = [
        ('repos', '0009_backfill_mirror_counts'),
    ]

    operations = [
        migrations.RunPython(strip_mirror_url_trailing_slash, migrations.RunPython.noop),
    ]
