#!/usr/bin/env python3
"""
Runs fixtures/offline.json against a command queue, one new process for each step, with the ledger
of server/server.py as the judge.

    python3 tests/offline.py <the results' .json> <command line of the queue>...

The command line is the Rust one (rust/src/bin/commands.rs) or the Dart one (dart_core/bin/commands.dart).
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
import server  # noqa: E402


def run(scenario, command, backend):
    state = server.start(0)
    trace = []
    queued = None  # What the device took, which nothing may change.
    with tempfile.TemporaryDirectory() as folder:
        for number, step in enumerate(scenario["steps"], 1):
            if what := step.get("server"):
                {
                    "submit": lambda: state.ledger.submit(command),
                    "advance": lambda: state.ledger.revisions.update({command["job"]: 2}),
                    "revoke": lambda: state.ledger.revoked.add(command["account"]),
                    "release": lambda: release(state),
                }[what]()
                continue
            state.faults = list(step.get("faults", []))
            changed = command | step.get("change", {})
            line = [*backend, f"{folder}/commands.sqlite3", f"127.0.0.1:{state.port}",
                    step.get("account", command["account"]), step["run"][0], json.dumps(changed)]
            process = subprocess.Popen(line, stdout=subprocess.PIPE, text=True)  # noqa: S603
            if step.get("kill"):
                assert state.wait(lambda entry: entry.get("status") == 200 and entry["path"] == "/commands")
                process.kill()  # SIGKILL, while it waits for the answer.
                process.communicate()
            else:
                said = json.loads(process.communicate(timeout=60)[0])
                assert process.returncode == 0, f"step {number}: exit {process.returncode}"
                assert said["error"] == step.get("error"), f"step {number}: {said}"
                if step.get("account"):  # Somebody else looks, and sees nothing of it.
                    assert said["commands"] == [], f"step {number}: {said}"
                    line[-3:-1] = [command["account"], "list"]
                    said = json.loads(subprocess.check_output(line, text=True))  # noqa: S603
                states = [entry["outcome"] for entry in said["commands"]]
                assert states == [step["state"]] * step.get("count", 1), f"step {number}: {said}"
                trace.append(states[0])
                queued = queued or changed
                stored = said["commands"][0]["command"]
                assert stored == queued, f"step {number}: the command changed to {stored}"
            if "effects" in step:
                assert len(state.ledger.effects) == step["effects"], f"step {number}: {state.ledger.effects}"
            if "submissions" in step:
                sent = [e for e in state.log if e["path"] == "/commands"]
                assert len(sent) == step["submissions"], f"step {number}: {sent}"
    state.release()
    state.stop()
    return trace


def release(state):
    before = sum(entry["path"] == "/commands" for entry in state.log)
    waiting_request = before == 0
    state.release()
    if waiting_request:
        assert state.wait(lambda entry: entry["path"] == "/commands"), "the late command never arrived"


def main(results, *backend):
    fixture = json.loads((ROOT / "fixtures" / "offline.json").read_text())
    outcome = []
    for scenario in fixture["scenarios"]:
        try:
            trace = run(scenario, fixture["command"], backend)
            outcome.append({"name": scenario["name"], "result": "pass", "trace": trace})
        except AssertionError as error:
            outcome.append({"name": scenario["name"], "result": "fail", "reason": str(error)})
        print(f"{outcome[-1]['result']}: {scenario['name']} {outcome[-1].get('reason', '')}")
    Path(results).write_text(json.dumps({"evidence": "harness only", "scenarios": outcome}, indent=1) + "\n")
    return any(entry["result"] != "pass" for entry in outcome)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
