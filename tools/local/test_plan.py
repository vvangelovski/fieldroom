"""The plan's promises: it finds what changed, chooses enough, and nothing but a plan that was carried out is fine."""

import contextlib
import io
import json
import os
import re
import runpy
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import ci_times
import plan
import targets
from steps import ROOT, git
from test_local import Case

ALL = list(plan.LANES)
NATIVE = {"linux", "macos", "android"}
A = {"scenarios/macos", "scenarios/android"}
GATES = {"gates/session", "gates/macos", "gates/android"}
WORKFLOWS = ROOT / ".github/workflows"
PORTABLE = "crates/fieldroom-core/src/portable/"


def lanes(*files):
    return set(plan.Plan("test", files).lanes)


class Routes(unittest.TestCase):
    def test_each_kind_of_change(self):
        for files, wanted in {
            # Prose, and what only looks like it.
            ("README.md", "docs/adr/README.md", "experiments/platform/README.md"): set(),
            ("docs/milestones/0-renderer-comparison/raw/macos-a.json",): set(),
            ("docs/generate.py",): set(ALL),
            ("docs/openapi.json",): set(ALL),
            ("protocol/README.md",): {"django", "core"},
            # The server.
            ("django-fieldroom/src/fieldroom/forms.py",): {"django"},
            ("django-fieldroom/tests/night_model.py", "django-fieldroom/tests/night_api.py"): {"django"},
            ("django-fieldroom/tests/recovery_upgrade.py", "examples/inspections-server/jobs/apps.py"): {"django"},
            ("django-fieldroom/tests/test_hardening.py",): {"django"},
            ("django-fieldroom/src/fieldroom/migrations/0004_receipt_incarnation.py",): {"django"},
            ("examples/inspections-server/jobs/migrations/0004_transactional_photos.py",): {"django"},
            ("django-fieldroom/tests/test_recovery.py", "django-fieldroom/src/fieldroom/accounts.py"): {"django"},
            ("django-fieldroom/src/fieldroom/migrations/0003_account_rotation.py",): {"django"},
            ("django-fieldroom/tests/night_traces.py",): {"django"},
            ("django-fieldroom/tests/test_incarnation.py", "django-fieldroom/tests/upgrade_identity.py"): {"django"},
            ("examples/inspections-server/jobs/migrations/0003_incarnation.py",): {"django"},
            ("django-fieldroom/src/fieldroom/static/fieldroom/outbox.js",): {"django"},
            ("django-fieldroom/tests/outbox.js", "django-fieldroom/tests/browser_outbox.py"): {"django"},
            ("crates/fieldroom-core/tests/protocol.rs",): {"core"},
            ("django-fieldroom/tests/sync_lab/model.py", "django-fieldroom/tests/sync_lab/api.py"): {"django"},
            ("examples/inspections-server/jobs/services.py", "scripts/test-django.sh"): {"django"},
            # Rust.
            ("crates/fieldroom-core/tests/drafts.rs",): {"core"},
            ("crates/fieldroom-core/src/drafts.rs",): {"core"} | NATIVE | A,
            ("crates/fieldroom-core/src/schema.rs",): {"core"} | NATIVE | A,
            ("crates/fieldroom-core/Cargo.toml",): {"core"} | NATIVE | A,
            # What only decides, and what only looks like it.
            ("crates/fieldroom-core/src/portable/draft.rs",): {"core"},
            ("crates/fieldroom-core/src/portable/new/deep.rs", "crates/fieldroom-core/tests/boundary.rs"): {"core"},
            ("crates/fieldroom-core/src/portable/table.json",): {"core"} | NATIVE | A,
            ("crates/fieldroom-core/src/portable.rs",): {"core"} | NATIVE | A,
            ("crates/fieldroom-nsh/src/portable/draft.rs",): {"core"} | NATIVE | A,
            # A portable file hides nothing beside it.
            ("crates/fieldroom-core/src/portable/draft.rs", "crates/fieldroom-nsh/src/lib.rs"): {"core"} | NATIVE | A,
            ("crates/fieldroom-core/src/portable/draft.rs", "crates/fieldroom-core/src/schema.rs"): {"core"} | NATIVE | A,
            ("crates/fieldroom-core/src/portable/draft.rs", "experiments/platform/session/src/secrets.rs"): {"core"} | GATES,
            ("crates/fieldroom-core/src/portable/draft.rs", "tools/local/plan.py"): set(ALL),
            ("crates/fieldroom-core/src/portable/draft.rs", "something/new.py"): set(ALL),
            ("crates/fieldroom-core/src/portable/draft.rs", "protocol/v1/command.json", "docs/a.md"): {"core", "django"},
            ("crates/fieldroom-nsh/src/lib.rs",): {"core"} | NATIVE | A,
            ("Cargo.lock",): {"core"} | NATIVE | A,
            # What both sides read.
            ("protocol/v1/snapshot.json",): {"django", "core"},
            # One platform.
            ("examples/inspections/tests/installed_linux.py",): {"core", "linux"},
            ("examples/inspections/tests/installed_macos.swift",): {"core", "macos"},
            ("examples/inspections/tests/installed_android.py",): {"core", "android"},
            ("experiments/renderers/tests/device_android.py",): {"scenarios/android", "gates/android"},
            ("experiments/renderers/tests/device_macos.swift",): {"scenarios/macos", "gates/macos"},
            ("experiments/platform/ext/nsh-oauth2/src/android.rs",): {"gates/session", "gates/android"},
            # Several platforms.
            ("examples/inspections/App.tsx",): NATIVE,
            ("examples/inspections/src/Inspection.tsx",): NATIVE | A,
            ("examples/inspections/src/ui/index.tsx",): NATIVE | A | {"gates/macos", "gates/android"},
            ("scripts/install-nsh.sh",): NATIVE | A | {"gates/macos", "gates/android"},
            ("experiments/platform/session/src/secrets.rs",): GATES,
            ("experiments/renderers/rust/src/lib.rs",): {"scenarios/cores"} | A,
            ("experiments/renderers/flutter/ui/lib/src/app.dart",): set(),
            # How things are checked, and what nobody thought of.
            ("tools/local/plan.py",): set(ALL),
            ("tools/local/checks.py",): set(ALL),
            ("tools/local/test_plan.py",): set(ALL),
            ("tools/local/ci_times.py",): set(),
            ("tools/local/ci_times.py", "tools/local/doctor.py"): set(ALL),
            ("experiments/platform/tests/by_hand.py",): set(),
            ("experiments/platform/tests/installed.py",): GATES,
            (".github/workflows/new.yml",): set(ALL),
            ("Makefile",): set(ALL),
            ("something/new.py",): set(ALL),
            ("crates/another/src/lib.rs",): set(ALL),
            (".cargo/config.toml",): set(ALL),
            # Together.
            ("README.md", "django-fieldroom/src/fieldroom/forms.py"): {"django"},
            ("django-fieldroom/src/fieldroom/forms.py", "examples/inspections/tests/installed_android.py"): {"django", "core", "android"},
        }.items():
            with self.subTest(files):
                self.assertEqual(lanes(*files), wanted)

    def test_every_file_has_a_route(self):
        """A new part of the repository needs a line in `ROUTES`, and one in the table above. Until then it gets every check."""
        lost = [name for name in plan.names(git("ls-files", "-z", "--cached", "--others", "--exclude-standard")) if "no route" in plan.route(name)[1]]
        self.assertEqual(lost, [])

    def test_what_an_app_is_made_of_reaches_its_lanes(self):
        """`targets.INPUTS` says what each app is built from. Each of its files has to lead to that app, tests of its parts aside."""
        for app, wanted in {"example": NATIVE, "a": A}.items():
            for name in plan.names(git("ls-files", "-z", "--", *targets.INPUTS[app])):
                if not name.endswith(".md") and "/tests/" not in name and not name.startswith(PORTABLE):
                    with self.subTest(app=app, file=name):
                        self.assertLessEqual(wanted, set(plan.route(name)[0]))

    def test_what_no_check_runs_is_run_by_no_check(self):
        """The two tools without a lane. Whatever starts to use one of them makes it a part of a check, and then it needs its lanes."""
        for name in ("ci_times", "by_hand"):
            own = [file for file in plan.names(git("ls-files", "-z")) if file.endswith(f"/{name}.py")]
            self.assertEqual([plan.route(file)[0] for file in own], [()])
            texts = [file for file in plan.names(git("ls-files", "-z", "--", "*.py", "*.sh", "*.yml", "*.swift", "Makefile"))
                     if file not in own and re.search(rf"\b{name}\b", (ROOT / file).read_text())]
            # This file names them, and plan.py has their routes.
            self.assertEqual(sorted(texts), ["tools/local/plan.py", "tools/local/test_plan.py"], name)
            self.assertEqual((ROOT / "tools/local/plan.py").read_text().count(name), 1)

    def test_a_plan_says_which_file_asks_for_a_mac(self):
        none = plan.Plan("test", [f"{PORTABLE}draft.rs"])
        self.assertEqual((none.mac, list(none.lines())[-1]), ({}, "No job needs a Mac."))
        some = plan.Plan("test", [f"{PORTABLE}draft.rs", "experiments/platform/tests/installed.py"])
        self.assertEqual(some.mac, {"gates/macos": ["experiments/platform/tests/installed.py: the platform proofs"]})
        said = "\n".join(some.mac_lines())
        for text in ("1 of 3", "gates/macos", "experiments/platform/tests/installed.py", plan.MAC["gates/macos"]):
            self.assertIn(text, said)
        self.assertNotIn("portable", said)
        self.assertEqual(set(plan.Plan("test", full="you asked for it").mac), set(plan.MAC))

    def test_changes_that_were_real(self):
        """What two commits changed, written down here because CI's clones don't have the history."""
        self.assertEqual(lanes(  # f7d5c4b, "Lock first, ask the whole scope, and require a rising revision".
            "django-fieldroom/README.md",
            "django-fieldroom/src/fieldroom/checks.py",
            "django-fieldroom/src/fieldroom/commands.py",
            "django-fieldroom/src/fieldroom/scopes.py",
            "django-fieldroom/tests/test_commands.py",
            "docs/adr/0010-receipts.md",
        ), {"django"})
        self.assertEqual(lanes(  # c8378cc, "Recover from a store that was locked at the start".
            "crates/fieldroom-core/src/drafts.rs",
            "crates/fieldroom-core/tests/boundary.rs",
            "crates/fieldroom-core/tests/drafts.rs",
            "examples/inspections/src/Inspection.tsx",
            "examples/inspections/src/ui/index.tsx",
            "examples/inspections/tests/LateDraft.tsx",
            "examples/inspections/tests/installed_linux.py",
            "examples/inspections/tests/late-draft.test.tsx",
        ), {"core", "gates/macos", "gates/android"} | NATIVE | A)


class Differences(Case):
    def setUp(self):
        super().setUp()
        self.git("branch", "-M", "main")
        self.main = self.head()
        self.git("checkout", "-qb", "work")

    def head(self):
        return git("rev-parse", "HEAD", root=self.root).strip()

    def commit(self, message="next"):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", message)
        return self.head()

    def pull_request(self, head, base=None):
        return plan.event("pull_request", {"pull_request": {"base": {"sha": base or self.main}, "head": {"sha": head}}}, root=self.root)

    def test_everything_in_the_checkout_counts(self):
        self.write("committed.md", "1")
        self.commit()
        self.write("staged and then put back.md", "1")
        self.git("add", "-A")
        (self.root / "staged and then put back.md").unlink()
        self.write("file.txt", "not staged")
        self.write("new/with spaces é.md", "1")
        self.write(".local/ignored", "1")
        self.assertEqual(plan.local("main", self.root).files,
                         ["committed.md", "file.txt", "new/with spaces é.md", "staged and then put back.md"])

    def test_a_file_that_moved_counts_at_both_places(self):
        self.write("crates/fieldroom-nsh/src/a.rs", "the same\n" * 50)
        self.main = self.commit()
        (self.root / "docs").mkdir()
        self.git("mv", "crates/fieldroom-nsh/src/a.rs", "docs/a.md")
        found = self.pull_request(self.commit())
        self.assertEqual(found.files, ["crates/fieldroom-nsh/src/a.rs", "docs/a.md"])
        self.assertIn("macos", found.lanes)

    def test_into_and_out_of_the_portable_part_is_a_change_of_both(self):
        inside, outside = "crates/fieldroom-core/src/portable/a.rs", "crates/fieldroom-core/src/a.rs"
        for number, (before, after) in enumerate([(inside, outside), (outside, inside)]):
            with self.subTest(before):
                self.git("checkout", "-qB", f"move-{number}", "main")
                self.write(before, "the same\n" * 50)
                start = self.commit()
                (self.root / after).parent.mkdir(parents=True, exist_ok=True)
                self.git("mv", before, after)
                found = self.pull_request(self.commit(), start)
                self.assertEqual(found.files, sorted([inside, outside]))
                self.assertEqual(set(found.lanes), {"core"} | NATIVE | A)

    def test_a_deleted_portable_file_is_a_portable_change(self):
        self.write("crates/fieldroom-core/src/portable/a.rs", "1")
        self.main = self.commit()
        (self.root / "crates/fieldroom-core/src/portable/a.rs").unlink()
        self.assertEqual(self.pull_request(self.commit()).lanes, ["core"])

    def test_an_old_base_still_gives_the_whole_branch(self):
        """The base in the event may be older than the commit where the branch began."""
        old = self.main
        self.write("README.md", "1")
        self.commit()
        self.write("Cargo.toml", "1")
        self.commit()
        self.write("crates/fieldroom-core/src/portable/a.rs", "1")
        self.assertIn("macos", self.pull_request(self.commit(), old).lanes)

    def test_a_deleted_lockfile_counts(self):
        self.write("Cargo.lock", "1")
        self.main = self.commit()
        (self.root / "Cargo.lock").unlink()
        self.assertIn("android", self.pull_request(self.commit()).lanes)

    def test_what_main_got_meanwhile_isn_t_part_of_a_pull_request(self):
        self.write("django-fieldroom/a.py", "1")
        ours = self.commit()
        self.git("checkout", "-q", "main")
        self.write("Cargo.lock", "1")
        theirs = self.commit()
        found = self.pull_request(ours, theirs)
        self.assertEqual((found.files, found.lanes, found.full), (["django-fieldroom/a.py"], ["django"], ""))

    def test_a_push_is_compared_with_what_was_there(self):
        self.write("django-fieldroom/a.py", "1")
        first = self.commit()
        self.write("README.md", "1")
        second = self.commit()
        push = plan.event("push", {"before": first, "after": second}, root=self.root)
        self.assertEqual((push.files, push.lanes), (["README.md"], []))
        self.assertEqual(plan.event("push", {"before": self.main, "after": second}, root=self.root).lanes, ["django"])

    def test_whatever_isn_t_known_is_checked_fully(self):
        self.write("README.md", "1")
        head = self.commit()
        gone, zeros = "1" * 40, "0" * 40
        for name, details in [
            ("pull_request", {}), ("pull_request", []), ("push", {"before": zeros, "after": head}),
            ("push", {"before": gone, "after": head}), ("push", {"before": head, "after": head}), ("push", {"before": "--output=x", "after": head}),
            ("pull_request", {"pull_request": {"base": {"sha": gone}, "head": {"sha": head}}}),
            ("pull_request", {"pull_request": {"base": {"sha": self.main}, "head": {"sha": None}}}),
            ("schedule", {}), ("workflow_dispatch", {}), ("merge_group", {}), ("", {}),
        ]:
            with self.subTest(name=name, details=details):
                found = plan.event(name, details, root=self.root)
                self.assertEqual(found.lanes, ALL)
                self.assertTrue(found.full)
        self.assertEqual(plan.local("no-such-branch", self.root).lanes, ALL)
        self.assertEqual(plan.local("main", self.root, full=True).lanes, ALL)
        details = {"pull_request": {"base": {"sha": self.main}, "head": {"sha": head}}}
        self.assertEqual(plan.event("pull_request", details, root=self.root).lanes, [])
        self.assertEqual(plan.event("pull_request", details, root=self.root, full=True).lanes, ALL)

    def test_a_shallow_clone_is_checked_fully(self):
        self.write("README.md", "1")
        head = self.commit()
        shallow = self.root / ".local/shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{self.root}", shallow], check=True, capture_output=True)
        found = plan.event("pull_request", {"pull_request": {"base": {"sha": self.main}, "head": {"sha": head}}}, root=shallow)
        self.assertEqual(found.lanes, ALL)
        self.assertIn("shallow", found.full)


def needs(chosen, **changes):
    """What GitHub gives the last job when everything went as planned, but for the `changes`."""
    whole = {"plan": {"result": "success", "outputs": {"lanes": json.dumps(list(chosen))}}, plan.ALWAYS: {"result": "success", "outputs": {}}}
    for lane in plan.LANES:
        group, _, job = lane.partition("/")
        said = "success" if lane in chosen else "skipped"
        entry = whole.setdefault(group, {"result": "skipped", "outputs": {}})
        if job and any(one.startswith(f"{group}/") for one in chosen):
            entry["result"], entry["outputs"][job] = "success", said
        elif not job:
            entry["result"] = said
    return whole | changes


class Judging(unittest.TestCase):
    def problems(self, whole, name="pull_request"):
        return plan.judge(whole, name)[1]

    def test_a_plan_that_was_carried_out(self):
        for chosen in ([], ["django"], ["core", "scenarios/android", "gates/android"], ALL):
            self.assertEqual(self.problems(needs(chosen)), [], chosen)
        self.assertEqual(self.problems(needs(ALL), "schedule"), [])

    def test_each_job_that_didn_t_pass(self):
        for said in ("failure", "cancelled", "skipped", "", None):
            for job in ("core", "django", "macos", plan.ALWAYS):
                with self.subTest(job=job, said=said):
                    self.assertEqual(len(self.problems(needs(ALL, **{job: {"result": said, "outputs": {}}}))), 1)

    def test_a_job_inside_a_called_workflow(self):
        for said in ("failure", "cancelled", "skipped", None):
            whole = needs(["scenarios/cores", "scenarios/macos"])
            whole["scenarios"]["outputs"]["macos"] = said
            with self.subTest(said):
                self.assertIn("scenarios/macos", self.problems(whole)[0])
        whole = needs(["gates/session"])
        whole["gates"]["result"] = "failure"
        self.assertEqual(self.problems(whole), ["gates says failure"])

    def test_a_called_workflow_without_a_machine_gives_no_results(self):
        """Main's run 52353700606: no Mac came for one of the three, and GitHub gave nothing for the two that had passed."""
        whole = needs(ALL, gates={"result": "abandoned", "outputs": {}})
        found, problems = plan.judge(whole, "push")
        self.assertEqual(len(problems), 1)
        self.assertIn("gates says abandoned", problems[0])
        self.assertEqual({found[lane][1] for lane in GATES}, {"not given"})
        self.assertEqual(found["scenarios/macos"][1], "success")
        # A workflow that says it passed, and doesn't say what did, isn't believed.
        self.assertEqual(len(self.problems(needs(ALL, gates={"result": "success", "outputs": {}}))), 3)

    def test_a_job_that_ran_without_being_chosen(self):
        self.assertIn("not chosen", self.problems(needs(["django"], macos={"result": "success", "outputs": {}}))[0])

    def test_a_job_that_is_gone_or_that_nobody_knows(self):
        whole = needs(["django"])
        del whole["android"]
        self.assertIn("missing", self.problems(whole)[0])
        self.assertIn("doesn't know", self.problems(needs(["django"], windows={"result": "success"}))[0])

    def test_no_plan_is_never_fine(self):
        skipped = needs([])
        for planned in ({"result": "failure", "outputs": {}}, {"result": "cancelled"}, {"result": "success", "outputs": {}},
                        *({"result": "success", "outputs": {"lanes": text}} for text in ("", "x", "{}", '["windows"]', '["core", "core"]', "null"))):
            with self.subTest(planned):
                self.assertTrue(self.problems(skipped | {"plan": planned}))
        self.assertTrue(self.problems({}))

    def test_a_full_run_has_to_be_full(self):
        for name in ("schedule", "workflow_dispatch"):
            self.assertIn("everything", self.problems(needs(["django"]), name)[0])


class InCI(Case):
    """The very commands of ci.yml."""

    def run_plan(self, command, **environment):
        files = {name: str(self.root / name) for name in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY")}
        done = subprocess.run([sys.executable, ROOT / "tools/local/plan.py", command], capture_output=True, text=True, check=False,
                              env={"PATH": os.environ["PATH"], **files, **environment})
        return done, {name: Path(path).read_text() if Path(path).exists() else "" for name, path in files.items()}

    def test_the_lanes_and_the_summary(self):
        done, wrote = self.run_plan("ci", GITHUB_EVENT_NAME="workflow_dispatch")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(wrote["GITHUB_OUTPUT"], f"lanes={json.dumps(ALL)}\n")
        self.assertIn("| gates/android |", wrote["GITHUB_STEP_SUMMARY"])

    def test_the_result(self):
        for whole, code in ((needs(["django"]), 0), (needs(["django"], django={"result": "failure"}), 1)):
            done, wrote = self.run_plan("judge", GITHUB_EVENT_NAME="pull_request", NEEDS=json.dumps(whole), HEAD_SHA="a" * 40)
            self.assertEqual(done.returncode, code)
            self.assertIn("aaaaaaaaaaaa", wrote["GITHUB_STEP_SUMMARY"])
        self.assertNotEqual(self.run_plan("judge", NEEDS="")[0].returncode, 0)
        self.assertNotEqual(self.run_plan("judge")[0].returncode, 0)

    def test_a_file_name_can_t_speak_to_github(self):
        name = "x\n::error::`|"
        with mock.patch.object(plan, "event", return_value=plan.Plan("test", [name])), contextlib.redirect_stdout(io.StringIO()) as said:
            plan.main("ci")
        self.assertFalse([line for line in said.getvalue().splitlines() if line.lstrip().startswith("::")])


class Workflows(unittest.TestCase):
    """What the workflows do with the plan. They're read as text, because Python has no YAML of its own."""

    def jobs(self, file):
        body = (WORKFLOWS / file).read_text().split("\njobs:\n", 1)[1]
        parts = re.split(r"^  ([\w-]+):\n", body, flags=re.MULTILINE)
        return dict(zip(parts[1::2], parts[2::2]))

    def test_each_lane_is_a_job_that_asks_for_that_lane(self):
        ci, called = self.jobs("ci.yml"), {"scenarios": "renderers.yml", "gates": "platform-gates.yml"}
        for lane in plan.LANES:
            group, _, job = lane.partition("/")
            if not job:
                self.assertIn(f"    needs: plan\n    if: contains(needs.plan.outputs.lanes, '\"{lane}\"')\n", ci[lane])
                continue
            self.assertIn(f"    needs: plan\n    if: contains(needs.plan.outputs.lanes, '\"{group}/')\n", ci[group])
            self.assertIn(f"uses: ./.github/workflows/{called[group]}\n", ci[group])
            self.assertIn("lanes: ${{ needs.plan.outputs.lanes }}", ci[group])
            self.assertIn(f"    if: ${{{{ !inputs.lanes || contains(inputs.lanes, '\"{lane}\"') }}}}\n", self.jobs(called[group])[job])
            self.assertIn(f"      {job}:\n        value: ${{{{ jobs.{job}.result }}}}\n", (WORKFLOWS / called[group]).read_text())
        for group, file in called.items():
            self.assertEqual({f"{group}/{job}" for job in self.jobs(file)}, {lane for lane in plan.LANES if lane.startswith(f"{group}/")})

    def test_the_portable_part_is_built_alone(self):
        """Its route leaves out every app because of this. Without these lines it would have to go."""
        core = self.jobs("ci.yml")["core"]
        for command in ("cargo test -p fieldroom-core --locked --no-default-features\n", "cargo test -p fieldroom-core --locked\n",
                        "cargo clippy -p fieldroom-core --all-targets --locked --no-default-features -- -D warnings\n"):
            self.assertIn(f"      - run: {command}", core)

    def test_a_full_plan_has_every_mac(self):
        for name, full in (("schedule", False), ("workflow_dispatch", False), ("pull_request", True)):
            self.assertEqual(set(plan.event(name, {}, full=full).mac), {"macos", "scenarios/macos", "gates/macos"})
        starts = {f"{file.name}: {job}" for file in WORKFLOWS.glob("*.yml") for job, body in self.jobs(file.name).items() if "runs-on: macos" in body}
        self.assertEqual(starts, {"ci.yml: macos", "renderers.yml: macos", "platform-gates.yml: macos"})

    def test_the_result_waits_for_every_job_and_always_runs(self):
        ci = self.jobs("ci.yml")
        result = ci.pop("result")
        self.assertEqual(re.search(r"needs: \[(.*)\]", result).group(1).split(", "), list(ci))
        self.assertIn("    if: always()\n", result)
        self.assertEqual(set(ci), {"plan", plan.ALWAYS, *(lane.split("/")[0] for lane in plan.LANES)})
        self.assertNotIn("    if:", ci["plan"].split("steps:")[0] + ci[plan.ALWAYS].split("steps:")[0])

    def test_caches_that_are_shared_have_one_name_and_only_main_fills_them(self):
        texts = {file.name: file.read_text() for file in WORKFLOWS.glob("*.yml")}
        keys = re.compile(r" key: (\S+-v2-.*)")
        for name in ("renderers.yml", "renderers-android.yml"):
            found = keys.findall(texts[name])
            self.assertTrue(found, name)
            self.assertLessEqual(set(found), set(keys.findall(texts["ci.yml"])), name)
        for name, text in texts.items():
            for step in re.split(r"\n      - ", text):
                if "actions/cache/save" in step and "            target\n" in step:
                    self.assertIn("github.ref == 'refs/heads/main'", step, name)

    def test_nothing_else_starts_by_itself_or_forgives(self):
        for file in WORKFLOWS.glob("*.y*ml"):
            text = file.read_text()
            self.assertNotIn("continue-on-error", text, file.name)
            self.assertNotIn("pull_request_target", text, file.name)
            starts = text.split("\njobs:\n")[0]
            self.assertNotIn("    paths", starts, file.name)
            if file.name != "ci.yml":
                self.assertNotRegex(starts, r"(?m)^  (push|pull_request|schedule):", file.name)


class Times(unittest.TestCase):
    """What ci_times.py makes of GitHub's answers."""

    def job(self, name, started, ended, attempt=1, runner="one", conclusion="success", label="ubuntu-24.04"):
        return {"id": name + str(attempt), "name": name, "run_attempt": attempt, "runner_name": runner, "conclusion": conclusion, "labels": [label],
                "created_at": "2026-12-28T10:00:00Z", "started_at": started, "completed_at": ended}

    def run_of(self, *jobs, conclusion="success", attempt=1):
        return {"id": 1, "name": "CI", "head_sha": "a" * 40, "status": "completed", "conclusion": conclusion, "run_attempt": attempt,
                "created_at": "2026-12-28T10:00:00Z", "jobs": list(jobs)}

    def test_the_longest_job_is_the_wall_and_all_are_the_minutes(self):
        found = ci_times.summary([self.run_of(self.job("a", "2026-12-28T10:01:00Z", "2026-12-28T10:03:00Z"),
                                              self.job("b", "2026-12-28T10:00:00Z", "2026-12-28T10:06:00Z"))])
        self.assertEqual((found["wall"], found["longest_wait"], found["runner_minutes"], found["result"]), (360, 60, 8, "passed"))

    def test_a_job_without_a_runner_has_no_time(self):
        never = self.job("macos", "2026-12-28T10:00:00Z", "2026-12-28T10:15:00Z", runner="", conclusion="cancelled", label="macos-15")
        found = ci_times.summary([self.run_of(never, conclusion="failure")])
        self.assertEqual((found["wall"], found["longest_wait"], found["runner_minutes"], found["result"]), (None, None, 0, "failed"))
        self.assertEqual((found["macos_jobs"], found["macos_never_started"]), (1, 1))

    def test_what_a_second_attempt_kept_counts_once(self):
        first = self.job("a", "2026-12-28T10:00:00Z", "2026-12-28T10:01:00Z")
        found = ci_times.summary([self.run_of(first, first | {"id": "other", "run_attempt": 2, "created_at": "2026-12-28T11:00:00Z"}, attempt=2)])
        self.assertEqual((found["jobs"], found["runner_minutes"], found["longest_wait"]), (1, 1, 0))

    def test_when_somebody_was_told(self):
        quick = self.job("core", "2026-12-28T10:00:00Z", "2026-12-28T10:01:00Z")
        slow = self.job("linux", "2026-12-28T10:00:00Z", "2026-12-28T10:05:00Z")
        mac = self.job("macos", "2026-12-28T10:10:00Z", "2026-12-28T10:20:00Z", label="macos-15")
        found = ci_times.waits([self.run_of(quick, slow, mac)])
        self.assertEqual((found["first_word"], found["all_done"], found["without_macs"]), (60, 1200, 300))
        self.assertEqual((found["last_job"], found["last_was_a_mac"], found["mac_minutes"]), ("macos", True, 10))
        early = self.job("linux", "2026-12-28T10:00:00Z", "2026-12-28T10:00:30Z", conclusion="failure")
        self.assertEqual(ci_times.waits([self.run_of(quick, early)])["first_word"], 30)

    def test_without_an_answer_from_each_job_nothing_is_done(self):
        quick = self.job("core", "2026-12-28T10:00:00Z", "2026-12-28T10:01:00Z")
        never = self.job("macos", "2026-12-28T10:00:00Z", "2026-12-28T10:15:00Z", runner="", conclusion="cancelled", label="macos-15")
        found = ci_times.waits([self.run_of(quick, never)])
        self.assertEqual((found["first_word"], found["all_done"], found["last_job"], found["mac_minutes"]), (60, None, None, 0))
        self.assertEqual(ci_times.summary([self.run_of(quick, never)])["macos_given_up"], 1)

    def test_the_replay_names_what_asked_for_a_mac(self):
        found = ci_times.replay([f"{PORTABLE}draft.rs", "crates/fieldroom-core/src/schema.rs", "README.md"])
        self.assertEqual(found["mac"], ["macos", "scenarios/macos"])
        self.assertEqual(found["why"], {"persistence": ["crates/fieldroom-core/src/schema.rs"]})
        self.assertEqual(ci_times.replay([f"{PORTABLE}draft.rs"]), {"mac": [], "native": False, "why": {}})
        for file, name in {"tools/local/plan.py": "how things are checked", "experiments/platform/tests/installed.py": "sign-in and secrets",
                           "examples/inspections/src/ui/index.tsx": "screens and scenarios", "Cargo.lock": "build inputs",
                           "crates/fieldroom-nsh/src/lib.rs": "platform bridge or driver", "new/x.py": "a path that no route knows"}.items():
            self.assertEqual(ci_times.kind(file), name)


class Commands(unittest.TestCase):
    """`make plan`, `make fast` and `make verify-changed`, with checks that only say their names."""

    def setUp(self):
        self.main = runpy.run_path(str(Path(__file__).with_name("__main__.py")))
        self.ran, self.run, self.doctor = [], mock.Mock(folder=mock.MagicMock()), mock.Mock()
        self.doctor.missing.return_value = ["a tool is missing"]
        checks = self.main["checks"]
        for name in ("documents", "core", "django", "bridge", "experiment", "session"):
            patch = mock.patch.object(checks, name, side_effect=lambda *_, name=name, **__: self.ran.append(name))
            patch.start()
            self.addCleanup(patch.stop)
        redirect = contextlib.redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def start(self, command, *files, missing=()):
        self.doctor.configure_mock(**{f"need_{need}.return_value": "nsh is missing" if need in missing else None for need in self.main["checks"].BRIDGE})
        with mock.patch.object(plan, "local", return_value=plan.Plan("test", files)):
            self.main[command](self.run, self.doctor, mock.Mock(full=False, base="test"))
        return self.ran

    def test_a_change_of_the_server_asks_for_no_native_tool(self):
        for command in ("fast", "verify_changed"):
            self.ran.clear()
            self.assertEqual(self.start(command, "django-fieldroom/src/fieldroom/forms.py"), ["documents", "django"])
        self.doctor.missing.assert_not_called()

    def test_a_change_of_the_core_s_tests_asks_for_no_native_tool(self):
        self.assertEqual(self.start("fast", "crates/fieldroom-core/tests/drafts.rs"), ["documents", "core"])
        self.doctor.missing.assert_not_called()

    def test_a_portable_change_asks_for_no_native_tool(self):
        for command in ("fast", "verify_changed"):
            self.ran.clear()
            self.assertEqual(self.start(command, f"{PORTABLE}draft.rs"), ["documents", "core"])
        self.doctor.missing.assert_not_called()
        for need in ("nsh", "linux"):
            getattr(self.doctor, f"need_{need}").assert_not_called()

    def test_fast_says_what_it_leaves(self):
        self.start("fast", "examples/inspections/App.tsx", missing=["nsh"])
        said = " ".join(str(call) for call in self.run.not_here.call_args_list)
        for text in ("nsh is missing", "CI job `linux`", "CI job `macos`", "CI job `android`", "make verify-changed"):
            self.assertIn(text, said)

    def test_what_can_t_be_done_here_is_recorded_and_names_its_job(self):
        self.start("verify_changed", "experiments/platform/App.tsx", "examples/inspections/App.tsx")
        self.assertEqual(self.ran, ["documents", "session", "bridge"])
        said = {call.args[0]: call.args for call in self.run.record.call_args_list}
        self.assertEqual({said[plan.LANES[lane]][1] for lane in ("gates/macos", "gates/android")}, {"untested"})
        for lane in NATIVE:
            _what, status, why = said[plan.LANES[lane]]
            self.assertIn(status, ("blocked", "unsupported"))
            self.assertIn(f"CI job `{lane}`", why)

    def test_the_plan_for_a_program(self):
        done = subprocess.run([sys.executable, ROOT / "tools/local", "plan", "--full", "--json"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(done.stdout)["lanes"], ALL)


if __name__ == "__main__":
    unittest.main()
