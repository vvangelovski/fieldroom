"""The shared examples in the repository's protocol folder, read by the server's side."""

import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from django import forms
from django.test import SimpleTestCase, override_settings
from fieldroom import Action, protocol, site
from fieldroom.manifest import describe_action, describe_resource
from fieldroom.protocol import ProtocolError, encode_time, encode_value, parse_command

EXAMPLES = Path(__file__).parents[2] / "protocol/v1"


def example(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class CommandTests(SimpleTestCase):
    def test_the_example(self):
        command = example("command.json")["command"]
        parsed = parse_command(json.dumps(command).encode())
        self.assertEqual(parsed.command_id, uuid.UUID(command["command_id"]))
        self.assertEqual(parsed.base_revision, "17")
        self.assertEqual(parsed.action_version, 1)
        self.assertEqual(parsed.answers, {"result": "repair", "notes": "Replace belt"})

    def test_malformed_ones(self):
        good = example("command.json")["command"]
        for case in example("malformed-commands.json"):
            body = case["body"] if "body" in case else json.dumps(good | case["change"])
            with self.subTest(case["why"]), self.assertRaises(ProtocolError) as caught:
                parse_command(body.encode())
            self.assertEqual(caught.exception.code, "malformed_request")

    def test_each_member_is_needed(self):
        good = example("command.json")["command"]
        for name in good:
            rest = {key: value for key, value in good.items() if key != name}
            with self.subTest(name), self.assertRaises(ProtocolError):
                parse_command(json.dumps(rest).encode())

    def test_hostile_ones(self):
        for body in (b"[" * 200_000, b'{"a":' * 200_000, b"\xff\xfe\x00", b"1" * 10_000):
            with self.subTest(body[:5]), self.assertRaises(ProtocolError):
                parse_command(body)


class ErrorTests(SimpleTestCase):
    def test_the_codes_and_statuses(self):
        self.assertEqual({code: one["status"] for code, one in example("errors.json").items()}, protocol.ERRORS)

    def test_the_bodies(self):
        for code, one in example("errors.json").items():
            details = dict(one["body"]["error"])
            self.assertEqual(details.pop("code"), code)
            error = ProtocolError(code, details.pop("message"), **details)
            self.assertEqual((error.status, error.body), (one["status"], one["body"]))


class ManifestTests(SimpleTestCase):
    maxDiff = None

    def test_the_example_project_is_the_example(self):
        described = [describe_resource(resource) for resource in site.resources]
        self.assertEqual(described, example("manifest.json")["resources"])

    def test_forms(self):
        class Form(forms.Form):
            agreed = forms.BooleanField(label="I agree", help_text="Read it first")
            day = forms.DateField(required=False)
            size = forms.ChoiceField(choices=lambda: [("", "---"), ("Small", [(1, "One"), (2, "Two")]), (9, "Nine")])
            photo = forms.FileField(required=False)

        self.assertEqual(
            describe_action(Action(key="act", form=Form))["fields"],
            [
                {"key": "agreed", "kind": "boolean", "label": "I agree", "required": True, "help": "Read it first"},
                {"key": "day", "kind": "date", "label": "Day", "required": False},
                {
                    "key": "size",
                    "kind": "choice",
                    "label": "Size",
                    "required": True,
                    "options": [
                        {"value": "1", "label": "One"},
                        {"value": "2", "label": "Two"},
                        {"value": "9", "label": "Nine"},
                    ],
                },
            ],
        )


class ValueTests(SimpleTestCase):
    def test_values(self):
        for value, kind, expected in (
            ("Каиш", "text", "Каиш"),
            ("", "text", ""),
            (uuid.UUID(int=1), "text", "00000000-0000-0000-0000-000000000001"),
            (3, "choice", "3"),
            ("", "choice", None),
            (None, "date", None),
            (date(2026, 12, 28), "date", "2026-12-28"),
            (False, "boolean", False),
            (0, "integer", 0),
        ):
            with self.subTest(value=value, kind=kind):
                self.assertIs(type(encode_value(value, kind)), type(expected))
                self.assertEqual(encode_value(value, kind), expected)

    def test_times_are_utc(self):
        skopje = timezone(timedelta(hours=1))
        self.assertEqual(encode_time(datetime(2026, 12, 28, 10, tzinfo=skopje)), "2026-12-28T09:00:00Z")

    @override_settings(USE_TZ=False, TIME_ZONE="Europe/Skopje")
    def test_a_project_without_time_zones(self):
        self.assertEqual(encode_time(datetime(2026, 12, 28, 10)), "2026-12-28T09:00:00Z")
