"""Regression cases for commands queued before replacement or upgrade."""

import json
import uuid
from unittest.mock import patch

from django.db import IntegrityError, transaction
from fieldroom.models import Receipt
from jobs.fieldroom import MyJobs
from jobs.models import WorkOrder
from jobs.services import reassign, record_inspection

from .test_api import ANA, BORIS, DUE
from .test_commands import COMMAND, INSPECT, CommandTestCase, replaced_service


class IdentityTests(CommandTestCase):
    def test_legacy_is_held(self):
        old = COMMAND.copy()
        del old["incarnation"]
        response = self.client.post(INSPECT, json.dumps(old), content_type="application/json", headers=ANA)
        self.refused(response, "malformed_request")
        self.assertFalse(Receipt.objects.exists())

    def replace(self):
        WorkOrder.objects.filter(pk=self.job.pk).delete()
        replacement = WorkOrder.objects.create(
            pk=17, asset_label="Replacement", technician=self.ana, due_at=DUE, revision=17
        )
        self.assertNotEqual(str(replacement.incarnation), COMMAND["incarnation"])
        return replacement

    def test_replacement_blocks_offline_update_and_delete(self):
        before = self.get("resources/jobs")["records"][0]
        self.assertEqual(before["incarnation"], COMMAND["incarnation"])
        new = self.replace()
        self.refused(self.send(), "stale_incarnation")
        self.assertNothingHappened()
        with replaced_service(lambda resource, request, record, data: record.delete()):
            self.refused(self.send(), "stale_incarnation")
            self.assertNothingHappened()
            fresh = self.get("resources/jobs")["records"][0]
            self.assertEqual(fresh["incarnation"], str(new.incarnation))
            args = {"incarnation": fresh["incarnation"], "command_id": str(uuid.uuid4())}
            receipt = self.accepted(self.send(**args))
            self.assertIsNone(receipt["revision"])
            self.assertFalse(WorkOrder.objects.exists())
            self.assertEqual(self.accepted(self.send(**args)), receipt)
            self.refused(self.send(command_id=args["command_id"]), "command_id_reused")

    def test_scope_and_permission_precede_identity(self):
        self.replace()
        self.refused(self.send(headers=BORIS), "not_found")
        with patch.object(MyJobs, "has_action_permission", return_value=False):
            self.refused(self.send(), "not_allowed")
        self.assertNothingHappened()

    def test_receipt_is_private_and_bound_to_original(self):
        receipt = self.accepted(self.send())
        self.assertEqual(self.accepted(self.send()), receipt)
        self.refused(self.send(incarnation=str(uuid.uuid4())), "command_id_reused")
        with patch("fieldroom.development.DevelopmentSite.get_workspace", return_value="other"):
            self.get(f"commands/{COMMAND['command_id']}", status=404)
            self.refused(self.send(), "not_found")
        self.assertEqual(Receipt.objects.count(), 1)

    def test_retired_and_live_tokens_are_protected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkOrder.objects.update(incarnation=uuid.uuid4())
        WorkOrder.objects.all().delete()
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkOrder.objects.create(pk=17, incarnation=self.job.incarnation, technician=self.ana, due_at=DUE)

    def test_stale_service_instances_cannot_be_retargeted(self):
        self.replace()
        with self.assertRaises(WorkOrder.DoesNotExist):
            reassign(job=self.job, technician=self.boris)
        with self.assertRaises(WorkOrder.DoesNotExist):
            record_inspection(job=self.job, actor=self.ana, result="pass")
        self.assertNothingHappened()

    def test_snapshot_identity_is_read_with_values(self):
        def replace_before_encoding(request, records):
            self.replace()
            return {}

        with (
            patch.object(MyJobs, "get_queryset", return_value=WorkOrder.objects.defer("incarnation")),
            patch.object(MyJobs, "snapshot_actions", side_effect=replace_before_encoding),
        ):
            row = self.get("resources/jobs")["records"][0]
        self.assertEqual(row["values"]["asset_label"], "Pump 3")
        self.assertEqual(row["incarnation"], COMMAND["incarnation"])

    def test_handler_cannot_swap_in_a_new_row_even_with_a_higher_revision(self):
        def swap(resource, request, record, answers):
            record.delete()
            WorkOrder.objects.create(pk=17, due_at=DUE, technician=self.ana, revision=18)

        with replaced_service(swap), self.assertRaisesMessage(RuntimeError, "replaced its own target"):
            self.send()
        self.assertNothingHappened()
        self.assertEqual(str(WorkOrder.objects.get().incarnation), COMMAND["incarnation"])

    def test_old_delete_retry_after_replacement_is_held(self):
        with replaced_service(lambda resource, request, record, data: record.delete()):
            receipt = self.accepted(self.send())
            new = WorkOrder.objects.create(pk=17, due_at=DUE, technician=self.ana, revision=17)
            self.assertIsNone(receipt["revision"])
            self.refused(self.send(), "not_found")
            self.assertEqual(WorkOrder.objects.get().incarnation, new.incarnation)
            self.refused(self.send(incarnation=str(new.incarnation)), "command_id_reused")
