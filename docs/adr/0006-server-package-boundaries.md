# 6. The HTTP API stays in the Django package

Proposed, 28 December 2026. Django 5.2 as the oldest version is decided. The first code of milestone 1 has to confirm the
rest.

## Decision

- The native HTTP API lives in `django-fieldroom`, as the design decided. It's versioned in its path and only calls the
  project's own services, so it can be moved out when a second client exists.
- `django-fieldroom` depends on Django only. Adapters import Backroom, Frontroom or Wagtail inside their own modules.
- Django 5.2 and later, on the Python versions Django supports.
- Until Frontroom is on PyPI there's a `backroom` extra and no `frontroom` extra.
- Fieldroom brings no login. A project names the authentication it already has.

## Why

- Backroom supports Django 2.2 and Python 3.8. Fieldroom is new and has nobody to keep on an old Django. 5.2 is also
  what Frontroom needs.
- PyPI had no `frontroom` on 28 December 2026. An extra that names it couldn't be installed. It also requires Wagtail, which
  a project that only wants Frontroom's forms should know before it asks for the extra.
- "No mandatory dependencies" and "tokens for native clients" exclude each other unless the project supplies the
  second. Django has no OAuth server of its own.

## Consequences

The quickstart has to show one working way to sign in, with `django-oauth-toolkit` as the likely candidate, and say
that it's an example.
