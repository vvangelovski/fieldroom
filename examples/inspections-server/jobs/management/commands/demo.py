from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from jobs.models import WorkOrder

EQUIPMENT = {"ana": ["Pump 3", "Boiler 1", "Lift, north side"], "boris": ["Fan 12", "Pump 4"]}


class Command(BaseCommand):
    help = "Adds two technicians, who can't sign in to the admin, and new made-up work orders for them."

    def handle(self, **options):
        start = timezone.now().replace(minute=0, second=0, microsecond=0)
        for username, labels in EQUIPMENT.items():
            technician, created = get_user_model().objects.get_or_create(username=username)
            if created:
                technician.set_unusable_password()
                technician.save()
            for hours, label in enumerate(labels, start=1):
                WorkOrder.objects.create(
                    asset_label=label, due_at=start + timedelta(hours=hours), technician=technician
                )
        self.stdout.write(f"Added {sum(map(len, EQUIPMENT.values()))} work orders for {' and '.join(EQUIPMENT)}.")
