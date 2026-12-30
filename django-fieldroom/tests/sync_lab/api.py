"""In-process differential checks against the inspections project."""

import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jobs.fieldroom import MyJobs
from jobs.models import Inspection, InspectionPhoto, WorkOrder
from jobs.services import reassign

from fieldroom.models import Attachment, Receipt
from tests.test_api import DUE, ApiTestCase
from tests.test_protocol import example

from .model import Device, Edit, Server, Snapshot
from .store import migrate, transition

JOB = "/fieldroom/v1/resources/jobs"
COMMAND = example("command.json")["command"]
OTHER = COMMAND | {
    "command_id": "74f54bc7-a280-4f97-9da7-63d7d51908a9",
    "answers": {"result": "repair", "notes": "Check motor"},
}
MEDIA = example("photos.json")
PNG = base64.b64decode(MEDIA["photo_in_base64"])


def decode(body):
    answers = body["answers"]
    return Edit(
        body["command_id"],
        answers.get("notes", ""),
        body["base_revision"],
        body["action_version"],
        answers.get("photos", [""])[0],
    )


class Offline(ApiTestCase):
    def setUp(self):
        self.server = Server()
        actor = patch("fieldroom.development.DevelopmentSite.authenticate", return_value=self.ana)
        actor.start()
        self.addCleanup(actor.stop)

    def effects(self, count):
        self.assertEqual((Inspection.objects.count(), Receipt.objects.count()), (count, count))

    def submit(self, body, expected):
        self.assertEqual(self.server.submit(decode(body)), expected)
        response = self.client.post(f"{JOB}/17/actions/inspect", json.dumps(body), content_type="application/json")
        if expected == "accepted":
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), example("command.json")["receipt"] | {"command_id": body["command_id"]})
        else:
            self.refused(response, expected)
        self.effects(len(self.server.receipts))
        return response.json()

    def records(self):
        records = self.get("resources/jobs", headers={})["records"]
        self.assertEqual(bool(records), self.server.visible)
        return records

    def race(self, first, second):
        self.assertEqual(self.records(), example("snapshot.json")["records"][:1])
        a, b = Device(decode(first)), Device(decode(second))
        receipt = self.submit(first, "accepted")
        self.assertEqual(a.outcome, "queued")
        error = self.submit(second, "not_found")
        b.receive(b.pending.key, error["error"]["code"])
        self.assertEqual(b.outcome, "not_found")
        self.assertEqual(b.pending.notes, second["answers"]["notes"])
        self.assertEqual(Inspection.objects.get().notes, first["answers"]["notes"])
        self.assertEqual(self.records(), [])
        reassign(job=self.job, technician=self.boris)
        with patch.object(MyJobs.get_actions()[0], "version", 2):
            self.server.version = 2
            self.assertEqual(self.submit(first, "accepted"), receipt)
        self.submit(first | {"answers": second["answers"]}, "command_id_reused")
        lookup = self.get(f"commands/{a.pending.key}", headers={})
        self.assertEqual(lookup, receipt)
        self.get(f"commands/{b.pending.key}", headers={}, status=404)
        for device in (a, b):
            device.receive(lookup["command_id"], lookup["outcome"])
            device.refresh(Snapshot(2, bool(self.records()), -100))
            device.refresh(Snapshot(1, True, 100))
            self.assertFalse(device.visible)
        self.assertEqual((a.outcome, b.outcome), ("accepted", "not_found"))
        duplicate = Inspection.objects.get()
        duplicate.pk = None
        duplicate.save()
        with self.assertRaises(AssertionError):
            self.effects(1)

    def test_a_first(self):
        self.race(COMMAND, OTHER)

    def test_b_first(self):
        self.race(OTHER, COMMAND)

    def test_visible_conflict(self):
        WorkOrder.objects.filter(pk=17).update(asset_label="New label", revision=18)
        self.server.revision = 18
        self.submit(COMMAND, "stale_revision")
        self.assertEqual(self.records()[0]["revision"], "18")
        self.effects(0)

    def replace(self, revision, expected):
        self.job.delete()
        self.server.visible = False
        self.submit(COMMAND, "not_found")
        self.assertEqual(self.records(), [])
        WorkOrder.objects.create(pk=17, asset_label="Other pump", technician=self.ana, due_at=DUE, revision=revision)
        self.server = Server(revision)
        self.submit(COMMAND, expected)

    def test_distinct_generation(self):
        self.replace(18, "stale_revision")
        self.effects(0)

    def test_reused_identity_gap(self):
        self.replace(17, "accepted")
        self.assertEqual(Inspection.objects.get().work_order.asset_label, "Other pump")

    def test_form_upgrade(self):
        original = json.dumps(COMMAND).encode()
        with TemporaryDirectory() as folder:
            restored, status = migrate(Path(folder) / "device.sqlite", original)
        self.assertEqual((restored, status), (original, "queued"))
        with patch.object(MyJobs.get_actions()[0], "version", 2):
            self.server.version = 2
            self.submit(json.loads(restored), "unsupported_action_version")
            self.effects(0)
            self.submit(OTHER | {"action_version": 2}, "accepted")

    def stage(self):
        command = MEDIA["command"]
        digest = decode(command).photo
        self.assertEqual(self.submit(command, "attachments_missing"), MEDIA["first_answer"])
        for data in (PNG[:-1], PNG, PNG):
            response = self.client.put("/fieldroom/" + MEDIA["upload"]["path"], data, content_type="image/png")
            actual = self.server.upload(digest, data)
            if data == PNG:
                self.assertEqual(actual, "uploaded")
                self.assertEqual((response.status_code, response.json()), (200, MEDIA["upload"]["answer"]))
            else:
                self.assertEqual(actual, "malformed_request")
                self.refused(response, actual)
                self.submit(command, "attachments_missing")
            self.assertEqual(Attachment.objects.count(), int(data == PNG))
            self.effects(0)
        return command

    def test_resume(self):
        command = self.stage()
        for _ in range(2):
            self.assertEqual(self.submit(command, "accepted"), MEDIA["second_answer"])
        self.assertEqual(InspectionPhoto.objects.get().file.read(), PNG)
        self.assertFalse(Attachment.objects.exists())

    def test_revoke_after_upload(self):
        command = self.stage()
        reassign(job=self.job, technician=self.boris)
        self.server.visible = False
        self.submit(command, "not_found")
        self.effects(0)
        self.assertFalse(InspectionPhoto.objects.exists())
        self.assertEqual(self.records(), [])

    def test_late_put(self):
        command = MEDIA["command"]
        upload = MEDIA["upload"]
        for remaining in (0, 1):
            response = self.client.put("/fieldroom/" + upload["path"], PNG, content_type="image/png")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(self.server.upload(decode(command).photo, PNG), "uploaded")
            self.submit(command, "accepted")
            self.assertEqual(Attachment.objects.count(), remaining)
            self.assertEqual(len(self.server.staged), remaining)
            self.assertEqual(InspectionPhoto.objects.count(), 1)

    def test_denial_then_lost_success(self):
        raw = json.dumps(COMMAND).encode()
        device = Device(decode(COMMAND))
        lookup = f"commands/{device.pending.key}"
        with TemporaryDirectory() as folder:
            queue = Path(folder) / "device.sqlite"
            self.assertEqual(migrate(queue, raw), (raw, "queued"))
            with patch.object(MyJobs, "has_action_permission", return_value=False):
                self.server.allowed = False
                self.assertEqual(self.records()[0]["actions"], [])
                self.submit(COMMAND, "not_allowed")
                self.effects(0)
                miss = self.get(lookup, headers={}, status=404)
            self.server.allowed = True
            body, state = transition(queue, "queued", "uncertain")
            self.assertEqual((body, state), (raw, "uncertain"))
            self.submit(json.loads(body), "accepted")
            self.assertEqual(self.records(), [])
            self.assertEqual(transition(queue, "queued", "failed"), (raw, "uncertain"))
            receipt = self.get(lookup, headers={})
            device.receive(receipt["command_id"], receipt["outcome"])
            self.assertEqual(transition(queue, "uncertain", device.outcome), (raw, "accepted"))
            device.receive(device.pending.key, miss["error"]["code"])
            self.assertEqual(device.outcome, "accepted")
            self.assertEqual(transition(queue, "uncertain", "queued"), (raw, "accepted"))

    def test_reuse_without_intermediate_requests(self):
        self.job.delete()
        WorkOrder.objects.create(pk=17, asset_label="Replacement", technician=self.ana, due_at=DUE, revision=17)
        self.submit(COMMAND, "accepted")
        self.assertEqual(Inspection.objects.get().work_order.asset_label, "Replacement")

    def test_two_errors_for_one_id(self):
        command = MEDIA["command"]
        early = self.submit(command, "attachments_missing")["error"]["code"]
        reassign(job=self.job, technician=self.boris)
        self.server.visible = False
        late = self.submit(command, "not_found")["error"]["code"]
        device = Device(decode(command))
        naive = Device(decode(command))
        for attempt, result in ((2, late), (1, early)):
            device.receive(device.pending.key, result, attempt)
            naive.receive(naive.pending.key, result)
        self.assertEqual(device.outcome, "not_found")
        self.assertEqual(naive.outcome, "attachments_missing")
        self.effects(0)
