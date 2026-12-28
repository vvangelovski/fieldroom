"""The HTTP side. It finds out who asks, and turns what the other modules say into JSON."""

from functools import wraps

from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied, RequestDataTooBig
from django.http import HttpResponseNotAllowed, JsonResponse
from django.urls import path
from django.views.decorators.csrf import csrf_exempt

from .attachments import store_attachment
from .commands import find_receipt, run_command
from .manifest import build_manifest
from .protocol import ProtocolError, not_found, parse_command
from .snapshots import build_snapshot


def get_urls(site):
    return [
        path("v1/manifest", _endpoint(site, "GET", manifest), name="manifest"),
        path("v1/resources/<str:key>", _endpoint(site, "GET", snapshot), name="snapshot"),
        path(
            "v1/resources/<str:key>/<path:record_id>/actions/<str:action_key>",
            _endpoint(site, "POST", command),
            name="command",
        ),
        path("v1/resources/<str:key>/attachments/<str:digest>", _endpoint(site, "PUT", attachment), name="attachment"),
        path("v1/commands/<uuid:command_id>", _endpoint(site, "GET", receipt), name="receipt"),
    ]


def manifest(site, request):
    return build_manifest(site, request)


def snapshot(site, request, key):
    return build_snapshot(site, find_resource(site, key), request)


def find_resource(site, key):
    if resource := site.get_resource(key):
        return resource
    raise not_found()


def command(site, request, key, record_id, action_key):
    resource = find_resource(site, key)
    action = next((one for one in resource.get_actions() if one.key == action_key), None)
    if action is None:
        raise not_found()
    # A form on another website can't send this type, should a project go by a cookie after all.
    if request.content_type != "application/json":
        raise ProtocolError("malformed_request", "The Content-Type has to be application/json.")
    return run_command(site, resource, action, record_id, parse_command(request.body), request).describe()


def attachment(site, request, key, digest):
    return store_attachment(site, find_resource(site, key), digest, request)


def receipt(site, request, command_id):
    if found := find_receipt(site, command_id, request):
        return found.describe()
    raise not_found()


def _endpoint(site, method, view):
    @wraps(view)
    def answer(request, **kwargs):
        if request.method != method:
            return HttpResponseNotAllowed([method])
        try:
            user = site.authenticate(request)
            if user is None or not user.is_authenticated or not user.is_active:
                raise ProtocolError("not_signed_in", "Sign in first.")
            request.user = user
            response = JsonResponse(view(site, request, **kwargs))
        except ProtocolError as error:
            response = _refusal(error)
        except PermissionDenied:
            response = _refusal(ProtocolError("not_allowed", "You can't do this."))
        except RequestDataTooBig:
            response = _refusal(ProtocolError("request_too_large", "The request is too large."))
        # These are somebody's records. The app decides what it keeps.
        response["Cache-Control"] = "private, no-store"
        return response

    # site.authenticate() says why there's no CSRF token. A project's LoginRequiredMiddleware would send an app
    # to a login page.
    return csrf_exempt(login_not_required(answer))


def _refusal(error):
    response = JsonResponse(error.body, status=error.status)
    if error.status == 401:
        response["WWW-Authenticate"] = "Bearer"
    return response
