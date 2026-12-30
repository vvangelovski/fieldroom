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

# For job 1 at revision 1, replace INCARNATION with its UUID from that snapshot.
# Send the identical command twice to repeat the receipt.
curl -H "Authorization: Bearer development-ana" -H "Content-Type: application/json" \
  -d '{"command_id": "74f54bc7-a280-4f97-9da7-63d7d51908a8", "incarnation": "INCARNATION", "base_revision": "1", "action_version": 1, "answers": {"result": "pass"}}' \
  http://localhost:8000/fieldroom/v1/resources/jobs/1/actions/inspect

# A photo for job 2. Its command names the digest: "answers": {"result": "pass", "photos": ["<digest>"]}
curl -H "Authorization: Bearer development-ana" -T photo.jpg \
  "http://localhost:8000/fieldroom/v1/resources/jobs/attachments/$(sha256sum < photo.jpg | cut -d ' ' -f 1)"
```

The photos are in the admin, with their inspection. They're stored in `media`, which has no address of its own.

Before upgrading an existing deployment, follow [incarnation rollout and recovery](../../django-fieldroom/README.md#incarnation-rollout-and-recovery).
