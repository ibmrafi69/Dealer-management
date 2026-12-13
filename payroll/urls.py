from django.urls import path
from . import views

app_name = "payroll"

urlpatterns = [
    # Dashboard
    path("", views.dashboard, name="dashboard"),
    path("reset/", views.reset_payroll_data, name="payroll-reset"),

    # Employees Directory & Profile
    path("employees/", views.employee_list, name="employee-list"),
    path("employees/new/", views.employee_create, name="employee-create"),
    path("employees/<int:pk>/", views.employee_detail, name="employee-detail"),
    path("employees/<int:pk>/edit/", views.employee_edit, name="employee-edit"),
    path("employees/<int:pk>/delete/", views.employee_delete, name="employee-delete"),
    path("employees/<int:pk>/toggle-status/", views.employee_toggle_status, name="employee-toggle-status"),
    path("employees/<int:pk>/documents/upload/", views.document_upload, name="document-upload"),
    path("employees/<int:pk>/documents/<int:doc_id>/delete/", views.document_delete, name="document-delete"),
    path("employees/<int:pk>/attendance/update/", views.employee_attendance_update, name="employee-attendance-update"),
    path("employees/<int:pk>/attendance/batch/", views.employee_attendance_batch, name="employee-attendance-batch"),

    # Monthly Salary Matrix & Exports
    path("salary-sheet/", views.salary_sheet, name="salary-sheet"),
    path("salary-sheet/initialize/", views.initialize_month, name="initialize-month"),
    path("salary-sheet/excel/", views.export_salary_sheet_excel, name="salary-sheet-excel"),
    path("salary-sheet/pdf/", views.export_salary_sheet_pdf, name="salary-sheet-pdf"),

    # Payments & Vouchers
    path("payments/", views.payment_list, name="payment-list"),
    path("payments/new/", views.payment_create, name="payment-create"),
    path("payments/<int:pk>/receipt/", views.payment_receipt, name="payment-receipt"),
    path("payments/<int:pk>/pdf/", views.payment_receipt_pdf, name="payment-receipt-pdf"),
    path("payments/<int:pk>/reverse/", views.payment_reverse, name="payment-reverse"),

    # Advances & Loans
    path("advances/", views.advance_list, name="advance-list"),
    path("advances/new/", views.advance_create, name="advance-create"),

    # Deductions
    path("deductions/", views.deduction_list, name="deduction-list"),
    path("deductions/new/", views.deduction_create, name="deduction-create"),
    path("deductions/<int:pk>/delete/", views.deduction_delete, name="deduction-delete"),

    # Incidents & Shortages
    path("incidents/", views.incident_list, name="incident-list"),
    path("incidents/new/", views.incident_create, name="incident-create"),
    path("incidents/<int:pk>/deduct/", views.incident_deduct, name="incident-deduct"),

    # Salary Payslip
    path("payslip/<int:pk>/<str:month>/", views.salary_slip, name="salary-slip"),
    path("payslip/<int:pk>/<str:month>/pdf/", views.salary_slip_pdf, name="salary-slip-pdf"),
]
