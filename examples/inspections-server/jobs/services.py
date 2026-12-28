"""The business rules. The admin and the native app both go through these, and each advances the revision."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import Inspection, InspectionPhoto, WorkOrder


@transaction.atomic
def record_inspection(*, job, actor, result, notes="", photos=()):
    job = WorkOrder.objects.select_for_update().get(pk=job.pk)
    if job.technician_id != actor.pk:
        raise PermissionDenied("This job is assigned to somebody else.")
    if job.status != WorkOrder.Status.ASSIGNED:
        raise ValidationError("This job was already inspected.", code="already_inspected")
    inspection = Inspection.objects.create(work_order=job, technician=actor, result=result, notes=notes)
    for photo in photos:
        InspectionPhoto.objects.create(inspection=inspection, file=photo)
    job.status = WorkOrder.Status.INSPECTED
    job.revision += 1
    job.save(update_fields=["status", "revision"])
    return inspection


@transaction.atomic
def reassign(*, job, technician):
    job = WorkOrder.objects.select_for_update().get(pk=job.pk)
    job.technician = technician
    job.revision += 1
    job.save(update_fields=["technician", "revision"])
    return job
