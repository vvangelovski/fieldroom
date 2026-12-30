"""One assigned inspection, immutable requests, no transport or real device storage."""

from dataclasses import dataclass, field
from hashlib import sha256


@dataclass(frozen=True)
class Edit:
    key: str
    notes: str
    base: str = "17"
    version: int = 1
    photo: str = ""


@dataclass
class Server:
    revision: int = 17
    allowed: bool = True
    visible: bool = True
    version: int = 1
    receipts: dict[str, Edit] = field(default_factory=dict)
    staged: set[str] = field(default_factory=set)

    def upload(self, digest: str, data: bytes) -> str:
        # Only the fixture PNG and its truncated prefix are in scope.
        if sha256(data).hexdigest() != digest:
            return "malformed_request"
        self.staged.add(digest)
        return "uploaded"

    def submit(self, edit: Edit) -> str:
        prior = self.receipts.get(edit.key)
        if prior:
            return "accepted" if prior == edit else "command_id_reused"
        if not self.visible:
            return "not_found"
        if not self.allowed:
            return "not_allowed"
        if edit.version != self.version:
            return "unsupported_action_version"
        if edit.base != str(self.revision):
            return "stale_revision"
        if edit.photo and edit.photo not in self.staged:
            return "attachments_missing"
        self.staged.discard(edit.photo)
        self.receipts[edit.key] = edit
        self.visible = False
        self.revision += 1
        return "accepted"


@dataclass(frozen=True)
class Snapshot:
    request: int
    visible: bool
    local_time: int
    complete: bool = True


@dataclass
class Device:
    pending: Edit
    visible: bool = True
    applied: int = 0
    outcome: str = "queued"
    latest: int = 0

    def refresh(self, reply: Snapshot) -> None:
        if reply.complete and reply.request > self.applied:
            self.visible = reply.visible
            self.applied = reply.request

    def receive(self, key: str, result: str, attempt: int = 0) -> None:
        # A receipt is historical. It says nothing about current visibility.
        if key == self.pending.key and self.outcome != "accepted":
            if result == "accepted" or attempt >= self.latest:
                self.latest = attempt
                self.outcome = result
