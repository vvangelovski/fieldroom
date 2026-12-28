from django.contrib import admin

from .models import Inspection, WorkOrder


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


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = ("work_order", "result", "technician", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
