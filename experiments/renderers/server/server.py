#!/usr/bin/env python3
"""
The local server of the renderer comparison: form definitions, a ledger of commands, and what the
apps report about themselves. It listens on this machine only, has no real data, and keeps
everything in memory.

    python3 server.py [port]                      # then, from another terminal:
    curl -d '{"name": "B"}' localhost:8765/admin/fixture

The log never holds what somebody typed: a command is logged by its id, and an event by its numbers.
"""

import copy
import hashlib
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
PORT = 8765


class Ledger:
    """
    What the server did with each command. It's independent of the clients, and the only judge of
    how often something took effect. Everything happens under one lock, as in one transaction.
    """

    def __init__(self):
        self.receipts = {}  # (account, workspace, id) -> {"digest", "outcome"}
        self.effects = []  # the ids that changed something, once for each time
        self.revisions = {}  # job -> revision
        self.revoked = set()  # accounts

    def submit(self, command):
        who = (command["account"], command["workspace"], command["id"])
        digest = hashlib.sha256(json.dumps(command, sort_keys=True).encode()).hexdigest()
        if known := self.receipts.get(who):
            if known["outcome"] == "cancelled":
                return 410, {"outcome": "cancelled"}
            if known["digest"] != digest:
                return 422, {"outcome": "id_reused"}
            return 200, {"outcome": known["outcome"]}
        if command["account"] in self.revoked:
            return 403, {"outcome": "revoked"}
        revision = self.revisions.get(command["job"], 1)
        if command["expected_revision"] != revision:
            return 409, {"outcome": "stale"}
        self.revisions[command["job"]] = revision + 1
        self.effects.append(command["id"])
        self.receipts[who] = {"digest": digest, "outcome": "accepted"}
        return 200, {"outcome": "accepted"}

    def cancel(self, who):
        known = self.receipts.setdefault(who, {"digest": None, "outcome": "cancelled"})
        return 200, {"outcome": known["outcome"]}

    def receipt(self, who):
        known = self.receipts.get(who)
        return (200, {"outcome": known["outcome"]}) if known else (404, {"outcome": "missing"})


class State:
    def __init__(self):
        self.lock = threading.Condition()
        self.reset()

    def reset(self):
        with self.lock:
            self.body = (FIXTURES / "A.json").read_bytes()
            self.fixture = "A"
            self.log = []
            self.ledger = Ledger()
            self.faults = []
            self.held = 0
            self.releases = getattr(self, "releases", 0) + 1
            self.down = False
            self.lock.notify_all()

    def serve(self, name, change=None):
        """Which definition comes next. `change` replaces the labels of fields, by key."""
        if name == "E-oversized":
            body = json.loads((FIXTURES / "B.json").read_text())
            body["title"] = "x" * 70_000
            raw = json.dumps(body).encode()
        else:
            raw = (FIXTURES / f"{name}.json").read_bytes()
        if change:
            body = copy.deepcopy(json.loads(raw))
            for field in body["fields"]:
                field["label"] = change.get(field["key"], field["label"])
            raw = json.dumps(body).encode()
        with self.lock:
            self.fixture, self.body = name, raw

    def note(self, **entry):
        with self.lock:
            self.log.append({"at": time.monotonic(), **entry})
            self.lock.notify_all()

    def wait(self, look, seconds=30):
        """The first entry of the log that `look` takes, waiting for it if needed."""
        end = time.monotonic() + seconds
        with self.lock:
            while True:
                for entry in self.log:
                    if look(entry):
                        return entry
                if (left := end - time.monotonic()) <= 0:
                    return None
                self.lock.wait(left)

    def hold(self):
        """Until the next release()."""
        with self.lock:
            now = self.releases
            self.held += 1
            self.lock.notify_all()
            self.lock.wait_for(lambda: self.releases != now, 120)

    def release(self):
        with self.lock:
            self.releases += 1
            self.held = 0
            self.lock.notify_all()


def handler(state):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def answer(self, status, body):
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)
            self.close_connection = True

        def lose(self):
            """The request was handled, and nobody hears about it."""
            self.close_connection = True
            self.connection.shutdown(2)

        def read(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

        def do_GET(self):
            path = self.path
            if path == "/admin/log":
                return self.answer(200, state.log)
            if state.down:
                state.note(path=path, down=True)
                return self.lose()
            if path == "/definition":
                state.note(path=path, fixture=state.fixture, bytes=len(state.body),
                           sha256=hashlib.sha256(state.body).hexdigest()[:16])
                return self.answer(200, state.body)
            if path == "/sentinel":
                state.note(path=path)
                return self.answer(200, {"sentinel": "reached"})
            if path.startswith("/receipts/"):
                who = tuple(path.removeprefix("/receipts/").split("/"))
                with state.lock:
                    status, body = state.ledger.receipt(who)
                state.note(path="/receipts", id=who[-1], status=status)
                return self.answer(status, body)
            return self.answer(404, {})

        def do_POST(self):
            path, body = self.path, self.read()
            if path == "/admin/fixture":
                state.serve(body["name"], body.get("labels"))
                return self.answer(200, {})
            if path == "/admin/down":
                state.down = bool(body["down"])
                return self.answer(200, {})
            if path == "/event":
                state.note(path=path, name=body.pop("name"), data=body)
                return self.answer(200, {})
            if state.down:
                state.note(path=path, down=True)
                return self.lose()
            if path == "/commands":
                with state.lock:
                    fault = state.faults.pop(0) if state.faults else None
                if fault == "drop_request":
                    return self.lose()
                if fault == "delay_request":
                    state.hold()  # It's on its way, and the server hasn't seen it.
                with state.lock:
                    status, answer = state.ledger.submit(body)
                state.note(path=path, id=body["id"], status=status, fault=fault)
                if fault == "lose_response":
                    return self.lose()
                if fault == "delay_response":
                    state.hold()
                try:
                    return self.answer(status, answer)
                except OSError:
                    return None  # The client went meanwhile.
            if path == "/cancellations":
                who = (body["account"], body["workspace"], body["id"])
                with state.lock:
                    status, answer = state.ledger.cancel(who)
                state.note(path=path, id=body["id"], outcome=answer["outcome"])
                return self.answer(status, answer)
            return self.answer(404, {})

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        pass  # A killed client is a part of the tests.


def start(port=PORT):
    """Serves in the background. Returns the state, for the tests to change and look at."""
    state = State()
    server = Server(("127.0.0.1", port), handler(state))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.port = server.server_address[1]
    state.stop = server.shutdown
    return state


if __name__ == "__main__":
    running = start(int(sys.argv[1]) if len(sys.argv) > 1 else PORT)
    print(f"Serving form A on http://127.0.0.1:{running.port}")
    threading.Event().wait()
