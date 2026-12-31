"""The endpoints, with the example project behind them."""

import json
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase, override_settings
from fieldroom import FieldroomSite, site
from fieldroom.checks import check_sites
from fieldroom.development import check_deployment, check_tokens
from jobs.fieldroom import MyJobs
from jobs.models import Inspection, WorkOrder
from jobs.services import reassign

from .test_protocol import example

ANA = {"Authorization": "Bearer development-ana"}
BORIS = {"Authorization": "Bearer development-boris"}
DUE = datetime(2026, 12, 28, 9, tzinfo=timezone.utc)


# Django's test runner turns DEBUG off, and with it the tokens.
@override_settings(DEBUG=True)
class ApiTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.ana, cls.boris = users.create_user("ana", pk=7), users.create_user("boris", pk=8)
        cls.job = WorkOrder.objects.create(
            incarnation=example("command.json")["command"]["incarnation"],
            pk=17,
            asset_label="Pump 3",
            due_at=DUE,
            technician=cls.ana,
            revision=17,
            dispatcher_notes="Rude customer",
        )

    def get(self, path, headers=ANA, status=200):
        answer = self.client.get(f"/fieldroom/v1/{path}", headers=headers)
        self.assertEqual(answer.status_code, status, answer.content)
        return answer.json()

    def refused(self, answer, code):
        expected = example("errors.json")[code]
        self.assertEqual((answer.status_code, answer.json()["error"]["code"]), (expected["status"], code))
        return answer.json()["error"]


class SignInTests(ApiTestCase):
    def test_nobody_gets_in_without_a_token(self):
        for value in (
            "",
            "development-ana",
            "Basic development-ana",
            "Bearer ",
            "Bearer development-x",
            "Bearer ana",
        ):
            for path in ("manifest", "resources/jobs", "resources/nothing"):
                with self.subTest(value=value, path=path):
                    answer = self.client.get(f"/fieldroom/v1/{path}", headers={"Authorization": value})
                    self.refused(answer, "not_signed_in")
                    self.assertEqual(answer["WWW-Authenticate"], "Bearer")

    def test_a_session_of_the_website_isn_t_enough(self):
        self.client.force_login(self.ana)
        self.refused(self.client.get("/fieldroom/v1/manifest"), "not_signed_in")

    def test_a_blocked_account(self):
        get_user_model().objects.filter(username="ana").update(is_active=False)
        self.refused(self.client.get("/fieldroom/v1/manifest", headers=ANA), "not_signed_in")

    def test_without_debug_the_tokens_are_worth_nothing(self):
        with override_settings(DEBUG=False):
            self.refused(self.client.get("/fieldroom/v1/manifest", headers=ANA), "not_signed_in")

    def test_an_app_isn_t_sent_to_a_login_page(self):
        with self.modify_settings(MIDDLEWARE={"append": "django.contrib.auth.middleware.LoginRequiredMiddleware"}):
            self.get("manifest")
            self.refused(self.client.get("/fieldroom/v1/manifest"), "not_signed_in")


class ManifestTests(ApiTestCase):
    maxDiff = None

    def test_it_s_the_example(self):
        found, expected = self.get("manifest"), example("manifest.json")
        self.assertEqual(found | {"revision": expected["revision"]}, expected)

    def test_its_revision_changes_with_what_it_says(self):
        before = self.get("manifest")["revision"]
        self.assertEqual(self.get("manifest")["revision"], before)
        with mock.patch.object(MyJobs, "label", "Today"):
            self.assertNotEqual(self.get("manifest")["revision"], before)
            self.assertNotEqual(self.get("resources/jobs")["manifest_revision"], before)

    def test_nothing_is_kept_on_the_way(self):
        answer = self.client.get("/fieldroom/v1/manifest", headers=ANA)
        self.assertEqual(answer["Cache-Control"], "private, no-store")

    def test_other_methods(self):
        answer = Client(enforce_csrf_checks=True).post("/fieldroom/v1/manifest", headers=ANA)
        self.assertEqual((answer.status_code, answer["Allow"]), (405, "GET"))


class SnapshotTests(ApiTestCase):
    maxDiff = None

    def test_it_s_the_example(self):
        WorkOrder.objects.create(
            incarnation=example("snapshot.json")["records"][1]["incarnation"],
            pk=18,
            asset_label="Каиш 皮带",
            due_at=DUE + timedelta(minutes=90),
            technician=self.ana,
        )
        expected = example("snapshot.json")
        allowed = lambda self, request, record, action: record.pk == 17  # noqa: E731
        with mock.patch.object(MyJobs, "has_action_permission", allowed):
            found = self.get("resources/jobs")
        self.assertLess(datetime.fromisoformat(found["taken_at"].replace("Z", "+00:00")), datetime.now(timezone.utc))
        self.assertEqual(found["manifest_revision"], self.get("manifest")["revision"])
        for name in ("taken_at", "manifest_revision"):
            found[name] = expected[name]
        self.assertEqual(found, expected)

    def test_each_technician_sees_their_own(self):
        self.assertEqual(self.get("resources/jobs", BORIS)["records"], [])
        reassign(job=self.job, technician=self.boris)
        self.assertEqual(self.get("resources/jobs", ANA)["records"], [])
        self.assertEqual([one["id"] for one in self.get("resources/jobs", BORIS)["records"]], ["17"])

    def test_what_wasn_t_named_stays_here(self):
        for path in ("manifest", "resources/jobs"):
            self.assertNotIn("dispatcher", json.dumps(self.get(path)))
            self.assertNotIn("Rude", json.dumps(self.get(path)))

    def test_250_records_and_not_one_more(self):
        def add(ids):
            WorkOrder.objects.bulk_create(
                WorkOrder(pk=pk, asset_label="Fan", due_at=DUE, technician=self.ana) for pk in ids
            )

        add(range(1000, 1249))
        with self.assertNumQueries(2):  # The user and the records.
            self.assertEqual(len(self.get("resources/jobs")["records"]), 250)
        add([2000])
        error = self.refused(self.client.get("/fieldroom/v1/resources/jobs", headers=ANA), "too_many_records")
        self.assertEqual(error, example("errors.json")["too_many_records"]["body"]["error"])

    def test_a_scope_with_a_join_repeats_nothing(self):
        for _ in range(2):
            Inspection.objects.create(work_order=self.job, technician=self.ana, result="pass")
        twice = lambda self, request: WorkOrder.objects.filter(inspections__result="pass")  # noqa: E731
        with mock.patch.object(MyJobs, "get_queryset", twice):
            self.assertEqual(len(self.get("resources/jobs")["records"]), 1)

    def test_an_unknown_resource(self):
        self.refused(self.client.get("/fieldroom/v1/resources/nothing", headers=ANA), "not_found")


class SiteTests(SimpleTestCase):
    def test_the_settings_choose_it(self):
        self.assertTrue(site.development)

    def test_one_that_signs_nobody_in(self):
        mine = FieldroomSite()
        self.assertEqual(check_sites(), [])
        mine.register(MyJobs)
        self.assertEqual([problem.id for problem in check_sites()], ["fieldroom.E020"])

    @override_settings(FIELDROOM_DEVELOPMENT_TOKENS={"s3cret": "ana", "development-boris": "boris"})
    def test_a_development_token_looks_like_one(self):
        (problem,) = check_tokens()
        self.assertEqual(problem.id, "fieldroom.E021")
        self.assertNotIn("s3cret", str(problem))

    def test_a_deployment_needs_a_real_one(self):
        self.assertEqual([problem.id for problem in check_deployment()], ["fieldroom.E022"])


@override_settings(DEBUG=True)
class DemoTests(TestCase):
    def test_the_demo_has_work_for_both(self):
        call_command("demo", verbosity=0, stdout=mock.Mock())
        for headers, count in ((ANA, 3), (BORIS, 2)):
            answer = self.client.get("/fieldroom/v1/resources/jobs", headers=headers)
            self.assertEqual(len(answer.json()["records"]), count)
