"""Small independent receipt and media failure witnesses."""

from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from fieldroom.models import Attachment, Receipt
from jobs.models import InspectionPhoto

from .test_photos import PHOTO, PhotoTestCase


class RollbackTests(PhotoTestCase):
    def test_outer_rollback(self):
        self.upload()
        with transaction.atomic():
            self.accepted(self.send())
            name = InspectionPhoto.objects.get().file.name
            transaction.set_rollback(True)
        self.assertEqual((Receipt.objects.count(), Attachment.objects.count()), (0, 1))
        self.assertFalse(default_storage.exists(name))
        with patch.object(default_storage, "save", side_effect=AssertionError("external write")):
            receipt = self.accepted(self.send())
            self.assertEqual(self.accepted(self.send()), receipt)
        self.assertEqual(InspectionPhoto.objects.count(), 1)
        self.assertEqual(InspectionPhoto.objects.get().file.read(), PHOTO)

    def test_existing_file_survives_nested_rollback_and_retry(self):
        self.upload()
        existing = default_storage.save("inspections/keep.png", ContentFile(b"keep"))
        with transaction.atomic():
            self.accepted(self.send())
            transaction.set_rollback(True)
        self.accepted(self.send())
        current = InspectionPhoto.objects.get()
        old = InspectionPhoto.objects.create(inspection=current.inspection, legacy_file=existing)
        self.assertEqual(old.file.read(), b"keep")
        current.delete()
        self.assertEqual(default_storage.open(existing).read(), b"keep")
