from django.db import models


class Receipt(models.Model):
    """Says that a command was done, so that it's never done twice. It holds none of the answers."""

    class Outcome(models.TextChoices):
        ACCEPTED = "accepted", "Accepted"

    # Texts and no foreign keys: a receipt outlives the account, the record and the resource.
    workspace = models.CharField(max_length=100)
    actor = models.CharField("account", max_length=100)
    command_id = models.UUIDField()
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
        return {"command_id": str(self.command_id), "outcome": self.outcome, "revision": self.revision}
