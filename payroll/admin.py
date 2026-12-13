from django.contrib import admin
from .models import (
    Employee,
    MonthlySalary,
    SalaryPayment,
    SalaryAdvance,
    SalaryDeduction,
    EmployeeIncident,
    EmployeeDocument,
    PayrollActivityLog,
    EmployeeAttendance,
)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ["employee_id", "name", "designation", "phone", "monthly_salary", "status", "group"]
    list_filter = ["status", "designation", "group"]
    search_fields = ["name", "employee_id", "phone"]


@admin.register(MonthlySalary)
class MonthlySalaryAdmin(admin.ModelAdmin):
    list_display = ["employee", "salary_month", "base_salary", "status", "group"]
    list_filter = ["salary_month", "status", "group"]
    search_fields = ["employee__name", "employee__employee_id"]


@admin.register(SalaryPayment)
class SalaryPaymentAdmin(admin.ModelAdmin):
    list_display = ["transaction_id", "employee", "salary_month", "payment_date", "amount", "payment_type", "payment_method", "is_reversed", "group"]
    list_filter = ["salary_month", "payment_type", "payment_method", "is_reversed", "group"]
    search_fields = ["transaction_id", "employee__name", "reference_no"]


@admin.register(SalaryAdvance)
class SalaryAdvanceAdmin(admin.ModelAdmin):
    list_display = ["advance_id", "employee", "advance_date", "amount", "adjusted_amount", "status", "group"]
    list_filter = ["status", "group"]
    search_fields = ["advance_id", "employee__name"]


@admin.register(SalaryDeduction)
class SalaryDeductionAdmin(admin.ModelAdmin):
    list_display = ["employee", "salary_month", "deduction_date", "amount", "reason", "group"]
    list_filter = ["salary_month", "group"]
    search_fields = ["employee__name", "reason"]


@admin.register(EmployeeIncident)
class EmployeeIncidentAdmin(admin.ModelAdmin):
    list_display = ["title", "employee", "category", "amount", "status", "incident_date", "group"]
    list_filter = ["category", "status", "group"]
    search_fields = ["title", "employee__name", "description"]


@admin.register(EmployeeDocument)
class EmployeeDocumentAdmin(admin.ModelAdmin):
    list_display = ["title", "employee", "document_type", "created_at", "group"]
    list_filter = ["document_type", "group"]
    search_fields = ["title", "employee__name"]


@admin.register(PayrollActivityLog)
class PayrollActivityLogAdmin(admin.ModelAdmin):
    list_display = ["timestamp", "action", "employee", "group"]
    list_filter = ["action", "group"]
    search_fields = ["action", "details"]


@admin.register(EmployeeAttendance)
class EmployeeAttendanceAdmin(admin.ModelAdmin):
    list_display = ["employee", "date", "status", "note", "group"]
    list_filter = ["status", "date", "group"]
    search_fields = ["employee__name", "employee__employee_id", "note"]
