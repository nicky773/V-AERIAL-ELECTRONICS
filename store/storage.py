import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    """Stores uploaded files in the PostgreSQL StoredFile table."""

    def _save(self, name, content):
        from store.models import StoredFile
        content.seek(0)
        data = content.read()
        if isinstance(data, str):
            data = data.encode('utf-8')
        content_type = mimetypes.guess_type(name)[0] or 'application/octet-stream'
        StoredFile.objects.update_or_create(
            path=name, defaults={'content': data, 'content_type': content_type}
        )
        return name

    def _open(self, name, mode='rb'):
        from store.models import StoredFile
        obj = StoredFile.objects.filter(path=name).first()
        if obj is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(obj.content), name=name)

    def exists(self, name):
        from store.models import StoredFile
        return StoredFile.objects.filter(path=name).exists()

    def delete(self, name):
        from store.models import StoredFile
        StoredFile.objects.filter(path=name).delete()

    def size(self, name):
        from store.models import StoredFile
        obj = StoredFile.objects.filter(path=name).only('content').first()
        return len(bytes(obj.content)) if obj else 0

    def url(self, name):
        return reverse('stored_file', kwargs={'path': name})
