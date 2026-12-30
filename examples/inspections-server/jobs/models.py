import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import models


class WorkOrderQuerySet(models.QuerySet):
    def assigned_to(self, user):
        return self.filter(technician=user, status=WorkOrder.Status.ASSIGNED)


class WorkOrder(models.Model):
    class Status(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        INSPECTED = "inspected", "Inspected"

    incarnation = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    asset_label = models.CharField("equipment", max_length=200)
    due_at = models.DateTimeField("due")
    status = models.CharField(max_length=20, choices=Status, default=Status.ASSIGNED)
    technician = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="work_orders")
    #: What only the dispatcher sees. It must never reach a device.
    dispatcher_notes = models.TextField(blank=True)
    #: Goes up with every change, whoever makes it. See services.py.
    revision = models.PositiveIntegerField(default=1, editable=False)

    objects = WorkOrderQuerySet.as_manager()

    class Meta:
        ordering = ["due_at", "pk"]

    def __str__(self):
        return self.asset_label


class Inspection(models.Model):
    class Result(models.TextChoices):
        PASS = "pass", "Pass"
        REPAIR = "repair", "Needs repair"

    work_order = models.ForeignKey(WorkOrder, models.PROTECT, related_name="inspections")
    technician = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="inspections")
    result = models.CharField(max_length=20, choices=Result)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.work_order}: {self.get_result_display()}"


class InspectionPhoto(models.Model):
    inspection = models.ForeignKey(Inspection, models.CASCADE, related_name="photos")
    legacy_file = models.FileField(db_column="file", upload_to="inspections/", blank=True, editable=False)
    content = models.BinaryField(null=True)
    filename = models.CharField(max_length=100, blank=True, editable=False)

    def __str__(self):
        return self.file.name

    @property
    def file(self):
        """Open new content from its owning row. Never reuse a legacy storage path for new bytes."""
        if self.content is None:
            return self.legacy_file
        return ContentFile(bytes(self.content), name=self.filename)


class IssuedIncarnation(models.Model):
    """Permanent reservation, including after the work order is gone."""

    token = models.UUIDField(primary_key=True, editable=False)

    def __str__(self):
        return str(self.token)
