#!/usr/bin/env python3
"""
A real OAuth server with made-up people, for the two proofs of ADR 7: django-oauth-toolkit on this machine only.

    python3 -m venv .venv && .venv/bin/pip install -r identity/requirements.txt
    .venv/bin/python identity/service.py 8766

It has no passwords: a page asks which of two people you are, and then whether the app may know. It forgets
everything when it ends. `/seen` tells a test what was asked of it, without tokens. `/last-callback` has the last
address that a browser was sent back to, so a test can send it again. `/issued` has every token it ever gave, so a
test can look for them where none may be. No real service would have the last two.
"""

import atexit
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from socketserver import TCPServer

import django
from django.conf import settings

APP = "org.fieldroom.gates"
PEOPLE = {"ana": "Ana Test", "boris": "Boris Test"}
PAGE = """{% load i18n %}<!doctype html><html lang="en"><meta name="viewport" content="width=device-width">
<title>Test identity service</title><style>body{font:18px sans-serif;margin:2em}button{font:inherit;display:block;margin:1em 0;padding:.6em 1em}</style>
<h1>{{ heading }}</h1><form method="post">{% csrf_token %}{% for field in form %}{% if field.is_hidden %}{{ field }}{% endif %}{% endfor %}
{% for name, value, label in choices %}<button name="{{ name }}" value="{{ value }}">{{ label }}</button>{% endfor %}</form></html>"""

folder = Path(tempfile.mkdtemp(prefix="identity-"))
atexit.register(shutil.rmtree, folder, ignore_errors=True)
settings.configure(
    ALLOWED_HOSTS=["127.0.0.1"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": folder / "db.sqlite3", "OPTIONS": {"timeout": 20}}},
    INSTALLED_APPS=["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "oauth2_provider"],
    LOGIN_URL="/who",
    MIDDLEWARE=[
        f"{__name__}.watch",
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.csrf.CsrfViewMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
    ],
    OAUTH2_PROVIDER={
        "ALLOWED_REDIRECT_URI_SCHEMES": [APP],
        "PKCE_REQUIRED": True,
        "REFRESH_TOKEN_REUSE_PROTECTION": True,
        "ROTATE_REFRESH_TOKEN": True,
        "SCOPES": {"identity": "Your name"},
    },
    ROOT_URLCONF=__name__,
    SECRET_KEY=os.urandom(32).hex(),  # Nothing outlives this process.
    TEMPLATES=[{
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "OPTIONS": {"loaders": [("django.template.loaders.locmem.Loader", {"page.html": PAGE})]},
    }],
    USE_TZ=True,
)
django.setup()

from django.contrib.auth import get_user_model, login, logout  # noqa: E402
from django.http import HttpResponse, JsonResponse  # noqa: E402
from django.shortcuts import redirect, render  # noqa: E402
from django.urls import path  # noqa: E402
from oauth2_provider import views  # noqa: E402
from oauth2_provider.decorators import protected_resource  # noqa: E402

seen, issued, last = [], [], {"callback": ""}


def watch(get_response):
    def middleware(request):
        kind = request.POST.get("grant_type", "") if request.path == "/o/token/" else ""
        answer = get_response(request)
        if request.path not in ("/seen", "/issued", "/last-callback", "/ready", "/favicon.ico"):
            seen.append({"path": request.path, "method": request.method, "grant": kind, "status": answer.status_code})
        if kind and answer.status_code == 200:
            issued.extend(value for key, value in json.loads(answer.content).items() if key.endswith("_token"))
        if (place := answer.headers.get("Location", "")).startswith(f"{APP}:"):
            last["callback"] = place
        return answer

    return middleware


def who(request):
    """Which of the made-up people somebody is. Asked each time, so a test can be two of them in one browser."""
    if request.method == "POST":
        login(request, get_user_model().objects.get(username=request.POST["person"]))
        request.session["fresh"] = True
        return redirect(request.GET["next"])
    return render(request, "page.html", {
        "heading": "Who are you?", "choices": [("person", key, f"I am {name}") for key, name in PEOPLE.items()],
    })


class Authorize(views.AuthorizationView):
    template_name = "page.html"

    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.session.pop("fresh", False):
            logout(request)
            return redirect(request.get_full_path())
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        choices = [("allow", "Authorize", "Allow Fieldroom"), ("refuse", "yes", "Refuse")]
        return super().get_context_data(**kwargs) | {"heading": f"Hello {self.request.user.first_name}", "choices": choices}


@protected_resource(scopes=["identity"])
def whoami(request):
    return JsonResponse({"sub": f"test-{request.resource_owner.username}", "name": request.resource_owner.first_name})


urlpatterns = [
    path("who", who),
    path("o/authorize/", Authorize.as_view()),
    path("o/token/", views.TokenView.as_view()),
    path("o/revoke_token/", views.RevokeTokenView.as_view()),
    path("whoami", whoami),
    path("ready", lambda request: HttpResponse("ready")),
    path("seen", lambda request: JsonResponse(seen, safe=False)),
    path("issued", lambda request: JsonResponse(issued, safe=False)),
    path("last-callback", lambda request: HttpResponse(last["callback"], content_type="text/plain")),
]


def main(port="8766"):
    from django.core.management import call_command
    from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler
    from django.core.wsgi import get_wsgi_application
    from oauth2_provider.models import get_application_model

    call_command("migrate", verbosity=0)
    for key, name in PEOPLE.items():
        get_user_model().objects.create_user(key, first_name=name)
    # A public client, so there's no secret that an app could leak.
    get_application_model().objects.create(
        name="Fieldroom", client_id="fieldroom-gates", client_type="public",
        authorization_grant_type="authorization-code", redirect_uris=f"{APP}:/signed-in",
    )

    class Quiet(WSGIRequestHandler):
        def log_message(self, *args):
            """Addresses have codes in them, so they aren't written down."""

    class Here(ThreadedWSGIServer):
        def server_bind(self):
            """Python would ask for this machine's name. On a Mac that goes out to the local network, takes seconds,
            and brings up a question about it in front of everything."""
            TCPServer.server_bind(self)
            self.server_name, self.server_port = "localhost", self.server_address[1]
            self.setup_environ()

    server = Here(("127.0.0.1", int(port)), Quiet)
    server.daemon_threads = True
    server.set_app(get_wsgi_application())
    print(json.dumps({"port": server.server_port}), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    sys.modules[Path(__file__).stem] = sys.modules["__main__"]
    main(*sys.argv[1:])
