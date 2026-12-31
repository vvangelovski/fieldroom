"""Finite local controls, independent of the Django runner."""

import json
from itertools import combinations, permutations
from pathlib import Path

import pytest

from .model import Device, Edit, Snapshot
from .store import migrate

OLD = Snapshot(1, True, 100)
REMOVED = Snapshot(2, False, -100)
PARTIAL = Snapshot(3, True, 200, False)
EDIT = Edit("a", "keep")
ACK = ("a", "accepted")
MISS = ("a", "attachments_missing")
FOREIGN = ("b", "accepted")


def smallest(trace, fails):
    assert len(trace) <= 6
    for size in range(len(trace) + 1):
        for part in combinations(trace, size):
            if fails(part):
                return part
    return None


def wrong_view(trace, policy):
    device = Device(EDIT)
    stamp = None
    for snap in trace:
        if policy == "guarded":
            device.refresh(snap)
        elif snap.complete and (policy == "arrival" or stamp is None or stamp < snap.local_time):
            device.visible = snap.visible
            stamp = snap.local_time
    return device.visible != (REMOVED not in trace)


def wrong_outcome(trace, policy):
    device = Device(EDIT)
    for key, result in trace:
        if policy == "guarded":
            device.receive(key, result)
        elif policy == "uncorrelated" or key == EDIT.key:
            device.outcome = result
    return (device.outcome == "accepted") != (ACK in trace)


def test_all_orders():
    for order in permutations((OLD, REMOVED, PARTIAL)):
        trace = (*order, order[0])
        assert smallest(trace, lambda part: wrong_view(part, "guarded")) is None
    for order in permutations((ACK, MISS, FOREIGN)):
        trace = (*order, order[0])
        assert smallest(trace, lambda part: wrong_outcome(part, "guarded")) is None
    device = Device(EDIT)
    device.refresh(Snapshot(1, False, 0, False))
    assert device.visible
    device.receive(*ACK)
    assert device.visible


def test_minimal_mutants():
    trace = (PARTIAL, REMOVED, REMOVED, OLD)
    for policy in ("arrival", "clock"):
        assert smallest(trace, lambda part, p=policy: wrong_view(part, p)) == (REMOVED, OLD)
    replies = (FOREIGN, ACK, ACK, MISS)
    assert smallest(replies, lambda part: wrong_outcome(part, "overwrite")) == (ACK, MISS)
    assert smallest(replies, lambda part: wrong_outcome(part, "uncorrelated")) == (FOREIGN,)


def test_overlapping_reads_break_request_order():
    # Request 2 reads before revocation. Request 1 reads after it.
    early = Snapshot(2, True, 0)
    late = Snapshot(1, False, 1)

    def resurrects(trace):
        device = Device(EDIT)
        for snap in trace:
            device.refresh(snap)
        return late in trace and device.visible

    assert smallest((late, early, early), resurrects) == (late, early)
    assert not resurrects((late, early, Snapshot(3, False, 2)))


def test_migration_control(tmp_path):
    fixture = Path(__file__).resolve().parents[3] / "protocol/v1/command.json"
    original = json.loads(fixture.read_bytes())["command"]
    raw = json.dumps(original).encode()
    restored, status = migrate(tmp_path / "queue", raw)
    assert (restored, status) == (raw, "queued")
    rewritten = json.dumps(json.loads(restored) | {"action_version": 2}).encode()
    with pytest.raises(AssertionError):
        assert (rewritten, status) == (raw, "queued")
