from django.contrib import admin
from .models import *


@admin.register(Factory)
class FactoryAdmin(admin.ModelAdmin):
    list_display = ['name']
    search_fields = ['name']


@admin.register(Plant)
class PlantAdmin(admin.ModelAdmin):
    list_display = ['location', 'factory']
    search_fields = ['location', 'factory__name', 'contact_number', 'address']
    list_filter = ['factory__name'] 


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = ['name', 'timing', 'day', 'plant']
    search_fields = ['name', 'plant__factory__name']
    list_filter = ['plant__factory__name', 'day']

    def timing(self, shift):
        return f"{shift.start_time} to {shift.end_time}"


@admin.register(EmployeeRequirement)
class EmployeeRequirementAdmin(admin.ModelAdmin):
    list_display = ['shift', 'employee_type', 'count']
    search_fields = ['shift__name']
    list_filter = ['shift__name', 'employee_type']


@admin.register(EmployeePay)
class EmployeePayAdmin(admin.ModelAdmin):
    list_display = ['plant', 'employee_type', 'pay_per_hour', 'overtime_extra_pay_percent']
    list_filter = ['plant']


@admin.register(Machine)
class MachineAdmin(admin.ModelAdmin):
    list_display = ['name', 'plant', 'normal_level', 'metric']
    list_filter = ['plant']


@admin.register(MachineConditionRecord)
class MachineConditionRecordAdmin(admin.ModelAdmin):
    list_display = ['machine', 'recorded_on', 'morning_value', 'afternoon_value', 'evening_value']
    list_filter = ['machine__plant', 'machine__name']