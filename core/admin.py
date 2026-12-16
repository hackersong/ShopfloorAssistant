from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from . import models as m


@admin.register(m.User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ('其他信息', {'fields': ('role', 'user_group', 'phone')}),
    )
    list_display = ('username', 'email', 'get_full_name', 'role', 'user_group', 'is_active')
    list_filter = ('role', 'user_group', 'is_active')


@admin.register(m.Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'code')


@admin.register(m.Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ('name', 'department')


@admin.register(m.UserGroup)
class UserGroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'description')


@admin.register(m.Factory)
class FactoryAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')


@admin.register(m.Workshop)
class WorkshopAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'factory')


@admin.register(m.ProductionLine)
class ProductionLineAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'workshop', 'leader')


@admin.register(m.Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'production_line')


@admin.register(m.ProductionTask)
class ProductionTaskAdmin(admin.ModelAdmin):
    list_display = ('date', 'product_name', 'planned_quantity', 'actual_quantity', 'status', 'assigned_to')
    list_filter = ('status', 'workshop')
    search_fields = ('product_name',)


@admin.register(m.MaintenanceTemplate)
class MaintenanceTemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'equipment', 'frequency', 'is_active', 'created_by')


@admin.register(m.MaintenanceTask)
class MaintenanceTaskAdmin(admin.ModelAdmin):
    list_display = ('date', 'equipment', 'status', 'assigned_to')
    list_filter = ('status',)


@admin.register(m.MaintenanceChecklistItem)
class MaintenanceChecklistItemAdmin(admin.ModelAdmin):
    list_display = ('content', 'template', 'sort_order')


@admin.register(m.InspectionTemplate)
class InspectionTemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'equipment', 'frequency', 'is_active', 'created_by')


@admin.register(m.InspectionTask)
class InspectionTaskAdmin(admin.ModelAdmin):
    list_display = ('date', 'equipment', 'status', 'assigned_to')
    list_filter = ('status', 'frequency')


@admin.register(m.InspectionResult)
class InspectionResultAdmin(admin.ModelAdmin):
    list_display = ('task', 'content', 'result')


@admin.register(m.RepairTask)
class RepairTaskAdmin(admin.ModelAdmin):
    list_display = ('date', 'equipment', 'fault_description', 'status', 'assigned_to')
    list_filter = ('status', 'workshop')


@admin.register(m.RepairRecord)
class RepairRecordAdmin(admin.ModelAdmin):
    list_display = ('task', 'engineer', 'start_time', 'end_time', 'duration')


@admin.register(m.FivesTemplate)
class FivesTemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'production_line', 'frequency', 'is_active', 'created_by')


@admin.register(m.FivesTask)
class FivesTaskAdmin(admin.ModelAdmin):
    list_display = ('date', 'production_line', 'status', 'assigned_to')
    list_filter = ('status', 'frequency')


@admin.register(m.FivesResult)
class FivesResultAdmin(admin.ModelAdmin):
    list_display = ('task', 'content', 'result')


@admin.register(m.RedCardTask)
class RedCardTaskAdmin(admin.ModelAdmin):
    list_display = ('date', 'production_line', 'problem_description', 'status', 'assigned_to')
    list_filter = ('status',)


@admin.register(m.TaskAttachment)
class TaskAttachmentAdmin(admin.ModelAdmin):
    list_display = ('filename', 'uploaded_at')
