from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError

from .models import BusinessPartner, PartnerTransaction


class CompanySetupForm(forms.ModelForm):
    """
    Setup and edit the single partner company profile for the active group.
    (Opening balance field removed as requested)
    """
    class Meta:
        model = BusinessPartner
        fields = [
            "code",
            "name",
            "address",
            "phone",
            "notes",
        ]
        widgets = {
            "code": forms.TextInput(attrs={"placeholder": "e.g. 100486", "class": "form-control"}),
            "name": forms.TextInput(attrs={"placeholder": "Company Full Name", "class": "form-control"}),
            "address": forms.TextInput(attrs={"placeholder": "e.g. Aafia Enterprise Ariful Islam", "class": "form-control"}),
            "phone": forms.TextInput(attrs={"placeholder": "e.g. Mokrabpur Bazar, Nangalkot, Comilla", "class": "form-control"}),
            "notes": forms.TextInput(attrs={"placeholder": "Optional notes", "class": "form-control"}),
        }

    def __init__(self, *args, group=None, **kwargs):
        self.group = group
        super().__init__(*args, **kwargs)
        if not self.instance.pk and self.group and not self.initial.get("code"):
            self.initial["code"] = "100486"

    def clean_name(self):
        name = self.cleaned_data.get("name", "").strip()
        if not name:
            raise ValidationError("Company / Partner Name is required.")
        return name

    def clean_code(self):
        code = self.cleaned_data.get("code", "").strip()
        if not code:
            raise ValidationError("Partner Code is required.")
        return code


class QuickTransactionForm(forms.ModelForm):
    """
    Direct row insertion into the active group's Business Partner Ledger.
    """
    class Meta:
        model = PartnerTransaction
        fields = [
            "date",
            "document_number",
            "document_type",
            "narration",
            "debit",
            "credit",
            "bank_cash",
            "allocation_no",
            "unallocated_amount",
        ]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date", "class": "form-control", "id": "id_tx_date"}),
            "document_number": forms.TextInput(attrs={"placeholder": "Doc No", "class": "form-control", "id": "id_document_number"}),
            "document_type": forms.Select(attrs={"class": "form-control", "id": "id_document_type"}),
            "narration": forms.TextInput(attrs={"placeholder": "Description / Narration", "class": "form-control", "id": "id_narration"}),
            "debit": forms.NumberInput(attrs={"step": "0.01", "min": "0", "placeholder": "0.00", "class": "form-control", "id": "id_debit"}),
            "credit": forms.NumberInput(attrs={"step": "0.01", "min": "0", "placeholder": "0.00", "class": "form-control", "id": "id_credit"}),
            "bank_cash": forms.TextInput(attrs={"placeholder": "e.g. Pubali Bank Limited", "class": "form-control", "id": "id_bank_cash"}),
            "allocation_no": forms.TextInput(attrs={"placeholder": "Allocation No", "class": "form-control", "id": "id_allocation_no"}),
            "unallocated_amount": forms.NumberInput(attrs={"step": "0.01", "placeholder": "0.00", "class": "form-control", "id": "id_unallocated_amount"}),
        }

    def __init__(self, *args, group=None, partner=None, **kwargs):
        self.group = group
        self.partner = partner
        super().__init__(*args, **kwargs)
        self.fields["debit"].required = False
        self.fields["credit"].required = False
        self.fields["unallocated_amount"].required = False
        if not self.instance.pk and self.group and not self.initial.get("bank_cash"):
            self.initial["bank_cash"] = "Pubali Bank Limited"

    def clean(self):
        cleaned_data = super().clean()
        debit = Decimal(str(cleaned_data.get("debit") or 0))
        credit = Decimal(str(cleaned_data.get("credit") or 0))
        doc_type = cleaned_data.get("document_type")

        if debit < 0:
            self.add_error("debit", "Debit cannot be negative.")
        if credit < 0:
            self.add_error("credit", "Credit cannot be negative.")

        if debit == 0 and credit == 0:
            raise ValidationError("Either Debit Amount or Credit Amount must be greater than zero.")

        if doc_type != PartnerTransaction.DocType.ADJUSTMENT and debit > 0 and credit > 0:
            raise ValidationError("Standard entries must be either Debit OR Credit, not both.")

        return cleaned_data
