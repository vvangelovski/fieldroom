"""What technicians get in the native app. Fieldroom imports this file by its name, as the admin does admin.py."""

from django import forms
from fieldroom import Action, PhotosField, Resource, site

from .models import Inspection, WorkOrder
from .services import record_inspection


class InspectionForm(forms.Form):
    result = forms.ChoiceField(choices=Inspection.Result.choices)
    notes = forms.CharField(required=False, max_length=1000, widget=forms.Textarea)
    photos = PhotosField(required=False, max_count=5)


@site.register
class MyJobs(Resource):
    key = "jobs"
    model = WorkOrder
    label = "My jobs"
    fields = ("asset_label", "due_at", "status")

    def get_queryset(self, request):
        return WorkOrder.objects.assigned_to(request.user)

    def get_receipt_queryset(self, request):
        return WorkOrder.objects.filter(technician=request.user)

    def has_deleted_receipt_permission(self, request, receipt):
        # The scoped actor may see the outcome of their own deletion while the key stays absent.
        return True

    @Action(key="inspect", form=InspectionForm, offline=True)
    def inspect(self, request, job, cleaned_data):
        record_inspection(job=job, actor=request.user, **cleaned_data)
