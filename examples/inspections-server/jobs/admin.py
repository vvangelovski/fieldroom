from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html

from .models import Inspection, InspectionPhoto, WorkOrder


@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ("asset_label", "due_at", "status", "technician", "revision")
    list_filter = ("status", "technician")
    readonly_fields = ("status", "revision")

    def save_model(self, request, obj, form, change):
        # The dispatcher's changes count too, or a technician could overwrite one without having seen it.
        if change:
            current = WorkOrder.objects.select_for_update().get(pk=obj.pk)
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
