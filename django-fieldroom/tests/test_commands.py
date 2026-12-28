"""Commands one after the other. What happens when they meet is in test_concurrency.py."""

import json
import uuid
from datetime import date
from unittest import mock

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import F
from django.test import Client, SimpleTestCase, override_settings
from fieldroom.forms import check_answers
from fieldroom.models import Receipt
from fieldroom.protocol import ProtocolError
from jobs.fieldroom import InspectionForm, MyJobs
from jobs.models import Inspection, WorkOrder
from jobs.services import reassign

from .test_api import ANA, BORIS, ApiTestCase
from .test_protocol import example

INSPECT = "/fieldroom/v1/resources/jobs/17/actions/inspect"
COMMAND = example("command.json")["command"]
RECEIPT = example("command.json")["receipt"]


def replaced_service(service):
    """The example's action, with another service behind it."""
    action = next(action for action in MyJobs.get_actions() if action.key == "inspect")
    return mock.patch.object(action, "handler", service)


class CommandTestCase(ApiTestCase):
    def send(self, path=INSPECT, headers=ANA, client=None, **changes):
        return (client or self.client).post(
            path, json.dumps(COMMAND | changes), content_type="application/json", headers=headers
        )

    def accepted(self, answer):
        self.assertEqual(answer.status_code, 200, answer.content)
        return answer.json()

    def assertNothingHappened(self):
        self.assertEqual((Inspection.objects.count(), Receipt.objects.count()), (0, 0))
        self.assertEqual(WorkOrder.objects.get(pk=17).status, "assigned")


class AcceptedTests(CommandTestCase):
    def test_it_s_the_example(self):
        # The app has no cookie, and so no CSRF token either.
        self.assertEqual(self.accepted(self.send(client=Client(enforce_csrf_checks=True))), RECEIPT)
        inspection = Inspection.objects.get()
        self.assertEqual((inspection.result, inspection.notes), ("repair", "Replace belt"))
        self.assertEqual(inspection.technician, self.ana)
        self.assertEqual(WorkOrder.objects.get(pk=17).revision, 18)

    def test_a_retry_gets_the_same_receipt(self):
        self.accepted(self.send())
        # The job was inspected, so Ana can't see it any more. The receipt is hers all the same.
        self.assertEqual(self.get("resources/jobs")["records"], [])
        self.assertEqual(self.accepted(self.send()), RECEIPT)
        reassign(job=self.job, technician=self.boris)
        self.assertEqual(self.accepted(self.send()), RECEIPT)
        self.assertEqual(Inspection.objects.count(), 1)

    def test_the_order_of_answers_means_nothing(self):
        self.accepted(self.send())
        self.accepted(self.send(answers=dict(reversed(COMMAND["answers"].items()))))

    def test_a_retry_after_the_form_changed(self):
        self.accepted(self.send())
        action = MyJobs.get_actions()[0]
        with mock.patch.object(action, "version", 2):
            self.assertEqual(self.accepted(self.send()), RECEIPT)

    def test_looking_up_a_receipt(self):
        path = f"commands/{COMMAND['command_id']}"
        self.get(path, status=404)
        self.accepted(self.send())
        self.assertEqual(self.get(path), RECEIPT)
        self.assertEqual(self.get(path, BORIS, status=404)["error"]["code"], "not_found")

    def test_receipts_are_kept_apart_by_workspace(self):
        self.accepted(self.send())
        with mock.patch("fieldroom.development.DevelopmentSite.get_workspace", return_value="other"):
            self.get(f"commands/{COMMAND['command_id']}", status=404)

    def test_an_action_that_removes_the_record(self):
        def remove(resource, request, job, cleaned_data):
            job.delete()

        with replaced_service(remove):
            self.assertIsNone(self.accepted(self.send())["revision"])

    def test_answers_aren_t_kept_in_the_receipt(self):
        self.accepted(self.send())
        self.assertNotIn("belt", str(Receipt.objects.values().get()))


class RefusedTests(CommandTestCase):
    def test_an_id_for_two_commands(self):
        self.accepted(self.send())
        other = WorkOrder.objects.create(pk=18, asset_label="Fan", due_at=self.job.due_at, technician=self.ana)
        for changes in (
            {"answers": {"result": "pass"}},
            {"base_revision": "18"},
            {"action_version": 2},
            {"path": INSPECT.replace("17", str(other.pk))},
        ):
            with self.subTest(changes):
                self.refused(self.send(**changes), "command_id_reused")
        self.assertEqual(Inspection.objects.count(), 1)

    def test_another_account_with_the_same_id(self):
        self.accepted(self.send())
        self.refused(self.send(headers=BORIS), "not_found")

    def test_a_stale_revision(self):
        for revision in ("16", "18", "017", "x"):
            self.refused(self.send(base_revision=revision), "stale_revision")
        self.assertNothingHappened()

    def test_what_isn_t_there_for_this_account(self):
        reassign(job=self.job, technician=self.boris)
        paths = [INSPECT, *(INSPECT.replace("17", other) for other in ("99", "017", "x", "1/7", "%00", "9" * 300))]
        paths += [INSPECT.replace("jobs", "nothing"), INSPECT.replace("inspect", "approve")]
        bodies = set()
        for path in paths:
            with self.subTest(path):
                answer = self.send(path)
                self.refused(answer, "not_found")
                bodies.add(answer.content)
        self.assertEqual(len(bodies), 1)
        self.assertNothingHappened()

    def test_an_action_that_this_record_doesn_t_allow(self):
        with mock.patch.object(MyJobs, "has_action_permission", return_value=False):
            self.refused(self.send(), "not_allowed")
        self.assertNothingHappened()

    def test_a_form_of_another_version(self):
        error = self.refused(self.send(action_version=2), "unsupported_action_version")
        self.assertEqual(error["supported"], 1)
        self.assertNothingHappened()

    def test_invalid_answers(self):
        error = self.refused(self.send(answers={"notes": "x" * 1001}), "invalid_answers")
        self.assertEqual(
            {name: one[0]["code"] for name, one in error["fields"].items()},
            {"result": "required", "notes": "max_length"},
        )
        self.assertNothingHappened()

    def test_what_the_service_refuses(self):
        # Inspected without a new revision, which only somebody who goes around the service can do.
        everything = lambda self, request: WorkOrder.objects.all()  # noqa: E731
        WorkOrder.objects.update(status="inspected")
        with mock.patch.object(MyJobs, "get_queryset", everything):
            error = self.refused(self.send(), "invalid_answers")
            self.assertEqual(error["form"], example("errors.json")["invalid_answers"]["body"]["error"]["form"])
            WorkOrder.objects.update(status="assigned", technician=self.boris)
            self.refused(self.send(), "not_allowed")
        self.assertNothingHappened()

    def test_a_service_that_names_fields(self):
        def service(*args):
            raise ValidationError({"notes": "Too short.", "budget": "Too low."})

        with replaced_service(service):
            error = self.refused(self.send(), "invalid_answers")
        self.assertEqual([one["message"] for one in error["fields"]["notes"]], ["Too short."])
        self.assertEqual([one["message"] for one in error["form"]], ["Too low."])

    def test_requests_that_can_t_be_read(self):
        self.refused(self.client.post(INSPECT, COMMAND, headers=ANA), "malformed_request")
        self.refused(self.send(command_id="c-1"), "malformed_request")
        with override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=100):
            self.refused(self.send(), "request_too_large")
        self.assertEqual(self.client.get(INSPECT, headers=ANA).status_code, 405)
        self.refused(self.send(headers={}), "not_signed_in")
        self.assertNothingHappened()


class FaultTests(CommandTestCase):
    """A fault of the project is a 500, after which the app tries the same command again."""

    def fails(self, service):
        with replaced_service(service):
            with self.assertLogs("django.request", "ERROR"):
                answer = self.send(client=Client(raise_request_exception=False))
        self.assertEqual(answer.status_code, 500)
        self.assertNothingHappened()

    def test_a_service_that_fails_halfway(self):
        def service(resource, request, job, cleaned_data):
            Inspection.objects.create(work_order=job, technician=request.user, **cleaned_data)
            WorkOrder.objects.filter(pk=job.pk).update(status="inspected", revision=F("revision") + 1)
            raise RuntimeError("The disk is full")

        self.fails(service)
        self.assertEqual(self.accepted(self.send()), RECEIPT)

    def test_a_service_that_forgets_the_revision(self):
        def service(resource, request, job, cleaned_data):
            Inspection.objects.create(work_order=job, technician=request.user, **cleaned_data)

        self.fails(service)
        with replaced_service(service), self.assertRaisesMessage(RuntimeError, "'inspect' of MyJobs didn't advance"):
            self.send(command_id=str(uuid.uuid4()))


class AnswerTests(SimpleTestCase):
    class Form(forms.Form):
        prefix = "visit"
        day = forms.DateField(input_formats=["%d/%m/%Y"])
        agreed = forms.BooleanField()
        note = forms.CharField(required=False)
        photo = forms.FileField(required=False)

        def clean_photo(self):
            if self.cleaned_data.get("note") == "photo":
                raise ValidationError("A photo is needed.", code="no_photo")

    good = {"day": "2026-12-28", "agreed": True}

    def codes(self, **answers):
        with self.assertRaises(ProtocolError) as caught:
            check_answers(self.Form, self.good | answers)
        details = caught.exception.details
        return {name: [one["code"] for one in found] for name, found in details["fields"].items()} | (
            {"form": [one["code"] for one in details["form"]]} if details["form"] else {}
        )

    def test_good_ones(self):
        cleaned = check_answers(self.Form, self.good | {"note": None}).cleaned_data
        self.assertEqual((cleaned["day"], cleaned["agreed"], cleaned["note"]), (date(2026, 12, 28), True, ""))

    def test_the_wrong_type(self):
        for name, value in (
            ("day", 20261228),
            ("agreed", "true"),
            ("agreed", 1),
            ("note", 5),
            ("note", ["x"]),
            ("note", {}),
        ):
            with self.subTest(name=name, value=value):
                self.assertEqual(self.codes(**{name: value}), {name: ["wrong_type"]})

    def test_dates(self):
        for value in ("28/12/2026", "20261228", "2026-02-30", "2026-W53-1", "", "٢٠٢٦-١٢-٢٨"):
            with self.subTest(value):
                self.assertEqual(self.codes(day=value), {"day": ["invalid"]})

    def test_a_required_box_has_to_be_ticked(self):
        self.assertEqual(self.codes(agreed=False), {"agreed": ["required"]})

    def test_a_null_is_no_answer(self):
        self.assertEqual(self.codes(day=None), {"day": ["required"]})

    def test_a_field_that_the_app_can_t_have(self):
        self.assertEqual(self.codes(gone="x", photo="x"), {"gone": ["unknown_field"], "photo": ["unknown_field"]})
        self.assertEqual(self.codes(note="photo"), {"form": ["no_photo"]})

    def test_null_characters(self):
        with self.assertRaises(ProtocolError):
            check_answers(InspectionForm, {"result": "pass", "notes": "\0"})
