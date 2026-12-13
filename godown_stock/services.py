from collections import defaultdict
from datetime import datetime, time
from decimal import Decimal

from django.utils import timezone

from inventory.models import StockTransaction
from sales.models import SalesItem, SalesTransaction

from .models import GodownStockReceipt


ZERO = Decimal("0")


def _piece_quantity(quantity):
    return Decimal(quantity or 0)


def _display_number(value):
    value = Decimal(value or 0)
    if value == value.to_integral_value():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def stock_display(total_pieces, pieces_per_ctn, unit_label="PCS"):
    """Convert source-of-truth sale units into a CTN plus configured-unit display."""
    total_pieces = Decimal(total_pieces or 0)
    per_ctn = Decimal(pieces_per_ctn or 1)
    sign = -1 if total_pieces < 0 else 1
    cartons, pieces = divmod(abs(total_pieces), per_ctn)
    cartons *= sign
    return f"{_display_number(cartons)} CTN {_display_number(pieces)} {unit_label}"


def _finalized_items(product_ids, group=None):
    filters = {
        "product_id__in": product_ids,
        "transaction__status": SalesTransaction.Status.FINALIZED,
    }
    if group is not None:
        filters["group"] = group
    return (
        SalesItem.objects.filter(**filters)
        .select_related("product", "transaction", "transaction__route", "transaction__dealer")
        .order_by("transaction__date", "transaction__created_at", "pk")
    )


def _adjustment_datetime(adj):
    if adj.created_at:
        return timezone.localtime(adj.created_at) if timezone.is_aware(adj.created_at) else timezone.make_aware(adj.created_at)
    value = datetime.combine(adj.date, time.max)
    return timezone.make_aware(value) if timezone.is_naive(value) else value


def stock_balances(products, group=None):
    """Return usable piece balances without inventing opening stock.

    Each product begins at zero. When stock is reset via 'Reset All Stock',
    any inventory present prior to the reset is cleared, and all new receipts,
    dispatches, and adjustments recorded after the reset count cleanly from zero.
    """
    product_ids = [product.pk for product in products]
    if group is None and products:
        group = products[0].group
    if not product_ids:
        return {}

    # Identify the latest reset time for each product
    latest_reset_by_product = {}
    adjustment_filters = {
        "product_id__in": product_ids,
        "transaction_type": StockTransaction.ADJUSTMENT,
    }
    if group is not None:
        adjustment_filters["group"] = group
    for adj in StockTransaction.objects.filter(**adjustment_filters):
        if "Manual bulk stock reset" in (adj.reference or ""):
            reset_time = adj.created_at if adj.created_at else _adjustment_datetime(adj)
            current = latest_reset_by_product.get(adj.product_id)
            if current is None or reset_time > current:
                latest_reset_by_product[adj.product_id] = reset_time

    balances = defaultdict(Decimal)

    # 1. Receipts: count all receipts that exist or were added after the latest reset
    receipt_filters = {"product_id__in": product_ids}
    if group is not None:
        receipt_filters["group"] = group
    for receipt in GodownStockReceipt.objects.filter(**receipt_filters):
        rst = latest_reset_by_product.get(receipt.product_id)
        if rst is None or receipt.created_at > rst or receipt.received_at > rst:
            balances[receipt.product_id] += Decimal(receipt.total_pieces)

    # 2. Finalized sales items: deduct sales after the reset
    for item in _finalized_items(product_ids, group):
        rst = latest_reset_by_product.get(item.product_id)
        tx = item.transaction
        tx_created = tx.created_at
        tx_date = tx.date
        if rst is None or (tx_created and tx_created > rst) or (tx_date and tx_date > rst.date()):
            product = item.product
            is_ctn = getattr(product, "is_ctn_unit", False) if product else False
            ctn_size = Decimal(item.ctn_size_snapshot or getattr(product, "ctn_size", 1) or 1)

            if item.order_quantity:
                order_pieces = _piece_quantity(item.order_quantity) * (ctn_size if is_ctn else Decimal("1"))
                balances[item.product_id] -= order_pieces
            if item.free_product_quantity:
                # Free product quantity is entered in PCS for CTN as well as PCS products
                balances[item.product_id] -= _piece_quantity(item.free_product_quantity)
            if item.return_quantity:
                return_pieces = _piece_quantity(item.return_quantity) * (ctn_size if is_ctn else Decimal("1"))
                balances[item.product_id] += return_pieces

    # 3. Non-reset manual adjustments
    for adj in StockTransaction.objects.filter(**adjustment_filters):
        if "Manual bulk stock reset" not in (adj.reference or ""):
            rst = latest_reset_by_product.get(adj.product_id)
            adj_time = adj.created_at if adj.created_at else _adjustment_datetime(adj)
            if rst is None or adj_time > rst or adj.date > rst.date():
                balances[adj.product_id] += Decimal(adj.quantity)

    return {product.pk: max(ZERO, balances[product.pk]) for product in products}


def available_stock_pieces(product):
    """Return the current stock balance in pieces for one Product."""
    return stock_balances([product], product.group).get(product.pk, ZERO)


def stock_rows(products):
    """Return calculated balances. Receipts, finalized invoices, and adjustments remain sources of truth."""
    if not products:
        return []
    balances = stock_balances(products, products[0].group)
    rows = []
    for product in products:
        balance = balances[product.pk]
        unit_price = Decimal(str(product.effective_sale_price or 0))
        ctn_size = Decimal(product.ctn_size or 1)
        is_ctn = getattr(product, "is_ctn_unit", False) or (str(product.unit or "").strip().upper() == "CTN")
        if balance > 0:
            if is_ctn:
                stock_value = ((Decimal(balance) / ctn_size) * unit_price).quantize(Decimal("0.01"))
            else:
                stock_value = (Decimal(balance) * unit_price).quantize(Decimal("0.01"))
        else:
            stock_value = ZERO
        sub_unit = product.unit if (product.unit and str(product.unit).strip().upper() not in ("CTN", "PCS", "UNIT")) else "PCS"
        rows.append(
            {
                "product": product,
                "balance_pieces": balance,
                "current_stock": stock_display(balance if balance > 0 else ZERO, product.ctn_size, sub_unit),
                "status": "In stock" if balance > 0 else "Out of stock",
                "unit_price": unit_price,
                "is_ctn_unit": is_ctn,
                "unit_label": "CTN" if is_ctn else "PCS",
                "stock_value": stock_value,
            }
        )
    return rows


def _invoice_datetime(item):
    transaction = item.transaction
    transaction_time = timezone.localtime(transaction.created_at).time() if transaction.created_at else time.min
    value = datetime.combine(transaction.date, transaction_time)
    return timezone.make_aware(value) if timezone.is_naive(value) else value


def stock_history(product):
    """Build a readable ledger from stored receipts, finalized invoice data, and stock adjustments."""
    events = []
    for receipt in GodownStockReceipt.objects.filter(group=product.group, product=product).order_by("received_at", "created_at", "pk"):
        events.append(
            {
                "occurred_at": receipt.received_at,
                "effective_time": max(receipt.received_at, receipt.created_at),
                "order": (0, receipt.pk),
                "movement": "Received",
                "in_pieces": Decimal(receipt.total_pieces),
                "out_pieces": ZERO,
                "reference": receipt.reference or "Stock receipt",
                "notes": receipt.notes,
            }
        )

    for item in _finalized_items([product.pk], product.group):
        is_ctn = getattr(product, "is_ctn_unit", False)
        ctn_size = Decimal(item.ctn_size_snapshot or product.ctn_size or 1)
        raw_order = _piece_quantity(item.order_quantity)
        raw_return = _piece_quantity(item.return_quantity)
        dispatch = raw_order * (ctn_size if is_ctn else Decimal("1"))
        returned = raw_return * (ctn_size if is_ctn else Decimal("1"))
        damage = _piece_quantity(item.damage_quantity)
        free_pieces = _piece_quantity(item.free_product_quantity)
        occurred_at = _invoice_datetime(item)
        reference = item.transaction.invoice_number
        if dispatch:
            events.append(
                {
                    "occurred_at": occurred_at,
                    "effective_time": occurred_at,
                    "order": (1, item.pk),
                    "movement": "Finalized dispatch",
                    "in_pieces": ZERO,
                    "out_pieces": dispatch,
                    "reference": reference,
                    "notes": "Finalized Daily Sales invoice",
                }
            )
        if free_pieces:
            events.append(
                {
                    "occurred_at": occurred_at,
                    "effective_time": occurred_at,
                    "order": (2, item.pk),
                    "movement": "Free product",
                    "in_pieces": ZERO,
                    "out_pieces": free_pieces,
                    "reference": reference,
                    "notes": f"{_display_number(free_pieces)} PCS free product on finalized Daily Sales invoice",
                }
            )
        if returned:
            events.append(
                {
                    "occurred_at": occurred_at,
                    "effective_time": occurred_at,
                    "order": (3, item.pk),
                    "movement": "Finalized return",
                    "in_pieces": returned,
                    "out_pieces": ZERO,
                    "reference": reference,
                    "notes": "Return recorded on the finalized invoice",
                }
            )
        if damage:
            events.append(
                {
                    "occurred_at": occurred_at,
                    "effective_time": occurred_at,
                    "order": (4, item.pk),
                    "movement": "Damage",
                    "in_pieces": ZERO,
                    "out_pieces": ZERO,
                    "reference": reference,
                    "notes": f"{_display_number(damage)} PCS damaged; already included in that invoice's dispatched quantity.",
                }
            )

    for adj in StockTransaction.objects.filter(
        group=product.group, product=product, transaction_type=StockTransaction.ADJUSTMENT
    ).order_by("created_at", "pk"):
        occurred_at = _adjustment_datetime(adj)
        qty = Decimal(adj.quantity)
        is_reset = "Manual bulk stock reset" in (adj.reference or "")
        adj_time = adj.created_at if adj.created_at else occurred_at
        events.append(
            {
                "occurred_at": occurred_at,
                "effective_time": adj_time,
                "order": (4, adj.pk),
                "is_reset": is_reset,
                "movement": "Stock adjustment",
                "in_pieces": qty if qty > 0 else ZERO,
                "out_pieces": abs(qty) if qty < 0 else ZERO,
                "reference": adj.reference or "Manual bulk stock reset",
                "notes": adj.reference or "Manual bulk stock reset",
            }
        )

    events.sort(key=lambda event: (event.get("effective_time") or event["occurred_at"], event["order"]))
    balance = ZERO
    for event in events:
        if event.get("is_reset"):
            balance = ZERO
        else:
            balance = max(ZERO, balance + event["in_pieces"] - event["out_pieces"])
        event["balance_pieces"] = balance
        event["in_display"] = _display_number(event["in_pieces"]) if event["in_pieces"] else "-"
        event["out_display"] = _display_number(event["out_pieces"]) if event["out_pieces"] else "-"
        event["balance_display"] = stock_display(balance, product.ctn_size, product.unit)
    return events
