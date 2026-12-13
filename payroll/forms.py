import base64
import io
from decimal import Decimal
from django import forms
from django.utils import timezone
from PIL import Image

from .models import (
    Employee,
    SalaryPayment,
    SalaryAdvance,
    SalaryDeduction,
    EmployeeIncident,
    EmployeeDocument,
)


class EmployeeForm(forms.ModelForm):
    photo_file = forms.FileField(
        required=False,
        widget=forms.FileInput(attrs={"class": "form-input", "accept": "image/*", "id": "staff_photo_input"}),
        label="Staff Photo / Picture",
    )
    remove_photo = forms.BooleanField(
        required=False,
        widget=forms.HiddenInput(attrs={"id": "staff_remove_photo_input"}),
    )

    class Meta:
        model = Employee
        fields = [
            "employee_id",
            "name",
            "phone",
            "designation",
            "monthly_salary",
            "joining_date",
            "status",
            "address",
            "notes",
        ]
        widgets = {
            "employee_id": forms.TextInput(attrs={"class": "form-input", "placeholder": "e.g. EMP-001 (leave blank to auto-generate)"}),
            "name": forms.TextInput(attrs={"class": "form-input", "placeholder": "Full name of staff"}),
            "phone": forms.TextInput(attrs={"class": "form-input", "placeholder": "018..."}),
            "designation": forms.TextInput(attrs={"class": "form-input", "placeholder": "e.g. Sales Representative, Manager, Driver"}),
            "monthly_salary": forms.NumberInput(attrs={"class": "form-input", "step": "100", "min": "0"}),
            "joining_date": forms.DateInput(attrs={"class": "form-input", "type": "date"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "address": forms.Textarea(attrs={"class": "form-textarea", "rows": 2, "placeholder": "Village/Area, Thana, District"}),
            "notes": forms.Textarea(attrs={"class": "form-textarea", "rows": 2, "placeholder": "Internal remarks or emergency contacts"}),
        }

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.group = group
        self.fields["employee_id"].required = False
        if not self.instance.pk and not self.initial.get("employee_id"):
            self.fields["employee_id"].initial = Employee.generate_next_code(group)

    def clean_employee_id(self):
        code = self.cleaned_data.get("employee_id", "").strip()
        if not code:
            code = Employee.generate_next_code(self.group)
        qs = Employee.objects.filter(employee_id=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(f'Employee ID "{code}" is already in use.')
        return code

    def save(self, commit=True):
        employee = super().save(commit=False)

        # Handle removing photo
        if self.cleaned_data.get("remove_photo"):
            employee.photo = ""

        # Handle new photo upload
        photo_file = self.cleaned_data.get("photo_file")
        if photo_file:
            try:
                img = Image.open(photo_file)
                # Convert to RGB (in case of RGBA/PNG)
                if img.mode in ("RGBA", "P"):
                    img = img.convert("RGB")
                # Optimize to max 500x500 box
                img.thumbnail((500, 500), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=85, optimize=True)
                b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")
                employee.photo = f"data:image/jpeg;base64,{b64_str}"
            except Exception:
                pass

        if commit:
            employee.save()
        return employee


class SalaryPaymentForm(forms.Form):
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Employee",
    )
    salary_month = forms.CharField(
        max_length=7,
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "YYYY-MM"}),
        label="Salary Month",
    )
    payment_date = forms.DateField(
        initial=timezone.now,
        widget=forms.DateInput(attrs={"class": "form-input", "type": "date"}),
        label="Payment Date",
    )
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("1.00"),
        widget=forms.NumberInput(attrs={"class": "form-input", "step": "100", "id": "payment_amount_input"}),
        label="Disbursed Amount (৳)",
    )
    payment_type = forms.ChoiceField(
        choices=SalaryPayment.TYPE_CHOICES,
        initial="Weekly",
        widget=forms.Select(attrs={"class": "form-select", "id": "payment_type_select"}),
        label="Payment Type",
    )
    payment_method = forms.ChoiceField(
        choices=SalaryPayment.METHOD_CHOICES,
        initial="Cash",
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Payment Method",
    )
    reference_no = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "Cheque No / bKash TrxID / Voucher #"}),
        label="Reference / Cheque / TrxID",
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-textarea", "rows": 2, "placeholder": "Remarks (optional)"}),
        label="Notes",
    )

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = Employee.objects.all().order_by("status", "name")


class SalaryAdvanceForm(forms.Form):
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Employee",
    )
    advance_date = forms.DateField(
        initial=timezone.now,
        widget=forms.DateInput(attrs={"class": "form-input", "type": "date"}),
        label="Advance Disbursal Date",
    )
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("1.00"),
        widget=forms.NumberInput(attrs={"class": "form-input", "step": "100"}),
        label="Loan / Advance Amount (৳)",
    )
    payment_method = forms.ChoiceField(
        choices=SalaryPayment.METHOD_CHOICES,
        initial="Cash",
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Disbursed Via",
    )
    reason = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-textarea", "rows": 2, "placeholder": "Reason for advance loan"}),
        label="Reason / Purpose",
    )

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = Employee.objects.filter(status="Active").order_by("name")


class SalaryDeductionForm(forms.Form):
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Employee",
    )
    salary_month = forms.CharField(
        max_length=7,
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "YYYY-MM"}),
        label="Deduct from Salary Month",
    )
    deduction_date = forms.DateField(
        initial=timezone.now,
        widget=forms.DateInput(attrs={"class": "form-input", "type": "date"}),
        label="Deduction Date",
    )
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("1.00"),
        widget=forms.NumberInput(attrs={"class": "form-input", "step": "50"}),
        label="Deduction Amount (৳)",
    )
    reason = forms.CharField(
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "Reason (e.g. 2 days absence, shortage penalty)"}),
        label="Reason for Deduction",
    )

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = Employee.objects.all().order_by("name")


class EmployeeIncidentForm(forms.ModelForm):
    class Meta:
        model = EmployeeIncident
        fields = [
            "employee",
            "incident_date",
            "category",
            "title",
            "amount",
            "description",
            "status",
            "action_taken",
        ]
        widgets = {
            "employee": forms.Select(attrs={"class": "form-select"}),
            "incident_date": forms.DateInput(attrs={"class": "form-input", "type": "date"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "title": forms.TextInput(attrs={"class": "form-input", "placeholder": "e.g. Challan #412 Cash Shortage"}),
            "amount": forms.NumberInput(attrs={"class": "form-input", "step": "50", "min": "0"}),
            "description": forms.Textarea(attrs={"class": "form-textarea", "rows": 3, "placeholder": "Explain the shortage or incident in detail..."}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "action_taken": forms.Textarea(attrs={"class": "form-textarea", "rows": 2, "placeholder": "Management decision or actions taken"}),
        }

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = Employee.objects.all().order_by("status", "name")


class PaymentReversalForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={
            "class": "form-textarea",
            "rows": 3,
            "placeholder": "Explain why this transaction is being reversed (mandatory for audit)...",
        }),
        label="Audit Reversal Reason",
    )


class IncidentDeductForm(forms.Form):
    salary_month = forms.CharField(
        max_length=7,
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "YYYY-MM"}),
        label="Salary Month to Deduct",
    )
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("1.00"),
        widget=forms.NumberInput(attrs={"class": "form-input"}),
        label="Deduction Amount (৳)",
    )
    reason = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "Optional customized reason"}),
        label="Deduction Reason",
    )


class EmployeeDocumentForm(forms.ModelForm):
    class Meta:
        model = EmployeeDocument
        fields = ["document_type", "title", "document_number", "file", "notes"]
        widgets = {
            "document_type": forms.Select(attrs={"class": "form-select", "id": "doc_type_select"}),
            "title": forms.TextInput(attrs={"class": "form-input", "id": "doc_title_input", "placeholder": "e.g. Staff Smart NID Front & Back, Father's NID"}),
            "document_number": forms.TextInput(attrs={"class": "form-input", "id": "doc_number_input", "placeholder": "e.g. NID No / Passport No (optional)"}),
            "file": forms.FileInput(attrs={"class": "form-input", "accept": ".jpg,.jpeg,.png,.webp,.pdf", "id": "doc_file_input"}),
            "notes": forms.Textarea(attrs={"class": "form-textarea", "rows": 2, "placeholder": "Additional notes (optional)"}),
        }
