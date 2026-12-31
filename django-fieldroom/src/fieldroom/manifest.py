"""Describes resources and forms for apps, so that they can draw them without knowing the project."""

import hashlib
import json

from django import forms
from django.forms.utils import pretty_name
from django.utils.text import capfirst

from . import protocol
from .accounts import account_id
from .fields import form_kind, model_kind


def build_manifest(site, request):
    """All that an app has to know before it shows anything, for the user of this request."""
    found = {
        "protocol": protocol.VERSION,
        **describe_account(site, request),
        "development": site.development,
        "resources": [describe_resource(resource) for resource in site.resources],
    }
    text = json.dumps(found, sort_keys=True)
    return found | {"revision": hashlib.sha256(text.encode()).hexdigest()[:16]}


def describe_account(site, request):
    """Whose data it is. An app stores nothing without it."""
    return {
        "workspace": site.get_workspace(request),
        "account": {"id": account_id(request), "label": request.user.get_username()},
    }


def describe_resource(resource):
    return {
        "key": resource.key,
        "label": resource.get_label(),
        "fields": [_describe_record_field(resource.model._meta.get_field(name)) for name in resource.fields],
        "list_display": list(resource.get_list_display()),
        "actions": [describe_action(action) for action in resource.get_actions()],
    }


def describe_action(action):
    return {
        "key": action.key,
        "label": str(action.label),
        "version": action.version,
        "offline": action.offline,
        "fields": [
            _describe_form_field(name, field)
            for name, field in action.form.base_fields.items()
            # The checks refuse a required one, and warn about an optional one.
            if form_kind(field) is not None
        ],
    }


def _describe_record_field(field):
    kind = model_kind(field)
    found = {"key": field.name, "kind": kind, "label": str(capfirst(field.verbose_name))}
    if kind == "choice":
        found["options"] = _options(field.flatchoices)
    return found


def _describe_form_field(name, field):
    kind = form_kind(field)
    label = pretty_name(name) if field.label is None else str(field.label)
    found = {"key": name, "kind": kind, "label": label, "required": field.required}
    if field.help_text:
        found["help"] = str(field.help_text)
    if kind == "choice":
        found["options"] = _options(_without_groups(field.choices))
    if kind == "text":
        if isinstance(field.widget, forms.Textarea):
            found["multiline"] = True
        if field.max_length is not None:
            found["max_length"] = field.max_length
    if kind == "photos":
        found["max_count"] = field.max_count
    return found


def _options(choices):
    # Django's empty choice is how HTML says "nothing chosen". Here that's null.
    return [{"value": str(value), "label": str(label)} for value, label in choices if value not in (None, "")]


def _without_groups(choices):
    for value, label in choices:
        if isinstance(label, (list, tuple)):
            yield from label
        else:
            yield value, label
