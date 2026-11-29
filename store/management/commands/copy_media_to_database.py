import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from store.models import StoredFile


class Command(BaseCommand):
    help = 'Copy files from the local MEDIA_ROOT folder into the database (StoredFile). Local files are kept.'

    def handle(self, *args, **options):
        root = Path(settings.MEDIA_ROOT)
        if not root.exists():
            self.stdout.write('No local media folder found; nothing to copy.')
            return
        copied = 0
        for file_path in sorted(p for p in root.rglob('*') if p.is_file()):
            name = file_path.relative_to(root).as_posix()
            content_type = mimetypes.guess_type(name)[0] or 'application/octet-stream'
            StoredFile.objects.update_or_create(
                path=name,
                defaults={'content': file_path.read_bytes(), 'content_type': content_type},
            )
            copied += 1
            self.stdout.write(f'  {name}')
        self.stdout.write(self.style.SUCCESS(f'Copied {copied} file(s) into the database.'))
