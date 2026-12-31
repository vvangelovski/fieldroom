"""Finds declarations that can't work when the project starts, not when a technician opens a form."""

import re

from django import forms
from django.core import checks
from django.core.exceptions import FieldDoesNotExist
from django.db import models

from .fields import form_kind, model_kind
from .resources import Resource
from .sites import FieldroomSite, all_sites

KEY = re.compile(r"[a-z][a-z0-9_-]{0,49}")


def check_sites(app_configs=None, **kwargs):
    found = []
    for site in all_sites:
        if site.resources and type(site).authenticate is FieldroomSite.authenticate:
            found.append(
                checks.Error(
                    "Nobody can sign in, because the site has no authenticate().",
                    hint="Name a subclass of fieldroom.FieldroomSite in FIELDROOM_SITE. While you develop, "
                    "fieldroom.development.DevelopmentSite will do.",
                    obj=type(site),
                    id="fieldroom.E020",
                )
            )
        found += [problem for resource in site.resources for problem in check_resource(resource)]
    return found


def check_resource(resource):
    """All that's wrong with one resource class."""

    def error(number, message, hint=None):
        return checks.Error(message, hint=hint, obj=resource, id=f"fieldroom.E{number:03}")

    found = []
    if not _is_key(resource.key):
        found.append(error(1, f"The key {resource.key!r} isn't usable in a URL.", _KEY_HINT))
    if resource.get_queryset is Resource.get_queryset:
        found.append(
            error(2, "get_queryset() is missing.", "Return only what request.user may see. There is no default.")
        )
    if not (isinstance(resource.model, type) and issubclass(resource.model, models.Model)):
        found.append(error(3, "'model' has to be a model."))
    else:
        found += _check_fields(resource, error)
    found += _check_actions(resource, error)
    return found


def _check_fields(resource, error):
    found = []
    model, revision = resource.model, _model_field(resource.model, resource.revision_field)
    if not isinstance(revision, models.IntegerField) or revision.null:
        found.append(
            error(
                4,
                f"{model.__name__} needs a whole number {resource.revision_field!r} that's never null.",
                "Add a PositiveIntegerField that every write advances, or name yours in 'revision_field'.",
            )
        )
    identity = _model_field(model, "incarnation")
    if (
        not isinstance(identity, models.UUIDField)
        or identity.null
        or identity.editable
        or not identity.unique
        or identity.primary_key
    ):
        found.append(
            error(21, f"{model.__name__} needs a unique, non-editable incarnation UUID separate from its key.")
        )
    for option in ("fields", "list_display"):
        value = getattr(resource, option)
        if not (isinstance(value, (list, tuple)) or (option == "list_display" and value is None)):
            # A string is a sequence of letters, and each would be reported as an unknown field.
            return [*found, error(5, f"'{option}' has to be a list or a tuple.")]
    if len(set(resource.fields)) < len(resource.fields):
        found.append(error(5, "'fields' names a field twice."))
    for name in resource.fields:
        field = _model_field(model, name)
        if field is None:
            found.append(error(6, f"'fields' names {name!r}, which isn't a field of {model.__name__}."))
        elif field.primary_key or name in (resource.revision_field, "incarnation"):
            found.append(error(7, f"'fields' names {name!r}, which is always sent.", "Remove it from 'fields'."))
        elif model_kind(field) is None:
            found.append(error(8, f"{name!r} is a {type(field).__name__}, which apps can't show."))
    for name in resource.get_list_display():
        if name not in resource.fields:
            found.append(error(9, f"'list_display' names {name!r}, which isn't in 'fields'."))
    return found


def _check_actions(resource, error):
    found, seen = [], set()
    for action in resource.get_actions():
        where = f"The action {action.key!r}"
        if not _is_key(action.key):
            found.append(error(10, f"{where} has a key that isn't usable in a URL.", _KEY_HINT))
        if action.key in seen:
            found.append(error(11, f"Two actions have the key {action.key!r}."))
        seen.add(action.key)
        if not callable(action.handler):
            found.append(error(12, f"{where} has no method.", "Use Action(...) as a decorator."))
        if type(action.version) is not int or action.version < 1:
            found.append(error(13, f"{where} needs a version that's a whole number from 1."))
        if not (isinstance(action.form, type) and issubclass(action.form, forms.Form)):
            found.append(
                error(
                    14,
                    f"{where} needs a subclass of forms.Form.",
                    "A ModelForm would check the answers against a new record, not the one that's changed.",
                )
            )
            continue
        for name, field in action.form.base_fields.items():
            if form_kind(field) is not None:
                continue
            what = f"{name!r} in {action.form.__name__} is a {type(field).__name__} with {type(field.widget).__name__}"
            if field.required:
                hint = "Apps know text, choice, boolean, date and photos fields with Django's own visible widgets."
                found.append(error(15, f"{where} can't be used: {what}, which apps can't ask for.", hint))
            else:
                found.append(
                    checks.Warning(
                        f"{where} leaves out a field: {what}, which apps can't ask for.",
                        obj=resource,
                        id="fieldroom.W001",
                    )
                )
    return found


_KEY_HINT = "Use up to 50 lowercase letters, digits, '-' and '_', and start with a letter."


def _is_key(key):
    return isinstance(key, str) and KEY.fullmatch(key) is not None


def _model_field(model, name):
    try:
        field = model._meta.get_field(name)
    except FieldDoesNotExist:
        return None
    # Django also finds relations that point here, by the other model's name.
    return field if field.concrete else None
