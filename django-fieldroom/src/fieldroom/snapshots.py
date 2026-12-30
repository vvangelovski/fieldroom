"""All records of a resource that one account may see, at one moment."""

from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from .fields import model_kind
from .manifest import build_manifest, describe_account
from .protocol import ProtocolError, encode_time, encode_value
from .scopes import fetch_records, get_scope

#: A person's work for a few days. What's above this needs another way to synchronize, not a larger number.
MAX_RECORDS = 250


def build_snapshot(site, resource, request):
    taken_at = timezone.now()
    # One more than allowed, to tell. These are records, however many rows a join makes of each.
    # Lazy reads by primary key could attach a replacement identity to old values.
    scope = get_scope(resource, request)
    try:
        scope = scope.defer(None)
    except TypeError as error:
        raise ImproperlyConfigured(f"{type(resource).__name__}.get_queryset() has to return whole records") from error
    records = fetch_records(resource, scope, MAX_RECORDS + 1)
    if len(records) > MAX_RECORDS:
        raise ProtocolError(
            "too_many_records", f"More than {MAX_RECORDS} records are assigned to you.", limit=MAX_RECORDS
        )
    actions = resource.snapshot_actions(request, records)
    fields = [resource.model._meta.get_field(name) for name in resource.fields]
    return {
        "resource": resource.key,
        # Tells an app that the forms it knows are out of date.
        "manifest_revision": build_manifest(site, request)["revision"],
        **describe_account(site, request),
        "taken_at": encode_time(taken_at),
        "records": [_encode_record(resource, record, fields, actions.get(record.pk, [])) for record in records],
    }


def _encode_record(resource, record, fields, actions):
    return {
        "id": str(record.pk),
        "incarnation": str(record.incarnation),
        "revision": str(getattr(record, resource.revision_field)),
        "values": {field.name: encode_value(getattr(record, field.attname), model_kind(field)) for field in fields},
        "actions": actions,
    }
