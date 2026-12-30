"""Serial Django comparisons. Some cases intentionally characterize undesirable outcomes."""

import base64
import hashlib
import json
from datetime import timedelta
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import transaction
from fieldroom.models import Attachment, Receipt
from jobs.fieldroom import MyJobs
from jobs.models import Inspection, InspectionPhoto, WorkOrder

from .night_model import HOME, OTHER, Device, Edit, Server, View, upgrade
from .test_api import DUE, ApiTestCase
from .test_commands import COMMAND, INSPECT, replaced_service
from .test_protocol import example

TOKEN = COMMAND["incarnation"]
NEW = str(UUID(int=100))
PHOTO = example("photos.json")
PNG = base64.b64decode(PHOTO["photo_in_base64"])
JOBS = "/fieldroom/v1/resources/jobs"


def device(index, token=TOKEN):
    edit = Edit(str(UUID(int=index + 1)), token, f"device {index}")
    return Device(edit, (-365, 0, 365)[index], token)


def wire(edit):
    return COMMAND | {
        "command_id": edit.key,
        "incarnation": edit.token,
        "answers": {"result": "repair", "notes": edit.notes},
    }


class ThreeDevices(ApiTestCase):
    def setUp(self):
        self.actor = self.ana
        actor = patch("fieldroom.development.DevelopmentSite.authenticate", side_effect=lambda request: self.actor)
        actor.start()
        self.addCleanup(actor.stop)

    def post(self, body, expected):
        response = self.client.post(INSPECT, json.dumps(body), content_type="application/json")
        if expected == "accepted":
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()["outcome"], "accepted")
            self.assertEqual(response.json()["command_id"], body["command_id"])
        else:
            self.refused(response, expected)
        return response.json()

    def compare(self, server, client, expected):
        self.assertEqual(server.submit(client), expected)
        return self.post(wire(client.edit), expected)

    def lookup(self, key, status=200):
        return self.get(f"commands/{key}", headers={}, status=status)

    def read(self, number, day, client):
        rows = self.get("resources/jobs", headers={})["records"]
        return View(number, rows[0]["incarnation"] if rows else None, day + client.offset)

    def test_orders(self):
        for order in permutations(range(3)):
            with self.subTest(order=order), transaction.atomic():
                server = Server(TOKEN)
                clients = [device(i) for i in range(3)]
                cached = [self.read(1, 0, client) for client in clients]
                for client, view in zip(clients, cached, strict=True):
                    self.assertEqual(view.token, client.edit.token)
                    self.assertEqual(server.submit(client), "partitioned")
                replies = {}
                for position, i in enumerate(order):
                    clients[i].online = True
                    replies[i] = self.compare(server, clients[i], "accepted" if not position else "not_found")
                    clients[i].online = False
                winner = clients[order[0]]
                self.assertEqual(Inspection.objects.get().notes, winner.edit.notes)
                self.assertFalse(any(c.accepted for c in clients))
                winner.online = True
                self.assertEqual(self.compare(server, winner, "accepted"), replies[order[0]])
                receipt = self.lookup(winner.edit.key)
                self.assertEqual(receipt, replies[order[0]])
                self.assertEqual((Receipt.objects.count(), Inspection.objects.count()), (1, 1))
                for i, client in enumerate(clients):
                    client.online = True
                    client.snapshot(self.read(2, 90, client))
                    client.snapshot(cached[i])
                    for _ in range(2):
                        client.receipt(HOME, receipt["command_id"])
                    self.assertEqual(client.visible, server.visible)
                    self.assertEqual(client.accepted, client is winner)
                    if client is not winner:
                        self.lookup(client.edit.key, 404)
                        self.assertEqual(client.edit.notes, f"device {i}")
                transaction.set_rollback(True)

    def test_delete_replace_and_migrate(self):
        server = Server(TOKEN)
        a, b, c = [device(i) for i in range(3)]
        a.online = True
        old = wire(c.edit)
        del old["incarnation"]
        rows = [
            (json.dumps(wire(b.edit)).encode(), TOKEN),
            (json.dumps(old).encode(), None),
            (json.dumps(wire(a.edit)).encode(), NEW),
        ]
        with replaced_service(lambda resource, request, record, answers: record.delete()):
            receipt = self.compare(server, a, "accepted")
            self.assertIsNone(receipt["revision"])
            gone = self.read(2, 1, a)
            self.assertIsNone(gone.token)
            WorkOrder.objects.create(pk=17, incarnation=NEW, revision=17, technician=self.ana, due_at=DUE)
            server.visible = NEW
            self.assertEqual(self.compare(server, a, "accepted"), receipt)
            b.online = True
            self.compare(server, b, "stale_incarnation")
        for client in (a, b, c):
            client.snapshot(self.read(3, 90, client))
            client.snapshot(gone)
            client.receipt(HOME, receipt["command_id"])
            self.assertEqual(client.visible, NEW)
            self.assertEqual(client.accepted, client is a)
        with TemporaryDirectory() as folder:
            recovered = upgrade(Path(folder) / "queue", rows)
        self.assertEqual([body for body, _ in recovered], [body for body, _ in rows])
        self.assertEqual([state for _, state in recovered], ["ready", "held", "held"])
        with patch.object(MyJobs, "has_action_permission", return_value=False):
            server.permitted = False
            self.compare(server, b, "not_allowed")
        server.permitted = True
        self.post(json.loads(recovered[0][0]), "stale_incarnation")
        self.post(json.loads(recovered[1][0]), "malformed_request")
        self.assertFalse(Inspection.objects.exists())
        self.assertEqual(Receipt.objects.count(), 1)
        # Negative control. A rewriter erases the only signal the server can check.
        with transaction.atomic():
            self.post(old | {"incarnation": NEW}, "accepted")
            self.assertEqual(Inspection.objects.get().notes, c.edit.notes)
            transaction.set_rollback(True)
        fresh = device(2, NEW)
        fresh.edit = Edit(str(UUID(int=10)), NEW, "reviewed")
        fresh.online = True
        self.compare(server, fresh, "accepted")
        self.assertEqual(Inspection.objects.get().notes, "reviewed")

    def upload(self, data):
        digest = hashlib.sha256(data).hexdigest()
        reply = self.client.put(f"{JOBS}/attachments/{digest}", data, content_type="image/png")
        self.assertEqual((reply.status_code, reply.json()), (200, {"sha256": digest, "size": len(data)}))

    def test_long_partition_and_late_upload(self):
        body = PHOTO["command"]
        client = Device(Edit(body["command_id"], TOKEN, "", media=True), 365, TOKEN, online=True, file=PNG)
        server = Server(TOKEN)
        self.assertEqual(self.post(body, server.submit(client)), PHOTO["first_answer"])
        self.upload(PNG)
        server.upload(0, True)
        client.online = False
        self.assertEqual(server.submit(client), "partitioned")
        Attachment.objects.update(created_at=DUE - timedelta(days=90))
        with patch("fieldroom.attachments.timezone.now", return_value=DUE):
            self.upload(PNG + b"x")
        server.upload(90, False)
        client.online = True
        self.assertEqual(self.post(body, server.submit(client)), PHOTO["first_answer"])
        self.assertFalse(Receipt.objects.exists())
        self.upload(client.file)
        server.upload(90, True)
        receipt = self.post(body, server.submit(client))
        self.assertEqual(receipt, PHOTO["second_answer"])
        self.assertFalse(Attachment.objects.filter(digest=body["answers"]["photos"][0]).exists())
        self.upload(PNG)
        server.upload(91, True)
        self.assertEqual(self.post(body, server.submit(client)), receipt)
        self.assertTrue(Attachment.objects.filter(digest=body["answers"]["photos"][0]).exists())
        self.assertEqual(InspectionPhoto.objects.get().file.read(), PNG)
        self.assertEqual((Receipt.objects.count(), Inspection.objects.count()), (1, 1))
        client.receipt(HOME, receipt["command_id"])
        self.assertIsNone(client.file)

    def test_recycled_account_receipt(self):
        with replaced_service(lambda resource, request, record, answers: record.delete()):
            original = self.post(COMMAND, "accepted")
        key = COMMAND["command_id"]
        self.ana.delete()
        self.actor = self.boris
        self.lookup(key, 404)
        self.actor = get_user_model().objects.create_user("successor", pk=7)
        with patch("fieldroom.development.DevelopmentSite.get_workspace", return_value="other"):
            self.lookup(key, 404)
        self.assertEqual(self.lookup(key), original)

    def test_recycled_account_media(self):
        self.upload(PNG)
        self.job.delete()
        self.ana.delete()
        fresh = PHOTO["command"] | {"incarnation": NEW}
        for pk in (9, 7):
            with self.subTest(pk=pk), transaction.atomic():
                self.actor = get_user_model().objects.create_user("successor", pk=pk)
                WorkOrder.objects.create(pk=17, incarnation=NEW, technician=self.actor, revision=17, due_at=DUE)
                with patch("fieldroom.development.DevelopmentSite.get_workspace", return_value="other"):
                    self.post(fresh, "attachments_missing")
                if pk == 9:
                    self.post(fresh, "attachments_missing")
                    self.assertFalse(Inspection.objects.exists())
                else:
                    self.post(fresh, "accepted")
                    self.assertEqual(Inspection.objects.get().technician, self.actor)
                    self.assertEqual(InspectionPhoto.objects.get().file.read(), PNG)
                transaction.set_rollback(True)

    def test_switch_around_reply(self):
        client = device(0)
        client.online = True
        reply = self.compare(Server(TOKEN), client, "accepted")
        client.active = OTHER
        self.actor = self.boris
        self.lookup(client.edit.key, 404)
        client.receipt(HOME, reply["command_id"])
        self.assertFalse(client.accepted)
        self.actor = self.ana
        client.active = HOME
        client.receipt(HOME, self.lookup(client.edit.key)["command_id"])
        self.assertTrue(client.accepted)

    def test_duplicate_uuid_lookup(self):
        a, b = device(0), device(1)
        b.edit = Edit(a.edit.key, TOKEN, b.edit.notes)
        server = Server(TOKEN)
        a.online = b.online = True
        first = self.compare(server, a, "accepted")
        self.compare(server, b, "command_id_reused")
        reply = self.lookup(b.edit.key)
        self.assertEqual(reply, first)
        b.receipt(HOME, reply["command_id"])
        self.assertTrue(b.accepted)
        self.assertNotEqual(Inspection.objects.get().notes, b.edit.notes)
