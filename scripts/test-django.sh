#!/bin/sh
# Tests django-fieldroom, with the oldest Python and Django by default. For others:
#
#     scripts/test-django.sh 3.14 6.1
#
# SQLite by default. FIELDROOM_DB=postgresql uses the server that PGHOST, PGUSER and PGPASSWORD name.
set -eu
python=${1:-3.10}
django=${2:-5.2}
[ $# -lt 2 ] || shift 2
cd "$(dirname "$0")/../django-fieldroom"
# Isolated, so that neither the project nor its tests can use something that isn't declared.
exec uv run --no-project --isolated --python "$python" --with-editable . --with "django==$django.*" --with "psycopg[binary]>=3.2" \
    python -W error::DeprecationWarning -m django test --settings=tests.settings "$@"
