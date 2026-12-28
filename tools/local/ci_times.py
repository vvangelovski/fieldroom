#!/usr/bin/env python3
"""
How long CI took for each pushed revision, from GitHub's own times. It only reads, with `gh`.

    python3 tools/local/ci_times.py [how many runs] [the workflow's event, pull_request by default]

Raw answers and a table for each revision go to .local/ci. A time that GitHub didn't give is missing, never zero.
"""

import json
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from steps import LOCAL

REPOSITORY = "repos/{owner}/{repo}"  # `gh` fills these in from the checkout.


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
    ran = [job for job in jobs.values() if job.get("runner_name") and job["started_at"] and job["completed_at"]]
    waits = [wait for job in ran if (wait := seconds(job["created_at"], job["started_at"])) is not None and wait >= 0]
    ends = [job["completed_at"] for job in ran]
    last = {run["name"]: run["conclusion"] for run in sorted(runs, key=lambda run: run["created_at"])}.values()
    mac = [job for job in jobs.values() if any("macos" in label for label in job.get("labels") or [])]
    never = [job for job in jobs.values() if not job.get("runner_name") and job["conclusion"] == "cancelled"]
    done = all(run["status"] == "completed" for run in runs)
    return {
        "sha": runs[0]["head_sha"][:7], "workflows": sorted({run["name"] for run in runs}), "jobs": len(ran), "finished": done,
        "result": "running" if not done else "failed" if "failure" in last else "cancelled" if "cancelled" in last else "passed",
        "wall": seconds(min(run["created_at"] for run in runs), max(ends)) if ends and done else None,
        "longest_wait": max(waits, default=None), "runner_minutes": sum(seconds(job["started_at"], job["completed_at"]) for job in ran) / 60,
        "macos_jobs": sum(job["conclusion"] != "skipped" for job in mac), "macos_never_started": sum(job in never for job in mac),
        "attempts": max(run["run_attempt"] for run in runs),
    }


def minutes(value):
    return "missing" if value is None else f"{value / 60:.1f}"


def main(limit="100", event="pull_request"):
    folder = LOCAL / "ci"
    folder.mkdir(parents=True, exist_ok=True)
    runs = [run for run in pages(f"actions/runs?event={event}", "workflow_runs", int(limit))]
    with ThreadPoolExecutor(6) as pool:
        for run, jobs in zip(runs, pool.map(lambda run: pages(f"actions/runs/{run['id']}/jobs?filter=all", "jobs"), runs)):
            run["jobs"] = jobs
    (folder / f"{event}.json").write_text(json.dumps(runs))
    revisions = {}
    for run in runs:
        revisions.setdefault(run["head_sha"], []).append(run)
    rows = [summary(some) for some in revisions.values()]
    lines = ["| Revision | Result | Jobs | Wall, min | Longest wait for a runner, min | Runner minutes | macOS jobs | of them never started | Attempts |",
             "|---|---|---|---|---|---|---|---|---|"]
    lines += [f"| {row['sha']} | {row['result']} | {row['jobs']} | {minutes(row['wall'])} | {minutes(row['longest_wait'])} | {row['runner_minutes']:.0f} "
              f"| {row['macos_jobs']} | {row['macos_never_started']} | {row['attempts']} |" for row in rows]
    whole = [row for row in rows if row["finished"] and row["result"] != "cancelled" and row["wall"] is not None]
    if whole:
        walls = [row["wall"] / 60 for row in whole]
        lines += ["", f"{len(rows)} revisions, {len(whole)} of them ran to an end. Wall time of those: median {statistics.median(walls):.1f} min, "
                      f"{min(walls):.1f} to {max(walls):.1f}. Without a macOS job: {sum(not row['macos_jobs'] for row in whole)} of {len(whole)}."]
    (folder / f"{event}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(*sys.argv[1:])
