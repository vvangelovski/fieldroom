"""Makes a site that `nsh package --target web` wrote start without a connection: add_offline.py SITE

NSH 0.11.1 has no part for that, and its page can't get one from outside alone. It runs the app in a hidden `about:blank`
frame. In Chromium no service worker answers that frame's requests, so without a server its scripts are missing. This gives
the frame an address of its own, which means changing one line of NSH's published script.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

site = Path(sys.argv[1])

[runtime] = site.glob("browser.*/runtime.js")
before = re.compile(r"(\(document\.body\?\?document\.documentElement\)\.append\((\w+)\);)let (\w+)=\2\.contentWindow")
script, changes = before.subn(
    r'\2.src="./realm.html";let framed=new Promise(done=>\2.addEventListener("load",done,{once:!0}));'
    r"\1await framed;let \3=\2.contentWindow",
    runtime.read_text(),
)
if changes != 1 and "realm.html" not in script:
    sys.exit("This NSH makes its frame in another way. Look at runtime.js again.")
runtime.write_text(script)
for old in (".br", ".gz"):
    runtime.with_name(runtime.name + old).unlink(missing_ok=True)
# about:blank takes the policy of the page, and a page of its own doesn't.
policy = "\n".join(re.findall(r"<meta http-equiv=[^>]*>", (site / "index.html").read_text()))
(site / "realm.html").write_text(f"<!doctype html>\n{policy}\n<title>App</title>\n")

files = sorted(
    path.relative_to(site).as_posix()
    for path in site.rglob("*")
    if path.is_file() and path.suffix not in {".br", ".gz", ".map"} and path.name not in {"sw.js", "index.html"}
)
digest = hashlib.sha256()
for name in ["index.html", *files]:
    digest.update(name.encode() + (site / name).read_bytes())
worker = (Path(__file__).parent / "app/sw.js").read_text()
worker = worker.replace("__VERSION__", digest.hexdigest()[:16]).replace("__FILES__", json.dumps(["./", *files]))
(site / "sw.js").write_text(worker)
total = sum((site / name).stat().st_size for name in ["index.html", *files])
print(f"{len(files) + 1} files, {total / 1e6:.1f} MB, kept for starting offline")
