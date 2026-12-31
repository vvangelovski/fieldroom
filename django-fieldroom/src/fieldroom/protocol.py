"""What goes over the wire, without HTTP. The repository's protocol/README.md explains it, with examples."""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone as utc
from typing import Any, NoReturn

from django.utils import timezone

VERSION = 1

#: Each error that an app can get, with its HTTP status.
ERRORS = {
    "malformed_request": 400,
    "not_signed_in": 401,
    "not_allowed": 403,
    "not_found": 404,
    "stale_revision": 409,
    "stale_incarnation": 409,
    "command_id_reused": 409,
    "unsupported_action_version": 409,
    "too_many_records": 409,
    "attachments_missing": 409,
    "request_too_large": 413,
    "unsupported_photo": 415,
    "invalid_answers": 422,
}


class ProtocolError(Exception):
    """Something an app is told in a way that it can act on."""

    def __init__(self, code: str, message: str, **details: object) -> None:
        super().__init__(message)
        self.code, self.message, self.details = code, message, details

    @property
    def status(self) -> int:
        return ERRORS[self.code]

    @property
    def body(self) -> dict[str, object]:
        return {"error": {"code": self.code, "message": self.message, **self.details}}


@dataclass(frozen=True)
class Command:
    """One thing that somebody did, exactly as the device keeps it."""

    workspace: str
    account_id: str
    command_id: uuid.UUID
    incarnation: str
    base_revision: str
    action_version: int
    answers: dict[str, object]


def parse_command(body: bytes) -> Command:
    """Reads the bytes of a command, or raises a ProtocolError. Whether the answers are right is up to the form."""
    try:
        data = json.loads(
            body, object_pairs_hook=_without_repeats, parse_constant=_refuse_constant, parse_float=_refuse_constant
        )
        # JSON can spell half of a surrogate pair. No database takes it.
        json.dumps(data, ensure_ascii=False).encode()
    except (ValueError, RecursionError) as error:
        raise _malformed(f"This isn't usable JSON: {error}") from None
    if not isinstance(data, dict):
        raise _malformed("A command has to be an object.")
    names = Command.__dataclass_fields__.keys()
    if data.keys() != names:
        raise _malformed(f"A command has the members {', '.join(names)}, all of them and no others.")
    for key in ("workspace", "account_id"):
        if not isinstance(data[key], str) or not 1 <= len(data[key]) <= 100:
            raise _malformed(f"Invalid {key}.")
    if not _is_uuid(data["command_id"]):
        raise _malformed("'command_id' has to be a UUID in lowercase, with hyphens.")
    if not _is_uuid(data["incarnation"]):
        raise _malformed("Expected a canonical incarnation UUID.")
    if not isinstance(data["base_revision"], str) or not data["base_revision"]:
        raise _malformed("'base_revision' has to be a text.")
    # Not isinstance(), because True is an int.
    if type(data["action_version"]) is not int or data["action_version"] < 1:
        raise _malformed("'action_version' has to be a whole number from 1.")
    if not isinstance(data["answers"], dict):
        raise _malformed("'answers' has to be an object.")
    return Command(
        workspace=data["workspace"],
        account_id=data["account_id"],
        command_id=uuid.UUID(data["command_id"]),
        incarnation=data["incarnation"],
        base_revision=data["base_revision"],
        action_version=data["action_version"],
        answers=data["answers"],
    )


def encode_value(value: Any, kind: str) -> object:
    """A record's value as the app gets it."""
    if value is None or (kind == "choice" and value == ""):
        return None
    if kind == "datetime":
        return encode_time(value)
    if kind == "date":
        return value.isoformat()
    return str(value) if kind in ("text", "choice") else value


def encode_time(value: datetime) -> str:
    if timezone.is_naive(value):
        value = timezone.make_aware(value)
    return value.astimezone(utc.utc).isoformat().replace("+00:00", "Z")


def not_found() -> ProtocolError:
    # The same for what doesn't exist and for what's somebody else's.
    return ProtocolError("not_found", "There's nothing here for you.")


def _malformed(message: str) -> ProtocolError:
    return ProtocolError("malformed_request", message)


def _without_repeats(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found = dict(pairs)
    if len(found) < len(pairs):
        raise ValueError("a member is there twice")
    return found


def _refuse_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} isn't a number")


def _is_uuid(value: object) -> bool:
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except ValueError:
        return False
