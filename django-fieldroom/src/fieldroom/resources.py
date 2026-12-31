"""What a project declares: resources, and the actions people can take on their records."""

from django.utils.text import capfirst


class Action:
    """Turns a method of a resource into an action with a form.

    The method gets the request, the record and the form's cleaned data. It should call the project's own
    service, which decides whether the change is allowed and advances the record's revision.
    """

    def __init__(self, *, key, form, label=None, version=1, offline=False):
        self.key = key
        self.form = form
        self.label = label or capfirst(str(key).replace("_", " ").replace("-", " "))
        #: Goes up when the same answers would mean something else.
        self.version = version
        #: Whether a device may accept answers without a connection, and send them later.
        self.offline = offline
        self.handler = None

    def __call__(self, handler):
        self.handler = handler
        return self

    def __get__(self, instance, owner=None):
        # The method stays callable as an ordinary one, for tests and for super().
        return self if instance is None else self.handler.__get__(instance, owner)


class Resource:
    """A deliberately small view of a model for native apps. Only what's named here leaves the server."""

    #: Names the resource in URLs and on devices. Keep it once an app is in use.
    key = None
    model = None
    label = None
    #: The model's fields that devices may have. The record's id and revision are always sent.
    fields = ()
    #: The fields a list shows, all of them by default.
    list_display = None
    #: A whole number on the model that every write advances, so that nobody overwrites what they haven't seen.
    revision_field = "revision"

    def get_queryset(self, request):
        """The records that this request's user may see. There's no default, so nobody publishes all by accident."""
        raise NotImplementedError(f"{type(self).__name__} needs get_queryset(request)")

    def get_receipt_queryset(self, request):
        """Records whose history is visible, including any completed records explicitly allowed."""
        return self.get_queryset(request)

    def has_deleted_receipt_permission(self, request, receipt):
        """Whether the original actor can retrieve the receipt after a deleting action."""
        return False

    def has_action_permission(self, request, record, action):
        """Whether this request's user may do `action` with this record, which get_queryset() returned.

        An app only offers what this allows. It's asked again when the command arrives.
        """
        return True

    def snapshot_actions(self, request, records):
        """Allowed action names per primary key. Commands check permission independently."""
        return {
            record.pk: [a.key for a in self.get_actions() if self.has_action_permission(request, record, a)]
            for record in records
        }

    @classmethod
    def get_label(cls):
        return str(cls.label or capfirst(cls.model._meta.verbose_name_plural))

    @classmethod
    def get_list_display(cls):
        return cls.fields if cls.list_display is None else cls.list_display

    @classmethod
    def get_actions(cls):
        """The actions, in the order they were written, those of base classes first."""
        names = dict.fromkeys(name for base in reversed(cls.__mro__) for name in vars(base))
        return [found for name in names if isinstance(found := getattr(cls, name), Action)]
