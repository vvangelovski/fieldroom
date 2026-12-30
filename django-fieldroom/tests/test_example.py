"""The example's own rules. Fieldroom relies on every write advancing the revision."""

from datetime import datetime, timezone

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from jobs.models import Inspection, WorkOrder
from jobs.services import reassign, record_inspection


class ExampleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.ana, cls.boris = users.create_user("ana"), users.create_user("boris")
        cls.boss = users.create_superuser("boss")
        cls.job = WorkOrder.objects.create(
            asset_label="Pump 3", due_at=datetime(2026, 12, 28, 9, tzinfo=timezone.utc), technician=cls.ana
        )

    def revision(self):
        self.job.refresh_from_db()
        return self.job.revision

    def test_an_inspection(self):
        record_inspection(job=self.job, actor=self.ana, result="repair", notes="Replace belt")
        self.assertEqual(self.revision(), 2)
        self.assertEqual(self.job.status, "inspected")
        with self.assertRaises(ValidationError):
            record_inspection(job=self.job, actor=self.ana, result="pass")
        self.assertEqual(Inspection.objects.count(), 1)

    def test_only_the_assigned_technician(self):
        reassign(job=self.job, technician=self.boris)
        self.assertEqual(self.revision(), 2)
        with self.assertRaises(PermissionDenied):
            record_inspection(job=self.job, actor=self.ana, result="pass")

    def test_the_admin_advances_the_revision(self):
        self.client.force_login(self.boss)
        answer = self.client.post(
            f"/admin/jobs/workorder/{self.job.pk}/change/",
            {
                "original": str(self.job.incarnation),
                "base_revision": self.job.revision,
                "asset_label": "Pump 3",
                "due_at_0": "2026-12-28",
                "due_at_1": "09:00",
                "technician": self.boris.pk,
                "dispatcher_notes": "",
            },
        )
        self.assertEqual(answer.status_code, 302)
        self.assertEqual(self.revision(), 2)
        self.assertEqual(self.job.technician, self.boris)
