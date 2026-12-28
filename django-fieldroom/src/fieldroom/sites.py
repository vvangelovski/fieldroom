"""The registry, in the manner of the admin's."""

from weakref import WeakSet

from django.conf import settings
from django.utils.functional import LazyObject
from django.utils.module_loading import import_string

all_sites = WeakSet()


class AlreadyRegistered(Exception):
    """Two resources have the same key."""


class FieldroomSite:
    """What one server offers to native apps. A project names its own subclass in FIELDROOM_SITE."""

    #: Whether signing in means nothing here. Apps say so on the screen.
    development = False

    def __init__(self):
        # Django puts this back, by this name, if an app's fieldroom.py fails halfway.
        self._registry = {}
        all_sites.add(self)

    def authenticate(self, request):
        """The user that a request comes from, or None. Fieldroom has no login of its own.

        Go by the Authorization header, not by a cookie: these views don't have Django's protection against
        requests that another website makes in somebody's browser.
        """
        return None

    def get_workspace(self, request):
        """Names a part of the server whose data an app keeps apart from the others, such as a tenant.

        Receipts and the files on devices belong to one, so changing the name later loses track of them.
        """
        return "default"

    def register(self, resource):
        """Offers a resource class to devices. Returns it, so this works as a decorator too."""
        if existing := self._registry.get(resource.key):
            raise AlreadyRegistered(
                f"The key {resource.key!r} of {_name(resource)} is already used by {_name(existing)}."
            )
        self._registry[resource.key] = resource
        return resource

    @property
    def resources(self):
        """The registered classes, in the order they were registered."""
        return tuple(self._registry.values())

    def get_resource(self, key):
        """An instance of the resource with this key, or None."""
        resource = self._registry.get(key)
        return resource and resource()

    @property
    def urls(self):
        """For path("fieldroom/", site.urls)."""
        from .views import get_urls

        return get_urls(self), "fieldroom", "fieldroom"


def _name(resource):
    return f"{resource.__module__}.{resource.__qualname__}"


class DefaultSite(LazyObject):
    def _setup(self):
        self._wrapped = import_string(getattr(settings, "FIELDROOM_SITE", "fieldroom.sites.FieldroomSite"))()


# Made when it's first used, so that the settings can name a class that imports this module.
site = DefaultSite()
