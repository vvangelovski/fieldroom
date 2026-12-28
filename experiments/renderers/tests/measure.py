"""Startup, memory and saves of an installed app. Raw samples, and a summary of them."""

import statistics
import time

from scenarios import begin, fill


def summary(samples, digits=1):
    ordered = sorted(samples)
    return {
        "n": len(ordered), "median": round(statistics.median(ordered), digits),
        "min": round(ordered[0], digits), "max": round(ordered[-1], digits),
    }


def run(app, server):
    raw = {"memory_metric": app.memory_metric, "installed_bytes": app.installed_size()}
    begin(app, server)
    fill(app)

    # From the call that launches it until it told the server that the restored form was in a frame.
    launches = []
    for _ in range(11):
        app.kill()
        time.sleep(1)
        with server.lock:
            server.log.clear()
        started = time.monotonic()
        app.start()
        ready = server.wait(lambda entry: entry.get("name") == "ready")
        if ready is None:
            raise AssertionError("the app never said that it was ready")
        launches.append((ready["at"] - started) * 1000)
    raw["launch_ms"] = launches

    time.sleep(5)
    raw["memory_idle"] = app.memory()
    app.tap("Test tools")
    app.tap("Time 100 saves")
    saves = server.wait(lambda entry: entry.get("name") == "saves", 300)["data"]
    raw["saves"] = saves
    time.sleep(1)
    raw["memory_after_saves"] = app.memory()
    app.tap("Open and close 100 times")
    if server.wait(lambda entry: entry.get("name") == "cycles", 300) is None:
        raise AssertionError("the cycles never ended")
    time.sleep(5)
    raw["memory_after_cycles"] = app.memory()

    def latency(name):
        samples = [value / 1000 for value in saves[name]]
        return summary(samples, 2) | {"p95": round(statistics.quantiles(samples, n=20)[-1], 2)}

    megabytes = 1024 * 1024
    raw["summary"] = {
        "first_launch_ms": round(launches[0]), "launch_ms": summary(launches[1:], 0),
        "stored_ms": latency("stored_us"), "shown_ms": latency("shown_us"), "last_kept": saves["last_kept"],
        "memory_mb": {
            when: round(raw[f"memory_{when}"] / megabytes, 1) for when in ("idle", "after_saves", "after_cycles")},
        "installed_mb": round(raw["installed_bytes"] / megabytes, 1),
    }
    return raw
