#!/bin/sh
# Serves the web check on this machine, for a tablet or phone that reaches it through Tailscale:
#
#     experiments/web/serve.sh my-mac.my-tailnet.ts.net
#
# Without a name, only this machine can use it. It has made-up data, and lets anybody in who reaches it.
set -eu
cd "$(dirname "$0")/../.."
folder=.local/web-check
export FIELDROOM_WEB_HOST="${1:-}" FIELDROOM_WEB_SITE="$PWD/$folder/site/Fieldroom Web Check" FIELDROOM_WEB_DB="$PWD/$folder/db.sqlite3"
export FIELDROOM_WEB_MEDIA="$PWD/$folder/media"
export PYTHONPATH="$PWD/experiments/web/server:$PWD/examples/inspections-server" DJANGO_SETTINGS_MODULE=web_settings
mkdir -p "$folder"
[ -x .nsh-dist/nsh/bin/nsh ] || scripts/install-nsh.sh
[ -d "$folder/venv" ] || uv venv -q "$folder/venv"
uv pip install -q --python "$folder/venv" -e django-fieldroom
.nsh-dist/nsh/bin/nsh package experiments/web/app --target web -o "$folder/site"
"$folder/venv/bin/python" experiments/web/add_offline.py "$FIELDROOM_WEB_SITE"
"$folder/venv/bin/python" -m django migrate -v0
"$folder/venv/bin/python" -m django demo
exec "$folder/venv/bin/python" -m django runserver --noreload 8765
