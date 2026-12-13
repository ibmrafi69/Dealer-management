from datetime import date, datetime
from decimal import Decimal
from django.db import transaction as db_transaction
from django.db.models import Sum, Count, Q
from django.utils import timezone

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
import calendar

ZERO = Decimal("0.00")


def log_payroll_activity(group, action, details, employee=None):
    """Helper to record audit trail in PayrollActivityLog."""
    try:
        target_group = getattr(employee, "group", None) or group
        PayrollActivityLog.objects.create(
            group=target_group,
            action=action,
            details=details,
            employee=employee,
        )
    except Exception:
        pass


def get_current_year_month():
    """Returns current month formatted as YYYY-MM."""
    now = timezone.now().date()
    return f"{now.year:04d}-{now.month:02d}"


def get_employee_month_salary(group, employee, salary_month):
    """
    Calculates or retrieves the salary snapshot and live balance for an employee in a specific month.
    Working-day based calculation:
    - Standard holidays: all Fridays in the month (e.g. 4 Fridays in Nov 2026).
    - Standard working days = total_days_in_month - fridays_in_month (e.g. 30 - 4 = 26).
    - Daily Rate = base_salary / standard_working_days.
    - Absenteeism deduction: absent_days * Daily Rate.
    - Holiday / Friday duty (Overtime): if an employee works on a Friday / Holiday,
      overtime pay = overtime_days * Daily Rate is added to their salary!
    - Gross Earned Salary = Base Salary - Absenteeism Deduction + Overtime Pay.
    - Net Payable = max(0, Gross Earned Salary - Manual Deductions).
    - Also keeps the MonthlySalary table status in sync.
    """
    try:
        parts = salary_month.split("-")
        y = int(parts[0])
        m = int(parts[1])
        _, days_in_month = calendar.monthrange(y, m)
    except Exception:
        now = timezone.localdate()
        y = now.year
        m = now.month
        salary_month = f"{y:04d}-{m:02d}"
        _, days_in_month = calendar.monthrange(y, m)

    # Count total Fridays in this month (standard weekly holidays)
    total_fridays = sum(
        1 for d in range(1, days_in_month + 1)
        if date(y, m, d).weekday() == 4
    )
    working_days = max(1, days_in_month - total_fridays)

    # 1. Get or create snapshot record for base salary
    monthly_record = MonthlySalary.objects.filter(
        employee=employee,
        salary_month=salary_month,
    ).first()

    if not monthly_record:
        monthly_record = MonthlySalary.objects.create(
            group=employee.group,
            employee=employee,
            salary_month=salary_month,
            base_salary=employee.monthly_salary,
            status="Unpaid",
            notes="",
        )

    base_salary = Decimal(str(monthly_record.base_salary or ZERO))

    # Daily rate based on working days: base_salary / working_days
    if working_days > 0:
        per_day_salary = (base_salary / Decimal(working_days)).quantize(Decimal("0.01"))
    else:
        per_day_salary = ZERO

    # 2. Attendance & Absent deduction calculation
    attendances_qs = EmployeeAttendance.objects.filter(
        employee=employee,
        date__year=y,
        date__month=m,
    )
    att_by_date = {att.date: att for att in attendances_qs}

    absent_days = 0
    overtime_days = 0
    present_days = 0
    holiday_days = 0

    for d in range(1, days_in_month + 1):
        cur_date = date(y, m, d)
        is_friday = (cur_date.weekday() == 4)
        att = att_by_date.get(cur_date)
        status = att.status if att else ""

        if is_friday:
            if status in ("Present", "Overtime"):
                # Worked on Friday = Overtime duty!
                overtime_days += 1
                present_days += 1
            elif status == "Holiday" or not status:
                holiday_days += 1
            elif status == "Absent":
                # Friday off recorded as absent (no deduction as it's a weekend)
                pass
        else:
            if status == "Absent":
                absent_days += 1
            elif status == "Present":
                present_days += 1
            elif status == "Overtime":
                overtime_days += 1
                present_days += 1
            elif status == "Holiday":
                holiday_days += 1

    # Absenteeism deduction: absent_days * per_day_salary
    absent_deduction = (Decimal(absent_days) * per_day_salary).quantize(Decimal("0.01"))

    # Overtime pay: overtime_days * per_day_salary (added to salary)
    overtime_pay = (Decimal(overtime_days) * per_day_salary).quantize(Decimal("0.01"))

    # Gross earned salary
    gross_earned_salary = max(ZERO, base_salary - absent_deduction + overtime_pay)

    # 3. Total active payments in this month (is_reversed=False)
    payments_agg = SalaryPayment.objects.filter(
        employee=employee,
        salary_month=salary_month,
        is_reversed=False,
    ).aggregate(
        total_paid=Sum("amount"),
        payment_count=Count("id"),
    )
    total_paid = Decimal(str(payments_agg["total_paid"] or ZERO))
    payment_count = payments_agg["payment_count"] or 0

    # 4. Total manual deductions in this month
    deductions_agg = SalaryDeduction.objects.filter(
        employee=employee,
        salary_month=salary_month,
    ).aggregate(
        total_deductions=Sum("amount"),
        deduction_count=Count("id"),
    )
    manual_deductions = Decimal(str(deductions_agg["total_deductions"] or ZERO))
    deduction_count = deductions_agg["deduction_count"] or 0

    total_deductions = absent_deduction + manual_deductions

    # 5. Mathematical net payable & remaining salary
    net_payable = max(ZERO, gross_earned_salary - manual_deductions)
    remaining_salary = max(ZERO, net_payable - total_paid)

    # 6. Determine status
    if total_paid >= net_payable and net_payable > ZERO:
        computed_status = "Fully Paid"
    elif total_paid > ZERO:
        computed_status = "Partially Paid"
    elif net_payable == ZERO and base_salary > ZERO:
        computed_status = "Fully Paid"  # Fully covered by deductions
    else:
        computed_status = "Unpaid"

    if monthly_record.status != computed_status:
        monthly_record.status = computed_status
        monthly_record.save(update_fields=["status", "updated_at"])

    # Advance balance
    advance_summary = get_employee_advance_summary(group, employee)

    return {
        "monthly_salary_id": monthly_record.id,
        "employee": employee,
        "employee_id": employee.id,
        "employee_code": employee.employee_id,
        "name": employee.name,
        "designation": employee.designation,
        "phone": employee.phone,
        "photo": employee.photo,
        "employee_status": employee.status,
        "salary_month": salary_month,
        "days_in_month": days_in_month,
        "total_fridays": total_fridays,
        "working_days": working_days,
        "present_days": present_days,
        "absent_days": absent_days,
        "holiday_days": holiday_days,
        "overtime_days": overtime_days,
        "per_day_salary": per_day_salary,
        "base_salary": base_salary,
        "absent_deduction": absent_deduction,
        "overtime_pay": overtime_pay,
        "gross_earned_salary": gross_earned_salary,
        "manual_deductions": manual_deductions,
        "total_deductions": total_deductions,
        "deduction_count": deduction_count,
        "net_payable": net_payable,
        "total_paid": total_paid,
        "payment_count": payment_count,
        "remaining_salary": remaining_salary,
        "advance_balance": advance_summary["advance_balance"],
        "status": computed_status,
    }


def get_employee_advance_summary(group, employee):
    """Calculates overall advance loan balance for an employee."""
    agg = SalaryAdvance.objects.filter(
        employee=employee,
    ).aggregate(
        total_advances=Sum("amount"),
        total_adjusted=Sum("adjusted_amount"),
    )
    total_advances = Decimal(str(agg["total_advances"] or ZERO))
    total_adjusted = Decimal(str(agg["total_adjusted"] or ZERO))
    advance_balance = max(ZERO, total_advances - total_adjusted)

    return {
        "total_advances": total_advances,
        "total_adjusted": total_adjusted,
        "advance_balance": advance_balance,
    }


def get_monthly_salary_sheet(group, salary_month, search="", status_filter="", designation_filter=""):
    """
    Returns complete monthly salary matrix for all staff universally with financial aggregates.
    """
    # Active staff or staff with monthly salary records in this month
    employees_qs = Employee.objects.filter(
        Q(status="Active") | Q(monthly_salaries__salary_month=salary_month)
    ).distinct()

    if designation_filter and designation_filter != "all":
        employees_qs = employees_qs.filter(designation=designation_filter)

    if search:
        term = search.strip()
        employees_qs = employees_qs.filter(
            Q(name__icontains=term) | Q(employee_id__icontains=term) | Q(phone__icontains=term)
        )

    employees = list(employees_qs.order_by("employee_id"))

    records = [get_employee_month_salary(emp.group, emp, salary_month) for emp in employees]

    if status_filter and status_filter != "all":
        records = [r for r in records if r["status"].lower() == status_filter.lower()]

    totals = {
        "month": salary_month,
        "total_employees": len(records),
        "total_base_expense": sum(r["base_salary"] for r in records) or ZERO,
        "total_overtime_pay": sum(r.get("overtime_pay", ZERO) for r in records) or ZERO,
        "total_absent_deductions": sum(r["absent_deduction"] for r in records) or ZERO,
        "total_manual_deductions": sum(r["manual_deductions"] for r in records) or ZERO,
        "total_deductions": sum(r["total_deductions"] for r in records) or ZERO,
        "total_net_payable": sum(r["net_payable"] for r in records) or ZERO,
        "total_paid": sum(r["total_paid"] for r in records) or ZERO,
        "total_remaining": sum(r["remaining_salary"] for r in records) or ZERO,
        "fully_paid_count": len([r for r in records if r["status"] == "Fully Paid"]),
        "partially_paid_count": len([r for r in records if r["status"] == "Partially Paid"]),
        "unpaid_count": len([r for r in records if r["status"] == "Unpaid"]),
    }

    return {
        "records": records,
        "totals": totals,
    }


def initialize_month_salaries(group, salary_month):
    """Initializes snapshot for all active employees universally for given month."""
    active_employees = Employee.objects.filter(status="Active")
    created_count = 0
    for emp in active_employees:
        if not MonthlySalary.objects.filter(employee=emp, salary_month=salary_month).exists():
            MonthlySalary.objects.create(
                group=emp.group,
                employee=emp,
                salary_month=salary_month,
                base_salary=emp.monthly_salary,
                status="Unpaid",
                notes="",
            )
            created_count += 1

    log_payroll_activity(
        group=group,
        action="Salary Month Initialized",
        details=f"Initialized {salary_month} salary sheets for {created_count} active employees.",
    )
    return created_count


def record_payment(group, employee, salary_month, amount, payment_date, payment_type, payment_method, reference_no="", notes=""):
    """
    Records an installment or partial salary payment with optional advance adjustment.
    """
    amount = Decimal(str(amount))
    if amount <= ZERO:
        raise ValueError("Payment amount must be greater than zero.")

    target_group = employee.group
    txn_id = SalaryPayment.generate_next_txn_id(target_group, salary_month)

    with db_transaction.atomic():
        payment = SalaryPayment.objects.create(
            group=target_group,
            transaction_id=txn_id,
            employee=employee,
            salary_month=salary_month,
            payment_date=payment_date,
            amount=amount,
            payment_type=payment_type,
            payment_method=payment_method,
            reference_no=reference_no.strip(),
            notes=notes.strip(),
        )

        # If advance adjustment, adjust against active advances FIFO
        if payment_type == "Advance Adjustment":
            remaining_to_adjust = amount
            active_advances = SalaryAdvance.objects.filter(
                employee=employee,
            ).exclude(status="Fully Adjusted").order_by("advance_date", "id")

            for adv in active_advances:
                if remaining_to_adjust <= ZERO:
                    break
                unadjusted = adv.amount - adv.adjusted_amount
                chunk = min(remaining_to_adjust, unadjusted)
                new_adjusted = adv.adjusted_amount + chunk
                new_status = "Fully Adjusted" if new_adjusted >= adv.amount else "Partially Adjusted"

                adv.adjusted_amount = new_adjusted
                adv.status = new_status
                adv.save(update_fields=["adjusted_amount", "status"])

                remaining_to_adjust -= chunk

        # Keep monthly salary status synchronized
        get_employee_month_salary(group, employee, salary_month)

        log_payroll_activity(
            group=group,
            action="Payment Recorded",
            details=f"Disbursed ৳{amount:,.2f} to {employee.name} ({txn_id}) via {payment_method} for {salary_month} [{payment_type}]",
            employee=employee,
        )

    return payment


def reverse_payment(payment, reason):
    """
    Reverses a payment transaction and unwinds advance adjustments if applicable.
    """
    if payment.is_reversed:
        raise ValueError("This payment has already been reversed.")

    if not reason or not reason.strip():
        raise ValueError("A valid reason is required to reverse a payment transaction.")

    group = payment.group
    employee = payment.employee

    with db_transaction.atomic():
        payment.is_reversed = True
        payment.reversal_reason = reason.strip()
        payment.reversal_date = timezone.now()
        payment.save(update_fields=["is_reversed", "reversal_reason", "reversal_date"])

        # Unwind advance adjustments in reverse chronological order
        if payment.payment_type == "Advance Adjustment":
            amount_to_restore = payment.amount
            adjusted_advances = SalaryAdvance.objects.filter(
                employee=employee,
                adjusted_amount__gt=ZERO,
            ).order_by("-advance_date", "-id")

            for adv in adjusted_advances:
                if amount_to_restore <= ZERO:
                    break
                unadjust_chunk = min(amount_to_restore, adv.adjusted_amount)
                new_adjusted = adv.adjusted_amount - unadjust_chunk
                new_status = "Active" if new_adjusted <= ZERO else "Partially Adjusted"

                adv.adjusted_amount = new_adjusted
                adv.status = new_status
                adv.save(update_fields=["adjusted_amount", "status"])

                amount_to_restore -= unadjust_chunk

        # Recalculate monthly status
        get_employee_month_salary(group, employee, payment.salary_month)

        log_payroll_activity(
            group=group,
            action="Payment Reversed",
            details=f"Reversed transaction {payment.transaction_id} (৳{payment.amount:,.2f}) for {employee.name}. Reason: {reason.strip()}",
            employee=employee,
        )

    return payment


def record_advance(group, employee, advance_date, amount, payment_method="Cash", reason=""):
    """Records a new salary advance loan."""
    amount = Decimal(str(amount))
    if amount <= ZERO:
        raise ValueError("Advance amount must be greater than zero.")

    target_group = employee.group
    adv_id = SalaryAdvance.generate_next_advance_id(target_group)

    with db_transaction.atomic():
        advance = SalaryAdvance.objects.create(
            group=target_group,
            advance_id=adv_id,
            employee=employee,
            advance_date=advance_date,
            amount=amount,
            adjusted_amount=ZERO,
            payment_method=payment_method,
            reason=reason.strip(),
            status="Active",
        )

        log_payroll_activity(
            group=target_group,
            action="Advance Given",
            details=f"Disbursed advance loan of ৳{amount:,.2f} to {employee.name} ({adv_id})",
            employee=employee,
        )

    return advance


def record_deduction(group, employee, salary_month, deduction_date, amount, reason):
    """Records a salary deduction for an employee in a specific month."""
    amount = Decimal(str(amount))
    if amount <= ZERO:
        raise ValueError("Deduction amount must be greater than zero.")

    target_group = employee.group
    with db_transaction.atomic():
        deduction = SalaryDeduction.objects.create(
            group=target_group,
            employee=employee,
            salary_month=salary_month,
            deduction_date=deduction_date,
            amount=amount,
            reason=reason.strip(),
        )

        get_employee_month_salary(target_group, employee, salary_month)

        log_payroll_activity(
            group=target_group,
            action="Deduction Added",
            details=f"Applied deduction of ৳{amount:,.2f} to {employee.name} for {salary_month}. Reason: {reason.strip()}",
            employee=employee,
        )

    return deduction


def convert_incident_to_deduction(incident, salary_month, amount=None, reason=""):
    """Converts an employee market shortage/incident into a salary deduction."""
    deduct_amount = Decimal(str(amount)) if amount is not None else incident.amount
    if deduct_amount <= ZERO:
        raise ValueError("Deduction amount must be greater than zero.")

    deduct_reason = reason.strip() or f"{incident.category}: {incident.title}"
    deduction_date = timezone.now().date()

    with db_transaction.atomic():
        deduction = SalaryDeduction.objects.create(
            group=incident.group,
            employee=incident.employee,
            salary_month=salary_month,
            deduction_date=deduction_date,
            amount=deduct_amount,
            reason=deduct_reason,
        )

        action_note = f"Deducted ৳{deduct_amount:,.2f} from {salary_month} salary. {incident.action_taken}".strip()
        incident.status = "Deducted from Salary"
        incident.action_taken = action_note
        incident.salary_deduction = deduction
        incident.save(update_fields=["status", "action_taken", "salary_deduction", "updated_at"])

        get_employee_month_salary(incident.group, incident.employee, salary_month)

        log_payroll_activity(
            group=incident.group,
            action="Shortage Deducted",
            details=f"Converted incident #{incident.id} ({incident.title} - ৳{deduct_amount:,.2f}) into salary deduction for {salary_month}",
            employee=incident.employee,
        )

    return deduction


def get_dashboard_analytics(group, salary_month):
    """Aggregates metrics, trends, and recent transactions universally across all employees."""
    total_staff = Employee.objects.all().count()
    active_staff = Employee.objects.filter(status="Active").count()

    sheet = get_monthly_salary_sheet(group, salary_month)
    totals = sheet["totals"]

    # 6-Month comparative trend
    today = timezone.now().date()
    monthly_trend = []
    for i in range(5, -1, -1):
        # Calculate month i months ago
        year = today.year
        month = today.month - i
        while month <= 0:
            month += 12
            year -= 1
        m_str = f"{year:04d}-{month:02d}"
        m_label = datetime(year, month, 1).strftime("%b '%y")

        base_sum = MonthlySalary.objects.filter(
            salary_month=m_str
        ).aggregate(s=Sum("base_salary"))["s"] or ZERO

        paid_sum = SalaryPayment.objects.filter(
            salary_month=m_str, is_reversed=False
        ).aggregate(s=Sum("amount"))["s"] or ZERO

        monthly_trend.append({
            "month": m_str,
            "label": m_label,
            "expense": float(base_sum),
            "paid": float(paid_sum),
        })

    # Payment methods distribution
    methods_qs = SalaryPayment.objects.filter(
        is_reversed=False
    ).values("payment_method").annotate(
        count=Count("id"),
        total=Sum("amount"),
    ).order_by("-total")

    # Recent transactions
    recent_transactions = SalaryPayment.objects.all().select_related("employee").order_by("-payment_date", "-id")[:6]

    # Recent activity logs
    recent_activities = PayrollActivityLog.objects.all().select_related("employee").order_by("-timestamp", "-id")[:8]

    return {
        "current_month": salary_month,
        "cards": {
            "total_employees": total_staff,
            "active_employees": active_staff,
            "total_monthly_expense": totals["total_base_expense"],
            "total_net_payable": totals["total_net_payable"],
            "total_salary_paid": totals["total_paid"],
            "total_outstanding_salary": totals["total_remaining"],
            "pending_payments_count": totals["partially_paid_count"] + totals["unpaid_count"],
            "fully_paid_count": totals["fully_paid_count"],
        },
        "monthly_trend": monthly_trend,
        "payment_methods": list(methods_qs),
        "recent_transactions": recent_transactions,
        "recent_activities": recent_activities,
        "top_records": sheet["records"][:8],
    }


def get_employee_attendance_calendar(group, employee, salary_month=None):
    """
    Returns monthly attendance calendar data and aggregated stats for an employee.
    Includes day-by-day status (Present, Absent, Holiday, Unmarked) and notes.
    """
    if not salary_month:
        salary_month = get_current_year_month()

    try:
        parts = salary_month.split("-")
        year = int(parts[0])
        month = int(parts[1])
        if not (1 <= month <= 12):
            raise ValueError
    except Exception:
        now = timezone.localdate()
        year = now.year
        month = now.month
        salary_month = f"{year:04d}-{month:02d}"

    # Previous and Next Month strings
    if month == 1:
        prev_month = f"{year - 1:04d}-12"
    else:
        prev_month = f"{year:04d}-{month - 1:02d}"

    if month == 12:
        next_month = f"{year + 1:04d}-01"
    else:
        next_month = f"{year:04d}-{month + 1:02d}"

    month_name = calendar.month_name[month]
    month_title = f"{month_name} {year}"
    _, total_days = calendar.monthrange(year, month)

    # Calculate standard weekly holidays (Fridays) and working days
    total_fridays = sum(
        1 for d in range(1, total_days + 1)
        if date(year, month, d).weekday() == 4
    )
    working_days = max(1, total_days - total_fridays)

    attendances_qs = EmployeeAttendance.objects.filter(
        employee=employee,
        date__year=year,
        date__month=month,
    )
    att_by_day = {att.date.day: att for att in attendances_qs}

    present_count = 0
    absent_count = 0
    holiday_count = 0
    overtime_count = 0

    for d in range(1, total_days + 1):
        cur_date = date(year, month, d)
        is_friday = (cur_date.weekday() == 4)
        att = att_by_day.get(d)
        status = att.status if att else ""

        if is_friday:
            if status in ("Present", "Overtime"):
                overtime_count += 1
                present_count += 1
            elif status == "Holiday" or not status:
                holiday_count += 1
        else:
            if status == "Present":
                present_count += 1
            elif status == "Absent":
                absent_count += 1
            elif status == "Overtime":
                overtime_count += 1
                present_count += 1
            elif status == "Holiday":
                holiday_count += 1

    marked_count = sum(1 for att in att_by_day.values() if att.status in ("Present", "Absent", "Holiday", "Overtime"))
    unmarked_count = max(0, total_days - marked_count)

    working_days_recorded = present_count + absent_count
    attendance_rate = 0.0
    if working_days_recorded > 0:
        attendance_rate = round((present_count / working_days_recorded) * 100, 1)

    today = timezone.localdate()

    # Bangladesh standard week starts on Saturday:
    # 0: Saturday, 1: Sunday, 2: Monday, 3: Tuesday, 4: Wednesday, 5: Thursday, 6: Friday
    cal = calendar.Calendar(firstweekday=5)  # 5 = Saturday
    day_headers = [
        {"code": "SAT", "name": "Saturday", "is_weekend": False},
        {"code": "SUN", "name": "Sunday", "is_weekend": False},
        {"code": "MON", "name": "Monday", "is_weekend": False},
        {"code": "TUE", "name": "Tuesday", "is_weekend": False},
        {"code": "WED", "name": "Wednesday", "is_weekend": False},
        {"code": "THU", "name": "Thursday", "is_weekend": False},
        {"code": "FRI", "name": "Friday", "is_weekend": True},
    ]

    month_days = cal.monthdayscalendar(year, month)
    weeks = []
    for week in month_days:
        week_days = []
        for col_idx, day_num in enumerate(week):
            if day_num == 0:
                week_days.append({
                    "day": None,
                    "date_str": "",
                    "is_today": False,
                    "is_friday": (col_idx == 6),
                    "is_overtime": False,
                    "status": "",
                    "note": "",
                    "attendance": None,
                })
            else:
                day_date = date(year, month, day_num)
                date_str = day_date.strftime("%Y-%m-%d")
                att = att_by_day.get(day_num)
                is_friday = (day_date.weekday() == 4)
                status = att.status if att else ""
                is_overtime = (is_friday and status in ("Present", "Overtime")) or (status == "Overtime")
                week_days.append({
                    "day": day_num,
                    "date": day_date,
                    "date_str": date_str,
                    "is_today": (day_date == today),
                    "is_friday": is_friday,
                    "is_overtime": is_overtime,
                    "status": status,
                    "note": att.note if att else "",
                    "attendance": att,
                })
        weeks.append(week_days)

    return {
        "salary_month": salary_month,
        "year": year,
        "month": month,
        "month_name": month_name,
        "month_title": month_title,
        "prev_month": prev_month,
        "next_month": next_month,
        "total_days": total_days,
        "total_fridays": total_fridays,
        "working_days": working_days,
        "present_count": present_count,
        "absent_count": absent_count,
        "holiday_count": holiday_count,
        "overtime_count": overtime_count,
        "unmarked_count": unmarked_count,
        "marked_count": marked_count,
        "attendance_rate": attendance_rate,
        "day_headers": day_headers,
        "weeks": weeks,
    }
