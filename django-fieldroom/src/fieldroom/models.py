from django.db import models
from django.utils import timezone


class Attachment(models.Model):
    """An uploaded photo that waits for its command. In the database, so that it goes together with the change, and
    isn't in a folder that a web server may publish. The project stores it for good."""

    workspace = models.CharField(max_length=100)
    actor = models.CharField("account", max_length=100)
    #: The SHA-256 of the content, by which an answer names it.
    digest = models.CharField(max_length=64)
    content = models.BinaryField()
    #: When it was last uploaded.
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "actor", "digest"], name="fieldroom_one_attachment")
        ]

    def __str__(self):
        return self.digest


class Receipt(models.Model):
    """Says that a command was done, so that it's never done twice. It holds none of the answers."""

    class Outcome(models.TextChoices):
        ACCEPTED = "accepted", "Accepted"

    # Texts and no foreign keys: a receipt outlives the account, the record and the resource.
    workspace = models.CharField(max_length=100)
    actor = models.CharField("account", max_length=100)
    command_id = models.UUIDField()
    incarnation = models.UUIDField(null=True, editable=False)
    resource = models.CharField(max_length=50)
    record_id = models.CharField(max_length=255)
    action = models.CharField(max_length=50)
    #: Tells a retry from another command with the same id. See commands.py.
    fingerprint = models.CharField(max_length=64)
    outcome = models.CharField(max_length=20, choices=Outcome)
    #: The record's revision afterwards, or null if the action removed it.
    revision = models.CharField(max_length=50, null=True)  # noqa: DJ001
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "actor", "command_id"], name="fieldroom_one_receipt")
        ]

    def __str__(self):
        return f"{self.resource}/{self.record_id} {self.action}: {self.outcome}"

    def describe(self):
        return {
            "intent": self.fingerprint,
            "command_id": str(self.command_id),
            "outcome": self.outcome,
            "revision": self.revision,
        }


class AccountRotation(models.Model):
    """The next lifetime of a retired user key, kept on the authentication database."""

    user_key = models.CharField(max_length=100, primary_key=True)
    generation = models.UUIDField(unique=True, editable=False)

    def __str__(self):
        return self.user_key
