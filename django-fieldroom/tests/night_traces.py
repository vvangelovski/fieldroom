"""Model-only mutation checks with no server imports."""

from functools import partial
from itertools import permutations
from unittest import TestCase

from .night_model import HOME, OTHER, Device, Edit, Server, View, smallest


def pending() -> Device:
    return Device(Edit("a", "old", "keep"), 365, "old")


class Mutations(TestCase):
    def test_snapshot_delivery(self) -> None:
        old = View(1, "old", 365)
        removed = View(2, None, 90 - 365)
        fresh = View(3, "new", 91)
        for replies in permutations((old, removed, fresh)):
            device = pending()
            for view in (*replies, replies[0]):
                device.snapshot(view)
            self.assertEqual(device.visible, "new")

        def resurrects(events: tuple[View, ...], policy: str) -> bool:
            device = pending()
            for view in events:
                device.snapshot(view, policy)
            return removed in events and device.visible == "old"

        schedule = (removed, removed, old, old)
        self.assertIsNone(smallest(schedule, lambda part: resurrects(part, "request")))
        for policy in ("arrival", "clock"):
            witness = smallest(schedule, partial(resurrects, policy=policy))
            self.assertEqual(witness, (removed, old))
        # Constant skew alone preserves ordering. The broken clock policy needs a clock change.
        self.assertFalse(resurrects((removed, View(1, "old", -365)), "clock"))

    def test_scope_switch(self) -> None:
        def leaks(events: tuple[str, ...], scoped: bool) -> bool:
            device = pending()
            for event in events:
                if event == "switch":
                    device.active = OTHER
                else:
                    before = device.accepted
                    device.receipt(HOME, event, scoped)
                    if device.active == OTHER and device.accepted != before:
                        return True
            return False

        trace = ("switch", "b", "a", "a")
        self.assertIsNone(smallest(trace, lambda part: leaks(part, True)))
        self.assertEqual(smallest(trace, lambda part: leaks(part, False)), ("switch", "a"))

    def test_incarnation(self) -> None:
        def wrong(events: tuple[str, ...], guard: bool) -> bool:
            server = Server("old")
            device = pending()
            device.online = True
            deleted = False
            for event in events:
                if event == "delete":
                    server.visible = None
                    deleted = True
                elif event == "replace" and deleted:
                    server.visible = "new"
                elif event == "send" and server.visible == "new":
                    return server.submit(device, guard=guard) == "accepted"
            return False

        trace = ("delete", "replace", "send", "send")
        self.assertIsNone(smallest(trace, lambda part: wrong(part, True)))
        self.assertEqual(smallest(trace, lambda part: wrong(part, False)), trace[:3])

    def test_lost_file(self) -> None:
        def stranded(events: tuple[str, ...], discard: bool) -> bool:
            server = Server("old")
            device = Device(Edit("a", "old", "", media=True), 0, "old", online=True, file=b"photo")
            day = 0
            for event in events:
                if event == "stage" and device.file:
                    server.upload(day, True)
                    if discard:
                        device.file = None
                elif event == "advance":
                    day = 90
                elif event == "other upload":
                    server.upload(day, False)
                elif event == "send":
                    return server.submit(device) == "attachments_missing" and device.file is None
            return False

        trace = ("stage", "stage", "advance", "other upload", "send")
        self.assertIsNone(smallest(trace, lambda part: stranded(part, False)))
        self.assertEqual(smallest(trace, lambda part: stranded(part, True)), trace[1:])
