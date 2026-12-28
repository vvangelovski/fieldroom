"""Puts answers from a device through the project's form."""

import re
from datetime import date

from django.core.exceptions import NON_FIELD_ERRORS

from .attachments import is_digest
from .fields import form_kind
from .protocol import ProtocolError

TYPES = {"text": str, "choice": str, "boolean": bool, "date": str, "photos": list}


def check_answers(form_class, answers, take_photos=None):
    """Returns the valid form, or raises a ProtocolError that says what to correct.

    `take_photos` turns digests into files. It's only called if nothing else is wrong with the types of the answers.
    """
    kinds = {name: form_kind(field) for name, field in form_class.base_fields.items()}
    data, errors = {}, {}
    for name, value in answers.items():
        kind = kinds.get(name)
        if kind is None:
            # The form changed without a new version. What the person wrote mustn't disappear in silence.
            errors[name] = [{"code": "unknown_field", "message": "This isn't part of the form any more."}]
        elif value is None:
            continue
        elif type(value) is not TYPES[kind]:
            errors[name] = [{"code": "wrong_type", "message": f"This has to be a {kind}."}]
        elif kind == "date" and (value := _parse_date(value)) is None:
            message = form_class.base_fields[name].error_messages["invalid"]
            errors[name] = [{"code": "invalid", "message": str(message)}]
        elif kind == "photos" and (problem := _check_digests(form_class.base_fields[name], value)):
            errors[name] = [problem]
        else:
            data[name] = value
    if errors:
        raise _invalid(errors, [])
    photos = {name: digests for name, digests in data.items() if kinds[name] == "photos"}
    if digests := {digest for found in photos.values() for digest in found}:
        files = take_photos(digests)
        data |= {name: [files[digest]() for digest in found] for name, found in photos.items()}
    # An empty prefix, because the names on the wire have none, whatever the project's pages use.
    form = form_class(data, prefix="")
    if not form.is_valid():
        _refuse(form)
    return form


def refuse_answers(form, error):
    """Raises the ProtocolError for a ValidationError of the project's service."""
    if hasattr(error, "error_dict"):
        for name, problems in error.error_dict.items():
            form.add_error(name if name in form.fields else None, problems)
    else:
        form.add_error(None, error)
    _refuse(form)


def _refuse(form):
    fields, general = {}, []
    for name, problems in form.errors.get_json_data().items():
        # An app can't show an error at a field that it doesn't have.
        if name == NON_FIELD_ERRORS or form_kind(form.fields[name]) is None:
            general += problems
        else:
            fields[name] = problems
    raise _invalid(fields, general)


def _invalid(fields, general):
    return ProtocolError("invalid_answers", "Some answers have to be corrected.", fields=fields, form=general)


def _check_digests(field, digests):
    if not all(is_digest(digest) for digest in digests):
        return {"code": "wrong_type", "message": "A photo is named by its SHA-256 digest, in lowercase."}
    if len(set(digests)) < len(digests):
        return {"code": "repeated", "message": "The same photo is there twice."}
    # Before anybody uploads them.
    if len(digests) > field.max_count:
        return {"code": "too_many", "message": f"Send {field.max_count} photos at most."}
    return None


def _parse_date(text):
    # Newer versions of Python also read other spellings.
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None
