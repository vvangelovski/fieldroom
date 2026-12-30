"""Preserve existing opaque ids until the corresponding Django user is deleted."""

from uuid import uuid4

from django.core.exceptions import PermissionDenied
from django.db.models import Model
from django.http import HttpRequest

from .models import AccountRotation


def retire_user(sender: type[Model], instance: Model, using: str, **kwargs: object) -> None:
    # post_delete runs in the collector's transaction, including for QuerySet.delete().
    AccountRotation.objects.using(using).update_or_create(user_key=str(instance.pk), defaults={"generation": uuid4()})


def account_id(request: HttpRequest) -> str:
    """Pin one account lifetime for the request, including every receipt and attachment query."""
    if getattr(request, "_fieldroom_principal", None) is not request.user:
        user = request.user
        key = str(user.pk)
        if user.pk is None or not key or len(key) > 100 or key.startswith("fr:"):
            raise PermissionDenied
        if hasattr(user, "_fieldroom_generation"):
            generation = user._fieldroom_generation
        else:
            generation = (
                AccountRotation.objects.using(user._state.db)
                .filter(pk=key)
                .values_list("generation", flat=True)
                .first()
            )
        request._fieldroom_principal = user
        request._fieldroom_account = f"fr:{generation}" if generation else key
    return str(request._fieldroom_account)
