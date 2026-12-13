from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Sum
from django.utils import timezone


ZERO = Decimal("0.00")


def format_signed_currency(val, include_prefix=True) -> str:
    """
    Format signed balance:
    - Positive: +Tk. 5,000.00 or +5,000.00
    - Negative: -Tk. 4,000.00 or -4,000.00
    - Zero: Tk. 0.00 or 0.00
    """
    if val is None:
        return "Tk. 0.00" if include_prefix else "0.00"
    val = Decimal(str(val))
    prefix = "Tk. " if include_prefix else ""
    if val > ZERO:
        return f"+{prefix}{val:,.2f}"
    elif val < ZERO:
        return f"-{prefix}{abs(val):,.2f}"
    return f"{prefix}0.00"


def get_partner_current_balance(partner) -> Decimal:
    """
    Total Balance = Total Debit − Total Credit
    (No artificial opening balance logic)
    """
    if not partner:
        return ZERO
    totals = partner.transactions.aggregate(
        total_debit=Sum("debit"),
        total_credit=Sum("credit"),
    )
    total_debit = totals["total_debit"] or ZERO
    total_credit = totals["total_credit"] or ZERO
    return total_debit - total_credit


def get_month_range(year: int, month: int):
    month_start = date(year, month, 1)
    if month == 12:
        next_month_start = date(year + 1, 1, 1)
    else:
        next_month_start = date(year, month + 1, 1)
    month_end = next_month_start - timedelta(days=1)
    return month_start, month_end, next_month_start


def get_partner_monthly_statement(partner, year: int, month: int) -> dict:
    """
    Computes monthly ledger statement:
    - Running balance calculated progressively from actual transactions.
    - No 'Opening Balance' row or artificial opening balance logic.
    - Cumulative running balance: prior net transactions + current month transactions.
    """
    month_start, month_end, next_month_start = get_month_range(year, month)

    # Prior net transactions before this month (for cumulative running balance)
    prior_totals = partner.transactions.filter(date__lt=month_start).aggregate(
        total_debit=Sum("debit"),
        total_credit=Sum("credit"),
    )
    prior_debit = prior_totals["total_debit"] or ZERO
    prior_credit = prior_totals["total_credit"] or ZERO
    prior_net = prior_debit - prior_credit

    # Month transactions
    tx_qs = partner.transactions.filter(
        date__gte=month_start,
        date__lte=month_end,
    ).order_by("date", "id")

    running = prior_net
    rows = []
    total_debit = ZERO
    total_credit = ZERO

    for tx in tx_qs:
        running = running + tx.debit - tx.credit
        total_debit += tx.debit
        total_credit += tx.credit
        rows.append({
            "tx": tx,
            "id": tx.id,
            "date": tx.date,
            "document_number": tx.document_number,
            "document_type": tx.document_type,
            "narration": tx.narration,
            "debit": tx.debit,
            "credit": tx.credit,
            "balance": running,
            "balance_formatted": f"{running:,.2f}",
            "balance_signed_formatted": format_signed_currency(running, include_prefix=False),
            "bank_cash": tx.bank_cash,
            "allocation_no": tx.allocation_no,
            "unallocated_amount": tx.unallocated_amount,
            "reference": tx.reference,
        })

    month_closing_balance = running
    current_overall_balance = get_partner_current_balance(partner)

    # Previous and next month helpers
    if month == 1:
        prev_year, prev_month = year - 1, 12
    else:
        prev_year, prev_month = year, month - 1

    if month == 12:
        next_year, next_month = year + 1, 1
    else:
        next_year, next_month = year, month + 1

    return {
        "partner": partner,
        "group": partner.group,
        "year": year,
        "month": month,
        "month_label": month_start.strftime("%B %Y"),
        "month_start": month_start,
        "month_end": month_end,
        "prev_year": prev_year,
        "prev_month": prev_month,
        "next_year": next_year,
        "next_month": next_month,
        "date_printed": timezone.now(),
        "rows": rows,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "closing_balance": month_closing_balance,
        "closing_balance_formatted": f"{month_closing_balance:,.2f}",
        "current_overall_balance": current_overall_balance,
        "current_overall_formatted": format_signed_currency(current_overall_balance),
        "net_movement": total_debit - total_credit,
    }


def get_monthly_ledger_list(partner) -> list:
    """
    Monthly Ledger List / Archive for easy access across all months.
    Clean list with:
    - Month Label (e.g. October 2026)
    - Total Debit (+)
    - Total Credit (−)
    - Net Month Balance
    - Transaction count
    """
    if not partner:
        return []

    today = timezone.now().date()
    earliest_tx = partner.transactions.order_by("date").first()
    start_date = earliest_tx.date if earliest_tx else today
    start_year = min(start_date.year, today.year)
    start_month = start_date.month if start_date.year == start_year else 1

    end_year = today.year
    end_month = today.month

    month_pairs = []
    y, m = start_year, start_month
    while (y < end_year) or (y == end_year and m <= end_month):
        month_pairs.append((y, m))
        if m == 12:
            y += 1
            m = 1
        else:
            m += 1

    month_pairs.reverse()

    monthly_list = []
    for yr, mn in month_pairs:
        stmt = get_partner_monthly_statement(partner, yr, mn)
        if len(stmt["rows"]) > 0 or (yr == today.year and mn == today.month):
            monthly_list.append({
                "year": yr,
                "month": mn,
                "month_label": stmt["month_label"],
                "total_debit": stmt["total_debit"],
                "total_credit": stmt["total_credit"],
                "closing_balance": stmt["closing_balance"],
                "tx_count": len(stmt["rows"]),
                "net_movement": stmt["net_movement"],
                "is_current": (yr == today.year and mn == today.month),
            })

    return monthly_list
