"""Commands that meet. SQLite ignores select_for_update(), so these need PostgreSQL."""

import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.test import Client, TransactionTestCase, override_settings, skipUnlessDBFeature
from fieldroom.models import Attachment, Receipt
from jobs.fieldroom import MyJobs
from jobs.models import Inspection, InspectionPhoto, WorkOrder
from jobs.services import reassign

from .test_api import ANA, DUE
from .test_commands import COMMAND, INSPECT, RECEIPT, replaced_service
from .test_photos import DIGEST, EXAMPLE, PHOTO

THREADS = 8


@skipUnlessDBFeature("has_select_for_update")
@override_settings(DEBUG=True)
class ConcurrencyTests(TransactionTestCase):
    def setUp(self):
        users = get_user_model().objects
        self.ana, self.boris = users.create_user("ana", pk=7), users.create_user("boris", pk=8)
        self.job = WorkOrder.objects.create(
            incarnation=COMMAND["incarnation"],
            pk=17,
            asset_label="Pump 3",
            due_at=DUE,
            technician=self.ana,
            revision=17,
        )
        self.pool = ThreadPoolExecutor(THREADS)
        self.addCleanup(self.pool.shutdown)

    def start(self, work, *args):
        """Runs `work` in a thread, with a connection of its own that's closed afterwards."""

        def run():
            try:
                return work(*args)
            finally:
                connection.close()

        return self.pool.submit(run)

    def send(self, **changes):
        answer = Client(raise_request_exception=False).post(
            INSPECT, json.dumps(COMMAND | changes), content_type="application/json", headers=ANA
        )
        return answer.status_code, answer.json() if answer.status_code != 500 else None

    def wait_for_one_that_waits(self):
        """Until PostgreSQL says that somebody waits for a lock. The deadline is only for a broken test."""
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            with connection.cursor() as cursor:
                # Within a transaction, PostgreSQL would show the same moment again and again.
                cursor.execute("SELECT pg_stat_clear_snapshot()")
                cursor.execute(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
                if cursor.fetchone()[0]:
                    return
            time.sleep(0.01)
        self.fail("Nobody waited for a lock")

    def together(self, commands):
        gate = threading.Barrier(len(commands))

        def one(changes):
            connection.ensure_connection()
            gate.wait(20)
            return self.send(**changes)

        return [started.result(60) for started in [self.start(one, changes) for changes in commands]]

    def test_the_same_command_many_times_at_once(self):
        answers = self.together([{}] * THREADS)
        self.assertEqual(answers, [(200, RECEIPT)] * THREADS)
        self.assertEqual((Inspection.objects.count(), Receipt.objects.count()), (1, 1))

    def test_many_commands_for_one_revision(self):
        # The example's scope drops a job once it's inspected. Here Ana keeps it, or the others would only get a 404.
        hers = lambda self, request: WorkOrder.objects.filter(technician=request.user)  # noqa: E731
        with mock.patch.object(MyJobs, "get_queryset", hers):
            answers = self.together([{"command_id": str(uuid.uuid4())} for _ in range(THREADS)])
        self.assertEqual(sorted(status for status, _ in answers), [200] + [409] * (THREADS - 1))
        self.assertEqual({body["error"]["code"] for status, body in answers if status == 409}, {"stale_revision"})
        self.assertEqual((Inspection.objects.count(), Receipt.objects.count()), (1, 1))

    def test_a_job_that_s_given_to_somebody_else_meanwhile(self):
        with transaction.atomic():
            reassign(job=self.job, technician=self.boris)
            sent = self.start(self.send)
            self.wait_for_one_that_waits()
        status, body = sent.result(60)
        self.assertEqual((status, body["error"]["code"]), (404, "not_found"))
        self.assertEqual((Inspection.objects.count(), Receipt.objects.count()), (0, 0))

    def test_a_retry_while_the_first_one_fails(self):
        """The retry mustn't take the claim of the first for a receipt, because that one is undone."""
        entered, go_on = threading.Event(), threading.Event()
        original = next(iter(MyJobs.get_actions())).handler

        def service(*args):
            if not entered.is_set():
                entered.set()
                go_on.wait(60)
                raise RuntimeError("The first one fails")
            return original(*args)

        with replaced_service(service):
            first = self.start(self.send)
            self.assertTrue(entered.wait(20))
            second = self.start(self.send)
            try:
                self.wait_for_one_that_waits()
            finally:
                go_on.set()
            self.assertEqual(first.result(60)[0], 500)
            self.assertEqual(second.result(60), (200, RECEIPT))
        self.assertEqual((Inspection.objects.count(), Receipt.objects.count()), (1, 1))

    def upload(self):
        path = INSPECT.replace("17/actions/inspect", f"attachments/{DIGEST}")
        return Client(raise_request_exception=False).put(path, PHOTO, headers=ANA).status_code

    def test_the_same_photo_many_times_at_once(self):
        gate = threading.Barrier(THREADS)

        def one():
            connection.ensure_connection()
            gate.wait(20)
            return self.upload()

        self.assertEqual([started.result(60) for started in [self.start(one) for _ in range(THREADS)]], [200] * THREADS)
        self.assertEqual(Attachment.objects.count(), 1)

    def test_the_same_command_with_a_photo_many_times_at_once(self):
        self.upload()
        answers = self.together([EXAMPLE["command"]] * THREADS)
        self.assertEqual(answers, [(200, EXAMPLE["second_answer"])] * THREADS)
        self.assertEqual((InspectionPhoto.objects.count(), Attachment.objects.count()), (1, 0))

    def test_an_upload_while_a_command_takes_the_same_photo(self):
        """It's from an app that never heard that its first upload arrived. It mustn't fail or disturb the command."""
        self.upload()
        original = next(iter(MyJobs.get_actions())).handler
        late = []

        def service(*args):
            late.append(self.start(self.upload))
            self.wait_for_one_that_waits()
            return original(*args)

        with replaced_service(service):
            status, _ = self.send(answers={"result": "pass", "photos": [DIGEST]})
        self.assertEqual((status, late[0].result(60)), (200, 200))
        self.assertEqual((InspectionPhoto.objects.count(), Attachment.objects.count()), (1, 1))
