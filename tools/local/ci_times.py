#!/usr/bin/env python3
"""
How long CI took for each pushed revision, and which of them waited for a Mac and why. It only reads, with `gh` and `git`.

    python3 tools/local/ci_times.py [how many runs] [the workflow's event, pull_request by default] [only since this time, 2026-12-28T20:00:00Z]

What happened comes from GitHub's own times. What today's planner would choose for the same files is a replay, and in
columns of its own. Raw answers and the tables go to .local/ci. A time that GitHub didn't give is missing, never zero.

No check uses this file, and tools/local/test_plan.py makes sure of that. So a change of it needs no app.
"""

import json
import re
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import plan
from steps import LOCAL, ROOT, git

REPOSITORY = "repos/{owner}/{repo}"  # `gh` fills these in from the checkout.
MAC = [lane for lane in plan.LANES if lane.endswith("macos")]
QUICK = ("documents", "core", "django", "cores", "session")  # Their jobs take a minute, whatever workflow they were in.
OWN = ("plan", "result")  # They check nothing themselves.

# What kind of change asked for a Mac. The first that fits.
KINDS = [
    (r"\.github/|Makefile$|tools/", "how things are checked"),
    (r"Cargo\.|.*/Cargo\.|.*nsh\.lock$|scripts/", "build inputs"),
    (r"crates/fieldroom-core/src/portable/", "portable Rust"),
    (r"crates/fieldroom-core/", "persistence"),
    (r"experiments/platform/", "sign-in and secrets"),
    (r"crates/fieldroom-nsh/|.*/tests/(device|installed|Nodes)", "platform bridge or driver"),
    (r"examples/inspections/|experiments/renderers/", "screens and scenarios"),
]


def ask(path):
    return json.loads(subprocess.run(["gh", "api", f"{REPOSITORY}/{path}"], capture_output=True, text=True, check=True).stdout)


def pages(path, key, limit=1000):
    found, page = [], 1
    while len(found) < limit:
        some = ask(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")[key]
        found += some
        if len(some) < 100:
            break
        page += 1
    return found[:limit]


def seconds(start, end):
    if not start or not end:
        return None
    first, last = (datetime.fromisoformat(text.replace("Z", "+00:00")) for text in (start, end))
    return (last - first).total_seconds()


def summary(runs):
    """One revision, from its runs, each with its `jobs`. A second attempt lists the jobs it didn't repeat again, and they count once."""
    jobs = {}
    for run in runs:
        for job in sorted(run["jobs"], key=lambda job: job["run_attempt"]):
            jobs.setdefault((run["id"], job["name"], job["started_at"] if job.get("runner_name") else job["run_attempt"]), job)
    done = [job for job in jobs.values() if ran(job)]
    queued = [wait for job in done if (wait := seconds(job["created_at"], job["started_at"])) is not None and wait >= 0]
    ends = [job["completed_at"] for job in done]
    last = {run["name"]: run["conclusion"] for run in sorted(runs, key=lambda run: run["created_at"])}.values()
    mac = [job for job in jobs.values() if is_mac(job)]
    never = [job for job in jobs.values() if not job.get("runner_name") and job["conclusion"] == "cancelled"]
    ended = all(run["status"] == "completed" for run in runs)
    return {
        "sha": runs[0]["head_sha"][:7], "workflows": sorted({run["name"] for run in runs}), "jobs": len(done), "finished": ended,
        "result": "running" if not ended else "failed" if "failure" in last else "cancelled" if "cancelled" in last else "passed",
        "wall": seconds(min(run["created_at"] for run in runs), max(ends)) if ends and ended else None,
        "longest_wait": max(queued, default=None), "runner_minutes": sum(seconds(job["started_at"], job["completed_at"]) for job in done) / 60,
        "macos_jobs": sum(job["conclusion"] != "skipped" for job in mac), "macos_never_started": sum(job in never for job in mac),
        # GitHub gives up after 15 minutes. The others were ended before by a newer push.
        "macos_given_up": sum(job in never and (seconds(job["created_at"], job["completed_at"]) or 0) > 14 * 60 for job in mac),
        "attempts": max(run["run_attempt"] for run in runs),
    }


def waits(runs):
    """
    When a revision was told something, in seconds after its first run began: the first failure or the end of the quick checks,
    and the end of all of them. The last only counts if each job really gave an answer.
    """
    last = {}
    for run in sorted(runs, key=lambda run: run["created_at"]):
        for job in sorted(run["jobs"], key=lambda job: (job["run_attempt"], job["completed_at"] or "")):
            if job["name"] not in OWN:
                last[run["name"], job["name"]] = job
    jobs = [job for job in last.values() if job["conclusion"] != "skipped"]
    began = min(run["created_at"] for run in runs)
    every = [job for run in runs for job in run["jobs"]]
    failures = [job["completed_at"] for job in every if job["conclusion"] == "failure" and job["name"] not in OWN]
    quick = [job for job in jobs if job["name"].split(" / ")[-1] in QUICK]
    told = failures + ([max(job["completed_at"] for job in quick)] if quick and all(job["conclusion"] == "success" for job in quick) else [])
    answered = jobs and all(job["conclusion"] in ("success", "failure") for job in jobs)
    end = max(jobs, key=lambda job: job["completed_at"]) if answered else None
    others = [job["completed_at"] for job in jobs if not is_mac(job)]
    return {
        "first_word": seconds(began, min(told)) if told else None,
        "all_done": seconds(began, end["completed_at"]) if end else None,
        "without_macs": seconds(began, max(others)) if answered and others else None,
        "last_job": end["name"] if end else None, "last_was_a_mac": bool(end) and is_mac(end),
        "mac_minutes": sum(seconds(job["started_at"], job["completed_at"]) for job in {job["id"]: job for job in every}.values()
                           if is_mac(job) and ran(job)) / 60,
    }


def is_mac(job):
    return any("macos" in label for label in job.get("labels") or [])


def ran(job):
    return bool(job.get("runner_name") and job["started_at"] and job["completed_at"])


def kind(file):
    return next((name for pattern, name in KINDS if re.match(pattern, file)), "a path that no route knows")


def replay(files):
    """What today's planner says about the files of a revision: its Mac jobs, and for each kind of change the files that ask for one."""
    chosen, why = plan.Plan("replay", files), {}
    for file in files:
        if set(MAC) & set(plan.route(file)[0]):
            why.setdefault(kind(file), []).append(file)
    return {"mac": [lane for lane in MAC if lane in chosen.lanes], "native": bool(set(plan.APPS + plan.GATES) & set(chosen.lanes)), "why": why}


def changed(run, pulls):
    """The files of a revision, against where its pull request left main: the base, and the files or why they aren't known."""
    fits = [pull for pull in pulls if pull["head"]["ref"] == run["head_branch"] and run["created_at"] <= (pull["closed_at"] or "9")]
    try:
        pull = min(fits, key=lambda pull: pull["closed_at"] or "9")
        for sha in (pull["base"]["sha"], run["head_sha"]):
            try:
                git("cat-file", "-e", f"{sha}^{{commit}}")
            except subprocess.CalledProcessError:
                git("fetch", "-q", "origin", sha)
        base = plan.left_at(pull["base"]["sha"], run["head_sha"], ROOT)
        return base[:7], sorted(plan.differ(base, run["head_sha"], root=ROOT))
    except Exception as error:  # noqa: BLE001
        return None, plan.explain(error)


def minutes(value):
    return "missing" if value is None else f"{value / 60:.1f}"


def short(files):
    return f"`{files[0]}`" + (f" and {len(files) - 1} more" if len(files) > 1 else "")


def report(rows):
    """Two tables, one for each kind of evidence, and what they come to. Nothing that failed is left out without being counted."""
    lines = ["## What happened", "",
             "| Revision | Result | First word, min | All done, min | Without the Macs, min | Last job | Mac minutes | Mac jobs | never started | of them given up by GitHub | Runner minutes | Longest wait, min |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in rows:
        lines.append(f"| {row['sha']} | {row['result']} | {minutes(row['first_word'])} | {minutes(row['all_done'])} | {minutes(row['without_macs'])} "
                     f"| {row['last_job'] or 'missing'} | {row['mac_minutes']:.0f} | {row['macos_jobs']} | {row['macos_never_started']} | {row['macos_given_up']} "
                     f"| {row['runner_minutes']:.0f} | {minutes(row['longest_wait'])} |")
    lines += ["", "## Replay: what today's planner chooses for the same files", "", "| Revision | Base | Files | Mac jobs | Why |", "|---|---|---|---|---|"]
    for row in rows:
        why = "; ".join(f"{name}: {short(files)}" for name, files in row["why"].items())
        lines.append(f"| {row['sha']} | {row['base'] or 'missing'} | {len(row['files']) if row['base'] else 'missing'} | "
                     f"{', '.join(row['mac']) or 'none'} | {why or (row['files'] if not row['base'] else '')} |")
    whole = [row for row in rows if row["all_done"] is not None]
    walls = [row["wall"] for row in rows if row["finished"] and row["result"] != "cancelled" and row["wall"] is not None]
    known = [row for row in rows if row["base"]]
    lines += ["", "## Together", "", f"- {len(rows)} revisions. In {len(whole)}, each job gave an answer."]
    if walls:
        lines.append(f"- {len(walls)} ran to an end, passed or failed. Push to the last job that had a runner: median {statistics.median(walls) / 60:.1f} min, "
                     f"{min(walls) / 60:.1f} to {max(walls) / 60:.1f}. Observed.")
    if whole:
        times = [row["all_done"] for row in whole]
        lines.append(f"- Push to the last answer, where each job gave one: median {statistics.median(times) / 60:.1f} min, {min(times) / 60:.1f} to {max(times) / 60:.1f}. "
                     f"A Mac was last in {sum(row['last_was_a_mac'] for row in whole)}. Observed.")
    if first := [row["first_word"] for row in rows if row["first_word"] is not None]:
        lines.append(f"- First word, a failure or the end of the quick checks: median {statistics.median(first) / 60:.1f} min of {len(first)}. Observed.")
    asked = [row for row in rows if row["finished"] and row["macos_jobs"]]
    lines.append(f"- Mac jobs: {sum(row['macos_jobs'] for row in rows)}, of which {sum(row['macos_never_started'] for row in rows)} never started, "
                 f"{sum(row['macos_given_up'] for row in rows)} because GitHub gave up. {len(asked)} ended revisions had one, and "
                 f"{sum(row['finished'] and not row['macos_jobs'] for row in rows)} had none. Observed.")
    lines.append(f"- Without a Mac job: {sum(not row['mac'] for row in known)} of {len(known)}. Without any native job: {sum(not row['native'] for row in known)}. Replayed.")
    ordinary = [row for row in known if "how things are checked" not in row["why"]]
    lines.append(f"- Of those that didn't change how things are checked: {sum(not row['mac'] for row in ordinary)} of {len(ordinary)} without a Mac job. Replayed.")
    causes = {}
    for row in known:
        if row["mac"]:
            causes.setdefault(" + ".join(sorted(row["why"])), []).append(row["sha"])
    lines += ["", "| What asked for a Mac, together | Revisions |", "|---|---|"]
    lines += [f"| {cause} | {len(shas)}: {', '.join(shas)} |" for cause, shas in sorted(causes.items(), key=lambda item: -len(item[1]))]
    return lines


def main(limit="100", event="pull_request", since=""):
    folder = LOCAL / "ci"
    folder.mkdir(parents=True, exist_ok=True)
    runs = [run for run in pages(f"actions/runs?event={event}", "workflow_runs", int(limit)) if run["created_at"] >= since]
    with ThreadPoolExecutor(6) as pool:
        for run, jobs in zip(runs, pool.map(lambda run: pages(f"actions/runs/{run['id']}/jobs?filter=all", "jobs"), runs)):
            run["jobs"] = jobs
    pulls = ask("pulls?state=all&per_page=100") if event == "pull_request" else []
    (folder / f"{event}.json").write_text(json.dumps(runs))
    revisions = {}
    for run in runs:
        revisions.setdefault(run["head_sha"], []).append(run)
    rows = []
    for some in revisions.values():
        base, files = changed(some[0], pulls)
        found = replay(files) if base else {"mac": [], "native": False, "why": {}}
        rows.append(summary(some) | waits(some) | found | {"base": base, "files": files})
    lines = report(rows)
    (folder / f"{event}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(*sys.argv[1:])
