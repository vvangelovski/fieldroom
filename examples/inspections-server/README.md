# Inspections, the Django side

An ordinary Django project: a dispatcher assigns work orders in the admin, and technicians inspect them.
[`jobs/fieldroom.py`](jobs/fieldroom.py) says what a native app gets. The data is synthetic, and the settings are only for development.

It doesn't serve anything to an app yet, and [the app](../inspections) doesn't know it. What works is the admin:

```sh
uv venv && uv pip install -e ../../django-fieldroom
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver
```
