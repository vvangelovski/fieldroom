"""The example's addresses, and the packaged web app on the same origin. Only for development."""

import os

from django.urls import path
from django.views.static import serve
from project.urls import urlpatterns as project_urls

SITE = os.environ["FIELDROOM_WEB_SITE"]


def page(request, name="index.html"):
    response = serve(request, name, document_root=SITE)
    response["Cache-Control"] = "no-cache"
    return response


urlpatterns = [*project_urls, path("", page), path("<path:name>", page)]
