from django.contrib.auth.decorators import login_required
from datetime import date, datetime
from decimal import Decimal



def _verify_partner_ownership(request, obj):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated or user.is_superuser:
        return
    obj_group = getattr(obj, 'group', None)
    if obj_group and obj_group.owner_id and obj_group.owner_id != user.id:
        raise Http404('Partner record does not belong to your business account.')

from django.contrib import messages
from django.db import transaction as db_transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from dealers.context import get_current_group

from .forms import CompanySetupForm, QuickTransactionForm
from .models import BusinessPartner, PartnerTransaction
from .pdf import generate_partner_ledger_pdf
from .services import (
    ZERO,
    format_signed_currency,
    get_monthly_ledger_list,
    get_partner_current_balance,
    get_partner_monthly_statement,
)


def _get_year_month(request, partner=None):
    month_param = request.GET.get("month", "").strip()
    today = timezone.now().date()
    if month_param:
        try:
            parts = month_param.split("-")
            return int(parts[0]), int(parts[1])
        except (ValueError, IndexError):
            pass
    year = request.GET.get("year")
    month = request.GET.get("month_num")
    if year and month:
        try:
            return int(year), int(month)
        except ValueError:
            pass
    if partner:
        has_today = partner.transactions.filter(date__year=today.year, date__month=today.month).exists()
        if not has_today:
            latest_tx = partner.transactions.order_by("-date").first()
            if latest_tx:
                return latest_tx.date.year, latest_tx.date.month
    return today.year, today.month


@login_required
def ledger_view(request):
    """
    Main Business Partner Ledger Sheet for the active group.
    - Set up once per group (Partner Code & Name, Address, Phone, Opening Balance).
    - Directly view monthly ledger sheet matching 100486.pdf.
    - Insert transaction rows directly on the sheet.
    - Seamlessly access past and current Monthly Ledger List.
    """
    group = get_current_group(request)
    if not group:
        return redirect("group-select")

    partner = BusinessPartner.get_for_group(group)

    # If company partner is not set up for this group yet, show setup form
    if not partner:
        if request.method == "POST" and "setup_company" in request.POST:
            setup_form = CompanySetupForm(request.POST, group=group)
            if setup_form.is_valid():
                with db_transaction.atomic():
                    partner = setup_form.save(commit=False)
                    partner.group = group
                    partner.save()
                messages.success(request, f"Company Partner '{partner.name}' successfully configured for {group.name}!")
                return redirect("partner-dashboard")
        else:
            # Prefill sensible default for this group
            default_code = "100486"
            default_name = f"{group.name} Company"
            setup_form = CompanySetupForm(
                group=group,
                initial={
                    "code": default_code,
                    "name": default_name,
                    "address": "Aafia Enterprise Ariful Islam",
                    "phone": "Mokrabpur Bazar, Nangalkot, Comilla",
                    "opening_balance": Decimal("-594.05"),
                },
            )
        return render(request, "partners/setup_company.html", {"group": group, "form": setup_form})

    # Year & Month handling
    year, month = _get_year_month(request, partner=partner)
    statement = get_partner_monthly_statement(partner, year, month)
    monthly_list = get_monthly_ledger_list(partner)

    # Next document number preview
    suggested_doc_num = PartnerTransaction.next_document_number(group, PartnerTransaction.DocType.INVOICE)

    quick_form = QuickTransactionForm(
        group=group,
        partner=partner,
        initial={
            "date": timezone.now().date(),
            "document_number": suggested_doc_num,
            "bank_cash": "Pubali Bank Limited",
            "document_type": PartnerTransaction.DocType.PAYMENT,
            "unallocated_amount": Decimal("0.00"),
        },
    )

    profile_form = CompanySetupForm(instance=partner, group=group)

    tab = request.GET.get("tab", "ledger")

    context = {
        "group": group,
        "partner": partner,
        "statement": statement,
        "year": year,
        "month": month,
        "selected_month_str": f"{year}-{month:02d}",
        "quick_form": quick_form,
        "profile_form": profile_form,
        "monthly_list": monthly_list,
        "tab": tab,
    }
    return render(request, "partners/ledger.html", context)


@login_required
@require_POST
def transaction_insert(request):
    """
    Directly insert a transaction row into the ledger sheet.
    """
    group = get_current_group(request)
    partner = BusinessPartner.get_for_group(group)
    if not partner:
        return redirect("partner-dashboard")

    form = QuickTransactionForm(request.POST, group=group, partner=partner)
    tx_year = request.POST.get("target_year")
    tx_month = request.POST.get("target_month")

    if form.is_valid():
        with db_transaction.atomic():
            tx = form.save(commit=False)
            tx.group = group
            tx.partner = partner
            tx.save()
        messages.success(request, f"Row inserted: {tx.document_number} ({tx.document_type})")
        # Stay on the month of the transaction
        return redirect(f"/partners/?month={tx.date.year}-{tx.date.month:02d}")
    else:
        err_msg = " / ".join([f"{k}: {', '.join(v)}" for k, v in form.errors.items()])
        messages.error(request, f"Could not insert row: {err_msg}")
        month_param = f"{tx_year}-{int(tx_month):02d}" if tx_year and tx_month else ""
        return redirect(f"/partners/?month={month_param}" if month_param else "/partners/")


@login_required
@require_POST
def company_profile_update(request):
    """
    Update company partner header profile (Code, Name, Address, Phone, Base Opening Balance).
    """
    group = get_current_group(request)
    partner = get_object_or_404(BusinessPartner, group=group)

    form = CompanySetupForm(request.POST, instance=partner, group=group)
    if form.is_valid():
        with db_transaction.atomic():
            form.save()
        messages.success(request, "Company partner profile updated successfully.")
    else:
        err_msg = " / ".join([f"{k}: {', '.join(v)}" for k, v in form.errors.items()])
        messages.error(request, f"Update failed: {err_msg}")

    return redirect("partner-dashboard")


@login_required
@require_POST
def transaction_delete(request, pk):
    """
    Delete a transaction row.
    """
    group = get_current_group(request)
    tx = get_object_or_404(PartnerTransaction, pk=pk, group=group)
    _verify_partner_ownership(request, tx)
    target_year = tx.date.year
    target_month = tx.date.month
    doc_num = tx.document_number

    with db_transaction.atomic():
        tx.delete()

    messages.success(request, f"Transaction {doc_num} deleted.")
    return redirect(f"/partners/?month={target_year}-{target_month:02d}")


@login_required
def ledger_pdf_export(request):
    """
    Export current monthly statement as PDF matching 100486.pdf.
    """
    group = get_current_group(request)
    partner = BusinessPartner.get_for_group(group)
    if not partner:
        raise Http404("Partner company not set up.")

    year, month = _get_year_month(request, partner=partner)
    statement = get_partner_monthly_statement(partner, year, month)
    pdf_bytes = generate_partner_ledger_pdf(statement)

    filename = f"Business_Partner_Ledger_{partner.code}_{year}_{month:02d}.pdf"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
def ledger_print(request):
    """
    Printable HTML statement view matching 100486.pdf.
    """
    group = get_current_group(request)
    partner = BusinessPartner.get_for_group(group)
    if not partner:
        raise Http404("Partner company not set up.")

    year, month = _get_year_month(request, partner=partner)
    statement = get_partner_monthly_statement(partner, year, month)

    context = {
        "group": group,
        "partner": partner,
        "statement": statement,
    }
    return render(request, "partners/statement_print.html", context)
