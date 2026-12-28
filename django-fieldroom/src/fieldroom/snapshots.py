"""All records of a resource that one account may see, at one moment."""

from django.utils import timezone

from .fields import model_kind
from .manifest import build_manifest, describe_account
from .protocol import ProtocolError, encode_time, encode_value

#: A person's work for a few days. What's above this needs another way to synchronize, not a larger number.
MAX_RECORDS = 250


def build_snapshot(site, resource, request):
    taken_at = timezone.now()
    # One more than allowed, to tell. A join may repeat a record, which then also counts here.
    records = list(resource.get_queryset(request)[: MAX_RECORDS + 1])
    if len(records) > MAX_RECORDS:
        raise ProtocolError(
            "too_many_records", f"More than {MAX_RECORDS} records are assigned to you.", limit=MAX_RECORDS
        )
    fields = [resource.model._meta.get_field(name) for name in resource.fields]
    unique = {record.pk: record for record in records}
    return {
        "resource": resource.key,
        # Tells an app that the forms it knows are out of date.
        "manifest_revision": build_manifest(site, request)["revision"],
        **describe_account(site, request),
        "taken_at": encode_time(taken_at),
        "records": [_encode_record(resource, request, record, fields) for record in unique.values()],
    }


def _encode_record(resource, request, record, fields):
    return {
        "id": str(record.pk),
        "revision": str(getattr(record, resource.revision_field)),
        "values": {field.name: encode_value(getattr(record, field.attname), model_kind(field)) for field in fields},
        "actions": [
            action.key for action in resource.get_actions() if resource.has_action_permission(request, record, action)
        ],
    }
