from decimal import Decimal
import re

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from dealers.models import Group


def next_product_code(group):
	"""Return the next unique 3-digit code for this group, e.g. '101', '102', etc."""
	if not group or not getattr(group, "pk", None):
		return "101"
	existing_codes = Product.objects.filter(group=group).values_list("code", flat=True)
	max_num = 100
	for val in existing_codes:
		if val and str(val).strip().isdigit():
			max_num = max(max_num, int(str(val).strip()))
	return f"{max_num + 1:03d}"


def natural_sort_key(value):
	"""
	Return a tuple key for natural (alphanumeric) sorting.
	Splits string into numeric (integer) and text chunks so that
	'A2' sorts before 'A10', and 'A10' before 'A20'.
	Blank/empty values sort to the end.
	"""
	s = str(value or "").strip()
	if not s:
		return (1, (), "")
	chunks = []
	for part in re.split(r"(\d+)", s):
		if not part:
			continue
		if part.isdigit():
			chunks.append((0, int(part)))
		else:
			chunks.append((1, part.lower()))
	return (0, tuple(chunks), s.lower())


def product_sort_key(product, category_order=None):
	"""
	Two-level natural sorting key for Product instances:
	Priority 1: Category - preserve canonical sequence configured in application.
	Priority 2: Product Code - ascending natural alphanumeric order (e.g. A1, A2, A6, A10, A20).
	Fallback: Product name (case-insensitive), product primary key.
	"""
	cat_id = getattr(product, "category_id", None)
	if category_order is not None:
		cat_pos = category_order.get(cat_id, len(category_order))
	else:
		cat = getattr(product, "category", None)
		cat_name = getattr(cat, "name", "") if cat else ""
		cat_pos = natural_sort_key(cat_name)
	code = getattr(product, "code", "")
	name = getattr(product, "name", "")
	pk = getattr(product, "pk", 0) or 0
	return (
		cat_pos,
		natural_sort_key(code),
		str(name or "").lower(),
		pk,
	)


def sort_products_canonical(products, group=None):
	"""
	Sort a queryset or iterable of Product instances in the exact canonical
	Product Setup order:
	  Priority 0: Group (preserving canonical/alphabetical group order if multiple groups)
	  Priority 1: Category (preserving canonical Category sequence configured for that group)
	  Priority 2: Product Code (ascending natural alphanumeric order, e.g. A1, A2, A6, A10, A20)
	  Priority 3: Product Name (case-insensitive)
	  Priority 4: Product ID
	"""
	if not products:
		return []
	prods = list(products)
	group_ids = {p.group_id for p in prods if getattr(p, "group_id", None)}
	if group and getattr(group, "pk", None):
		group_ids.add(group.pk)

	categories = Category.objects.filter(group_id__in=group_ids).order_by("group_id", "name", "id")
	cat_order = {}
	current_gid = None
	idx = 0
	for cat in categories:
		if cat.group_id != current_gid:
			current_gid = cat.group_id
			idx = 0
		cat_order[(cat.group_id, cat.pk)] = idx
		idx += 1

	def _sort_key(p):
		grp = getattr(p, "group", None)
		g_name = str(getattr(grp, "name", "") if grp else "").lower()
		g_id = getattr(p, "group_id", 0) or 0
		cat_id = getattr(p, "category_id", None)
		cat_idx = cat_order.get((g_id, cat_id), 999999)
		code = getattr(p, "code", "")
		name = getattr(p, "name", "")
		pk = getattr(p, "pk", 0) or 0
		return (
			g_name,
			g_id,
			cat_idx,
			natural_sort_key(code),
			str(name or "").lower(),
			pk,
		)

	return sorted(prods, key=_sort_key)


class Product(models.Model):
	group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="products")
	category = models.ForeignKey("Category", on_delete=models.PROTECT, related_name="products")
	# Legacy names remain as input aliases for imports and older callers. Categories
	# themselves are database records scoped to a Group.
	MILK = "Milk"
	GHEE = "Ghee"
	NDLS = "Ndls"
	CKRS = "Ckrs"
	WEFR = "Wefr"
	BISCT = "Bisct"
	MSALA = "Msala"
	RICE = "Rice"
	ATTA = "Atta"
	SUJI = "Suji"
	OIL = "Oil"
	UNIT_PCS = "PCS"
	UNIT_CTN = "CTN"
	UNIT_CHOICES = (
		(UNIT_PCS, "PCS"),
		(UNIT_CTN, "CTN"),
	)
	code = models.CharField(max_length=20, blank=True, default="")
	name = models.CharField(max_length=160)
	# This has always been the product-specific number of pieces in one carton.
	# Keep the field name for compatibility with saved sales snapshots, but expose
	# its business meaning consistently in Product Setup and Godown Stock.
	ctn_size = models.PositiveIntegerField("Pieces per CTN", default=1)
	dealer_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	trade_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	foc = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	selling_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	reference_dealer_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	markup_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	product_lab = models.DecimalField("Product Lab (%)", max_digits=5, decimal_places=2, default=0)
	is_dairy = models.BooleanField("Dairy Product", default=False)
	unit = models.CharField(max_length=30, default="unit")
	active = models.BooleanField(default=True)
	created_at = models.DateTimeField(auto_now_add=True)

	def __init__(self, *args, **kwargs):
		legacy_category = kwargs.pop("category", None)
		super().__init__(*args, **kwargs)
		if legacy_category is not None:
			if isinstance(legacy_category, Category):
				self.category = legacy_category
			else:
				self._legacy_category_name = str(legacy_category).strip()

	class Meta:
		ordering = ["name"]
		constraints = [
			models.UniqueConstraint(
				condition=models.Q(code__gt=""),
				fields=("group", "code"),
				name="unique_group_product_code",
			),
		]

	def clean(self):
		errors = {}
		if not self.group_id:
			self.group = Group.default()
		if self.group_id and not self.category_id:
			category_name = getattr(self, "_legacy_category_name", "")
			self.category = Category.objects.filter(group_id=self.group_id, name__iexact=category_name).first()
			if not self.category_id and category_name:
				self.category = Category.objects.create(group_id=self.group_id, name=category_name)
			if not self.category_id:
				self.category = Category.objects.filter(group_id=self.group_id).first()
		self.name = str(self.name or "").strip()
		self.code = str(self.code or "").strip()
		if not self.name:
			errors["name"] = "Product name is required."
		if not self.category_id:
			errors["category"] = "Select a valid category for this group."
		elif self.category.group_id != self.group_id:
			errors["category"] = "Category must belong to the selected group."
		if not str(self.unit or "").strip():
			errors["unit"] = "Unit is required."
		for field in ("dealer_price", "trade_price", "foc", "selling_price", "reference_dealer_price", "markup_price", "product_lab"):
			val = getattr(self, field, 0)
			if val is None:
				val = Decimal("0")
				setattr(self, field, val)
			if val < 0:
				errors[field] = "This value cannot be negative."
		duplicate = Product.objects.filter(group=self.group, name__iexact=self.name).exclude(pk=self.pk).exists()
		if duplicate:
			errors["name"] = "A product with this name already exists in this group."
		if self.code and self.group_id:
			duplicate_code = Product.objects.filter(group=self.group, code__iexact=self.code).exclude(pk=self.pk).exists()
			if duplicate_code:
				errors["code"] = "A product with this code already exists in this group."
		if errors:
			raise ValidationError(errors)

	def __str__(self):
		if self.code:
			return f"[{self.code}] {self.name}"
		return self.name

	def save(self, *args, **kwargs):
		if not self.group_id:
			self.group = Group.default()
		if self.group_id and not self.category_id:
			category_name = getattr(self, "_legacy_category_name", "")
			self.category = Category.objects.filter(group_id=self.group_id, name__iexact=category_name).first()
			if not self.category_id and category_name:
				self.category = Category.objects.create(group_id=self.group_id, name=category_name)
			if not self.category_id:
				self.category = Category.objects.filter(group_id=self.group_id).first()
		raw_u = str(self.unit or "").strip()
		u_upper = raw_u.upper()
		if not raw_u or u_upper == "UNIT":
			grp_name = getattr(self.group, "name", "").lower() if self.group else ""
			is_other_two = any(k in grp_name for k in ("bd food", "bdfood", "gold mark", "goldmark"))
			self.unit = self.UNIT_CTN if is_other_two else self.UNIT_PCS
		elif u_upper in (self.UNIT_PCS, self.UNIT_CTN):
			self.unit = u_upper
		else:
			self.unit = raw_u

		if not self.code and self.group_id:

			self.code = next_product_code(self.group)
		for field in ("dealer_price", "trade_price", "foc", "selling_price", "reference_dealer_price", "markup_price", "product_lab"):
			setattr(self, field, Decimal(str(getattr(self, field) or 0)))
		self.ctn_size = int(self.ctn_size or 1)
		if not self.is_dairy:
			cat_is_dairy = getattr(self.category, "is_dairy", False) if self.category_id else False
			cat_name = getattr(self.category, "name", "").lower() if self.category_id else ""
			grp_name = getattr(self.group, "name", "").lower() if self.group else ""
			if cat_is_dairy or (("new zealand" in grp_name or "nzd" in grp_name) and "dairy" in cat_name):
				self.is_dairy = True
		if not self.product_lab or self.product_lab <= 0:
			if self.category_id and getattr(self.category, "profit_percentage", None):
				self.product_lab = self.category.profit_percentage
			else:
				self.product_lab = self.default_profit_percentage
		if self.dealer_price and self.dealer_price > 0 and (not self.markup_price or self.markup_price <= 0):
			self.markup_price = (self.dealer_price * (Decimal("1") + self.profit_percentage / Decimal("100"))).quantize(Decimal("0.01"))
		self.clean()
		previous = Product.objects.get(pk=self.pk) if self.pk else None
		super().save(*args, **kwargs)
		if previous:
			changes = (
				("DEALER_PRICE", previous.dealer_price, self.dealer_price),
				("TRADE_PRICE", previous.trade_price, self.trade_price),
				("SALE_PRICE", previous.selling_price, self.selling_price),
			)
			for price_type, old_price, new_price in changes:
				if old_price != new_price:
					ProductPriceHistory.objects.create(product=self, price_type=price_type, old_price=old_price, new_price=new_price)

	@property
	def effective_sale_price(self):
		return self.selling_price or self.trade_price or self.dealer_price

	@property
	def pieces_per_ctn(self):
		"""Readable inventory name for the existing carton-size field."""
		return self.ctn_size

	@property
	def is_ctn_unit(self):
		"""Return True if product rate/valuation is carton-based, False if piece-based."""
		u = str(self.unit or "").strip().upper()
		if u == self.UNIT_CTN:
			return True
		if u == self.UNIT_PCS:
			return False
		grp_name = getattr(self.group, "name", "") if self.group_id else ""
		grp_lower = grp_name.lower()
		return any(k in grp_lower for k in ("bd food", "bdfood", "gold mark", "goldmark"))

	@property
	def unit_display(self):
		return self.UNIT_CTN if self.is_ctn_unit else self.UNIT_PCS

	@property
	def profit_percentage(self):
		if self.product_lab and self.product_lab > 0:
			return self.product_lab
		return self.default_profit_percentage

	@property
	def default_profit_percentage(self):
		"""
		Standard business profit percentage (Decimal) for this product:
		- New Zealand Dairy: 2.5% for Dairy, 5.0% for Non-Dairy
		- Gold Mark: 6.0% for all products
		- BD Foods: 5.0% for Chips/Crackers, 6.0% for all others
		"""
		from decimal import Decimal
		grp_name = getattr(self.group, "name", "").lower() if self.group_id else ""
		cat_name = getattr(self.category, "name", "").lower() if self.category_id else ""
		prod_name = (self.name or "").lower()

		if "new zealand" in grp_name or "nzd" in grp_name:
			if self.is_dairy or "dairy" in cat_name:
				return Decimal("2.5")
			return Decimal("5.0")
		elif "gold" in grp_name:
			return Decimal("6.0")
		elif "bd" in grp_name:
			if "crack" in cat_name or "chip" in cat_name or "crekar" in prod_name or "chip" in prod_name:
				return Decimal("5.0")
			return Decimal("6.0")
		if self.category_id and getattr(self.category, "profit_percentage", None):
			return self.category.profit_percentage
		return Decimal("5.0")

	@property
	def product_type_display(self):
		return "Dairy" if self.is_dairy else "Non-Dairy"

	@property
	def profit_percentage_display(self):
		val = self.profit_percentage
		return f"{val:.1f}%" if (val % 1) else f"{int(val)}%"

	@property
	def calculated_profit_amount(self):
		"""Profit per unit based on dealer_price and profit_percentage."""
		from decimal import Decimal
		base = self.dealer_price if (self.dealer_price and self.dealer_price > 0) else (self.selling_price or 0)
		if base and base > 0:
			return (Decimal(str(base)) * self.profit_percentage / Decimal("100")).quantize(Decimal("0.01"))
		return Decimal("0.00")


class Category(models.Model):
	group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="categories")
	name = models.CharField(max_length=80)
	is_dairy = models.BooleanField("Dairy Category", default=False)
	profit_percentage = models.DecimalField("Profit Margin (%)", max_digits=5, decimal_places=2, default=Decimal("5.00"))
	active = models.BooleanField(default=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["name", "id"]
		constraints = [models.UniqueConstraint(Lower("name"), "group", name="unique_group_category_name_ci")]

	@property
	def line_type_display(self):
		return "Dairy" if self.is_dairy else "Non-Dairy"

	@property
	def profit_percentage_display(self):
		val = self.profit_percentage or Decimal("0")
		return f"{val:.1f}%" if (val % 1) else f"{int(val)}%"

	def clean(self):
		self.name = self.name.strip()
		if not self.name:
			raise ValidationError({"name": "Category name is required."})
		if Category.objects.filter(group=self.group, name__iexact=self.name).exclude(pk=self.pk).exists():
			raise ValidationError({"name": "A category with this name already exists in this group."})

	def save(self, *args, **kwargs):
		from decimal import Decimal
		grp_name = getattr(self.group, "name", "").lower() if self.group_id else ""
		cat_lower = (self.name or "").lower()
		if ("new zealand" in grp_name or "nzd" in grp_name) and "dairy" in cat_lower:
			self.is_dairy = True
		if not self.profit_percentage or self.profit_percentage <= 0:
			if "new zealand" in grp_name or "nzd" in grp_name:
				self.profit_percentage = Decimal("2.50") if self.is_dairy else Decimal("5.00")
			elif "gold" in grp_name:
				self.profit_percentage = Decimal("6.00")
			elif "bd" in grp_name:
				if "crack" in cat_lower or "chip" in cat_lower:
					self.profit_percentage = Decimal("5.00")
				else:
					self.profit_percentage = Decimal("6.00")
			else:
				self.profit_percentage = Decimal("5.00")
		elif ("new zealand" in grp_name or "nzd" in grp_name) and self.is_dairy and self.profit_percentage == Decimal("5.00"):
			self.profit_percentage = Decimal("2.50")
		self.full_clean()
		return super().save(*args, **kwargs)

	def __str__(self):
		return self.name


class ProductPriceHistory(models.Model):
	group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="price_history")
	DEALER_PRICE = "DEALER_PRICE"
	TRADE_PRICE = "TRADE_PRICE"
	SALE_PRICE = "SALE_PRICE"
	PRICE_TYPES = ((DEALER_PRICE, "Dealer price"), (TRADE_PRICE, "Trade price"), (SALE_PRICE, "Sale price"))
	product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="price_history")
	product_id_snapshot = models.BigIntegerField(null=True, blank=True, editable=False)
	product_name_snapshot = models.CharField(max_length=160, blank=True)
	category_snapshot = models.CharField(max_length=120, blank=True)
	ctn_size_snapshot = models.PositiveIntegerField(default=1)
	old_price = models.DecimalField(max_digits=12, decimal_places=2)
	new_price = models.DecimalField(max_digits=12, decimal_places=2)
	price_type = models.CharField(max_length=20, choices=PRICE_TYPES)
	effective_at = models.DateTimeField(auto_now_add=True)

	def save(self, *args, **kwargs):
		if not self.group_id and self.product_id:
			self.group = self.product.group
		if self._state.adding and self.product_id:
			product = self.product
			self.product_id_snapshot = product.pk
			self.product_name_snapshot = (product.name or "")[:160]
			self.category_snapshot = (getattr(getattr(product, "category", None), "name", "") or "")[:120]
			self.ctn_size_snapshot = product.ctn_size
		return super().save(*args, **kwargs)
