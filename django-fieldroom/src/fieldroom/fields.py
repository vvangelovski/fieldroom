"""Which of Django's fields a native app can show, and which it can ask for."""

from django import forms
from django.db import models

# The closest class in the field's ancestry decides. None is for those that only look like their parent: a
# ModelChoiceField is a ChoiceField, but its choices are rows that nobody said may be sent.
FORM_KINDS = {
    forms.CharField: "text",
    forms.JSONField: None,
    forms.ChoiceField: "choice",
    forms.FilePathField: None,
    forms.ModelChoiceField: None,
    forms.MultipleChoiceField: None,
    forms.BooleanField: "boolean",
    forms.NullBooleanField: None,
    forms.DateField: "date",
}
MODEL_KINDS = {
    models.CharField: "text",
    models.TextField: "text",
    models.UUIDField: "text",
    models.BooleanField: "boolean",
    models.IntegerField: "integer",
    # JavaScript would round it.
    models.BigIntegerField: None,
    models.DateField: "date",
    models.DateTimeField: "datetime",
}


def _kind(field, kinds):
    return next((kinds[base] for base in type(field).__mro__ if base in kinds), None)


def form_kind(field):
    """How an app asks for this form field, or None if it can't."""
    widget = type(field.widget)
    # A widget of the project's own may be a signature or a map. A plain text box in its place would mislead.
    if widget.__module__ != "django.forms.widgets" or field.widget.is_hidden:
        return None
    # A draft is stored on the device as it's typed, which is no place for a password.
    if issubclass(widget, forms.PasswordInput):
        return None
    return _kind(field, FORM_KINDS)


def model_kind(field):
    """How an app shows this model field, or None if it can't."""
    kind = _kind(field, MODEL_KINDS)
    return "choice" if kind in ("text", "integer") and field.choices else kind
