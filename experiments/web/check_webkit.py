"""Uses the packaged web app in WebKitGTK against the real Django example: check_webkit.py SITE PYTHON [SECONDS] [PICTURES]

WebKitGTK shares its engine with Safari, and little of what is around that engine. So this isn't a test of Safari or an iPad.

PYTHON is one with django-fieldroom, and SECONDS how long the app stays open without a server. It needs `xvfb`, `xdotool`,
`gir1.2-webkit-6.0`, `python3-gi` and the system's own Python: run it in `xvfb-run -a -s "-screen 0 420x900x24"`.
Mouse and keys go through the X server. Only finding a control, and scrolling to it, is done by a script in the page.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent.resolve()
PORT = int(os.environ.get("PORT", "8766"))
FIND = """
const shown = (e) => e.getClientRects().length && getComputedStyle(e).visibility !== "hidden";
const name = (e) => e.getAttribute("aria-label") ?? e.innerText.trim();
const all = [...document.querySelectorAll(role === "textbox" ? "textarea" : `[role="${role}"], ${role}`)];
const found = all.find((e) => shown(e) && (role === "textbox" || name(e).startsWith(label)));
"""


class Browser:
    """One start of the browser, in a process of its own, so that it can be killed with all that belongs to it."""

    def __init__(self, folder, **env):
        self.process = subprocess.Popen(
            [sys.executable, __file__, "--browser", str(folder)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            start_new_session=True,
            env={**os.environ, "GDK_BACKEND": "x11", **env},
        )

    def ask(self, **question):
        self.process.stdin.write(json.dumps(question) + "\n")
        self.process.stdin.flush()
        while line := self.process.stdout.readline():
            if line.startswith("answer:"):
                answer = json.loads(line.removeprefix("answer:"))
                if "error" in answer:
                    raise RuntimeError(answer["error"])
                return answer["value"]
        raise RuntimeError("the browser is gone")

    def run(self, script, **arguments):
        lines = "".join(f"const {key} = {json.dumps(value)};\n" for key, value in arguments.items())
        return self.ask(script=lines + script)

    def until(self, what, script, **arguments):
        end = time.monotonic() + 20
        while time.monotonic() < end:
            if value := self.run(script, **arguments):
                return value
            time.sleep(0.1)
        text = self.run("return document.body.innerText.slice(0, 1500)")
        raise AssertionError(f"waited in vain for {what}. The page says:\n{text}")

    def sees(self, text):
        self.until(text, "return document.body.innerText.includes(text)", text=text)

    def gone(self, label):
        self.until(f"{label} to go", FIND + "return !found", role="button", label=label)

    def press(self, label, role="button"):
        self.until(label, FIND + "found?.scrollIntoView({block: 'center'}); return !!found", role=role, label=label)
        time.sleep(0.4)
        x, y = self.run(
            FIND + "const r = found.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]",
            role=role,
            label=label,
        )
        subprocess.run(["xdotool", "mousemove", str(int(x)), str(int(y)), "click", "1"], check=True)
        time.sleep(0.3)

    def notes(self):
        return self.run("return document.querySelector('textarea').value")

    def fill_in(self, asset, notes):
        self.press(asset)
        self.sees("Not started")
        self.press("Needs repair", "radio")
        self.press("Notes", "textbox")
        subprocess.run(["xdotool", "type", "--delay", "40", notes], check=True)
        self.until("the notes", "return document.querySelector('textarea').value === notes", notes=notes)
        self.sees("Saved on device")

    def kill(self):
        # Every process of this browser at once, so nothing gets a chance to write.
        os.killpg(self.process.pid, signal.SIGKILL)
        self.process.wait()


def browser(folder):
    """What runs in that process: shows the page, and answers questions on standard input."""
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("WebKit", "6.0")
    from gi.repository import GLib, Gtk, WebKit

    Gtk.init()
    session = WebKit.NetworkSession.new(f"{folder}/data", f"{folder}/cache")
    view = WebKit.WebView(network_session=session)
    view.get_settings().set_enable_write_console_messages_to_stdout(True)

    def choose(view, request):
        request.select_files([f"{folder}/belt.jpg"])
        return True

    view.connect("run-file-chooser", choose)
    window = Gtk.Window(child=view, decorated=False, default_width=420, default_height=900)
    window.present()
    view.load_uri(f"http://localhost:{PORT}/")

    def reply(value):
        print("answer:" + json.dumps(value), flush=True)

    def ran(view, result):
        try:
            text = view.call_async_javascript_function_finish(result).to_json(0)
            reply({"value": json.loads(text) if text else None})
        except GLib.Error as error:
            reply({"error": error.message})

    def pictured(view, result, name):
        view.get_snapshot_finish(result).save_to_png(name)
        reply({"value": True})

    def question(channel, condition):
        line = sys.stdin.readline()
        if not line:
            loop.quit()
            return False
        asked = json.loads(line)
        if "picture" in asked:
            region, options = WebKit.SnapshotRegion.VISIBLE, WebKit.SnapshotOptions.NONE
            view.get_snapshot(region, options, None, pictured, asked["picture"])
        else:
            view.call_async_javascript_function(asked["script"], -1, None, None, None, None, ran)
        return True

    loop = GLib.MainLoop()
    GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, question)
    loop.run()


def main(site, python, seconds="5", pictures=""):
    folder = Path(tempfile.mkdtemp(prefix="fieldroom-webkit-"))
    environment = {
        **os.environ,
        "PYTHONPATH": f"{HERE / 'server'}:{HERE.parents[1] / 'examples/inspections-server'}",
        "DJANGO_SETTINGS_MODULE": "web_settings",
        "FIELDROOM_WEB_SITE": str(Path(site).resolve()),
        "FIELDROOM_WEB_DB": str(folder / "db.sqlite3"),
        "FIELDROOM_WEB_MEDIA": str(folder / "media"),
    }

    def django(*arguments):
        command = [python, "-m", "django", *arguments]
        return subprocess.run(command, env=environment, check=True, capture_output=True, text=True).stdout

    def shell(code):
        out = django("shell", "-c", f"import json\nfrom jobs.models import *\n{code}")
        return json.loads(out.strip().splitlines()[-1])

    def inspections():
        return shell(
            "rows = Inspection.objects.order_by('pk').values_list('work_order__asset_label', 'result', 'notes')\n"
            "print(json.dumps(list(rows)))"
        )

    def start_server():
        command = [python, "-m", "django", "runserver", "--noreload", str(PORT)]
        quiet = subprocess.DEVNULL
        server = subprocess.Popen(command, env=environment, stdout=quiet, stderr=quiet)
        for _ in range(100):
            try:
                socket.create_connection(("localhost", PORT), 1).close()
                return server
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("Django didn't start")

    def step(text):
        print(f"ok  {text}", flush=True)

    def picture(name):
        if pictures:
            Path(pictures).mkdir(parents=True, exist_ok=True)
            app.ask(picture=f"{pictures}/{name}.png")

    make = "from PIL import Image; import sys; Image.effect_noise((4032, 3024), 60).convert('RGB').save(sys.argv[1])"
    pillow = ["uv", "run", "--no-project", "--with", "pillow", "python", "-c", make, str(folder / "belt.jpg")]
    subprocess.run(pillow, check=True, capture_output=True)
    django("migrate", "-v0")
    django("demo")
    server = start_server()
    app = Browser(folder)
    try:
        app.sees("Pump 3")
        app.run("await navigator.serviceWorker.ready; return true")
        # WebKit writes the worker down a moment after it says that it's ready. Killed at once, it often forgot it.
        time.sleep(2)
        step("the jobs of ana came from Django")
        app.kill()
        server.terminate()
        server.wait()

        app = Browser(folder)
        app.sees("Pump 3")
        step("the app starts again with the server gone")
        app.fill_in("Pump 3", "Replace belt")
        app.press("Add photo")
        app.sees("Photos on this device: 1")
        app.press("Send inspection")
        app.sees("1 not sent yet")
        app.press("Pump 3")
        app.fill_in("Boiler 1", "Valve leaks")
        app.press("Send inspection")
        app.sees("2 not sent yet")
        app.press("Boiler 1")
        app.fill_in("Lift, north side", "Only a draft")
        picture("webkit-waiting")
        step("two inspections, a photo and a draft are kept")

        time.sleep(float(seconds))
        app.press("Sync now")
        app.sees("2 not sent yet")
        step(f"after {seconds} seconds open without a server, all of it is still there")
        app.kill()
        ahead = {"LD_PRELOAD": "/usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1", "FAKETIME": "+8h"}
        app = Browser(folder, **ahead)
        app.sees("2 not sent yet")
        hours = (app.run("return Date.now()") / 1000 - time.time()) / 3600
        assert 7.9 < hours < 8.1, hours
        app.press("Lift, north side")
        app.sees("Saved on device")
        assert app.notes() == "Only a draft", app.notes()
        app.press("Lift, north side")
        app.press("Pump 3")
        app.sees("Photos on this device: 1")
        step("killed, and started without a server with a clock 8 hours ahead: all of it is still there")
        app.kill()

        shell(
            "from jobs.services import reassign\nj = WorkOrder.objects.get(asset_label='Boiler 1')\n"
            "reassign(job=j, technician=j.technician)\nprint(1)"
        )
        server = start_server()
        app = Browser(folder)
        app.sees("Boiler 1 (refused)")
        app.sees("Nothing waits to be sent")
        app.gone("Pump 3")
        assert inspections() == [["Pump 3", "repair", "Replace belt"]], inspections()
        sizes = shell("print(json.dumps([one.file.size for one in InspectionPhoto.objects.all()]))")
        assert len(sizes) == 1 and sizes[0] > 100_000, sizes
        step(f"with the server back, one was accepted with its photo ({sizes[0] / 1e6:.1f} MB), without a press")
        app.press("Boiler 1")
        app.sees("stale_revision")
        assert app.notes() == "Valve leaks", app.notes()
        picture("webkit-conflict")
        step("the job that changed meanwhile was refused, and the answers are still there")
        app.press("Send inspection")
        app.gone("Boiler 1")
        assert inspections()[1:] == [["Boiler 1", "repair", "Valve leaks"]], inspections()
        step("sent again by the person, it was accepted")
    except BaseException:
        app.ask(picture="/tmp/fieldroom-webkit-failed.png")
        raise
    finally:
        if app.process.poll() is None:
            app.kill()
        server.terminate()


if __name__ == "__main__":
    browser(sys.argv[2]) if sys.argv[1] == "--browser" else main(*sys.argv[1:])
