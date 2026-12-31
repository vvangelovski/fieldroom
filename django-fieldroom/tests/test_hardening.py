"""Small independent receipt and media failure witnesses."""

from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from fieldroom.models import Attachment, Receipt
from jobs.models import InspectionPhoto

from .test_api import ANA
from .test_commands import COMMAND, RECEIPT, CommandTestCase, replaced_service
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


class IntentTests(CommandTestCase):
    def test_lookup_needs_original_intent(self):
        self.accepted(self.send())
        path = f"commands/{COMMAND['command_id']}"
        self.get(path, status=404)

    def test_queue_does_not_follow_workspace_switch(self):
        with patch("fieldroom.development.DevelopmentSite.get_workspace", return_value="other"):
            self.assertEqual(self.send().status_code, 404)
        self.assertNothingHappened()

    def test_conflicting_lookup(self):
        self.accepted(self.send())
        path = f"/fieldroom/v1/commands/{COMMAND['command_id']}"
        # Same fixture, only "Replace belt" changed to "Replace filter".
        other = "437f67f3793fb0479db33a177bc8be637f69a58acedda7b2bb23b0e08eb1d0e6"
        self.refused(self.send(answers={"result": "repair", "notes": "Replace filter"}), "command_id_reused")
        for intent in (other, RECEIPT["intent"]):
            answer = self.client.get(path, headers=ANA | {"Fieldroom-Intent": intent})
            self.assertEqual(answer.status_code, 200 if intent == RECEIPT["intent"] else 404)

    def test_deleted_receipt_stops_at_replacement(self):
        from jobs.models import WorkOrder

        with replaced_service(lambda resource, request, record, data: record.delete()):
            receipt = self.accepted(self.send())
            path = f"commands/{COMMAND['command_id']}"
            headers = ANA | {"Fieldroom-Intent": receipt["intent"]}
            self.assertEqual(self.get(path, headers), receipt)
            WorkOrder.objects.create(pk=17, asset_label="New", technician=self.ana, due_at=self.job.due_at)
            self.get(path, headers, status=404)
            self.refused(self.send(), "not_found")
            self.assertTrue(WorkOrder.objects.filter(pk=17, asset_label="New").exists())

    def test_revocation(self):
        self.accepted(self.send())
        with patch("jobs.fieldroom.MyJobs.has_action_permission", return_value=False):
            self.assertEqual(self.send().status_code, 404)
        self.assertEqual(Receipt.objects.count(), 1)

    def test_legacy_claim_is_reserved(self):
        self.accepted(self.send())
        Receipt.objects.update(incarnation=None)
        self.refused(self.send(), "command_id_reused")
        self.get(f"commands/{COMMAND['command_id']}", ANA | {"Fieldroom-Intent": RECEIPT["intent"]}, status=404)
        self.assertEqual(Receipt.objects.count(), 1)

    def test_lookup_rechecks_permission(self):
        self.accepted(self.send())
        path = f"commands/{COMMAND['command_id']}"
        headers = ANA | {"Fieldroom-Intent": RECEIPT["intent"]}
        with patch("jobs.fieldroom.MyJobs.has_action_permission", return_value=False):
            self.get(path, headers, status=404)
        self.assertEqual(self.get(path, headers), RECEIPT)

    def test_account_replacement_holds_even_a_still_visible_target(self):
        from django.contrib.auth import get_user_model
        from jobs.models import WorkOrder

        WorkOrder.objects.filter(pk=17).update(technician=self.boris)
        self.ana.delete()
        new = get_user_model().objects.create_user("ana", pk=7)
        WorkOrder.objects.filter(pk=17).update(technician=new)
        self.refused(self.send(), "not_found")
        self.assertNothingHappened()
        self.accepted(self.send(account_id=self.get("manifest")["account"]["id"]))
