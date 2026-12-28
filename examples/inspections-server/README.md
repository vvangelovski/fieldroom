# Inspections, the Django side

An ordinary Django project: a dispatcher assigns work orders in the admin, and technicians inspect them.
[`jobs/fieldroom.py`](jobs/fieldroom.py) says what a native app gets. The data is synthetic, and the settings are only for development.

It serves the jobs of two technicians, Ana and Boris. [The app](../inspections) doesn't know it yet.

```sh
uv venv && uv pip install -e ../../django-fieldroom
.venv/bin/python manage.py migrate
.venv/bin/python manage.py demo               # made-up work orders for ana and boris
.venv/bin/python manage.py createsuperuser    # for the admin, on /admin/
.venv/bin/python manage.py runserver

curl -H "Authorization: Bearer development-ana" http://localhost:8000/fieldroom/v1/manifest
curl -H "Authorization: Bearer development-ana" http://localhost:8000/fieldroom/v1/resources/jobs
```
