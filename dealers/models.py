import re

from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone


class Group(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_groups",
        null=True,
        blank=True,
        help_text="User account that owns this business workspace",
    )
    name = models.CharField(max_length=160)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"],
                name="unique_group_per_owner",
            )
        ]

    def clean(self):
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError({"name": "Group name is required."})
        if self.owner_id:
            qs = Group.objects.filter(owner=self.owner, name__iexact=self.name)
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError({"name": "You already have a workspace with this name."})
        elif Group.objects.filter(owner__isnull=True, name__iexact=self.name).exclude(pk=self.pk).exists():
            raise ValidationError({"name": "A group with this name already exists."})

    def __str__(self):
        return self.name

    @property
    def is_empty(self):
        return not any(
            relation.exists()
            for relation in (
                self.products,
                self.price_history,
                self.routes,
                self.dealers,
                self.sales_transactions,
                self.sales_items,
                self.stock_receipts,
                self.damages,
                self.stock_transactions,
            )
        )

    def delete(self, *args, **kwargs):
        # validated

        if not self.is_empty:
            raise ValidationError("Groups containing business data cannot be deleted.")
        return super().delete(*args, **kwargs)

    def save(self, *args, **kwargs):
        if not self.owner_id:
            from django.contrib.auth import get_user_model
            User = get_user_model()
            first_user = User.objects.filter(is_superuser=True).first() or User.objects.first()
            if first_user:
                self.owner = first_user
        super().save(*args, **kwargs)

    @classmethod
    def default(cls, user=None):
        if user and getattr(user, "is_authenticated", False):
            grp = cls.objects.filter(owner=user, active=True).order_by("id").first()
            if grp:
                return grp
        return cls.objects.filter(active=True).order_by("id").first()


class Route(models.Model):
    SATURDAY = "Saturday"
    SUNDAY = "Sunday"
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    WEEKDAY_CHOICES = (
        (SATURDAY, "Saturday"),
        (SUNDAY, "Sunday"),
        (MONDAY, "Monday"),
        (TUESDAY, "Tuesday"),
        (WEDNESDAY, "Wednesday"),
        (THURSDAY, "Thursday"),
    )
    WEEKDAY_ORDER = [choice[0] for choice in WEEKDAY_CHOICES]
    DEFAULT_ROUTE_SCHEDULE = (
        (SATURDAY, "Doulkhar"),
        (SUNDAY, "Dhalua"),
        (MONDAY, "Boxganj"),
        (TUESDAY, "Bangodda"),
        (WEDNESDAY, "Nangalkot"),
        (THURSDAY, "Bholaine"),
    )
    DEFAULT_ROUTE_BY_WEEKDAY = dict(DEFAULT_ROUTE_SCHEDULE)

    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="routes")
    route_name = models.CharField(max_length=160)
    weekday = models.CharField(max_length=10, choices=WEEKDAY_CHOICES)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["group", "route_name"], name="unique_group_route_name")]

    def clean(self):
        if not self.group_id:
            self.group = Group.default()
        self.route_name = self.route_name.strip()
        if Route.objects.filter(group=self.group, route_name__iexact=self.route_name).exclude(pk=self.pk).exists():
            # validated

            raise ValidationError({"route_name": "A route with this name already exists."})

    def __str__(self):
        return self.route_name

    def save(self, *args, **kwargs):
        if not self.group_id:
            self.group = Group.default()
        self.full_clean()
        return super().save(*args, **kwargs)


class Dealer(models.Model):
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="dealers")
    route = models.ForeignKey("Route", on_delete=models.PROTECT, null=True, blank=True, related_name="dealers")
    name = models.CharField(max_length=160)
    code = models.CharField(max_length=40)
    address = models.TextField(blank=True)
    location = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    contact_person = models.CharField(max_length=120, blank=True)
    opening_due = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    memo = models.TextField(blank=True)
    memo_image = models.FileField(upload_to="dealer_memos/", blank=True, null=True)
    is_all_groups = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["group", "code"], name="unique_group_dealer_code")]

    def clean(self):
        if self.route_id and self.group_id and not self.is_all_groups and self.route.group_id != self.group_id:
            raise ValidationError({"route": "Route belongs to another group."})
        if self.name and self.group_id:
            cleaned_name = self.name.strip()
            if Dealer.objects.filter(group_id=self.group_id, name__iexact=cleaned_name).exclude(pk=self.pk).exists():
                raise ValidationError({"name": "A shop with this name already exists in this group. Please open the existing shop instead."})

    @property
    def group_display(self):
        if self.is_all_groups:
            return "All Groups"
        return self.group.name if self.group else "Universal"

    def __str__(self):
        return f"{self.name} ({self.code})"

    def save(self, *args, **kwargs):
        if not self.group_id:
            self.group = Group.default()
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def current_due(self):
        from .credit import dealer_due

        return dealer_due(self)

    @property
    def has_history(self):
        return (
            self.current_due != 0
            or self.manual_credits.exists()
            or self.payments.exists()
            or self.sales_transactions.exists()
            or self.credit_memos.exists()
            or self.stock_transactions.exists()
        )


def dealer_code_prefix(group):
    words = re.findall(r"[A-Za-z0-9]+", group.name or "GROUP")
    if len(words) >= 3:
        return "".join(word[0] for word in words[:3]).upper()
    if len(words) == 2:
        return f"{words[0][:2]}{words[1][0]}".upper()
    return (words[0][:3] or "GRP").upper()


def next_dealer_code(group):
    prefix = dealer_code_prefix(group)
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$", re.IGNORECASE)
    sequence = max(
        (int(match.group(1)) for code in Dealer.objects.filter(group=group).values_list("code", flat=True) if (match := pattern.match(code or ""))),
        default=0,
    )
    return f"{prefix}-{sequence + 1:04d}"


class DealerPayment(models.Model):
    CASH = "CASH"
    BANK = "BANK"
    MOBILE = "MOBILE"
    OTHER = "OTHER"
    PAYMENT_METHODS = ((CASH, "Cash"), (BANK, "Bank"), (MOBILE, "Mobile Banking"), (OTHER, "Other"))

    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="dealer_payments")
    dealer = models.ForeignKey(Dealer, on_delete=models.PROTECT, related_name="payments")
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=12, choices=PAYMENT_METHODS, default=CASH)
    reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["payment_date", "created_at", "id"]

    def clean(self):
        if self.dealer_id and self.group_id and not self.dealer.is_all_groups and self.dealer.group_id != self.group_id:
            raise ValidationError({"dealer": "Dealer belongs to another group."})
        if self.amount is not None and self.amount <= 0:
            raise ValidationError({"amount": "Payment amount must be greater than zero."})

    def save(self, *args, **kwargs):
        if not self.group_id and self.dealer_id:
            self.group = self.dealer.group
        self.full_clean()
        return super().save(*args, **kwargs)


def credit_memo_upload_to(instance, filename):
    import os
    import uuid
    from django.utils.text import get_valid_filename

    base, ext = os.path.splitext(filename)
    safe_name = get_valid_filename(base)[:40] + ext.lower()
    unique_prefix = uuid.uuid4().hex[:8]
    group_pk = instance.group_id or (instance.dealer.group_id if instance.dealer_id else 'common')
    return f'credit_memos/group_{group_pk}/{unique_prefix}_{safe_name}'


MAX_MEMO_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
ALLOWED_MEMO_EXTENSIONS = {'.pdf', '.jpg', '.jpeg', '.png'}


def validate_memo_file(uploaded_file):
    if not uploaded_file:
        return None
    if uploaded_file.size > MAX_MEMO_FILE_SIZE:
        raise ValidationError(f'File size exceeds maximum allowed limit of {MAX_MEMO_FILE_SIZE // (1024 * 1024)} MB.')
    import os

    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_MEMO_EXTENSIONS:
        raise ValidationError('Only PDF, JPG, JPEG, and PNG files are allowed as memo attachments.')
    header = uploaded_file.read(512)
    uploaded_file.seek(0)
    is_valid = False
    if ext == '.pdf' and header.startswith(b'%PDF-'):
        is_valid = True
    elif ext in ('.jpg', '.jpeg') and header.startswith(b'\xff\xd8\xff'):
        is_valid = True
    elif ext == '.png' and header.startswith(b'\x89PNG\r\n\x1a\n'):
        is_valid = True
    if not is_valid:
        raise ValidationError('The uploaded file content does not match a valid PDF, JPEG, or PNG document.')
    return uploaded_file


class DealerCredit(models.Model):
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="dealer_credits")
    dealer = models.ForeignKey(Dealer, on_delete=models.PROTECT, related_name="manual_credits")
    credit_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reference = models.CharField(max_length=120, blank=True)
    memo_number = models.CharField(max_length=120, blank=True, default="")
    memo_attachment = models.FileField(upload_to=credit_memo_upload_to, blank=True, null=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["credit_date", "created_at", "id"]

    def clean(self):
        if self.dealer_id and self.group_id and not self.dealer.is_all_groups and self.dealer.group_id != self.group_id:
            raise ValidationError({"dealer": "Dealer belongs to another group."})
        if self.amount is not None and self.amount <= 0:
            raise ValidationError({"amount": "Credit amount must be greater than zero."})

    def save(self, *args, **kwargs):
        if not self.group_id and self.dealer_id:
            self.group = self.dealer.group
        self.full_clean()
        return super().save(*args, **kwargs)


def next_memo_number(group):
    prefix = f"MEMO-{dealer_code_prefix(group)}"
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$", re.IGNORECASE)
    existing_memos = CreditMemo.objects.filter(memo_number__istartswith=prefix).values_list("memo_number", flat=True)
    existing_credits = DealerCredit.objects.filter(memo_number__istartswith=prefix).values_list("memo_number", flat=True)
    all_numbers = set(existing_memos).union(set(existing_credits))
    sequence = 0
    for num in all_numbers:
        match = pattern.match(num or "")
        if match:
            try:
                val = int(match.group(1))
                if val > sequence:
                    sequence = val
            except (ValueError, TypeError):
                pass
    candidate = f"{prefix}-{sequence + 1:04d}"
    while CreditMemo.objects.filter(memo_number=candidate).exists() or DealerCredit.objects.filter(memo_number=candidate).exists():
        sequence += 1
        candidate = f"{prefix}-{sequence + 1:04d}"
    return candidate


class CreditMemo(models.Model):
    DRAFT = "DRAFT"
    FINALIZED = "FINALIZED"
    STATUS_CHOICES = (
        (DRAFT, "Draft"),
        (FINALIZED, "Finalized"),
    )

    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="credit_memos")
    dealer = models.ForeignKey(Dealer, on_delete=models.PROTECT, related_name="credit_memos", null=True, blank=True)
    customer_name = models.CharField(max_length=160, blank=True, default="")
    customer_phone = models.CharField(max_length=50, blank=True, default="")
    customer_address = models.CharField(max_length=255, blank=True, default="")
    memo_number = models.CharField(max_length=60, unique=True)
    date = models.DateField(default=timezone.now)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=DRAFT)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    notes = models.TextField(blank=True, default="")
    credit_transaction = models.OneToOneField(
        DealerCredit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="internal_memo",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]

    @property
    def recipient_name(self):
        if self.customer_name and self.customer_name.strip():
            return self.customer_name.strip()
        if self.dealer:
            return self.dealer.name
        return "Customer"

    @property
    def recipient_phone(self):
        if self.customer_phone and self.customer_phone.strip():
            return self.customer_phone.strip()
        if self.dealer:
            return self.dealer.phone or ""
        return ""

    @property
    def recipient_address(self):
        if self.customer_address and self.customer_address.strip():
            return self.customer_address.strip()
        if self.dealer:
            return self.dealer.location or self.dealer.address or ""
        return ""

    def __str__(self):
        return f"{self.memo_number} - {self.recipient_name} ({self.total_amount})"

    def clean(self):
        if self.dealer_id and self.group_id and not self.dealer.is_all_groups and self.dealer.group_id != self.group_id:
            raise ValidationError({"dealer": "Shop belongs to another business group."})
        if not self.dealer_id and not (self.customer_name and self.customer_name.strip()):
            raise ValidationError({"customer_name": "Please enter a customer / recipient name or select a shop."})
        if self.subtotal < 0:
            raise ValidationError({"subtotal": "Subtotal cannot be negative."})
        if self.discount < 0:
            raise ValidationError({"discount": "Discount cannot be negative."})
        if self.total_amount < 0:
            raise ValidationError({"total_amount": "Total amount cannot be negative."})

    def save(self, *args, **kwargs):
        if not self.group_id and self.dealer_id:
            self.group = self.dealer.group
        self.full_clean()
        return super().save(*args, **kwargs)

    def post_to_credit_ledger(self):
        """
        Finalize memo and post a single credit transaction to the shop's credit ledger.
        Ensures idempotent posting: never posts more than once.
        """
        if self.credit_transaction_id:
            return self.credit_transaction

        if not self.dealer_id:
            raise ValidationError("Cannot post to shop ledger without selecting a registered shop.")

        if self.total_amount <= 0:
            raise ValidationError("Cannot post a credit memo with zero or negative total amount.")

        credit = DealerCredit.objects.create(
            group=self.group,
            dealer=self.dealer,
            credit_date=self.date,
            amount=self.total_amount,
            memo_number=self.memo_number,
            reference=f"Memo #{self.memo_number}",
            notes=self.notes or f"Internal memo {self.memo_number}",
        )
        self.credit_transaction = credit
        self.status = self.FINALIZED
        self.save(update_fields=["credit_transaction", "status", "updated_at"])
        return credit


class CreditMemoItem(models.Model):
    RATE_CTN = "CTN"
    RATE_PCS = "PCS"
    RATE_CHOICES = [
        (RATE_CTN, "Per CTN"),
        (RATE_PCS, "Per PCS"),
    ]

    memo = models.ForeignKey(CreditMemo, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="memo_items",
    )
    product_name = models.CharField(max_length=160)
    unit = models.CharField(max_length=30, default="PCS")
    ctn = models.PositiveIntegerField(default=0)
    pcs = models.PositiveIntegerField(default=0)
    rate_basis = models.CharField(max_length=10, choices=RATE_CHOICES, default=RATE_CTN)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    @property
    def display_ctn_pcs(self):
        if self.ctn > 0 and self.pcs > 0:
            return f"{self.ctn} CTN {self.pcs} PCS"
        if self.ctn > 0:
            return f"{self.ctn} CTN"
        if self.pcs > 0:
            return f"{self.pcs} PCS"
        if self.product and self.product.ctn_size and self.product.ctn_size > 1:
            try:
                per_ctn = self.product.ctn_size
                tot = int(self.quantity)
                c, p = divmod(tot, per_ctn)
                if c > 0 and p > 0:
                    return f"{c} CTN {p} PCS"
                if c > 0:
                    return f"{c} CTN"
                if p > 0:
                    return f"{p} PCS"
            except Exception:
                pass
        qty_int = int(self.quantity) if self.quantity == int(self.quantity) else self.quantity
        return f"{qty_int} {self.unit or 'PCS'}" 

    @property
    def display_rate(self):
        basis = " / CTN" if self.rate_basis == "CTN" else " / PCS"
        return f"৳{self.unit_price:.2f}{basis}"

    def __str__(self):
        return f"{self.product_name} x {self.quantity} = {self.total}"

    def clean(self):
        if self.quantity < 0:
            raise ValidationError({"quantity": "Quantity cannot be negative."})
        if self.unit_price < 0:
            raise ValidationError({"unit_price": "Unit price cannot be negative."})
        if self.total < 0:
            raise ValidationError({"total": "Total cannot be negative."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
