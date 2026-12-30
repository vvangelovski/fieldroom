"""Does what somebody asked for on a device: once, or not at all."""

import hashlib
import json
from functools import partial

from django.core.exceptions import ValidationError
from django.db import IntegrityError, router, transaction

from .accounts import account_id
from .attachments import take_attachments
from .forms import check_answers, refuse_answers
from .models import Receipt
from .protocol import ProtocolError, not_found
from .scopes import find_record, get_scope


def run_command(site, resource, action, record_id, command, request):
    """Returns the command's receipt, or raises a ProtocolError and leaves everything as it was."""
    if (command.workspace, command.account_id) != (site.get_workspace(request), account_id(request)):
        raise not_found()
    pk = _parse_id(resource.model, record_id)
    # The receipt goes where the record is. In two databases, one could be saved without the other.
    using = router.db_for_write(resource.model)
    # No cross-database uniqueness constraint. Refuse an id already claimed elsewhere.
    for alias in {router.db_for_write(item.model) for item in site.resources} - {using}:
        if _own_receipts(alias, site, request).filter(command_id=command.command_id).exists():
            raise ProtocolError("command_id_reused", "This id was used for another command.")
    with transaction.atomic(using=using):
        receipt, is_new = _claim(using, site, resource, action, record_id, command, request)
        # Before anything else is looked at: after the first time, the record has moved on, and may be out of sight.
        if is_new:
            receipt.revision = _act(using, site, resource, action, pk, command, request)
            receipt.save(using=using, update_fields=["revision"])
        return receipt


def find_receipt(site, command_id, request):
    """Resolve a single receipt only when the caller supplied its original intent."""
    intent = request.headers.get("Fieldroom-Intent")
    if not intent:
        return None
    matches = []
    for using in {router.db_for_write(resource.model) for resource in site.resources}:
        found = _own_receipts(using, site, request).filter(command_id=command_id).first()
        if found:
            matches.append((using, found))
    if len(matches) != 1:
        return None
    using, receipt = matches[0]
    resource = site.get_resource(receipt.resource)
    if not resource or router.db_for_write(resource.model) != using or receipt.fingerprint != intent:
        return None
    action = next((a for a in resource.get_actions() if a.key == receipt.action), None)
    if action is None:
        return None
    _authorize_history(using, resource, action, receipt, request)
    return receipt


def _authorize_history(using, resource, action, receipt, request):
    if receipt.incarnation is None or receipt.outcome != Receipt.Outcome.ACCEPTED:
        raise not_found()
    pk = _parse_id(resource.model, receipt.record_id)
    if receipt.revision is None:
        if resource.model._base_manager.using(using).filter(pk=pk).exists():
            raise not_found()
        if not resource.has_deleted_receipt_permission(request, receipt):
            raise not_found()
        return
    scope = get_scope(resource, request, receipts=True).using(using).defer(None)
    record = find_record(resource, scope, pk)
    if record is None or record.incarnation != receipt.incarnation:
        raise not_found()
    if not resource.has_action_permission(request, record, action):
        raise not_found()


def _own_receipts(using, site, request):
    return Receipt.objects.using(using).filter(workspace=site.get_workspace(request), actor=account_id(request))


def _claim(using, site, resource, action, record_id, command, request):
    """Takes the command's id. If another request is doing the same command, this waits for how that one ends."""
    envelope = vars(command) | {"command_id": str(command.command_id)}
    content = ["fieldroom.v1", resource.key, record_id, action.key, envelope]
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    try:
        with transaction.atomic(using=using):
            return Receipt.objects.using(using).create(
                workspace=site.get_workspace(request),
                actor=account_id(request),
                command_id=command.command_id,
                incarnation=command.incarnation,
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
    if (
        existing.fingerprint != fingerprint
        or existing.resource != resource.key
        or existing.record_id != record_id
        or existing.action != action.key
        or str(existing.incarnation) != command.incarnation
    ):
        raise ProtocolError("command_id_reused", "This id was used for another command.")
    _authorize_history(using, resource, action, existing, request)
    return existing, False


def _act(using, site, resource, action, pk, command, request):
    everything = resource.model._base_manager.using(using)
    revision_field = resource.revision_field
    # Locked by itself, because PostgreSQL can't lock what a scope with DISTINCT or an outer join returns. The scope is
    # asked afterwards, so it sees a change that this had to wait for, such as somebody else getting the job.
    locked = everything.select_for_update().filter(pk=pk).first()
    if locked is None:
        # Somebody may add it right now. Then it isn't locked, so it's for the next command.
        raise not_found()
    record = find_record(resource, get_scope(resource, request).using(using), pk)
    if record is None:
        raise not_found()
    if not resource.has_action_permission(request, record, action):
        raise ProtocolError("not_allowed", "You can't do this with this record.")
    if str(locked.incarnation) != command.incarnation or record.incarnation != locked.incarnation:
        raise ProtocolError("stale_incarnation", "This record was replaced. Review the original answers.")
    if command.action_version != action.version:
        raise ProtocolError("unsupported_action_version", "This form changed.", supported=action.version)
    # Kept as a number now, because the project's method may change the object that it gets.
    before = getattr(locked, revision_field)
    if before is None:
        raise RuntimeError(f"{type(resource).__name__} has a record without {revision_field!r}.")
    if str(before) != command.base_revision:
        raise ProtocolError("stale_revision", "The record changed since.")
    # Last, so that nobody uploads photos for a command that would be refused anyway.
    form = check_answers(action.form, command.answers, partial(take_attachments, using, site, request))
    try:
        action.handler(resource, request, record, form.cleaned_data)
    except ValidationError as error:
        # The project's service found something that only it can know.
        refuse_answers(form, error)
    # A row with null in it, or no row at all.
    stored = everything.filter(pk=pk).values_list(revision_field, "incarnation").first()
    if stored is None:
        return None
    after, identity = stored
    if str(identity) != command.incarnation:
        raise RuntimeError("The action replaced its own target.")
    if after is None or after <= before:
        # With the same one, somebody else's command for it would be accepted too, and overwrite this. With a lower one,
        # that happens to whoever still has the record from when it was used before.
        raise RuntimeError(
            f"{action.key!r} of {type(resource).__name__} has to advance {revision_field!r}, "
            f"which went from {before} to {after}. Everything was undone."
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
