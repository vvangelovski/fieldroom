"""Photos on their way: stored here from their upload until the command that they belong to is accepted."""

import hashlib
import re
from datetime import timedelta
from functools import partial

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, router, transaction
from django.utils import timezone

from .accounts import account_id
from .fields import form_kind
from .models import Attachment
from .protocol import ProtocolError, not_found

#: More than a photo of 2048 pixels needs. All photos of a command are in memory at once when it's done.
MAX_BYTES = 5 * 1024 * 1024
#: An app sends its command again right after the upload. If it doesn't, it's told what's missing and uploads again.
KEPT_FOR = timedelta(days=1)

_DIGEST = re.compile(r"[0-9a-f]{64}")


def is_digest(value):
    return isinstance(value, str) and _DIGEST.fullmatch(value) is not None


def store_attachment(site, resource, digest, request):
    """Keeps the body of the request for this account. Once more with the same bytes changes nothing."""
    if not any(
        form_kind(field) == "photos" for one in resource.get_actions() for field in one.form.base_fields.values()
    ):
        raise not_found()
    if not is_digest(digest):
        raise _malformed("An attachment is named by its SHA-256 digest, in lowercase.")
    content = _read(request)
    # Also finds a body that was cut off on its way.
    if hashlib.sha256(content).hexdigest() != digest:
        raise _malformed("These bytes have another digest.")
    if _find_type(content) is None:
        raise ProtocolError("unsupported_photo", "A photo has to be a JPEG, PNG or WebP.")
    # Where the command will look for it, which is where the record is.
    using = router.db_for_write(resource.model)
    _forget_old_ones(using)
    if not _own(using, site, request).filter(digest=digest).update(created_at=timezone.now()):
        try:
            with transaction.atomic(using=using):
                Attachment.objects.using(using).create(
                    workspace=site.get_workspace(request),
                    actor=account_id(request),
                    digest=digest,
                    content=content,
                )
        except IntegrityError:
            # Another request was faster with the same bytes. If it's something else, the row isn't there.
            if not _own(using, site, request).filter(digest=digest).exists():
                raise
    return {"sha256": digest, "size": len(content)}


def take_attachments(using, site, request, digests):
    """Removes these uploads of the account, and returns for each digest what makes a file of it.

    It runs in the command's transaction. If the command is refused or fails, they're all still there.
    """
    rows = _own(using, site, request).filter(digest__in=digests)
    found = {row.digest: bytes(row.content) for row in rows}
    if missing := sorted(digests - found.keys()):
        raise ProtocolError("attachments_missing", "Send these first.", missing=missing)
    rows.delete()
    return {digest: partial(_make_file, digest, content) for digest, content in found.items()}


def _make_file(digest, content):
    kind, ending = _find_type(content)
    return SimpleUploadedFile(f"{digest[:16]}.{ending}", content, kind)


def _find_type(content):
    """By its first bytes, and not by what the app says. It doesn't show that the rest is a picture."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def _read(request):
    # Not request.body, whose limit DATA_UPLOAD_MAX_MEMORY_SIZE is meant for forms and too small for a photo.
    content = request.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ProtocolError("request_too_large", f"A photo can have {MAX_BYTES} bytes at most.")
    return content


def _own(using, site, request):
    return Attachment.objects.using(using).filter(workspace=site.get_workspace(request), actor=account_id(request))


def _forget_old_ones(using):
    """Uploads whose command never came, of anybody. Done here, so a project needs no scheduled job for it."""
    with transaction.atomic(using=using):
        old = Attachment.objects.using(using).filter(created_at__lt=timezone.now() - KEPT_FOR)
        # Two uploads at once would otherwise wait for each other. A few at a time, so nobody waits long.
        ids = list(old.select_for_update(skip_locked=True).values_list("pk", flat=True)[:20])
        if ids:
            Attachment.objects.using(using).filter(pk__in=ids).delete()


def _malformed(message):
    return ProtocolError("malformed_request", message)
