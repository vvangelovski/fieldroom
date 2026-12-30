"""Commands one after the other. What happens when they meet is in test_concurrency.py."""

import json
import uuid
from datetime import date, timedelta
from unittest import mock

from django import forms
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import connection, models
from django.db.models import F, Window
from django.db.models.functions import RowNumber
from django.test import Client, SimpleTestCase, override_settings
from django.test.utils import isolate_apps
from fieldroom.checks import check_resource
from fieldroom.forms import check_answers
from fieldroom.models import Receipt
from fieldroom.protocol import ProtocolError
from jobs.fieldroom import InspectionForm, MyJobs
from jobs.models import Inspection, WorkOrder
from jobs.services import reassign

from .test_api import ANA, BORIS, DUE, ApiTestCase
from .test_protocol import example
from .test_scopes import scope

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
        self.refused(self.send(), "not_found")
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
        self.assertEqual(self.get(path, ANA | {"Fieldroom-Intent": RECEIPT["intent"]}), RECEIPT)
        self.assertEqual(
            self.get(path, BORIS | {"Fieldroom-Intent": RECEIPT["intent"]}, status=404)["error"]["code"], "not_found"
        )

    def test_receipts_are_kept_apart_by_workspace(self):
        self.accepted(self.send())
        with mock.patch("fieldroom.development.DevelopmentSite.get_workspace", return_value="other"):
            self.get(f"commands/{COMMAND['command_id']}", ANA | {"Fieldroom-Intent": RECEIPT["intent"]}, status=404)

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
            Inspection.objects.create(work_order=job, technician=request.user, result=cleaned_data["result"])
            WorkOrder.objects.filter(pk=job.pk).update(status="inspected", revision=F("revision") + 1)
            raise RuntimeError("The disk is full")

        self.fails(service)
        self.assertEqual(self.accepted(self.send()), RECEIPT)

    def test_a_service_that_forgets_the_revision(self):
        def service(resource, request, job, cleaned_data):
            Inspection.objects.create(work_order=job, technician=request.user, result=cleaned_data["result"])

        self.fails(service)
        with replaced_service(service), self.assertRaisesMessage(RuntimeError, "'inspect' of MyJobs has to advance"):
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


class ScopeTests(CommandTestCase):
    """The scope is asked after the record is locked, and says the same as in a snapshot."""

    def refuses_to_act(self, make, path=INSPECT, error=None, **changes):
        service = mock.Mock()
        with scope(make), replaced_service(service):
            if error:
                with self.assertRaisesMessage(ImproperlyConfigured, error):
                    self.send(path, **changes)
            else:
                self.refused(self.send(path, **changes), "not_found")
        service.assert_not_called()
        self.assertNothingHappened()

    @isolate_apps("jobs")
    def test_another_model_with_the_same_key(self):
        class Lookalike(models.Model):  # noqa: DJ008
            asset_label = models.CharField(max_length=200)
            revision = models.PositiveIntegerField()

            class Meta:
                app_label = "jobs"
                managed = False
                db_table = WorkOrder._meta.db_table

        self.refuses_to_act(lambda request: Lookalike.objects.all(), error="not of Lookalike")

    def test_what_isn_t_made_of_records(self):
        self.refuses_to_act(lambda request: WorkOrder.objects.values(), error="whole records")

    def test_a_record_that_appears_after_the_lock_found_none(self):
        def make(request):
            WorkOrder.objects.create(pk=99, asset_label="Fan", due_at=DUE, technician=self.ana, revision=17)
            return WorkOrder.objects.all()

        self.refuses_to_act(make, INSPECT.replace("17", "99"))

    def test_a_scope_that_compares_records(self):
        WorkOrder.objects.create(pk=18, asset_label="Fan", due_at=DUE + timedelta(days=1), technician=self.ana)
        first = Window(RowNumber(), partition_by=F("technician"), order_by="due_at")
        makes = {"window": lambda request: WorkOrder.objects.alias(place=first).filter(place=1)}
        if connection.features.can_distinct_on_fields:
            makes["distinct on"] = lambda request: WorkOrder.objects.order_by("technician", "due_at").distinct(
                "technician"
            )
        for name, make in makes.items():
            with self.subTest(name):
                with scope(make):
                    self.assertEqual([one["id"] for one in self.get("resources/jobs")["records"]], ["17"])
                # Looked for alone, 18 would be the first of its technician.
                self.refuses_to_act(make, INSPECT.replace("17", "18"), base_revision="1")

    def test_a_scope_with_a_join_and_an_annotation(self):
        for _ in range(2):
            Inspection.objects.create(work_order=self.job, technician=self.ana, result="pass")
        joined = WorkOrder.objects.filter(inspections__result="pass").distinct().annotate(who=F("technician__username"))
        permission = mock.Mock(side_effect=lambda request, record, action: record.who == "ana")
        with scope(lambda request: joined), mock.patch.object(MyJobs, "has_action_permission", permission):
            self.accepted(self.send())
        permission.assert_called_once()


class RevisionTests(CommandTestCase):
    """What's stored afterwards has to be higher than what was stored before, whatever the service says."""

    def setUp(self):
        WorkOrder.objects.update(revision=9)

    def run_with(self, change, **changes):
        def service(resource, request, job, cleaned_data):
            Inspection.objects.create(work_order=job, technician=request.user, result=cleaned_data["result"])
            change(job)

        with replaced_service(service):
            return self.send(client=Client(raise_request_exception=False), **{"base_revision": "9"} | changes)

    def test_it_goes_up(self):
        for revision in (10, 15, 100):
            before = WorkOrder.objects.get().revision
            with self.subTest(before=before, after=revision):
                answer = self.run_with(
                    lambda job, revision=revision: WorkOrder.objects.update(revision=revision),
                    base_revision=str(before),
                    command_id=str(uuid.uuid4()),
                )
                self.assertEqual(self.accepted(answer)["revision"], str(revision))

    def test_it_stays_or_goes_down(self):
        def only_in_memory(job):
            job.revision = 10

        def both(job):
            WorkOrder.objects.update(revision=8)
            job.revision = 10

        for name, change in {
            "the same": lambda job: WorkOrder.objects.update(revision=9),
            "lower": lambda job: WorkOrder.objects.update(revision=8),
            "used before": lambda job: WorkOrder.objects.update(revision=1),
            "an expression": lambda job: WorkOrder.objects.update(revision=F("revision") - 1),
            "only in memory": only_in_memory,
            "another in memory": both,
        }.items():
            with self.subTest(name):
                self.assertEqual(self.run_with(change).status_code, 500)
                self.assertNothingHappened()
                self.assertEqual(WorkOrder.objects.get().revision, 9)
        # Nothing of these is in the way of the same command once the service is right.
        WorkOrder.objects.update(revision=17)
        self.assertEqual(self.accepted(self.send()), RECEIPT)

    def test_an_expression_that_adds(self):
        def change(job):
            job.revision = F("revision") + 1
            job.save()

        self.assertEqual(self.accepted(self.run_with(change))["revision"], "10")

    def test_a_revision_is_compared_as_text_with_what_the_app_sent(self):
        for sent in ("8", "10", "09", " 9", "9.0"):
            with self.subTest(sent):
                self.refused(self.send(base_revision=sent), "stale_revision")
        self.assertNothingHappened()

    def test_a_retry_after_somebody_else_changed_it(self):
        self.assertEqual(self.accepted(self.send(base_revision="9"))["revision"], "10")
        reassign(job=self.job, technician=self.ana)
        self.assertEqual(self.accepted(self.send(base_revision="9"))["revision"], "10")
        self.assertEqual((Inspection.objects.count(), WorkOrder.objects.get().revision), (1, 11))


class OtherModelTests(CommandTestCase):
    """Models that the example doesn't have, with tables made for the test."""

    def make_model(self, **options):
        with connection.cursor() as cursor:
            if connection.features.has_native_uuid_field:
                cursor.execute(
                    "CREATE TABLE loose (id integer PRIMARY KEY, version integer NULL, incarnation uuid NOT NULL)"
                )
            else:
                cursor.execute(
                    "CREATE TABLE loose (id integer PRIMARY KEY, version integer NULL, incarnation char(32) NOT NULL)"
                )
            cursor.execute("INSERT INTO loose VALUES (17, 17, %s)", [COMMAND["incarnation"].replace("-", "")])

        class Loose(models.Model):  # noqa: DJ008
            incarnation = models.UUIDField(unique=True, editable=False)
            version = models.IntegerField(**options)

            class Meta:
                app_label = "jobs"
                managed = False
                db_table = "loose"

        for name, value in {
            "model": Loose,
            "revision_field": "version",
            "fields": (),
            "get_queryset": lambda self, request: Loose.objects.all(),
        }.items():
            patch = mock.patch.object(MyJobs, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        return Loose

    @isolate_apps("jobs")
    def test_a_revision_with_another_name(self):
        loose = self.make_model()
        with replaced_service(lambda resource, request, record, data: loose.objects.update(version=20)):
            self.assertEqual(self.accepted(self.send())["revision"], "20")
        with replaced_service(lambda resource, request, record, data: record.delete()):
            answer = self.send(base_revision="20", command_id=str(uuid.uuid4()))
            self.assertIsNone(self.accepted(answer)["revision"])

    @isolate_apps("jobs")
    def test_a_revision_that_s_gone_isn_t_a_record_that_s_gone(self):
        loose = self.make_model(null=True)
        # The system checks refuse the model. This is for a project that silences them.
        self.assertEqual([problem.id for problem in check_resource(MyJobs)], ["fieldroom.E004"])
        with replaced_service(lambda resource, request, record, data: loose.objects.update(version=None)):
            self.assertEqual(self.send(client=Client(raise_request_exception=False)).status_code, 500)
        self.assertEqual((loose.objects.get().version, Receipt.objects.count()), (17, 0))
        loose.objects.update(version=None)
        with replaced_service(lambda resource, request, record, data: loose.objects.update(version=1)):
            answer = self.send(client=Client(raise_request_exception=False), base_revision="None")
        self.assertEqual(answer.status_code, 500)
        self.assertEqual(Receipt.objects.count(), 0)
