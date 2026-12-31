"""Acceptance checks separate from the historical overnight characterizations."""

import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import transaction
from jobs.models import Inspection, WorkOrder

from .test_api import DUE, ApiTestCase
from .test_commands import COMMAND, INSPECT, replaced_service
from .test_photos import COMMAND as PHOTO_COMMAND
from .test_photos import DIGEST, PHOTO


class LifetimeTests(ApiTestCase):
    def setUp(self):
        self.actor = self.ana
        auth = patch("fieldroom.development.DevelopmentSite.authenticate", side_effect=lambda request: self.actor)
        auth.start()
        self.addCleanup(auth.stop)

    def send(self, body):
        return self.client.post(INSPECT, json.dumps(body), content_type="application/json")

    def upload(self):
        response = self.client.put(
            f"/fieldroom/v1/resources/jobs/attachments/{DIGEST}", PHOTO, content_type="image/png"
        )
        self.assertEqual(response.status_code, 200)

    def account(self):
        return self.get("manifest", headers={})["account"]["id"]

    def turnover(self):
        get_user_model().objects.filter(pk=7).delete()
        self.actor = get_user_model().objects.create_user("ana", pk=7)

    def test_receipt_not_inherited(self):
        with replaced_service(lambda resource, request, record, answers: record.delete()):
            intent = self.send(COMMAND).json()["intent"]
        path = f"commands/{COMMAND['command_id']}"
        self.get(path, headers={"Fieldroom-Intent": intent})
        self.turnover()
        self.get(path, headers={"Fieldroom-Intent": intent}, status=404)
        self.refused(self.send(COMMAND), "not_found")

    def test_media_not_inherited(self):
        self.upload()
        self.job.delete()
        self.turnover()
        job = WorkOrder.objects.create(pk=17, technician=self.actor, due_at=DUE, revision=17)
        command = PHOTO_COMMAND | {"incarnation": str(job.incarnation)}
        self.refused(self.send(command), "not_found")
        command["account_id"] = self.account()
        self.refused(self.send(command), "attachments_missing")
        self.assertFalse(Inspection.objects.exists())
        self.upload()
        self.assertEqual(self.send(command).status_code, 200)
        self.assertEqual(self.send(command).status_code, 200)
        self.assertEqual(Inspection.objects.count(), 1)

    def test_device_scope_is_stable_until_committed_delete(self):
        self.job.delete()
        original = self.account()
        with transaction.atomic():
            self.turnover()
            self.assertNotEqual(self.account(), original)
            transaction.set_rollback(True)
        self.actor = self.ana
        self.assertEqual(self.account(), original)
        self.turnover()
        second = self.account()
        self.assertNotEqual(second, original)
        self.assertEqual(self.get("resources/jobs", headers={})["account"]["id"], second)
        self.turnover()
        self.assertNotIn(self.account(), (original, second))


class DevelopmentLifetime(ApiTestCase):
    def test_development_authentication_agrees_with_direct_actor(self):
        old = self.get("manifest")["account"]["id"]
        self.job.delete()
        self.ana.delete()
        new = get_user_model().objects.create_user("ana", pk=7)
        after = self.get("manifest")["account"]["id"]
        self.assertNotEqual(old, after)
        with patch("fieldroom.development.DevelopmentSite.authenticate", return_value=new):
            self.assertEqual(self.get("manifest", headers={})["account"]["id"], after)


class AdminRecovery(ApiTestCase):
    def test_missing_and_stale_revision(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", pk=99))
        path = "/admin/jobs/workorder/17/change/"
        data = {"asset_label": "wrong", "due_at_0": "2026-12-28", "due_at_1": "09:00", "technician": "7"}
        for original in ({}, {"original": COMMAND["incarnation"], "base_revision": 16}):
            response = self.client.post(path, data | original)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["adminform"].form.errors)
        self.assertEqual(WorkOrder.objects.get().revision, 17)

    def test_old_change_form(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", pk=99))
        path = "/admin/jobs/workorder/17/change/"
        form = self.client.get(path).context["adminform"].form
        data = {"asset_label": "old edit", "due_at_0": "2026-12-28", "due_at_1": "09:00", "technician": "7"}
        data.update({field.name: field.value() for field in form.hidden_fields()})
        self.job.delete()
        WorkOrder.objects.create(pk=17, asset_label="replacement", technician=self.ana, due_at=DUE, revision=17)
        response = self.client.post(path, data)
        self.assertEqual(WorkOrder.objects.get().asset_label, "replacement")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["adminform"].form.errors)
