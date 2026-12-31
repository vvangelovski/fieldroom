"""Checks what a project's get_queryset() returns before any of it is used."""

from django.core.exceptions import ImproperlyConfigured
from django.db import NotSupportedError
from django.db.models import F, QuerySet, Window
from django.db.models.functions import RowNumber


def get_scope(resource, request, *, receipts=False):
    """The records that this request's user may see, as a queryset of the resource's own model.

    The system checks can't look at it, because it depends on the request. A mistake here could send records of
    another model whose fields happen to have the same names.
    """
    scope = resource.get_receipt_queryset(request) if receipts else resource.get_queryset(request)
    if not isinstance(scope, QuerySet):
        raise _mistake(resource, f"has to return a queryset, not {type(scope).__name__}")
    # A proxy is another model here. It can have its own rules, and a permission may rely on its methods.
    if scope.model is not resource.model:
        wanted, found = resource.model.__name__, scope.model.__name__
        raise _mistake(resource, f"has to return records of {wanted}, not of {found}")
    try:
        # Builds a query and doesn't run it. Django refuses here what can't be narrowed to one record later.
        scope.filter(pk__in=[])
    except (TypeError, NotSupportedError) as error:
        raise _mistake(resource, "can't be a slice or a union") from error
    return scope


def fetch_records(resource, scope, limit):
    """Up to `limit` records, each once, in the scope's order. All in one query.

    A join repeats a record for each row that it finds. The database numbers these rows, and only the first of each
    record is taken before the limit applies. distinct() isn't enough: it also compares the columns of the order.
    """
    row = Window(RowNumber(), partition_by=F("pk"))
    return check_records(resource, scope.alias(fieldroom_row=row).filter(fieldroom_row=1)[:limit])


def find_record(resource, scope, pk):
    """The record with this key if the scope has it, or None."""
    # Whether the scope has it is asked of the whole scope. One that compares records, with a window function or
    # DISTINCT ON, could take the only record that's left for the first one.
    rows = scope.filter(pk=pk, pk__in=scope.values("pk"))[:1]
    return next(iter(check_records(resource, rows)), None)


def check_records(resource, rows):
    """Runs a query of a scope. values() and the like have the right model, and still don't make records."""
    records = list(rows)
    for record in records:
        if type(record) is not resource.model:
            raise _mistake(resource, f"has to return whole records, not {type(record).__name__}")
    return records


def _mistake(resource, problem):
    return ImproperlyConfigured(f"{type(resource).__name__}.get_queryset() {problem}.")
