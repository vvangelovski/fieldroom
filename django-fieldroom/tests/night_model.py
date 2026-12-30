"""Finite research model. Integers measure logical days, never elapsed time."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")
Scope = tuple[str, int]
HOME = ("default", 7)
OTHER = ("default", 8)


def smallest(events: tuple[T, ...], fails: Callable[[tuple[T, ...]], bool]) -> tuple[T, ...] | None:
    if len(events) > 6:
        raise ValueError("outside research bound")
    for size in range(len(events) + 1):
        for candidate in combinations(events, size):
            if fails(candidate):
                return candidate
    return None


@dataclass(frozen=True)
class Edit:
    key: str
    token: str
    notes: str
    revision: str = "17"
    media: bool = False


@dataclass(frozen=True)
class View:
    request: int
    token: str | None
    local_day: int
    scope: Scope = HOME


@dataclass
class Device:
    edit: Edit
    offset: int
    visible: str | None
    online: bool = False
    active: Scope = HOME
    last: int = -1
    accepted: bool = False
    file: bytes | None = None

    def snapshot(self, reply: View, policy: str = "request") -> None:
        if self.active != HOME or reply.scope != HOME:
            return
        order = reply.local_day if policy == "clock" else reply.request
        if policy == "arrival" or self.last == -1 or order > self.last:
            self.last, self.visible = order, reply.token

    def receipt(self, scope: Scope, key: str, scoped: bool = True) -> None:
        if key == self.edit.key and (not scoped or self.active == scope == HOME):
            self.accepted = True
            self.file = None


@dataclass
class Server:
    visible: str | None
    permitted: bool = True
    history: dict[tuple[Scope, str], Edit] = field(default_factory=dict)
    staged_day: int | None = None

    def submit(self, device: Device, *, guard: bool = True) -> str:
        if not device.online:
            return "partitioned"
        edit = device.edit
        key = (device.active, edit.key)
        if key in self.history:
            return "accepted" if self.history[key] == edit else "command_id_reused"
        if device.active != HOME or self.visible is None:
            return "not_found"
        if not self.permitted:
            return "not_allowed"
        if guard and edit.token != self.visible:
            return "stale_incarnation"
        if edit.revision != "17":
            return "stale_revision"
        if edit.media:
            if self.staged_day is None:
                return "attachments_missing"
            self.staged_day = None
        self.visible = None
        self.history[key] = edit
        return "accepted"

    def upload(self, day: int, original: bool) -> None:
        if self.staged_day is not None and day - self.staged_day > 1:
            self.staged_day = None
        if original:
            self.staged_day = day


def upgrade(path: Path, rows: list[tuple[bytes, str | None]]) -> list[tuple[bytes, str]]:
    """One synthetic file, one row per device. Original snapshot identity is stored separately."""
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE queue(envelope BLOB NOT NULL, original TEXT)")
        db.executemany("INSERT INTO queue VALUES (?,?)", rows)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN")
        db.execute("ALTER TABLE queue ADD COLUMN state TEXT NOT NULL DEFAULT 'held'")
        db.execute("""UPDATE queue SET state='ready'
                      WHERE original = json_extract(envelope, '$.incarnation') AND original != ''""")
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT envelope,state FROM queue ORDER BY rowid").fetchall()
