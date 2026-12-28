"""Does what somebody asked for on a device: once, or not at all."""

import hashlib
import json

from django.core.exceptions import ValidationError
from django.db import IntegrityError, router, transaction

from .forms import check_answers, refuse_answers
from .models import Receipt
from .protocol import ProtocolError, not_found


def run_command(site, resource, action, record_id, command, request):
    """Returns the command's receipt, or raises a ProtocolError and leaves everything as it was."""
    pk = _parse_id(resource.model, record_id)
    # The receipt goes where the record is. In two databases, one could be saved without the other.
    using = router.db_for_write(resource.model)
    with transaction.atomic(using=using):
        receipt, is_new = _claim(using, site, resource, action, record_id, command, request)
        # Before anything else is looked at: after the first time, the record has moved on, and may be out of sight.
        if is_new:
            receipt.revision = _act(using, resource, action, pk, command, request)
            receipt.save(using=using, update_fields=["revision"])
        return receipt


def find_receipt(site, command_id, request):
    """The receipt of this account's command, or None if it wasn't done yet."""
    for using in {router.db_for_write(resource.model) for resource in site.resources}:
        if found := _own_receipts(using, site, request).filter(command_id=command_id).first():
            return found
    return None


def _own_receipts(using, site, request):
    return Receipt.objects.using(using).filter(workspace=site.get_workspace(request), actor=str(request.user.pk))


def _claim(using, site, resource, action, record_id, command, request):
    """Takes the command's id. If another request is doing the same command, this waits for how that one ends."""
    content = [
        resource.key,
        record_id,
        action.key,
        command.action_version,
        command.base_revision,
        command.answers,
    ]
    fingerprint = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    try:
        with transaction.atomic(using=using):
            return Receipt.objects.using(using).create(
                workspace=site.get_workspace(request),
                actor=str(request.user.pk),
                command_id=command.command_id,
                resource=resource.key,
                record_id=record_id,
                action=action.key,
                fingerprint=fingerprint,
                outcome=Receipt.Outcome.ACCEPTED,
            ), True
    except IntegrityError:
        existing = _own_receipts(using, site, request).filter(command_id=command.command_id).first()
        if existing is None:
            raise
    if existing.fingerprint != fingerprint:
        raise ProtocolError("command_id_reused", "This id was used for another command.")
    return existing, False


def _act(using, resource, action, pk, command, request):
    everything = resource.model._base_manager.using(using)
    # Locked by itself, because PostgreSQL can't lock what a scope with DISTINCT or an outer join returns. The scope is
    # asked afterwards, so it sees a change that this had to wait for, such as somebody else getting the job.
    everything.select_for_update().filter(pk=pk).first()
    record = resource.get_queryset(request).using(using).filter(pk=pk).first()
    if record is None:
        raise not_found()
    if not resource.has_action_permission(request, record, action):
        raise ProtocolError("not_allowed", "You can't do this with this record.")
    if command.action_version != action.version:
        raise ProtocolError("unsupported_action_version", "This form changed.", supported=action.version)
    if str(getattr(record, resource.revision_field)) != command.base_revision:
        raise ProtocolError("stale_revision", "The record changed since.")
    form = check_answers(action.form, command.answers)
    try:
        action.handler(resource, request, record, form.cleaned_data)
    except ValidationError as error:
        # The project's service found something that only it can know.
        refuse_answers(form, error)
    after = everything.filter(pk=pk).values_list(resource.revision_field, flat=True).first()
    if after is None:
        return None
    if str(after) == command.base_revision:
        # Somebody else's command for this revision would be accepted too, and overwrite this one.
        raise RuntimeError(
            f"{action.key!r} of {type(resource).__name__} didn't advance {resource.revision_field!r}, so it was undone."
        )
    return str(after)


def _parse_id(model, text):
    try:
        pk = model._meta.pk.to_python(text)
    except ValidationError:
        raise not_found() from None
    # Python reads "0_17" as 17, but an app only has ids that we sent. PostgreSQL takes no null characters.
    if str(pk) != text or len(text) > 255 or "\0" in text:
        raise not_found()
    return pk
