"""Photos, from the upload to the project's own model."""

import base64
import hashlib
import uuid
from datetime import timedelta
from unittest import mock

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import Client, override_settings
from fieldroom import PhotosField
from fieldroom.attachments import KEPT_FOR, MAX_BYTES
from fieldroom.manifest import describe_action
from fieldroom.models import Attachment, Receipt
from jobs.fieldroom import MyJobs
from jobs.models import Inspection, InspectionPhoto, WorkOrder
from jobs.services import reassign

from .test_api import ANA, BORIS
from .test_commands import INSPECT, CommandTestCase, replaced_service
from .test_protocol import example

EXAMPLE = example("photos.json")
PHOTO = base64.b64decode(EXAMPLE["photo_in_base64"])
COMMAND = EXAMPLE["command"]
DIGEST = COMMAND["answers"]["photos"][0]


def digest_of(content):
    return hashlib.sha256(content).hexdigest()


def another(number):
    return b"\xff\xd8\xff" + bytes([number]) * 100


class PhotoTestCase(CommandTestCase):
    def upload(self, content=PHOTO, digest=None, headers=ANA, resource="jobs", client=None):
        return (client or self.client).put(
            f"/fieldroom/v1/resources/{resource}/attachments/{digest or digest_of(content)}",
            content,
            content_type="image/png",
            headers=headers,
        )

    def send(self, photos=None, **changes):
        answers = COMMAND["answers"] | ({} if photos is None else {"photos": photos})
        return super().send(**{**COMMAND, "answers": answers, **changes})


class UploadTests(PhotoTestCase):
    def test_it_s_the_example(self):
        self.assertEqual(DIGEST, digest_of(PHOTO))
        answer = self.send()
        self.assertEqual((answer.status_code, answer.json()), (409, EXAMPLE["first_answer"]))
        self.assertNothingHappened()

        # As with a command, an app has no CSRF token.
        client, upload = Client(enforce_csrf_checks=True), EXAMPLE["upload"]
        answer = client.put(f"/fieldroom/{upload['path']}", PHOTO, content_type=upload["content_type"], headers=ANA)
        self.assertEqual((answer.status_code, answer.json()), (200, upload["answer"]))
        self.assertNothingHappened()

        self.assertEqual(self.accepted(self.send()), EXAMPLE["second_answer"])
        photo = InspectionPhoto.objects.get()
        self.assertEqual((photo.inspection.result, photo.file.read()), ("repair", PHOTO))
        self.assertTrue(photo.file.name.endswith(".png"))
        self.assertEqual(Attachment.objects.count(), 0)

    def test_the_same_photo_twice(self):
        for _ in range(2):
            self.assertEqual(self.upload().status_code, 200)
        self.assertEqual(Attachment.objects.count(), 1)

    def test_bytes_that_don_t_fit_their_name(self):
        self.refused(self.upload(PHOTO[:-1], DIGEST), "malformed_request")
        for digest in (DIGEST.upper(), DIGEST[1:], "x"):
            self.refused(self.upload(digest=digest), "malformed_request")
        self.assertEqual(Attachment.objects.count(), 0)

    def test_what_isn_t_a_photo(self):
        for content in (b"", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"<script>", b"GIF89a", b"RIFF\0\0\0\0WAVE"):
            with self.subTest(content):
                self.refused(self.upload(content), "unsupported_photo")
        self.assertEqual(self.upload(b"RIFF\0\0\0\0WEBPVP8 ").status_code, 200)

    def test_how_large_one_can_be(self):
        # Django's limit is for forms.
        with override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=100):
            self.assertEqual(self.upload(PHOTO.ljust(MAX_BYTES, b"\0")).status_code, 200)
            self.refused(self.upload(PHOTO.ljust(MAX_BYTES + 1, b"\0")), "request_too_large")

    def test_who_can_t(self):
        self.refused(self.upload(headers={}), "not_signed_in")
        self.refused(self.upload(resource="nothing"), "not_found")
        with without_photos():
            self.refused(self.upload(), "not_found")
        self.assertEqual(self.client.get(f"/fieldroom/{EXAMPLE['upload']['path']}", headers=ANA).status_code, 405)

    def test_old_ones_go_with_the_next_upload(self):
        self.upload()
        self.upload(another(1), headers=BORIS)
        old = Attachment.objects.get(digest=DIGEST)
        Attachment.objects.filter(pk=old.pk).update(created_at=old.created_at - KEPT_FOR - timedelta(minutes=1))
        self.upload(another(2), headers=BORIS)
        self.assertEqual(
            set(Attachment.objects.values_list("digest", flat=True)), {digest_of(another(1)), digest_of(another(2))}
        )
        # Ana's app hears about it, and can send it again.
        self.assertEqual(self.refused(self.send(), "attachments_missing")["missing"], [DIGEST])


def without_photos():
    """The example as if its form had no field for photos."""

    class Form(forms.Form):
        result = forms.CharField()

    action = next(iter(MyJobs.get_actions()))
    return mock.patch.object(action, "form", Form)


class CommandWithPhotosTests(PhotoTestCase):
    def test_a_retry_needs_no_photo(self):
        self.upload()
        receipt = self.accepted(self.send())
        self.assertEqual(self.accepted(self.send()), receipt)
        self.assertEqual((Inspection.objects.count(), InspectionPhoto.objects.count()), (1, 1))

    def test_another_photo_is_another_command(self):
        self.upload()
        self.accepted(self.send())
        self.refused(self.send(photos=[]), "command_id_reused")

    def test_only_what_s_missing_is_asked_for(self):
        contents = [another(number) for number in range(3)]
        digests = [digest_of(content) for content in contents]
        self.upload(contents[1])
        error = self.refused(self.send(photos=digests), "attachments_missing")
        self.assertEqual(set(error["missing"]), {digests[0], digests[2]})
        # The one that was there still is.
        self.assertEqual(Attachment.objects.get().digest, digests[1])
        self.upload(contents[0])
        self.upload(contents[2])
        self.accepted(self.send(photos=digests))
        stored = InspectionPhoto.objects.order_by("pk")
        self.assertEqual([photo.file.read() for photo in stored], contents)

    def test_without_photos(self):
        for number, photos in enumerate(([], None)):
            job = WorkOrder.objects.create(
                pk=30 + number, asset_label="Fan", due_at=self.job.due_at, technician=self.ana, revision=17
            )
            answers = {"result": "pass", "photos": photos}
            path = INSPECT.replace("17", str(job.pk))
            self.accepted(
                self.send(path=path, incarnation=str(job.incarnation), command_id=str(uuid.uuid4()), answers=answers)
            )
        self.assertEqual(InspectionPhoto.objects.count(), 0)

    def test_photos_of_somebody_else(self):
        """Whoever knows a digest gets neither the photo nor the news that it's there."""
        self.upload(headers=BORIS)
        self.assertEqual(self.refused(self.send(), "attachments_missing")["missing"], [DIGEST])
        with mock.patch("fieldroom.development.DevelopmentSite.get_workspace", return_value="other"):
            self.upload()
        self.refused(self.send(), "attachments_missing")

    def test_answers_that_can_t_be_right(self):
        for photos, code in (
            (DIGEST, "wrong_type"),
            ([5], "wrong_type"),
            ([None], "wrong_type"),
            ([DIGEST.upper()], "wrong_type"),
            ([DIGEST, DIGEST], "repeated"),
            ([digest_of(another(number)) for number in range(6)], "too_many"),
        ):
            with self.subTest(photos):
                error = self.refused(self.send(photos=photos), "invalid_answers")
                self.assertEqual([one["code"] for one in error["fields"]["photos"]], [code])
        self.assertNothingHappened()

    def test_nobody_uploads_for_what_would_be_refused_anyway(self):
        self.refused(self.send(base_revision="16"), "stale_revision")
        self.refused(self.send(action_version=2), "unsupported_action_version")
        with mock.patch.object(MyJobs, "has_action_permission", return_value=False):
            self.refused(self.send(), "not_allowed")
        reassign(job=self.job, technician=self.boris)
        self.refused(self.send(), "not_found")

    def test_photos_stay_until_a_command_is_accepted(self):
        def refuse(*args):
            raise ValidationError("Not today.")

        def fail(*args):
            raise RuntimeError("The disk is full")

        self.upload()
        with replaced_service(refuse):
            self.refused(self.send(), "invalid_answers")
        with replaced_service(fail):
            self.assertEqual(self.send(client=Client(raise_request_exception=False)).status_code, 500)
        self.assertEqual((Attachment.objects.count(), Receipt.objects.count()), (1, 0))
        self.accepted(self.send())

    def test_what_the_project_gets(self):
        service = mock.Mock(side_effect=lambda resource, request, job, data: job.delete())
        self.upload()
        with replaced_service(service):
            self.accepted(self.send())
        (photo,) = service.call_args.args[3]["photos"]
        self.assertEqual((photo.name, photo.content_type), (f"{DIGEST[:16]}.png", "image/png"))
        self.assertEqual((photo.size, photo.read()), (len(PHOTO), PHOTO))

    def test_a_form_that_needs_photos(self):
        class Form(forms.Form):
            photos = PhotosField(label="Evidence")

        action = next(iter(MyJobs.get_actions()))
        with mock.patch.object(action, "form", Form):
            self.assertEqual(
                describe_action(action)["fields"],
                [{"key": "photos", "kind": "photos", "label": "Evidence", "required": True, "max_count": 10}],
            )
            error = self.refused(self.send(answers={"photos": []}), "invalid_answers")
        self.assertEqual(error["fields"]["photos"][0]["code"], "required")


class AdminTests(PhotoTestCase):
    def test_who_sees_a_photo(self):
        self.upload()
        self.accepted(self.send())
        photo = InspectionPhoto.objects.get()
        address = f"/admin/jobs/inspection/photo/{photo.pk}"
        self.assertEqual(self.client.get(address).status_code, 302)

        clerk = get_user_model().objects.create_user("clerk", is_staff=True)
        self.client.force_login(clerk)
        self.assertEqual(self.client.get(address).status_code, 403)
        clerk.user_permissions.add(
            Permission.objects.get(codename="view_inspection"), Permission.objects.get(codename="view_inspectionphoto")
        )
        answer = self.client.get(address)
        self.assertEqual((b"".join(answer.streaming_content), answer["Content-Type"]), (PHOTO, "image/png"))
        self.assertEqual(answer["X-Content-Type-Options"], "nosniff")
        self.assertContains(self.client.get(f"/admin/jobs/inspection/{photo.inspection_id}/change/"), address)
