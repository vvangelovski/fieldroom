"""The registry, in the manner of the admin's."""

from weakref import WeakSet

all_sites = WeakSet()


class AlreadyRegistered(Exception):
    """Two resources have the same key."""


class FieldroomSite:
    """What one server offers to native apps."""

    def __init__(self):
        # Django puts this back, by this name, if an app's fieldroom.py fails halfway.
        self._registry = {}
        all_sites.add(self)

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


def _name(resource):
    return f"{resource.__module__}.{resource.__qualname__}"


site = FieldroomSite()
