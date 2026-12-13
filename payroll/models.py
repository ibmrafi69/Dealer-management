from decimal import Decimal
import re
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from dealers.models import Group


class Employee(models.Model):
    STATUS_CHOICES = [
        ("Active", "Active"),
        ("Inactive", "Inactive"),
    ]

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="employees",
        help_text="Business Group that employs this staff member",
    )
    employee_id = models.CharField(
        max_length=32,
        help_text="Unique employee code within group (e.g. EMP-001)",
    )
    name = models.CharField(max_length=200, help_text="Full Name")
    photo = models.TextField(
        blank=True,
        default="",
        help_text="Avatar data URI or image link",
    )
    phone = models.CharField(max_length=50, help_text="Mobile / Phone number")
    address = models.TextField(blank=True, default="", help_text="Residential Address")
    designation = models.CharField(max_length=120, help_text="Role / Job Title (e.g. Sales Representative, Manager, Driver)")
    joining_date = models.DateField(default=timezone.now, help_text="Date of joining")
    monthly_salary = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Base monthly salary in BDT (৳)",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="Active",
        help_text="Active / Inactive status",
    )
    notes = models.TextField(blank=True, default="", help_text="Internal notes")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "employee_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "employee_id"],
                name="unique_employee_per_group",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.employee_id}) - {self.designation}"

    @classmethod
    def generate_next_code(cls, group=None):
        """Generates next available sequential employee ID (e.g. EMP-001) universally."""
        existing_codes = set(
            cls.objects.all().values_list("employee_id", flat=True)
        )
        max_num = 0
        for code_str in existing_codes:
            m = re.search(r"(\d+)$", str(code_str or ""))
            if m:
                max_num = max(max_num, int(m.group(1)))
        counter = max(len(existing_codes), max_num) + 1
        code = f"EMP-{counter:03d}"
        while code in existing_codes:
            counter += 1
            code = f"EMP-{counter:03d}"
        return code


class MonthlySalary(models.Model):
    STATUS_CHOICES = [
        ("Unpaid", "Unpaid"),
        ("Partially Paid", "Partially Paid"),
        ("Fully Paid", "Fully Paid"),
    ]

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="monthly_salaries",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="monthly_salaries",
    )
    salary_month = models.CharField(
        max_length=7,
        help_text="Month formatted as YYYY-MM (e.g. 2026-11)",
    )
    base_salary = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Snapshot of base salary for this specific month",
    )
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default="Unpaid",
    )
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-salary_month", "employee__employee_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "employee", "salary_month"],
                name="unique_monthly_salary_per_employee_month",
            ),
        ]

    def __str__(self):
        return f"{self.employee.name} - {self.salary_month} ({self.status})"


class SalaryPayment(models.Model):
    TYPE_CHOICES = [
        ("Weekly", "Weekly Installment"),
        ("Partial", "Partial Salary"),
        ("Advance Adjustment", "Advance Adjustment"),
        ("Bonus", "Bonus / Festival Allowance"),
        ("Other", "Other Disbursal"),
    ]

    METHOD_CHOICES = [
        ("Cash", "Cash in Hand"),
        ("Bank Transfer", "Bank Transfer (EFT/NPSB)"),
        ("bKash", "bKash"),
        ("Nagad", "Nagad"),
        ("Rocket", "Rocket"),
    ]

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="salary_payments",
    )
    transaction_id = models.CharField(
        max_length=40,
        help_text="Unique transaction code (e.g. TXN-202611-0001)",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    salary_month = models.CharField(
        max_length=7,
        help_text="Month formatted as YYYY-MM",
    )
    payment_date = models.DateField(default=timezone.now)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Paid amount in BDT (৳)",
    )
    payment_type = models.CharField(
        max_length=40,
        choices=TYPE_CHOICES,
        default="Weekly",
    )
    payment_method = models.CharField(
        max_length=40,
        choices=METHOD_CHOICES,
        default="Cash",
    )
    reference_no = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Bank cheque no, bKash TrxID, or receipt reference",
    )
    notes = models.TextField(blank=True, default="", help_text="Remarks / Purpose")
    is_reversed = models.BooleanField(
        default=False,
        help_text="True if this payment has been cancelled/reversed",
    )
    reversal_reason = models.TextField(
        blank=True,
        default="",
        help_text="Mandatory audit explanation if transaction reversed",
    )
    reversal_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "transaction_id"],
                name="unique_payment_txn_per_group",
            ),
        ]

    def __str__(self):
        return f"{self.transaction_id} - {self.employee.name} (৳{self.amount})"

    @classmethod
    def generate_next_txn_id(cls, group=None, salary_month=""):
        """Generates next sequential transaction ID (e.g. TXN-202611-0001)."""
        clean_month = str(salary_month or "").replace("-", "")
        prefix = f"TXN-{clean_month}-"
        count = cls.objects.filter(salary_month=salary_month).count() + 1
        txn_id = f"{prefix}{count:04d}"
        while cls.objects.filter(transaction_id=txn_id).exists():
            count += 1
            txn_id = f"{prefix}{count:04d}"
        return txn_id


class SalaryAdvance(models.Model):
    STATUS_CHOICES = [
        ("Active", "Active (Unadjusted)"),
        ("Partially Adjusted", "Partially Adjusted"),
        ("Fully Adjusted", "Fully Adjusted"),
    ]

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="salary_advances",
    )
    advance_id = models.CharField(
        max_length=40,
        help_text="Unique advance ID (e.g. ADV-001)",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="advances",
    )
    advance_date = models.DateField(default=timezone.now)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Principal advance amount in BDT (৳)",
    )
    adjusted_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Amount adjusted against salary payments so far",
    )
    payment_method = models.CharField(
        max_length=40,
        default="Cash",
    )
    reason = models.TextField(blank=True, default="", help_text="Reason for advance loan")
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default="Active",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-advance_date", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "advance_id"],
                name="unique_advance_id_per_group",
            ),
        ]

    def __str__(self):
        return f"{self.advance_id} - {self.employee.name} (৳{self.amount})"

    @property
    def remaining_unadjusted(self):
        return max(Decimal("0.00"), self.amount - self.adjusted_amount)

    @classmethod
    def generate_next_advance_id(cls, group=None):
        """Generates next available sequential advance code (e.g. ADV-001)."""
        count = cls.objects.all().count() + 1
        adv_id = f"ADV-{count:03d}"
        while cls.objects.filter(advance_id=adv_id).exists():
            count += 1
            adv_id = f"ADV-{count:03d}"
        return adv_id


class SalaryDeduction(models.Model):
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="salary_deductions",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="deductions",
    )
    salary_month = models.CharField(
        max_length=7,
        help_text="Month formatted as YYYY-MM",
    )
    deduction_date = models.DateField(default=timezone.now)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Deduction amount in BDT (৳)",
    )
    reason = models.TextField(help_text="Detailed reason for deduction (e.g. 2 days absence, shortage penalty)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-deduction_date", "-id"]

    def __str__(self):
        return f"{self.employee.name} - ৳{self.amount} ({self.salary_month})"


class EmployeeIncident(models.Model):
    CATEGORY_CHOICES = [
        ("Market Cash Shortage", "Market Cash Shortage"),
        ("Product Damage", "Product Damage"),
        ("Goods Lost", "Goods Lost"),
        ("Vehicle Accident", "Vehicle Accident"),
        ("Customer Dispute", "Customer Dispute"),
        ("Other", "Other"),
    ]

    STATUS_CHOICES = [
        ("Pending", "Pending Review"),
        ("Under Investigation", "Under Investigation"),
        ("Deducted from Salary", "Deducted from Salary"),
        ("Waived", "Waived"),
        ("Resolved", "Resolved"),
    ]

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="employee_incidents",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="incidents",
    )
    incident_date = models.DateField(default=timezone.now)
    category = models.CharField(
        max_length=50,
        choices=CATEGORY_CHOICES,
        default="Market Cash Shortage",
    )
    title = models.CharField(max_length=200, help_text="Short summary (e.g. Challan #412 Shortage)")
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Shortage or damage amount in BDT",
    )
    description = models.TextField(help_text="Full explanation of what happened")
    status = models.CharField(
        max_length=40,
        choices=STATUS_CHOICES,
        default="Pending",
    )
    action_taken = models.TextField(blank=True, default="", help_text="Action notes taken by management")
    salary_deduction = models.ForeignKey(
        SalaryDeduction,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="source_incident",
        help_text="Salary deduction created from this incident",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-incident_date", "-id"]

    def __str__(self):
        return f"[{self.category}] {self.title} - {self.employee.name} (৳{self.amount})"


class EmployeeDocument(models.Model):
    DOC_TYPES = [
        ("National ID (NID)", "National ID (NID)"),
        ("Passport", "Passport"),
        ("Father's NID", "Father's NID"),
        ("Mother's NID", "Mother's NID"),
        ("Driving License", "Driving License"),
        ("Birth Certificate", "Birth Certificate"),
        ("Nominee / Guarantor NID", "Nominee / Guarantor NID"),
        ("Academic Certificate", "Academic Certificate"),
        ("Appointment Letter", "Appointment Letter"),
        ("Other", "Other Document"),
    ]

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="employee_documents",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    document_type = models.CharField(max_length=60, choices=DOC_TYPES, default="National ID (NID)")
    title = models.CharField(max_length=200)
    document_number = models.CharField(max_length=100, blank=True, default="", help_text="Document Number / ID No (optional)")
    file = models.FileField(upload_to="payroll_documents/%Y/%m/", blank=True, null=True)
    file_data = models.TextField(blank=True, default="", help_text="Base64 data or external link")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.title} ({self.document_type}) - {self.employee.name}"


class PayrollActivityLog(models.Model):
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="payroll_activity_logs",
    )
    action = models.CharField(max_length=120)
    details = models.TextField()
    employee = models.ForeignKey(
        Employee,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp", "-id"]

    def __str__(self):
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M')}] {self.action}: {self.details[:60]}"


class EmployeeAttendance(models.Model):
    STATUS_CHOICES = [
        ("Present", "Present"),
        ("Absent", "Absent"),
        ("Holiday", "Holiday"),
    ]

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="employee_attendances",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="attendances",
    )
    date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="Present",
    )
    note = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Attendance note / remarks (e.g. Leave reason, half-day, holiday name)",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "date"],
                name="unique_employee_attendance_date",
            ),
        ]

    def __str__(self):
        return f"{self.employee.name} - {self.date} ({self.status})"
