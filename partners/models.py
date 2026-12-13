from decimal import Decimal
import re

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from dealers.models import Group


class BusinessPartner(models.Model):
    """
    Company / Business Partner profile for the active group.
    Each group configures its partner company profile once.
    """
    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="business_partners",
        help_text="Business Group that owns this partner profile",
    )
    name = models.CharField(
        max_length=200,
        help_text="Partner Name / Company Name (e.g. New Zealand Dairy Products Bangladesh Ltd.)",
    )
    code = models.CharField(
        max_length=50,
        help_text="Partner Code (e.g. 100486)",
    )
    phone = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Phone Number / Contact Location",
    )
    address = models.TextField(
        blank=True,
        default="",
        help_text="Partner Address",
    )
    opening_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Base initial opening balance before recorded ledger transactions",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Active status",
    )
    notes = models.TextField(
        blank=True,
        default="",
        help_text="Notes / Remarks",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "code"],
                name="unique_group_partner_code",
            ),
            models.UniqueConstraint(
                fields=["group", "name"],
                name="unique_group_partner_name",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"

    def clean(self):
        super().clean()
        self.name = self.name.strip() if self.name else ""
        self.code = self.code.strip() if self.code else ""
        if not self.name:
            raise ValidationError({"name": "Company / Partner Name is required."})
        if not self.code:
            raise ValidationError({"code": "Partner Code is required."})

    @classmethod
    def get_for_group(cls, group):
        """Get the single partner company configured for this group."""
        return cls.objects.filter(group=group).first()

    @classmethod
    def next_partner_code(cls, group):
        """Safe default code generation if none provided."""
        if not group or not group.pk:
            return "100486"
        clean_name = re.sub(r"[^A-Za-z0-9]", "", group.name or "")
        abbr = (clean_name[:3] if len(clean_name) >= 3 else f"{clean_name}GRP")[:3].upper()
        prefix = f"BP-{abbr}-"
        existing = cls.objects.filter(group=group, code__startswith=prefix).values_list("code", flat=True)
        max_num = 1000
        for val in existing:
            m = re.search(r"(\d+)$", val)
            if m:
                max_num = max(max_num, int(m.group(1)))
        candidate_num = max_num + 1
        while cls.objects.filter(group=group, code=f"{prefix}{candidate_num:04d}").exists():
            candidate_num += 1
        return f"{prefix}{candidate_num:04d}"

    def get_current_balance(self):
        from .services import get_partner_current_balance
        return get_partner_current_balance(self)


class PartnerTransaction(models.Model):
    class DocType(models.TextChoices):
        PAYMENT = "Payment", "Payment"
        INVOICE = "Invoice", "Invoice"
        CREDIT_MEMO = "Customer credit memo", "Customer credit memo"
        RECEIPT = "Money Receipt", "Money Receipt"
        ADJUSTMENT = "Adjustment", "Adjustment"

    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="partner_transactions",
        help_text="Business Group that owns this transaction",
    )
    partner = models.ForeignKey(
        BusinessPartner,
        on_delete=models.PROTECT,
        related_name="transactions",
        help_text="Business Partner Company",
    )
    date = models.DateField(
        default=timezone.now,
        help_text="Transaction Date",
    )
    document_number = models.CharField(
        max_length=60,
        help_text="Document Number (e.g. 2000000268, 9400000328)",
    )
    document_type = models.CharField(
        max_length=50,
        choices=DocType.choices,
        default=DocType.INVOICE,
        help_text="Doc Type",
    )
    narration = models.TextField(
        blank=True,
        default="",
        help_text="Narration / Description (e.g. Nangalkot, Claim June'2026)",
    )
    debit = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Debit Amount (Tk.)",
    )
    credit = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Credit Amount (Tk.)",
    )
    bank_cash = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="Bank/Cash (e.g. Pubali Bank Limited)",
    )
    allocation_no = models.CharField(
        max_length=60,
        blank=True,
        default="",
        help_text="Allocation No",
    )
    unallocated_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="UNAllocated Amount",
    )
    reference = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="Optional Reference / Notes",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "document_number"],
                name="unique_group_partner_doc_num",
            ),
        ]

    def __str__(self):
        return f"{self.date} | {self.document_number} | {self.document_type} | {self.partner.name}"

    def clean(self):
        super().clean()
        self.document_number = self.document_number.strip() if self.document_number else ""
        if not self.document_number:
            raise ValidationError({"document_number": "Document number is required."})

        if self.debit is None or self.debit < Decimal("0.00"):
            raise ValidationError({"debit": "Debit amount cannot be negative."})
        if self.credit is None or self.credit < Decimal("0.00"):
            raise ValidationError({"credit": "Credit amount cannot be negative."})

        if self.debit == Decimal("0.00") and self.credit == Decimal("0.00"):
            raise ValidationError("Either Debit Amount or Credit Amount must be greater than zero.")

        if self.document_type != self.DocType.ADJUSTMENT and self.debit > 0 and self.credit > 0:
            raise ValidationError("Ordinary transactions must have only one Debit or Credit amount, not both.")

        if self.partner_id and self.group_id and self.partner.group_id != self.group_id:
            raise ValidationError("Business Partner does not belong to the selected group.")

    @classmethod
    def next_document_number(cls, group, doc_type=None, tx_date=None):
        tx_date = tx_date or timezone.now().date()
        prefix_map = {
            cls.DocType.INVOICE: "9400",
            cls.DocType.PAYMENT: "2000",
            cls.DocType.CREDIT_MEMO: "1600",
            cls.DocType.RECEIPT: "1100",
            cls.DocType.ADJUSTMENT: "8800",
        }
        prefix = prefix_map.get(doc_type, "9400")
        date_str = tx_date.strftime("%Y%m%d")
        full_prefix = f"{prefix}-{date_str}-"

        existing = cls.objects.filter(group=group, document_number__startswith=full_prefix).values_list("document_number", flat=True)
        max_seq = 0
        for doc in existing:
            m = re.search(r"-(\d+)$", doc)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
        candidate_seq = max_seq + 1
        while cls.objects.filter(group=group, document_number=f"{full_prefix}{candidate_seq:04d}").exists():
            candidate_seq += 1
        return f"{full_prefix}{candidate_seq:04d}"
