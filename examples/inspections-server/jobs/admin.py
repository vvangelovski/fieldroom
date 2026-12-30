from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html

from .models import Inspection, InspectionPhoto, WorkOrder


class WorkOrderForm(forms.ModelForm):
    original = forms.UUIDField(widget=forms.HiddenInput, required=False)
    base_revision = forms.IntegerField(widget=forms.HiddenInput, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance._state.adding:
            self.initial.update(original=self.instance.incarnation, base_revision=self.instance.revision)

    def clean(self):
        data = super().clean()
        if not self.instance._state.adding and (
            data.get("original") != self.instance.incarnation or data.get("base_revision") != self.instance.revision
        ):
            raise forms.ValidationError("This work order changed or was replaced. Reload before editing.")
        return data


@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    form = WorkOrderForm
    list_display = ("asset_label", "due_at", "status", "technician", "revision")
    list_filter = ("status", "technician")
    readonly_fields = ("status", "revision")

    def save_model(self, request, obj, form, change):
        # The dispatcher's changes count too, or a technician could overwrite one without having seen it.
        if change:
            current = (
                WorkOrder.objects.select_for_update()
                .filter(
                    pk=obj.pk, incarnation=form.cleaned_data["original"], revision=form.cleaned_data["base_revision"]
                )
                .first()
            )
            if current is None:
                raise PermissionDenied("Work order changed during editing.")
            obj.status = current.status
            obj.revision = current.revision + 1
        super().save_model(request, obj, form, change)


class PhotoInline(admin.TabularInline):
    model = InspectionPhoto
    fields = readonly_fields = ("picture",)

    def picture(self, photo):
        return format_html(
            '<img src="{}" alt="Photo {}" style="max-width: 100%; max-height: 24rem">',
            reverse("admin:jobs_inspection_photo", args=[photo.pk]),
            photo.pk,
        )

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    inlines = [PhotoInline]
    list_display = ("work_order", "result", "technician", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        return [
            path("photo/<int:pk>", self.admin_site.admin_view(self.photo), name="jobs_inspection_photo"),
            *super().get_urls(),
        ]

    def photo(self, request, pk):
        """The files have no public address. Whoever may see the inspections may see them."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        response = FileResponse(get_object_or_404(InspectionPhoto, pk=pk).file.open())
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response
