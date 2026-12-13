from dealers.context import get_current_group
from django.contrib.auth.decorators import login_required
from datetime import date, datetime
import calendar
from decimal import Decimal

from django.contrib import messages
from django.db import transaction as db_transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from dealers.models import Group

from .excel import generate_salary_sheet_excel
from .forms import (
    EmployeeDocumentForm,
    EmployeeForm,
    EmployeeIncidentForm,
    IncidentDeductForm,
    PaymentReversalForm,
    SalaryAdvanceForm,
    SalaryDeductionForm,
    SalaryPaymentForm,
)
from .models import (
    Employee,
    EmployeeAttendance,
    EmployeeDocument,
    EmployeeIncident,
    MonthlySalary,
    PayrollActivityLog,
    SalaryAdvance,
    SalaryDeduction,
    SalaryPayment,
)
from .pdf import (
    generate_monthly_salary_sheet_pdf,
    generate_payment_receipt_pdf,
    generate_salary_slip_pdf,
)
from .services import (
    convert_incident_to_deduction,
    get_current_year_month,
    get_dashboard_analytics,
    get_employee_advance_summary,
    get_employee_attendance_calendar,
    get_employee_month_salary,
    get_monthly_salary_sheet,
    initialize_month_salaries,
    log_payroll_activity,
    record_advance,
    record_deduction,
    record_payment,
    reverse_payment,
)


def _ensure_group(request):
    return get_current_group(request)


def _verify_payroll_ownership(request, obj):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated or user.is_superuser:
        return
    obj_group = getattr(obj, 'group', None)
    if obj_group and obj_group.owner_id and obj_group.owner_id != user.id:
        raise Http404('Payroll record does not belong to your business account.')



@login_required
def dashboard(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    salary_month = request.GET.get("month", get_current_year_month()).strip()
    data = get_dashboard_analytics(group, salary_month)

    # Distinct months list for selector
    months_qs = (
        MonthlySalary.objects.all()
        .values_list("salary_month", flat=True)
        .distinct()
    )
    available_months = sorted(list(set(list(months_qs) + [salary_month, get_current_year_month()])), reverse=True)

    context = {
        "group": group,
        "current_month": salary_month,
        "available_months": available_months,
        "cards": data["cards"],
        "monthly_trend": data["monthly_trend"],
        "payment_methods": data["payment_methods"],
        "recent_transactions": data["recent_transactions"],
        "recent_activities": data["recent_activities"],
        "top_records": data["top_records"],
    }
    return render(request, "payroll/dashboard.html", context)


@login_required
def employee_list(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "Active").strip()
    designation_filter = request.GET.get("designation", "").strip()
    salary_month = request.GET.get("month", get_current_year_month()).strip()

    qs = Employee.objects.all()

    if status_filter and status_filter != "all":
        qs = qs.filter(status=status_filter)

    if designation_filter and designation_filter != "all":
        qs = qs.filter(designation=designation_filter)

    if query:
        qs = qs.filter(name__icontains=query) | qs.filter(employee_id__icontains=query) | qs.filter(phone__icontains=query)

    employees = list(qs.order_by("status", "employee_id"))

    # Attach current month calculation & summary totals
    emp_cards = []
    total_base_salary = 0
    total_remaining_salary = 0
    total_advance_balance = 0
    active_count = 0
    inactive_count = 0
    for emp in employees:
        m_sal = get_employee_month_salary(emp.group, emp, salary_month)
        emp_cards.append({
            "employee": emp,
            "salary_info": m_sal,
        })
        total_base_salary += emp.monthly_salary or 0
        total_remaining_salary += m_sal.get("remaining_salary") or 0
        total_advance_balance += m_sal.get("advance_balance") or 0
        if emp.status == "Active":
            active_count += 1
        else:
            inactive_count += 1

    # Available designations for filter
    all_designations = sorted(
        list(Employee.objects.all().values_list("designation", flat=True).distinct())
    )

    context = {
        "group": group,
        "employees": emp_cards,
        "total_count": len(emp_cards),
        "active_count": active_count,
        "inactive_count": inactive_count,
        "total_base_salary": total_base_salary,
        "total_remaining_salary": total_remaining_salary,
        "total_advance_balance": total_advance_balance,
        "query": query,
        "status_filter": status_filter,
        "designation_filter": designation_filter,
        "salary_month": salary_month,
        "all_designations": all_designations,
    }
    return render(request, "payroll/employee_list.html", context)


@login_required
def employee_create(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    if request.method == "POST":
        form = EmployeeForm(request.POST, request.FILES, group=group)
        if form.is_valid():
            employee = form.save(commit=False)
            employee.group = group
            employee.save()

            # Initialize current month salary
            now_month = get_current_year_month()
            get_employee_month_salary(group, employee, now_month)

            log_payroll_activity(
                group=group,
                action="Employee Created",
                details=f"Added employee {employee.name} ({employee.employee_id}) with salary ৳{employee.monthly_salary:,.2f}",
                employee=employee,
            )
            messages.success(request, f"Employee '{employee.name}' ({employee.employee_id}) added successfully.")
            return redirect("payroll:employee-detail", pk=employee.pk)
    else:
        form = EmployeeForm(group=group)

    return render(request, "payroll/employee_form.html", {
        "group": group,
        "form": form,
        "is_create": True,
    })


@login_required
def employee_edit(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)

    if request.method == "POST":
        form = EmployeeForm(request.POST, request.FILES, instance=employee, group=employee.group)
        if form.is_valid():
            employee = form.save()
            log_payroll_activity(
                group=employee.group,
                action="Employee Updated",
                details=f"Updated profile for {employee.name} ({employee.employee_id})",
                employee=employee,
            )
            messages.success(request, f"Employee profile for '{employee.name}' updated successfully.")
            return redirect("payroll:employee-detail", pk=employee.pk)
    else:
        form = EmployeeForm(instance=employee, group=employee.group)

    return render(request, "payroll/employee_form.html", {
        "group": employee.group,
        "form": form,
        "employee": employee,
        "is_create": False,
    })


@login_required
@require_POST
def employee_toggle_status(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    new_status = "Inactive" if employee.status == "Active" else "Active"
    employee.status = new_status
    employee.save(update_fields=["status", "updated_at"])

    log_payroll_activity(
        group=employee.group,
        action="Status Changed",
        details=f"Employee {employee.name} status changed to {new_status}",
        employee=employee,
    )
    messages.success(request, f"Employee '{employee.name}' status marked as {new_status}.")
    return redirect("payroll:employee-detail", pk=employee.pk)


@login_required
@require_POST
def employee_delete(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    emp_name = employee.name
    emp_code = employee.employee_id
    emp_group = employee.group

    confirm_phrase = request.POST.get("confirm_phrase", "").strip()
    if confirm_phrase != "YES":
        messages.error(request, "Permission denied. You must type 'YES' to confirm deleting a staff member.")
        return redirect(request.META.get("HTTP_REFERER") or "payroll:employee-list")

    with db_transaction.atomic():
        # Delete related child records first to satisfy PROTECT foreign key constraints
        EmployeeAttendance.objects.filter(employee=employee).delete()
        SalaryPayment.objects.filter(employee=employee).delete()
        SalaryAdvance.objects.filter(employee=employee).delete()
        SalaryDeduction.objects.filter(employee=employee).delete()
        EmployeeIncident.objects.filter(employee=employee).delete()
        EmployeeDocument.objects.filter(employee=employee).delete()
        MonthlySalary.objects.filter(employee=employee).delete()

        log_payroll_activity(
            group=emp_group,
            action="Employee Deleted",
            details=f"Permanently deleted staff {emp_name} ({emp_code}) and all associated records",
            employee=None,
        )
        employee.delete()

    messages.success(request, f"Staff member '{emp_name}' ({emp_code}) and all related records were deleted successfully.")
    return redirect("payroll:employee-list")


@login_required
def employee_detail(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    emp_group = employee.group
    active_tab = request.GET.get("tab", "overview").strip()
    salary_month = request.GET.get("month", get_current_year_month()).strip()

    # Financial stat cards
    month_summary = get_employee_month_salary(emp_group, employee, salary_month)
    advance_summary = get_employee_advance_summary(emp_group, employee)

    # Tab 2: Salary History (All monthly salaries)
    monthly_salaries_qs = (
        MonthlySalary.objects.filter(employee=employee)
        .order_by("-salary_month")
    )
    monthly_history = [
        get_employee_month_salary(emp_group, employee, ms.salary_month)
        for ms in monthly_salaries_qs
    ]

    # Tab 3: Payment History
    payments = SalaryPayment.objects.filter(
        employee=employee
    ).order_by("-payment_date", "-id")

    # Tab 4: Advances & Deductions
    advances = SalaryAdvance.objects.filter(
        employee=employee
    ).order_by("-advance_date", "-id")

    deductions = SalaryDeduction.objects.filter(
        employee=employee
    ).order_by("-deduction_date", "-id")

    # Tab 5: Incidents & Shortages
    incidents = EmployeeIncident.objects.filter(
        employee=employee
    ).order_by("-incident_date", "-id")

    # Tab 6: Documents
    documents = EmployeeDocument.objects.filter(
        employee=employee
    ).order_by("-id")

    nid_doc = documents.filter(document_type="National ID (NID)").first()
    passport_doc = documents.filter(document_type="Passport").first()
    father_nid_doc = documents.filter(document_type="Father's NID").first()
    mother_nid_doc = documents.filter(document_type="Mother's NID").first()

    doc_form = EmployeeDocumentForm()
    incident_form = EmployeeIncidentForm(initial={"employee": employee})

    # Attendance & Calendar Data
    attendance_data = get_employee_attendance_calendar(emp_group, employee, salary_month)

    context = {
        "group": group,
        "employee": employee,
        "active_tab": active_tab,
        "salary_month": salary_month,
        "month_summary": month_summary,
        "advance_summary": advance_summary,
        "monthly_history": monthly_history,
        "payments": payments,
        "advances": advances,
        "deductions": deductions,
        "incidents": incidents,
        "documents": documents,
        "nid_doc": nid_doc,
        "passport_doc": passport_doc,
        "father_nid_doc": father_nid_doc,
        "mother_nid_doc": mother_nid_doc,
        "doc_form": doc_form,
        "incident_form": incident_form,
        "attendance_data": attendance_data,
    }
    return render(request, "payroll/employee_detail.html", context)


@login_required
def salary_sheet(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    salary_month = request.GET.get("month", get_current_year_month()).strip()
    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "all").strip()
    designation_filter = request.GET.get("designation", "all").strip()

    sheet = get_monthly_salary_sheet(
        group=group,
        salary_month=salary_month,
        search=query,
        status_filter=status_filter,
        designation_filter=designation_filter,
    )

    # Distinct months list
    months_qs = (
        MonthlySalary.objects.all()
        .values_list("salary_month", flat=True)
        .distinct()
    )
    available_months = sorted(list(set(list(months_qs) + [salary_month, get_current_year_month()])), reverse=True)

    all_designations = sorted(
        list(Employee.objects.all().values_list("designation", flat=True).distinct())
    )

    context = {
        "group": group,
        "current_month": salary_month,
        "available_months": available_months,
        "records": sheet["records"],
        "totals": sheet["totals"],
        "query": query,
        "status_filter": status_filter,
        "designation_filter": designation_filter,
        "all_designations": all_designations,
    }
    return render(request, "payroll/salary_sheet.html", context)


@login_required
@require_POST
def initialize_month(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    month = request.POST.get("month", get_current_year_month()).strip()
    created_count = initialize_month_salaries(group, month)
    messages.success(request, f"Initialized salary sheets for {created_count} active employees for month {month}.")
    return redirect(f"/payroll/salary-sheet/?month={month}")


@login_required
def payment_create(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id")
    salary_month = request.GET.get("month", get_current_year_month()).strip()

    preselected_emp = None
    if emp_id:
        preselected_emp = Employee.objects.filter(pk=emp_id).first()

    if request.method == "POST":
        form = SalaryPaymentForm(request.POST, group=group)
        if form.is_valid():
            emp = form.cleaned_data["employee"]
            month = form.cleaned_data["salary_month"]
            amount = form.cleaned_data["amount"]
            p_date = form.cleaned_data["payment_date"]
            p_type = form.cleaned_data["payment_type"]
            p_method = form.cleaned_data["payment_method"]
            ref_no = form.cleaned_data["reference_no"]
            notes = form.cleaned_data["notes"]

            try:
                payment = record_payment(
                    group=emp.group,
                    employee=emp,
                    salary_month=month,
                    amount=amount,
                    payment_date=p_date,
                    payment_type=p_type,
                    payment_method=p_method,
                    reference_no=ref_no,
                    notes=notes,
                )

                # Return JSON for AJAX requests (e.g. from Employee Profile Quick Pay)
                if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("ajax") == "1":
                    month_summary = get_employee_month_salary(emp.group, emp, month)
                    advance_summary = get_employee_advance_summary(emp.group, emp)
                    return JsonResponse({
                        "success": True,
                        "message": f"Payment of ৳{amount:,.2f} recorded successfully ({payment.transaction_id}).",
                        "transaction_id": payment.transaction_id,
                        "receipt_url": reverse("payroll:payment-receipt", args=[payment.pk]),
                        "payment": {
                            "id": payment.id,
                            "transaction_id": payment.transaction_id,
                            "amount": float(payment.amount),
                            "payment_date": payment.payment_date.strftime("%Y-%m-%d"),
                            "payment_type": payment.payment_type,
                            "payment_method": payment.payment_method,
                            "reference_no": payment.reference_no,
                        },
                        "financials": {
                            "base_salary": float(month_summary["base_salary"]),
                            "absent_days": month_summary["absent_days"],
                            "per_day_salary": float(month_summary["per_day_salary"]),
                            "absent_deduction": float(month_summary["absent_deduction"]),
                            "manual_deductions": float(month_summary["manual_deductions"]),
                            "total_deductions": float(month_summary["total_deductions"]),
                            "gross_earned_salary": float(month_summary["gross_earned_salary"]),
                            "net_payable": float(month_summary["net_payable"]),
                            "total_paid": float(month_summary["total_paid"]),
                            "remaining_salary": float(month_summary["remaining_salary"]),
                            "status": month_summary["status"],
                            "advance_balance": float(advance_summary["advance_balance"]),
                        },
                    })

                messages.success(request, f"Payment of ৳{amount:,.2f} recorded successfully ({payment.transaction_id}).")
                
                return_to = request.POST.get("return_to", "").strip() or request.GET.get("return_to", "").strip()
                if return_to == "profile":
                    return redirect(f"{reverse('payroll:employee-detail', args=[emp.id])}?tab=payments&month={month}")

                return redirect("payroll:payment-receipt", pk=payment.pk)
            except Exception as e:
                if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("ajax") == "1":
                    return JsonResponse({"success": False, "error": str(e)}, status=400)
                messages.error(request, f"Error saving payment: {str(e)}")
        else:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("ajax") == "1":
                errors = []
                for field, err_list in form.errors.items():
                    errors.append(f"{field}: {', '.join(err_list)}")
                return JsonResponse({"success": False, "error": "; ".join(errors)}, status=400)
    else:
        initial = {
            "salary_month": salary_month,
            "payment_date": timezone.now().date(),
            "payment_type": "Weekly",
            "payment_method": "Cash",
        }
        if preselected_emp:
            initial["employee"] = preselected_emp
            # suggest remaining balance as initial amount
            sal_info = get_employee_month_salary(group, preselected_emp, salary_month)
            if sal_info["remaining_salary"] > Decimal("0.00"):
                initial["amount"] = sal_info["remaining_salary"]

        form = SalaryPaymentForm(initial=initial, group=group)

    context = {
        "group": group,
        "form": form,
        "preselected_emp": preselected_emp,
        "salary_month": salary_month,
    }
    return render(request, "payroll/payment_form.html", context)


@login_required
def payment_list(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id", "").strip()
    month = request.GET.get("month", "").strip()
    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()
    p_method = request.GET.get("payment_method", "all").strip()
    p_type = request.GET.get("payment_type", "all").strip()
    status = request.GET.get("status", "all").strip()
    query = request.GET.get("q", "").strip()

    payments_qs = SalaryPayment.objects.all().select_related("employee")

    if emp_id:
        payments_qs = payments_qs.filter(employee_id=emp_id)

    if month:
        payments_qs = payments_qs.filter(salary_month=month)

    if start_date:
        payments_qs = payments_qs.filter(payment_date__gte=start_date)

    if end_date:
        payments_qs = payments_qs.filter(payment_date__lte=end_date)

    if p_method and p_method != "all":
        payments_qs = payments_qs.filter(payment_method=p_method)

    if p_type and p_type != "all":
        payments_qs = payments_qs.filter(payment_type=p_type)

    if status == "active":
        payments_qs = payments_qs.filter(is_reversed=False)
    elif status == "reversed":
        payments_qs = payments_qs.filter(is_reversed=True)

    if query:
        payments_qs = payments_qs.filter(
            employee__name__icontains=query
        ) | payments_qs.filter(
            transaction_id__icontains=query
        ) | payments_qs.filter(
            reference_no__icontains=query
        )

    payments = list(payments_qs.order_by("-payment_date", "-id"))

    active_payments = [p for p in payments if not p.is_reversed]
    total_amount = sum(p.amount for p in active_payments)

    totals = {
        "count": len(payments),
        "active_count": len(active_payments),
        "reversed_count": len(payments) - len(active_payments),
        "total_amount": total_amount,
    }

    all_employees = Employee.objects.all().order_by("name")

    context = {
        "group": group,
        "payments": payments,
        "totals": totals,
        "all_employees": all_employees,
        "emp_id": emp_id,
        "month": month,
        "start_date": start_date,
        "end_date": end_date,
        "p_method": p_method,
        "p_type": p_type,
        "status": status,
        "query": query,
    }
    return render(request, "payroll/payment_list.html", context)


@login_required
def payment_receipt(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    payment = get_object_or_404(SalaryPayment, pk=pk)
    _verify_payroll_ownership(request, payment)
    employee = payment.employee
    month_summary = get_employee_month_salary(employee.group, employee, payment.salary_month)

    context = {
        "group": employee.group,
        "payment": payment,
        "employee": employee,
        "month_summary": month_summary,
    }
    return render(request, "payroll/payment_receipt.html", context)


@login_required
def payment_receipt_pdf(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    payment = get_object_or_404(SalaryPayment, pk=pk)
    _verify_payroll_ownership(request, payment)
    employee = payment.employee
    month_summary = get_employee_month_salary(employee.group, employee, payment.salary_month)

    pdf_bytes = generate_payment_receipt_pdf(employee.group, payment, employee, month_summary)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="receipt_{payment.transaction_id}.pdf"'
    return response


@login_required
def payment_reverse(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    payment = get_object_or_404(SalaryPayment, pk=pk)
    _verify_payroll_ownership(request, payment)

    if payment.is_reversed:
        messages.error(request, "This payment has already been reversed.")
        return redirect("payroll:payment-list")

    if request.method == "POST":
        form = PaymentReversalForm(request.POST)
        if form.is_valid():
            reason = form.cleaned_data["reason"]
            try:
                reverse_payment(payment, reason)
                messages.success(request, f"Payment {payment.transaction_id} reversed successfully.")
                return redirect("payroll:payment-list")
            except Exception as e:
                messages.error(request, f"Error reversing payment: {str(e)}")
    else:
        form = PaymentReversalForm()

    return render(request, "payroll/reverse_payment_form.html", {
        "group": group,
        "payment": payment,
        "form": form,
    })


@login_required
def advance_create(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id")
    preselected_emp = None
    if emp_id:
        preselected_emp = Employee.objects.filter(pk=emp_id).first()

    if request.method == "POST":
        form = SalaryAdvanceForm(request.POST, group=group)
        if form.is_valid():
            emp = form.cleaned_data["employee"]
            a_date = form.cleaned_data["advance_date"]
            amount = form.cleaned_data["amount"]
            method = form.cleaned_data["payment_method"]
            reason = form.cleaned_data["reason"]

            try:
                adv = record_advance(emp.group, emp, a_date, amount, method, reason)
                messages.success(request, f"Advance loan of ৳{amount:,.2f} recorded for {emp.name} ({adv.advance_id}).")
                return redirect("payroll:advance-list")
            except Exception as e:
                messages.error(request, f"Error saving advance: {str(e)}")
    else:
        initial = {"advance_date": timezone.now().date(), "payment_method": "Cash"}
        if preselected_emp:
            initial["employee"] = preselected_emp
        form = SalaryAdvanceForm(initial=initial, group=group)

    return render(request, "payroll/advance_form.html", {
        "group": group,
        "form": form,
        "preselected_emp": preselected_emp,
    })


@login_required
def advance_list(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id", "").strip()
    status = request.GET.get("status", "all").strip()
    query = request.GET.get("q", "").strip()

    adv_qs = SalaryAdvance.objects.all().select_related("employee")

    if emp_id:
        adv_qs = adv_qs.filter(employee_id=emp_id)

    if status and status != "all":
        adv_qs = adv_qs.filter(status=status)

    if query:
        adv_qs = adv_qs.filter(employee__name__icontains=query) | adv_qs.filter(advance_id__icontains=query)

    advances = list(adv_qs.order_by("-advance_date", "-id"))

    totals = {
        "total_given": sum(a.amount for a in advances),
        "total_adjusted": sum(a.adjusted_amount for a in advances),
        "total_outstanding": sum(a.remaining_unadjusted for a in advances),
        "count": len(advances),
    }

    all_employees = Employee.objects.all().order_by("name")

    context = {
        "group": group,
        "advances": advances,
        "totals": totals,
        "all_employees": all_employees,
        "emp_id": emp_id,
        "status": status,
        "query": query,
    }
    return render(request, "payroll/advance_list.html", context)


@login_required
def deduction_create(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id")
    salary_month = request.GET.get("month", get_current_year_month()).strip()

    preselected_emp = None
    if emp_id:
        preselected_emp = Employee.objects.filter(pk=emp_id).first()

    if request.method == "POST":
        form = SalaryDeductionForm(request.POST, group=group)
        if form.is_valid():
            emp = form.cleaned_data["employee"]
            month = form.cleaned_data["salary_month"]
            d_date = form.cleaned_data["deduction_date"]
            amount = form.cleaned_data["amount"]
            reason = form.cleaned_data["reason"]

            try:
                record_deduction(emp.group, emp, month, d_date, amount, reason)
                messages.success(request, f"Deduction of ৳{amount:,.2f} applied to {emp.name} for {month}.")
                return redirect("payroll:deduction-list")
            except Exception as e:
                messages.error(request, f"Error saving deduction: {str(e)}")
    else:
        initial = {
            "salary_month": salary_month,
            "deduction_date": timezone.now().date(),
        }
        if preselected_emp:
            initial["employee"] = preselected_emp
        form = SalaryDeductionForm(initial=initial, group=group)

    return render(request, "payroll/deduction_form.html", {
        "group": group,
        "form": form,
        "preselected_emp": preselected_emp,
    })


@login_required
def deduction_list(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id", "").strip()
    month = request.GET.get("month", "").strip()
    query = request.GET.get("q", "").strip()

    ded_qs = SalaryDeduction.objects.all().select_related("employee")

    if emp_id:
        ded_qs = ded_qs.filter(employee_id=emp_id)

    if month:
        ded_qs = ded_qs.filter(salary_month=month)

    if query:
        ded_qs = ded_qs.filter(employee__name__icontains=query) | ded_qs.filter(reason__icontains=query)

    deductions = list(ded_qs.order_by("-deduction_date", "-id"))
    total_amount = sum(d.amount for d in deductions)

    all_employees = Employee.objects.all().order_by("name")

    context = {
        "group": group,
        "deductions": deductions,
        "total_amount": total_amount,
        "count": len(deductions),
        "all_employees": all_employees,
        "emp_id": emp_id,
        "month": month,
        "query": query,
    }
    return render(request, "payroll/deduction_list.html", context)


@login_required
@require_POST
def deduction_delete(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    deduction = get_object_or_404(SalaryDeduction, pk=pk)
    _verify_payroll_ownership(request, deduction)
    emp = deduction.employee
    month = deduction.salary_month
    amount = deduction.amount

    deduction.delete()
    get_employee_month_salary(emp.group, emp, month)

    log_payroll_activity(
        group=emp.group,
        action="Deduction Deleted",
        details=f"Removed deduction of ৳{amount:,.2f} for {emp.name} ({month})",
        employee=emp,
    )
    messages.success(request, f"Deduction of ৳{amount:,.2f} removed successfully.")
    return redirect("payroll:deduction-list")


@login_required
def incident_list(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id", "").strip()
    category = request.GET.get("category", "all").strip()
    status = request.GET.get("status", "all").strip()

    inc_qs = EmployeeIncident.objects.all().select_related("employee", "salary_deduction")

    if emp_id:
        inc_qs = inc_qs.filter(employee_id=emp_id)

    if category and category != "all":
        inc_qs = inc_qs.filter(category=category)

    if status and status != "all":
        inc_qs = inc_qs.filter(status=status)

    incidents = list(inc_qs.order_by("-incident_date", "-id"))

    summary = {
        "total_count": len(incidents),
        "total_amount": sum(i.amount for i in incidents),
        "pending_count": len([i for i in incidents if i.status in ["Pending", "Under Investigation"]]),
        "resolved_count": len([i for i in incidents if i.status in ["Resolved", "Waived"]]),
        "deducted_count": len([i for i in incidents if i.status == "Deducted from Salary"]),
    }

    all_employees = Employee.objects.all().order_by("name")

    context = {
        "group": group,
        "incidents": incidents,
        "summary": summary,
        "all_employees": all_employees,
        "emp_id": emp_id,
        "category": category,
        "status": status,
    }
    return render(request, "payroll/incident_list.html", context)


@login_required
def incident_create(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    emp_id = request.GET.get("employee_id")
    preselected_emp = None
    if emp_id:
        preselected_emp = Employee.objects.filter(pk=emp_id).first()

    if request.method == "POST":
        form = EmployeeIncidentForm(request.POST, group=group)
        if form.is_valid():
            incident = form.save(commit=False)
            incident.group = incident.employee.group
            incident.save()

            log_payroll_activity(
                group=incident.group,
                action="Incident Logged",
                details=f"Logged {incident.category} ('{incident.title}') for {incident.employee.name} (৳{incident.amount:,.2f})",
                employee=incident.employee,
            )
            messages.success(request, f"Incident report '{incident.title}' saved.")
            return redirect("payroll:incident-list")
    else:
        initial = {"incident_date": timezone.now().date()}
        if preselected_emp:
            initial["employee"] = preselected_emp
        form = EmployeeIncidentForm(initial=initial, group=group)

    return render(request, "payroll/incident_form.html", {
        "group": group,
        "form": form,
        "preselected_emp": preselected_emp,
    })


@login_required
def incident_deduct(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    incident = get_object_or_404(EmployeeIncident, pk=pk)
    _verify_payroll_ownership(request, incident)

    if request.method == "POST":
        form = IncidentDeductForm(request.POST)
        if form.is_valid():
            salary_month = form.cleaned_data["salary_month"]
            amount = form.cleaned_data["amount"]
            reason = form.cleaned_data["reason"]
            try:
                convert_incident_to_deduction(incident, salary_month, amount, reason)
                messages.success(request, f"Incident shortage of ৳{amount:,.2f} converted to salary deduction for {salary_month}.")
                return redirect("payroll:incident-list")
            except Exception as e:
                messages.error(request, f"Error converting to deduction: {str(e)}")
    else:
        form = IncidentDeductForm(initial={
            "salary_month": get_current_year_month(),
            "amount": incident.amount,
            "reason": f"{incident.category}: {incident.title}",
        })

    return render(request, "payroll/incident_deduct_form.html", {
        "group": group,
        "incident": incident,
        "form": form,
    })


@login_required
def salary_slip(request, pk, month):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    salary_summary = get_employee_month_salary(employee.group, employee, month)
    advance_summary = get_employee_advance_summary(employee.group, employee)

    payments = SalaryPayment.objects.filter(
        employee=employee, salary_month=month, is_reversed=False
    ).order_by("payment_date")

    deductions = SalaryDeduction.objects.filter(
        employee=employee, salary_month=month
    ).order_by("deduction_date")

    context = {
        "group": employee.group,
        "employee": employee,
        "salary_month": month,
        "salary_summary": salary_summary,
        "advance_summary": advance_summary,
        "payments": payments,
        "deductions": deductions,
    }
    return render(request, "payroll/salary_slip.html", context)


@login_required
def salary_slip_pdf(request, pk, month):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    salary_summary = get_employee_month_salary(employee.group, employee, month)

    payments = SalaryPayment.objects.filter(
        employee=employee, salary_month=month, is_reversed=False
    ).order_by("payment_date")

    deductions = SalaryDeduction.objects.filter(
        employee=employee, salary_month=month
    ).order_by("deduction_date")

    pdf_bytes = generate_salary_slip_pdf(employee.group, employee, month, salary_summary, payments, deductions)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="payslip_{employee.employee_id}_{month}.pdf"'
    return response


@login_required
def export_salary_sheet_excel(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    salary_month = request.GET.get("month", get_current_year_month()).strip()
    sheet = get_monthly_salary_sheet(group, salary_month)

    excel_bytes = generate_salary_sheet_excel(group, salary_month, sheet)
    response = HttpResponse(
        excel_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="salary_sheet_{salary_month}.xlsx"'
    return response


@login_required
def export_salary_sheet_pdf(request):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    salary_month = request.GET.get("month", get_current_year_month()).strip()
    sheet = get_monthly_salary_sheet(group, salary_month)

    pdf_bytes = generate_monthly_salary_sheet_pdf(group, salary_month, sheet)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="salary_sheet_{salary_month}.pdf"'
    return response


@login_required
@require_POST
def document_upload(request, pk):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    form = EmployeeDocumentForm(request.POST, request.FILES)
    if form.is_valid():
        doc = form.save(commit=False)
        doc.group = employee.group
        doc.employee = employee

        uploaded_file = request.FILES.get("file")
        if uploaded_file:
            try:
                import base64
                uploaded_file.seek(0)
                content = uploaded_file.read()
                uploaded_file.seek(0)
                fname = uploaded_file.name.lower()
                if fname.endswith((".jpg", ".jpeg")):
                    doc.file_data = f"data:image/jpeg;base64,{base64.b64encode(content).decode('utf-8')}"
                elif fname.endswith(".png"):
                    doc.file_data = f"data:image/png;base64,{base64.b64encode(content).decode('utf-8')}"
                elif fname.endswith(".webp"):
                    doc.file_data = f"data:image/webp;base64,{base64.b64encode(content).decode('utf-8')}"
                elif fname.endswith(".pdf"):
                    doc.file_data = f"data:application/pdf;base64,{base64.b64encode(content).decode('utf-8')}"
            except Exception:
                pass

        doc.save()
        log_payroll_activity(
            group=employee.group,
            action="Document Uploaded",
            details=f"Uploaded {doc.document_type} ({doc.title}) for staff {employee.name}",
            employee=employee,
        )
        messages.success(request, f"Document '{doc.title}' ({doc.document_type}) uploaded successfully.")
    else:
        messages.error(request, "Failed to upload document. Please check form inputs.")

    return redirect(f"/payroll/employees/{pk}/?tab=documents")


@login_required
@require_POST
def document_delete(request, pk, doc_id):
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    doc = get_object_or_404(EmployeeDocument, pk=doc_id, employee_id=pk)
    doc_title = doc.title
    doc.delete()
    messages.success(request, f"Document '{doc_title}' deleted.")
    return redirect(f"/payroll/employees/{pk}/?tab=documents")


@login_required
@require_POST
def employee_attendance_update(request, pk):
    """
    Updates or clears single-day attendance for an employee.
    Supports both instant AJAX calls and standard HTTP form POST.
    """
    group = _ensure_group(request)
    if not group:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("ajax") == "1":
            return JsonResponse({"success": False, "error": "No active enterprise context"}, status=403)
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    emp_group = employee.group
    date_str = request.POST.get("date", "").strip()
    status = request.POST.get("status", "").strip()
    note = request.POST.get("note", "").strip()

    try:
        att_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("ajax") == "1":
            return JsonResponse({"success": False, "error": "Invalid date format"}, status=400)
        messages.error(request, "Invalid date format.")
        return redirect("payroll:employee-detail", pk=pk)

    valid_statuses = ["Present", "Absent", "Holiday", "Overtime"]
    if status in valid_statuses:
        EmployeeAttendance.objects.update_or_create(
            employee=employee,
            date=att_date,
            defaults={"group": emp_group, "status": status, "note": note},
        )
        log_payroll_activity(
            emp_group,
            "Marked Attendance",
            f"{employee.name} ({employee.employee_id}) - {date_str}: {status}" + (f" ({note})" if note else ""),
            employee=employee,
        )
    elif status in ["Clear", "Unmarked", ""]:
        EmployeeAttendance.objects.filter(
            employee=employee,
            date=att_date,
        ).delete()
        log_payroll_activity(
            emp_group,
            "Cleared Attendance",
            f"{employee.name} ({employee.employee_id}) - {date_str} attendance cleared",
            employee=employee,
        )
    else:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("ajax") == "1":
            return JsonResponse({"success": False, "error": "Invalid status option"}, status=400)
        messages.error(request, "Invalid attendance status.")
        return redirect("payroll:employee-detail", pk=pk)

    salary_month = att_date.strftime("%Y-%m")
    cal_data = get_employee_attendance_calendar(emp_group, employee, salary_month)
    month_summary = get_employee_month_salary(emp_group, employee, salary_month)
    advance_summary = get_employee_advance_summary(emp_group, employee)

    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("ajax") == "1":
        fin_payload = {
            "base_salary": float(month_summary["base_salary"]),
            "working_days": month_summary["working_days"],
            "total_fridays": month_summary["total_fridays"],
            "per_day_salary": float(month_summary["per_day_salary"]),
            "absent_days": month_summary["absent_days"],
            "absent_deduction": float(month_summary["absent_deduction"]),
            "overtime_days": month_summary["overtime_days"],
            "overtime_pay": float(month_summary["overtime_pay"]),
            "manual_deductions": float(month_summary["manual_deductions"]),
            "total_deductions": float(month_summary["total_deductions"]),
            "gross_earned_salary": float(month_summary["gross_earned_salary"]),
            "net_payable": float(month_summary["net_payable"]),
            "total_paid": float(month_summary["total_paid"]),
            "remaining_salary": float(month_summary["remaining_salary"]),
            "status": month_summary["status"],
            "advance_balance": float(advance_summary["advance_balance"]),
        }
        return JsonResponse({
            "success": True,
            "date": date_str,
            "day": att_date.day,
            "status": status if status in valid_statuses else "",
            "note": note if status in valid_statuses else "",
            "is_friday": (att_date.weekday() == 4),
            "stats": {
                "present_count": cal_data["present_count"],
                "absent_count": cal_data["absent_count"],
                "holiday_count": cal_data["holiday_count"],
                "overtime_count": cal_data["overtime_count"],
                "unmarked_count": cal_data["unmarked_count"],
                "marked_count": cal_data["marked_count"],
                "total_days": cal_data["total_days"],
                "total_fridays": cal_data["total_fridays"],
                "working_days": cal_data["working_days"],
                "attendance_rate": cal_data["attendance_rate"],
            },
            "financials": fin_payload,
            "finance": fin_payload,
        })

    messages.success(request, f"Attendance for {att_date.strftime('%d %b %Y')} updated to {status or 'Unmarked'}.")
    return redirect(f"{reverse('payroll:employee-detail', args=[employee.id])}?tab=attendance&month={salary_month}")


@login_required
@require_POST
def employee_attendance_batch(request, pk):
    """
    Batch helper to mark weekend holidays, fill remaining working days as present, or clear month.
    """
    group = _ensure_group(request)
    if not group:
        return redirect("group-select")

    employee = get_object_or_404(Employee, pk=pk)
    _verify_payroll_ownership(request, employee)
    emp_group = employee.group
    action = request.POST.get("action", "").strip()
    salary_month = request.POST.get("month", get_current_year_month()).strip()

    try:
        parts = salary_month.split("-")
        year = int(parts[0])
        month = int(parts[1])
        _, total_days = calendar.monthrange(year, month)
    except Exception:
        messages.error(request, "Invalid month provided.")
        return redirect("payroll:employee-detail", pk=pk)

    if action == "mark_fridays_holiday":
        count = 0
        for day in range(1, total_days + 1):
            d = date(year, month, day)
            if d.weekday() == 4:  # Friday
                EmployeeAttendance.objects.update_or_create(
                    employee=employee,
                    date=d,
                    defaults={"group": emp_group, "status": "Holiday", "note": "Weekly Holiday (Friday)"},
                )
                count += 1
        log_payroll_activity(emp_group, "Batch Attendance", f"Marked {count} Fridays as Holiday for {employee.name}", employee)
        messages.success(request, f"Marked {count} Fridays as Holiday for {salary_month}.")

    elif action == "mark_unmarked_present":
        existing_days = set(
            EmployeeAttendance.objects.filter(
                employee=employee, date__year=year, date__month=month
            ).values_list("date__day", flat=True)
        )
        count = 0
        for day in range(1, total_days + 1):
            d = date(year, month, day)
            if day not in existing_days and d.weekday() != 4:
                EmployeeAttendance.objects.create(
                    group=emp_group,
                    employee=employee,
                    date=d,
                    status="Present",
                    note="",
                )
                count += 1
        log_payroll_activity(emp_group, "Batch Attendance", f"Marked {count} unmarked working days as Present for {employee.name}", employee)
        messages.success(request, f"Marked {count} days as Present for {salary_month}.")

    elif action == "clear_month":
        deleted, _ = EmployeeAttendance.objects.filter(
            employee=employee, date__year=year, date__month=month
        ).delete()
        log_payroll_activity(emp_group, "Cleared Attendance", f"Cleared {deleted} attendance records for {salary_month} for {employee.name}", employee)
        messages.info(request, f"Cleared attendance records for {salary_month}.")

    return redirect(f"{reverse('payroll:employee-detail', args=[employee.id])}?tab=attendance&month={salary_month}")


@login_required
@require_POST
def reset_payroll_data(request):
    """
    Clears all Salary Management and Payroll records universally across the enterprise.
    Requires confirm_phrase == 'YES' to prevent accidental deletion.
    """
    confirm_phrase = request.POST.get("confirm_phrase", "").strip()
    if confirm_phrase != "YES":
        messages.error(request, "Confirmation phrase must be 'YES' to clear salary management data.")
        return redirect("payroll:dashboard")

    try:
        with db_transaction.atomic():
            att_count, _ = EmployeeAttendance.objects.all().delete()
            pay_count, _ = SalaryPayment.objects.all().delete()
            adv_count, _ = SalaryAdvance.objects.all().delete()
            inc_count, _ = EmployeeIncident.objects.all().delete()
            ded_count, _ = SalaryDeduction.objects.all().delete()
            doc_count, _ = EmployeeDocument.objects.all().delete()
            sal_count, _ = MonthlySalary.objects.all().delete()
            log_count, _ = PayrollActivityLog.objects.all().delete()
            emp_count, _ = Employee.objects.all().delete()

            messages.success(
                request,
                f"Successfully cleared all Universal Salary Management data. "
                f"Removed {emp_count} staff profiles and all associated attendance, payment, advance, and deduction records.",
            )
    except Exception as e:
        messages.error(request, f"Failed to reset salary management data: {str(e)}")

    return redirect("payroll:dashboard")
