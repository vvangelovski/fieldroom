"""What get_queryset() may return, and how its records are counted. These use real joins."""

import json
from datetime import timedelta
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.db.models import Count, F, Window
from django.db.models.functions import RowNumber
from django.test import Client, override_settings, skipUnlessDBFeature
from django.test.utils import isolate_apps
from jobs.fieldroom import MyJobs
from jobs.models import Inspection, WorkOrder

from .test_api import DUE, ApiTestCase
from .test_protocol import example


def scope(make):
    """Lets the example's resource return something else."""
    return mock.patch.object(MyJobs, "get_queryset", lambda self, request: make(request))


class ScopeTestCase(ApiTestCase):
    def add_jobs(self, ids, technician=None, **values):
        values = {"asset_label": "Fan", "due_at": DUE, "technician": technician or self.ana} | values
        WorkOrder.objects.bulk_create(WorkOrder(pk=pk, **values) for pk in ids)

    def add_inspections(self, pk, count, result="pass"):
        Inspection.objects.bulk_create(
            Inspection(work_order_id=pk, technician=self.ana, result=result) for _ in range(count)
        )

    def ids(self):
        return [one["id"] for one in self.get("resources/jobs")["records"]]


class ValidationTests(ScopeTestCase):
    def assertRefused(self, make, message):
        with (
            scope(make),
            mock.patch.object(MyJobs, "has_action_permission") as permission,
            mock.patch("fieldroom.snapshots.encode_value") as encode,
        ):
            with self.assertRaisesMessage(ImproperlyConfigured, message):
                self.get("resources/jobs")
            permission.assert_not_called()
            encode.assert_not_called()

    @isolate_apps("jobs")
    def test_another_model_with_the_same_fields_and_keys(self):
        class Lookalike(models.Model):  # noqa: DJ008
            asset_label = models.CharField(max_length=200)
            due_at = models.DateTimeField()
            status = models.CharField(max_length=20)
            revision = models.PositiveIntegerField()

            class Meta:
                app_label = "jobs"
                managed = False
                db_table = WorkOrder._meta.db_table

        self.assertEqual(Lookalike.objects.get().pk, self.job.pk)
        self.assertRefused(
            lambda request: Lookalike.objects.all(), "has to return records of WorkOrder, not of Lookalike"
        )

    def test_what_isn_t_a_queryset(self):
        for make in (
            lambda request: None,
            lambda request: [self.job],
            lambda request: WorkOrder.objects,
            lambda request: WorkOrder.objects.raw("SELECT * FROM jobs_workorder"),
        ):
            with self.subTest(make(None)):
                self.assertRefused(make, "has to return a queryset")

    def test_what_isn_t_made_of_records(self):
        everything = WorkOrder.objects.all()
        for name, projection in {
            "values": everything.values(),
            "values_list": everything.values_list("pk", "revision"),
            "flat": everything.values_list("pk", flat=True),
            "named": everything.values_list("pk", "revision", named=True),
            "groups": everything.values("status").annotate(count=Count("pk")),
        }.items():
            with self.subTest(name):
                self.assertRefused(lambda request, found=projection: found, "has to return whole records")

    def test_what_can_t_be_narrowed_to_one_record(self):
        everything = WorkOrder.objects.all()
        for name, found in {"slice": everything[:5], "union": everything.union(everything)}.items():
            with self.subTest(name):
                self.assertRefused(lambda request, found=found: found, "can't be a slice or a union")

    def test_an_app_isn_t_told_what_s_wrong(self):
        with (
            scope(lambda request: Inspection.objects.all()),
            mock.patch("fieldroom.development.DevelopmentSite.authenticate", return_value=self.ana),
            override_settings(DEBUG=False),
        ):
            answer = Client(raise_request_exception=False).get("/fieldroom/v1/resources/jobs")
        self.assertEqual(answer.status_code, 500)
        self.assertNotIn(b"Inspection", answer.content)
        self.assertNotIn(b"get_queryset", answer.content)

    def test_a_queryset_class_of_the_project(self):
        self.assertIsNot(type(WorkOrder.objects.all()), models.QuerySet)
        with scope(lambda request: WorkOrder.objects.assigned_to(request.user)):
            self.assertEqual(self.ids(), ["17"])

    def test_nothing_is_a_fine_answer(self):
        for name, found in {"none": WorkOrder.objects.none(), "no rows": WorkOrder.objects.filter(pk=99)}.items():
            with self.subTest(name), scope(lambda request, found=found: found):
                self.assertEqual(self.ids(), [])

    @isolate_apps("jobs")
    def test_a_proxy_is_a_model_of_its_own(self):
        class UrgentWorkOrder(WorkOrder):
            class Meta:
                app_label = "jobs"
                proxy = True

        self.assertRefused(lambda request: UrgentWorkOrder.objects.all(), "not of UrgentWorkOrder")
        asked = []

        def permission(resource, request, record, action):
            asked.append(type(record))
            return True

        with mock.patch.object(MyJobs, "model", UrgentWorkOrder):
            self.assertRefused(lambda request: WorkOrder.objects.all(), "records of UrgentWorkOrder, not of WorkOrder")
            with (
                scope(lambda request: UrgentWorkOrder.objects.all()),
                mock.patch.object(MyJobs, "has_action_permission", permission),
            ):
                self.assertEqual(self.ids(), ["17"])
        self.assertEqual(asked, [UrgentWorkOrder])

    def test_it_s_asked_for_once(self):
        make = mock.Mock(return_value=WorkOrder.objects.all())
        with scope(make):
            self.ids()
        make.assert_called_once()


class CountTests(ScopeTestCase):
    """The limit is about records. How many rows a join makes of them is the project's affair."""

    def inspected(self, request):
        return WorkOrder.objects.filter(technician=request.user, inspections__result="pass")

    def test_250_records_with_repeated_rows(self):
        self.add_jobs(range(1000, 1249))
        for pk in (17, *range(1000, 1249)):
            self.add_inspections(pk, 1)
        self.add_inspections(17, 5)
        self.add_inspections(1100, 5)
        self.assertEqual(self.inspected(mock.Mock(user=self.ana)).count(), 260)
        with scope(self.inspected), self.assertNumQueries(2):  # The user and the records.
            found = self.ids()
        self.assertEqual(sorted(map(int, found)), [17, *range(1000, 1249)])

    def test_one_record_with_more_rows_than_the_limit(self):
        self.add_inspections(17, 300)
        with scope(self.inspected), self.assertNumQueries(2):
            self.assertEqual(self.ids(), ["17"])

    def test_251_records_with_the_repeated_rows_first(self):
        self.add_jobs(range(1000, 1250), due_at=DUE + timedelta(days=1))
        for pk in (17, *range(1000, 1250)):
            self.add_inspections(pk, 1)
        self.add_inspections(17, 300)
        with scope(self.inspected):
            answer = self.client.get(
                "/fieldroom/v1/resources/jobs", headers={"Authorization": "Bearer development-ana"}
            )
        self.assertEqual(answer.json(), example("errors.json")["too_many_records"]["body"])

    def test_somebody_else_s_rows_don_t_count(self):
        self.add_jobs(range(1000, 1300), technician=self.boris)
        for pk in (17, 1000):
            self.add_inspections(pk, 300)
        with scope(self.inspected):
            found = self.get("resources/jobs")
        self.assertEqual([one["id"] for one in found["records"]], ["17"])
        self.assertNotIn("Fan", json.dumps(found))

    def test_equal_values_aren_t_equal_records(self):
        self.add_jobs([18, 19], asset_label="Pump 3")
        self.add_inspections(18, 2)
        with scope(lambda request: WorkOrder.objects.order_by("asset_label", "technician__username", "pk")):
            self.assertEqual(self.ids(), ["17", "18", "19"])
        # Each row has another date to sort by, which is where a plain DISTINCT would give up.
        with scope(lambda request: WorkOrder.objects.order_by("inspections__id")):
            self.assertCountEqual(self.ids(), ["17", "18", "19"])

    def test_the_project_s_order_is_kept(self):
        self.add_jobs([18, 19, 20])
        for pk in (17, 18, 19, 20):
            self.add_inspections(pk, 2)
        with scope(lambda request: self.inspected(request).order_by("-pk")):
            self.assertEqual(self.ids(), ["20", "19", "18", "17"])

    def test_what_the_project_added_is_there_for_the_permission(self):
        self.add_jobs([18])
        self.add_inspections(17, 3)
        self.add_inspections(18, 1)
        for name, make in {
            "count": lambda request: WorkOrder.objects.annotate(times=Count("inspections")),
            "distinct": lambda request: WorkOrder.objects.annotate(times=Count("inspections")).distinct(),
            "having": lambda request: WorkOrder.objects.annotate(times=Count("inspections")).filter(times__gte=1),
        }.items():
            with (
                self.subTest(name),
                scope(make),
                mock.patch.object(MyJobs, "has_action_permission", lambda *args: args[2].times == 1),
                self.assertNumQueries(2),
            ):
                found = self.get("resources/jobs")["records"]
                self.assertEqual({one["id"]: one["actions"] for one in found}, {"17": [], "18": ["inspect"]})

    def test_a_scope_with_a_window_of_its_own(self):
        self.add_jobs([18, 19], due_at=DUE + timedelta(days=1))
        first = Window(RowNumber(), partition_by=F("technician"), order_by="due_at")
        with scope(lambda request: WorkOrder.objects.alias(place=first).filter(place=1)):
            self.assertEqual(self.ids(), ["17"])

    @skipUnlessDBFeature("can_distinct_on_fields")
    def test_distinct_on(self):
        self.add_jobs([18, 19], due_at=DUE + timedelta(days=1))
        with scope(lambda request: WorkOrder.objects.order_by("technician", "-due_at", "-pk").distinct("technician")):
            self.assertEqual(self.ids(), ["19"])

    def test_related_records_that_are_fetched_too(self):
        self.add_inspections(17, 2)
        whole = lambda request: self.inspected(request).select_related("technician").prefetch_related("inspections")  # noqa: E731
        permission = lambda *args: args[2].technician.username == "ana" and len(args[2].inspections.all()) == 2  # noqa: E731
        with scope(whole), mock.patch.object(MyJobs, "has_action_permission", permission), self.assertNumQueries(3):
            self.assertEqual(self.get("resources/jobs")["records"][0]["actions"], ["inspect"])
