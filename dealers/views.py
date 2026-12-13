from django.views.decorators.http import require_POST
import mimetypes
import re
import uuid
from calendar import month_name
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import SimpleNamespace

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import ProtectedError, Q, Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from products.models import Product, sort_products_canonical
from .pdf import generate_due_report_pdf, generate_memo_pdf
from .context import get_current_group

from .credit import dealer_aging, dealer_ledger
from .models import (
    Dealer,
    DealerCredit,
    DealerPayment,
    Group,
    Route,
    next_dealer_code,
    validate_memo_file,
    CreditMemo,
    CreditMemoItem,
    next_memo_number,
)


def _internal_support_id(prefix="SUPPORT"):
    return f"{prefix}-{uuid.uuid4().hex}"


def _verify_ownership(request, obj):
    """Enforce strict multi-tenant ownership check to prevent IDOR / URL tampering."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or user.is_superuser:
        return
    obj_group = getattr(obj, "group", None)
    if obj_group and obj_group.owner_id and obj_group.owner_id != user.id:
        raise Http404("Requested resource does not belong to your business account.")


@login_required
def group_select(request):
    user = request.user
    if user and user.is_authenticated and not user.is_superuser:
        groups = Group.objects.filter(owner=user, active=True).order_by("name", "id")
    else:
        groups = Group.objects.filter(active=True).order_by("name", "id")
    current_group_id = request.session.get("current_group_id")
    theme_palette = ["green", "orange", "blue", "purple", "teal"]
    group_data = []
    for idx, g in enumerate(groups):
        words = g.name.strip().split()
        category_desc = "Wholesale & Distribution"
        if g.name == "BD Foods":
            short_code = "BF"
            initials = "BF"
            theme = "green"
            category_desc = "Food & FMCG Distribution"
        elif g.name == "Gold mark":
            short_code = "GM"
            initials = "GM"
            theme = "orange"
            category_desc = "Consumer Goods & Retail"
        elif g.name == "New Zealand Dairy":
            short_code = "NZ"
            initials = "NZ"
            theme = "blue"
            category_desc = "Dairy & Nutrition Products"
        elif len(words) >= 2:
            short_code = "".join(w[0] for w in words)[:4].upper()
            initials = (words[0][0] + words[1][0]).upper()
            theme = theme_palette[idx % len(theme_palette)]
        elif words and len(words[0]) >= 2:
            short_code = words[0][:3].upper()
            initials = words[0][:2].upper()
            theme = theme_palette[idx % len(theme_palette)]
        elif words and len(words[0]) == 1:
            short_code = words[0][0].upper()
            initials = words[0][0].upper()
            theme = theme_palette[idx % len(theme_palette)]
        else:
            short_code = "GP"
            initials = "GP"
            theme = theme_palette[idx % len(theme_palette)]
        group_data.append({
            "group": g,
            "initials": initials,
            "short_code": short_code,
            "theme": theme,
            "category_desc": category_desc,
            "is_current": g.pk == current_group_id,
            "shops_count": g.dealers.count(),
            "dealers_count": g.dealers.count(),
            "products_count": g.products.count(),
        })
    from payroll.models import Employee

    return render(request, "groups/select.html", {
        "groups": group_data,
        "current_group_id": current_group_id,
        "total_groups_count": groups.count(),
        "total_products_count": Product.objects.filter(group__in=groups).count(),
        "universal_shops_count": Dealer.objects.filter(group__in=groups).count(),
        "universal_memos_count": CreditMemo.objects.filter(group__in=groups).count(),
        "universal_employees_count": Employee.objects.filter(group__in=groups, status="Active").count(),
    })


@login_required
def open_group(request, pk):
    user = request.user
    if user and user.is_authenticated and not user.is_superuser:
        group = Group.objects.filter(pk=pk, owner=user, active=True).first()
    else:
        group = Group.objects.filter(pk=pk, active=True).first()
    if not group:
        messages.error(request, "The selected business group is not available.")
        return redirect("group-select")
    request.session["current_group_id"] = group.pk
    messages.success(request, f"Switched to {group.name}.")
    return redirect("dashboard")


def logout_view(request):
    logout(request)
    request.session.flush()
    messages.info(request, "You have been logged out.")
    return redirect("login")


@login_required
def switch_group(request):
    if request.method != "POST":
        return redirect("group-select")
    group_id = request.POST.get("group_id")
    user = request.user
    if user and user.is_authenticated and not user.is_superuser:
        group = Group.objects.filter(pk=group_id, owner=user, active=True).first()
    else:
        group = Group.objects.filter(pk=group_id, active=True).first()
    if not group:
        messages.error(request, "The selected business group is not available.")
        return redirect("group-select")
    request.session["current_group_id"] = group.pk
    next_url = request.POST.get("next", "").strip()
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = "/dashboard/"
    else:
        # Sanitize next_url: Never carry forward object IDs specific to a group
        if re.match(r"^/credit/dealers/\d+", next_url) or next_url.startswith("/credit/dealers/new/"):
            next_url = "/credit/"
        elif re.match(r"^/godown-stock/history/(challan/\d+|\d+)", next_url):
            next_url = "/godown-stock/history/"
        elif re.match(r"^/sales/transactions/\d+", next_url):
            next_url = "/sales/"
        elif re.match(r"^/products/\d+", next_url):
            next_url = "/product-setup/"
    return redirect(next_url)


@login_required
def create_group(request):
    error = None
    if request.method == "POST":
        group = Group(
            name=request.POST.get("name", "").strip(),
            owner=request.user if (request.user and request.user.is_authenticated) else None,
        )
        try:
            group.full_clean()
            group.save()
        except ValidationError as exc:
            error = "; ".join(sum(exc.message_dict.values(), []))
        if error is None:
            request.session["current_group_id"] = group.pk
            messages.success(request, f"{group.name} is now the current group.")
            return redirect("dashboard")
    return render(request, "groups/create.html", {"error": error})


@login_required
def delete_group(request, pk):
    if request.method != "POST":
        return redirect("dashboard")
    with transaction.atomic():
        user = request.user
        group_qs = Group.objects.select_for_update()
        if user and user.is_authenticated and not user.is_superuser:
            group = get_object_or_404(group_qs, pk=pk, owner=user)
        else:
            group = get_object_or_404(group_qs, pk=pk)
        if not group.is_empty:
            messages.error(request, f"{group.name} contains business data and cannot be deleted.")
            return redirect("dashboard")
        group_name = group.name
        try:
            group.delete()
        except ProtectedError:
            messages.error(request, f"{group.name} now contains business data and cannot be deleted.")
            return redirect("dashboard")
        if request.session.get("current_group_id") == pk:
            replacement_qs = Group.objects.filter(active=True).order_by("id")
            if user and user.is_authenticated and not user.is_superuser:
                replacement_qs = replacement_qs.filter(owner=user)
            replacement = replacement_qs.first()
            if replacement:
                request.session["current_group_id"] = replacement.pk
            else:
                request.session.pop("current_group_id", None)
    messages.success(request, f"{group_name} was deleted permanently.")
    next_url = request.POST.get("next", "").strip()
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = "/dashboard/"
    else:
        if re.match(r"^/credit/dealers/\d+", next_url) or next_url.startswith("/credit/dealers/new/"):
            next_url = "/credit/"
        elif re.match(r"^/godown-stock/history/(challan/\d+|\d+)", next_url):
            next_url = "/godown-stock/history/"
    return redirect(next_url)


def _universal_group(request=None):
    if request:
        return get_current_group(request)
    return Group.default()


def _dealer_context(group=None, request=None):
    target_group = group or _universal_group(request)
    routes_qs = Route.objects.filter(group=target_group, active=True).order_by("route_name", "id") if target_group else Route.objects.none()
    distinct_names = sorted(list(set(routes_qs.values_list("route_name", flat=True))))
    user = getattr(request, "user", None) if request else None
    if user and user.is_authenticated and not user.is_superuser:
        all_routes = list(Route.objects.filter(group__owner=user, active=True).values("id", "route_name", "group_id"))
        all_groups = list(Group.objects.filter(owner=user, active=True).order_by("name"))
    elif target_group and target_group.owner:
        all_routes = list(Route.objects.filter(group__owner=target_group.owner, active=True).values("id", "route_name", "group_id"))
        all_groups = list(Group.objects.filter(owner=target_group.owner, active=True).order_by("name"))
    else:
        all_routes = list(Route.objects.filter(active=True).values("id", "route_name", "group_id"))
        all_groups = list(Group.objects.filter(active=True).order_by("name"))
    return {
        "routes": routes_qs,
        "distinct_route_names": distinct_names,
        "all_routes": all_routes,
        "current_group": target_group,
        "all_groups": all_groups,
        "products": sort_products_canonical(
            Product.objects.filter(group=target_group, active=True).select_related("category", "group"),
            group=target_group,
        ) if target_group else [],
        "default_memo_number": next_memo_number(target_group) if target_group else "MEMO-0001",
        "today": timezone.localdate(),
    }


def _resolve_route(route_input, group):
    """
    Resolve a Route object from user input (either an existing route ID or a typed route name).
    Ensures the returned Route belongs to `group` so Dealer validation remains consistent.
    """
    if not route_input:
        return None
    cleaned = " ".join(str(route_input).split())
    if not cleaned:
        return None

    # Check if input is an existing route ID
    if cleaned.isdigit():
        route = Route.objects.filter(pk=int(cleaned)).first()
        if route:
            if route.group_id == group.pk:
                return route
            cleaned = route.route_name

    # Check case-insensitive match by route_name in target group
    route = Route.objects.filter(group=group, route_name__iexact=cleaned).first()
    if route:
        return route

    # Create new route in target group
    day_name = timezone.localdate().strftime("%A")
    valid_weekdays = dict(Route.WEEKDAY_CHOICES)
    weekday = day_name if day_name in valid_weekdays else Route.SATURDAY
    route = Route(
        group=group,
        route_name=cleaned,
        weekday=weekday,
        active=True,
    )
    route.save()
    return route


def _get_scoped_dealer(request, pk, group=None):
    """
    Safely retrieve a shop and enforce multi-tenant isolation.
    """
    dealer = Dealer.objects.filter(pk=pk).select_related("group", "route").first()
    if dealer is None:
        messages.warning(request, "The requested shop was not found.")
        return None, redirect("dealer-list")
    _verify_ownership(request, dealer)
    return dealer, None


@login_required
def dealer_list(request):
    group = get_current_group(request)
    user = getattr(request, "user", None)
    if user and user.is_authenticated and not user.is_superuser:
        dealers = Dealer.objects.filter(group__owner=user).select_related("route", "group")
        all_group_dealers = Dealer.objects.filter(group__owner=user)
    elif group:
        dealers = Dealer.objects.filter(group=group).select_related("route", "group")
        all_group_dealers = Dealer.objects.filter(group=group)
    else:
        dealers = Dealer.objects.all().select_related("route", "group")
        all_group_dealers = Dealer.objects.all()

    query = request.GET.get("q", "").strip()
    route_id = request.GET.get("route", "").strip()
    group_filter = request.GET.get("group", "").strip()
    due_filter = request.GET.get("due", "").strip()
    status_filter = request.GET.get("status", "active").strip()

    if query:
        dealers = dealers.filter(
            Q(name__icontains=query)
            | Q(code__icontains=query)
            | Q(phone__icontains=query)
            | Q(location__icontains=query)
            | Q(address__icontains=query)
        )
    if route_id:
        dealers = dealers.filter(route_id=route_id)
    if group_filter:
        if group_filter in ("all_only", "universal"):
            dealers = dealers.filter(is_all_groups=True)
        elif group_filter.isdigit():
            dealers = dealers.filter(Q(group_id=int(group_filter)) | Q(is_all_groups=True))
    if status_filter in ("active", "inactive"):
        dealers = dealers.filter(active=(status_filter == "active"))

    rows = []

    for dealer in dealers.distinct().order_by("name", "id"):
        due = dealer.current_due

        # Filter by due status
        if due_filter == "due" and due <= 0:
            continue
        if due_filter in ("clear", "zero") and due > 0:
            continue
        if due_filter == "overpaid":
            ledger = dealer_ledger(dealer)
            last_balance = ledger[-1]["balance"] if ledger else Decimal("0")
            if last_balance >= 0:
                continue

        rows.append({
            "dealer": dealer,
            "due": due,
        })

    today = timezone.localdate()
    month_payments = DealerPayment.objects.filter(
        payment_date__year=today.year,
        payment_date__month=today.month,
    )
    credits_agg_qs = DealerCredit.objects.all()
    payments_agg_qs = DealerPayment.objects.all()

    if user and user.is_authenticated and not user.is_superuser:
        month_payments = month_payments.filter(group__owner=user)
        credits_agg_qs = credits_agg_qs.filter(group__owner=user)
        payments_agg_qs = payments_agg_qs.filter(group__owner=user)
    elif group:
        month_payments = month_payments.filter(group=group)
        credits_agg_qs = credits_agg_qs.filter(group=group)
        payments_agg_qs = payments_agg_qs.filter(group=group)

    total_group_shops = all_group_dealers.count()
    shops_with_due = 0
    shops_zero_due = 0
    total_outstanding = Decimal("0")

    for d in all_group_dealers.filter(active=True):
        d_due = d.current_due
        if d_due > 0:
            shops_with_due += 1
            total_outstanding += d_due
        else:
            shops_zero_due += 1

    totals = {
        "dealers": total_group_shops,
        "with_due": shops_with_due,
        "clear": shops_zero_due,
        "outstanding": total_outstanding,
        "payments": sum((payment.amount for payment in month_payments), Decimal("0")),
        "total_credit": credits_agg_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0"),
        "total_payments": payments_agg_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0"),
    }

    return render(
        request,
        "dealers/list.html",
        {
            "rows": rows,
            "totals": totals,
            "query": query,
            "route_id": route_id,
            "due_filter": due_filter,
            "status_filter": status_filter,
            "selected_group_id": group_filter,
            **_dealer_context(group),
        },
    )


@login_required
def dealer_create(request):
    group = get_current_group(request)
    dealer_code = next_dealer_code(group)
    products_qs = Product.objects.filter(group=group, active=True).select_related("category", "group")
    products = sort_products_canonical(products_qs, group=group)

    if request.method == "POST":
        try:
            shop_name = request.POST.get("name", "").strip()
            if not shop_name:
                raise ValidationError({"name": "Shop name is required."})

            if Dealer.objects.filter(group=group, name__iexact=shop_name).exists():
                raise ValidationError({"name": "A shop with this name already exists. Please open the existing shop instead."})

            create_pg_val = request.POST.get("product_group", "all").strip()
            is_all_groups = False
            if create_pg_val == "all" or not create_pg_val:
                is_all_groups = True
                group = get_current_group(request)
            elif create_pg_val.isdigit():
                target_create_g = Group.objects.filter(pk=int(create_pg_val), active=True).first()
                if target_create_g:
                    group = target_create_g
                    is_all_groups = False
                else:
                    group = get_current_group(request)
                    is_all_groups = True
            else:
                is_all_groups = True
                group = get_current_group(request)

            route_input = request.POST.get("route_name") or request.POST.get("route")
            route = _resolve_route(route_input, group)
            if route is None:
                raise ValidationError({"route": "Select or type a route for this shop."})

            is_active = request.POST.get("active", "1") in ("1", "true", "True", True)
            opening_due = Decimal(request.POST.get("opening_due") or 0)
            if opening_due < 0:
                raise ValidationError({"opening_due": "Opening due cannot be negative."})

            # Check if internal memo product lines were submitted
            product_ids = request.POST.getlist("product_id[]") or request.POST.getlist("product_id")
            product_names = request.POST.getlist("product_name[]") or request.POST.getlist("product_name")
            units = request.POST.getlist("unit[]") or request.POST.getlist("unit")
            quantities = request.POST.getlist("quantity[]") or request.POST.getlist("quantity")
            unit_prices = request.POST.getlist("unit_price[]") or request.POST.getlist("unit_price")

            valid_items = []
            subtotal = Decimal("0.00")
            max_len = max(len(product_ids), len(product_names), len(quantities))
            for idx in range(max_len):
                p_id = product_ids[idx] if idx < len(product_ids) else ""
                p_name = product_names[idx].strip() if idx < len(product_names) else ""
                p_unit = units[idx].strip() if idx < len(units) else "PCS"
                p_qty_str = quantities[idx] if idx < len(quantities) else "0"
                p_price_str = unit_prices[idx] if idx < len(unit_prices) else "0"

                if not p_id and not p_name:
                    continue

                try:
                    qty = Decimal(p_qty_str)
                    price = Decimal(p_price_str)
                except (InvalidOperation, TypeError, ValueError):
                    continue

                if qty <= 0:
                    continue

                # Universal product lookup: accepts active products across all groups for memo
                product_obj = Product.objects.filter(pk=p_id, active=True).first() if p_id else None
                if p_id and not product_obj:
                    # Stale or invalid ID
                    continue

                name = product_obj.name if product_obj else p_name
                unit_val = p_unit or (product_obj.unit if product_obj else "PCS")
                line_total = (qty * price).quantize(Decimal("0.01"))
                subtotal += line_total

                valid_items.append({
                    "product": product_obj,
                    "product_name": name,
                    "unit": unit_val,
                    "quantity": qty,
                    "unit_price": price,
                    "total": line_total,
                    "sort_order": len(valid_items) + 1,
                })

            try:
                discount = Decimal(request.POST.get("discount") or 0)
                if discount < 0:
                    discount = Decimal("0.00")
            except (InvalidOperation, TypeError):
                discount = Decimal("0.00")

            memo_total = max(subtotal - discount, Decimal("0.00")).quantize(Decimal("0.01"))
            post_immediately = request.POST.get("post_memo_to_ledger") in ("1", "true", "True", True, "on")

            # Avoid double-counting when opening_due is auto-synced from memo_total
            if valid_items and post_immediately:
                if opening_due == memo_total:
                    db_opening_due = Decimal("0.00")
                elif opening_due > memo_total:
                    db_opening_due = opening_due - memo_total
                else:
                    db_opening_due = opening_due
            else:
                db_opening_due = opening_due

            with transaction.atomic():
                dealer = Dealer(
                    group=group,
                    name=shop_name,
                    code=next_dealer_code(group),
                    route=route,
                    address=request.POST.get("address", "").strip(),
                    location=request.POST.get("location", "").strip(),
                    phone=request.POST.get("phone", "").strip(),
                    contact_person="",
                    opening_due=db_opening_due,
                    is_all_groups=is_all_groups,
                    active=is_active,
                    memo=request.POST.get("memo", "").strip(),
                    memo_image=request.FILES.get("memo_image"),
                )
                dealer.save()

                if valid_items:
                    memo_date_str = request.POST.get("memo_date") or timezone.localdate().isoformat()
                    try:
                        memo_date = date.fromisoformat(memo_date_str)
                    except ValueError:
                        memo_date = timezone.localdate()

                    memo_number = _internal_support_id("CREDIT-MEMO")

                    memo_notes = request.POST.get("memo_notes", "").strip()

                    credit_tx = None
                    memo_status = CreditMemo.DRAFT

                    if post_immediately and memo_total > 0:
                        credit_tx = DealerCredit.objects.create(
                            group=group,
                            dealer=dealer,
                            credit_date=memo_date,
                            amount=memo_total,
                            reference=f"Initial Memo #{memo_number}",
                            memo_number=memo_number,
                            notes=memo_notes or f"Initial credit memo {memo_number}",
                        )
                        memo_status = CreditMemo.FINALIZED

                    memo = CreditMemo.objects.create(
                        group=group,
                        dealer=dealer,
                        credit_transaction=credit_tx,
                        memo_number=memo_number,
                        date=memo_date,
                        subtotal=subtotal,
                        discount=discount,
                        total_amount=memo_total,
                        notes=memo_notes,
                        status=memo_status,
                    )
                    for item in valid_items:
                        CreditMemoItem.objects.create(
                            memo=memo,
                            product=item["product"],
                            product_name=item["product_name"],
                            unit=item["unit"],
                            quantity=item["quantity"],
                            unit_price=item["unit_price"],
                            total=item["total"],
                            sort_order=item["sort_order"],
                        )

                    if memo_status == CreditMemo.FINALIZED:
                        messages.success(request, f"{dealer.name} was added with initial memo '{memo_number}' (৳ {memo_total:.2f}) posted to credit ledger.")
                    else:
                        messages.success(request, f"{dealer.name} was added with initial draft memo '{memo_number}'. Draft memo does not alter due balance.")
                else:
                    messages.success(request, f"{dealer.name} was added.")

            return redirect("dealer-detail", dealer.pk)

        except (ValidationError, InvalidOperation, TypeError, ValueError) as exc:
            error_msg = "; ".join(sum(exc.message_dict.values(), [])) if hasattr(exc, "message_dict") else str(exc)
            return render(
                request,
                "dealers/form.html",
                {
                    "dealer": None,
                    "dealer_code": dealer_code,
                    "error": error_msg,
                    **_dealer_context(group),
                },
            )

    return render(
        request,
        "dealers/form.html",
        {
            "dealer": None,
            "dealer_code": dealer_code,
            **_dealer_context(group),
        },
    )


@login_required
def dealer_edit(request, pk):
    dealer, error_redirect = _get_scoped_dealer(request, pk)
    if error_redirect:
        return error_redirect
    group = dealer.group or get_current_group(request)
    dealer_code = dealer.code
    if request.method == "POST":
        try:
            shop_name = request.POST.get("name", "").strip()
            if not shop_name:
                raise ValidationError({"name": "Shop name is required."})

            if Dealer.objects.filter(group=dealer.group, name__iexact=shop_name).exclude(pk=dealer.pk).exists():
                raise ValidationError({"name": "A shop with this name already exists. Please open the existing shop instead."})

            dealer.name = shop_name
            if "product_group" in request.POST:
                edit_pg_val = request.POST.get("product_group", "").strip()
                if edit_pg_val == "all" or not edit_pg_val:
                    dealer.is_all_groups = True
                elif edit_pg_val.isdigit():
                    edit_tg = Group.objects.filter(pk=int(edit_pg_val), active=True).first()
                    if edit_tg:
                        dealer.group = edit_tg
                        dealer.is_all_groups = False
            route_input = request.POST.get("route_name") or request.POST.get("route")
            route = _resolve_route(route_input, dealer.group)
            if not route:
                raise ValidationError({"route": "Select or type a route for this shop."})
            dealer.route = route
            dealer.address = request.POST.get("address", "").strip()
            dealer.location = request.POST.get("location", "").strip()
            dealer.phone = request.POST.get("phone", "").strip()
            if "contact_person" in request.POST:
                dealer.contact_person = request.POST.get("contact_person", "").strip()
            if "active" in request.POST:
                dealer.active = request.POST.get("active") in ("1", "true", "True", True)
            dealer.opening_due = Decimal(request.POST.get("opening_due") or 0)
            dealer.memo = request.POST.get("memo", "").strip()
            if request.POST.get("remove_memo_image") == "1" and dealer.memo_image:
                dealer.memo_image.delete(save=False)
                dealer.memo_image = None
            if request.FILES.get("memo_image"):
                dealer.memo_image = request.FILES["memo_image"]
            dealer.save()
            messages.success(request, "Shop details updated.")
            return redirect("dealer-detail", dealer.pk)
        except (ValidationError, InvalidOperation, TypeError, ValueError) as exc:
            error_msg = "; ".join(sum(exc.message_dict.values(), [])) if hasattr(exc, "message_dict") else str(exc)
            return render(
                request,
                "dealers/form.html",
                {
                    "dealer": dealer,
                    "dealer_code": dealer_code,
                    "error": error_msg,
                    **_dealer_context(group),
                },
            )
    return render(request, "dealers/form.html", {"dealer": dealer, "dealer_code": dealer_code, **_dealer_context(group)})


@login_required
def dealer_detail(request, pk):
    group = _universal_group()
    dealer, error_redirect = _get_scoped_dealer(request, pk, group)
    if error_redirect:
        return error_redirect
    ledger = dealer_ledger(dealer)
    due = dealer.current_due
    invoices = dealer.sales_transactions.filter(status="FINALIZED").order_by("-date", "-created_at")
    payments = dealer.payments.order_by("-payment_date", "-created_at")
    manual_credits = dealer.manual_credits.order_by("-credit_date", "-created_at")

    total_debits = sum((event["debit"] for event in ledger), Decimal("0"))
    total_credits = sum((event["credit"] for event in ledger), Decimal("0"))
    recent_credit = manual_credits.first()
    credit_memos = dealer.credit_memos.select_related("credit_transaction").prefetch_related("items").order_by("-date", "-created_at")

    return render(
        request,
        "dealers/detail.html",
        {
            "dealer": dealer,
            "ledger": ledger,
            "due": due,
            "aging": dealer_aging(dealer),
            "payments": payments,
            "credits": manual_credits,
            "credit_memos": credit_memos,
            "invoices": invoices,
            "total_debits": total_debits,
            "total_credits": total_credits,
            "recent_credit": recent_credit,
            "can_delete": due <= 0,
            **_dealer_context(group),
        },
    )


@login_required
def dealer_payment(request, pk):
    group = _universal_group()
    dealer, error_redirect = _get_scoped_dealer(request, pk, group)
    if error_redirect:
        return error_redirect
    if request.method == "POST":
        try:
            method_raw = (request.POST.get("method") or DealerPayment.CASH).strip().upper()
            valid_methods = dict(DealerPayment.PAYMENT_METHODS)
            method_val = method_raw if method_raw in valid_methods else DealerPayment.CASH
            payment = DealerPayment(
                group=dealer.group,
                dealer=dealer,
                payment_date=date.fromisoformat(request.POST.get("payment_date") or timezone.localdate().isoformat()),
                amount=Decimal(request.POST.get("amount") or 0),
                method=method_val,
                reference=request.POST.get("reference", "").strip(),
                notes=request.POST.get("notes", "").strip(),
            )
            payment.save()
            messages.success(request, f"Payment of {payment.amount:.2f} received.")
            return redirect("dealer-detail", dealer.pk)
        except (ValidationError, InvalidOperation, TypeError, ValueError) as exc:
            error_msg = "; ".join(sum(exc.message_dict.values(), [])) if hasattr(exc, "message_dict") else str(exc)
            return render(
                request,
                "dealers/payment.html",
                {
                    "dealer": dealer,
                    "error": error_msg,
                    "methods": DealerPayment.PAYMENT_METHODS,
                    "today": timezone.localdate(),
                    **_dealer_context(group),
                },
            )
    return render(request, "dealers/payment.html", {"dealer": dealer, "methods": DealerPayment.PAYMENT_METHODS, "today": timezone.localdate(), **_dealer_context(group)})


@login_required
def dealer_credit(request, pk=None):
    group = _universal_group()
    dealer = None
    if pk:
        dealer, error_redirect = _get_scoped_dealer(request, pk, group)
        if error_redirect:
            return error_redirect
    else:
        shop_id = request.GET.get("shop") or request.POST.get("shop")
        if shop_id:
            dealer, error_redirect = _get_scoped_dealer(request, shop_id, group)
            if error_redirect:
                return error_redirect

    shops = Dealer.objects.filter(active=True).select_related("route", "group").order_by("name", "id")
    products_qs = Product.objects.filter(active=True).select_related("category", "group")
    products = sort_products_canonical(products_qs, group=group)
    default_memo_number = next_memo_number(group)

    if request.method == "POST":
        try:
            if not dealer:
                shop_id = request.POST.get("shop")
                if not shop_id:
                    raise ValidationError({"shop": "Please select a shop for this credit entry."})
                dealer, error_redirect = _get_scoped_dealer(request, shop_id, group)
                if error_redirect:
                    return error_redirect

            credit_date_str = request.POST.get("credit_date") or timezone.localdate().isoformat()
            try:
                credit_date = date.fromisoformat(credit_date_str)
            except ValueError:
                credit_date = timezone.localdate()

            notes = request.POST.get("notes", "").strip()
            memo_file = request.FILES.get("memo_attachment")
            if memo_file:
                validate_memo_file(memo_file)

            # Check if internal memo product lines were submitted
            product_ids = request.POST.getlist("product_id[]") or request.POST.getlist("product_id")
            product_names = request.POST.getlist("product_name[]") or request.POST.getlist("product_name")
            units = request.POST.getlist("unit[]") or request.POST.getlist("unit")
            quantities = request.POST.getlist("quantity[]") or request.POST.getlist("quantity")
            unit_prices = request.POST.getlist("unit_price[]") or request.POST.getlist("unit_price")

            valid_items = []
            subtotal = Decimal("0.00")

            max_len = max(len(product_ids), len(product_names), len(quantities))
            for idx in range(max_len):
                p_id = product_ids[idx] if idx < len(product_ids) else ""
                p_name = product_names[idx].strip() if idx < len(product_names) else ""
                p_unit = units[idx].strip() if idx < len(units) else "PCS"
                p_qty_str = quantities[idx] if idx < len(quantities) else "0"
                p_price_str = unit_prices[idx] if idx < len(unit_prices) else "0"

                if not p_id and not p_name:
                    continue

                try:
                    qty = Decimal(p_qty_str)
                    price = Decimal(p_price_str)
                except (InvalidOperation, TypeError, ValueError):
                    continue

                if qty <= 0:
                    continue

                product_obj = products_qs.filter(pk=p_id).first() if p_id else None
                name = product_obj.name if product_obj else p_name
                unit_val = p_unit or (product_obj.unit if product_obj else "PCS")
                line_total = (qty * price).quantize(Decimal("0.01"))
                subtotal += line_total

                valid_items.append({
                    "product": product_obj,
                    "product_name": name,
                    "unit": unit_val,
                    "quantity": qty,
                    "unit_price": price,
                    "total": line_total,
                    "sort_order": len(valid_items) + 1,
                })

            try:
                discount = Decimal(request.POST.get("discount") or 0)
                if discount < 0:
                    discount = Decimal("0.00")
            except (InvalidOperation, TypeError):
                discount = Decimal("0.00")

            memo_total = max(subtotal - discount, Decimal("0.00")).quantize(Decimal("0.01"))

            # Determine credit amount
            amount_str = (request.POST.get("amount") or "").strip()
            amount = Decimal(0)
            if amount_str:
                try:
                    amount = Decimal(amount_str)
                except (InvalidOperation, TypeError, ValueError):
                    amount = Decimal(0)

            if valid_items and (amount <= 0 or not amount_str):
                amount = memo_total

            if amount <= 0:
                raise ValidationError({"amount": "Credit amount must be greater than zero."})

            memo_number = _internal_support_id("CREDIT-MEMO")

            reference = request.POST.get("reference", "").strip() or "Manual credit"

            with transaction.atomic():
                credit_group = dealer.group if dealer else group
                credit = DealerCredit.objects.create(
                    group=credit_group,
                    dealer=dealer,
                    credit_date=credit_date,
                    amount=amount,
                    reference=reference,
                    memo_number=memo_number,
                    memo_attachment=memo_file,
                    notes=notes,
                )

                memo = CreditMemo.objects.create(
                    group=credit_group,
                    dealer=dealer,
                    credit_transaction=credit,
                    memo_number=_internal_support_id("CREDIT-MEMO"),
                    date=credit_date,
                    subtotal=subtotal if valid_items else amount,
                    discount=discount if valid_items else Decimal("0.00"),
                    total_amount=memo_total if valid_items else amount,
                    notes=notes,
                    status=CreditMemo.FINALIZED,
                )
                if valid_items:
                    for item in valid_items:
                        CreditMemoItem.objects.create(
                            memo=memo,
                            product=item["product"],
                            product_name=item["product_name"],
                            unit=item["unit"],
                            quantity=item["quantity"],
                            unit_price=item["unit_price"],
                            total=item["total"],
                            sort_order=item["sort_order"],
                        )
                else:
                    CreditMemoItem.objects.create(
                        memo=memo,
                        product_name="Credit supplied",
                        unit="LOT",
                        quantity=Decimal("1"),
                        unit_price=amount,
                        total=amount,
                        sort_order=1,
                    )
                messages.success(request, f"Credit of {credit.amount:.2f} recorded for {dealer.name}. Credit Memo created.")

            return redirect("dealer-detail", dealer.pk)

        except (ValidationError, InvalidOperation, TypeError, ValueError) as exc:
            error_msg = "; ".join(sum(exc.message_dict.values(), [])) if hasattr(exc, "message_dict") else str(exc)
            return render(
                request,
                "dealers/credit.html",
                {
                    "dealer": dealer,
                    "shops": shops,
                    "products": products,
                    "default_memo_number": default_memo_number,
                    "error": error_msg,
                    "today": timezone.localdate(),
                    **_dealer_context(group),
                },
            )

    return render(
        request,
        "dealers/credit.html",
        {
            "dealer": dealer,
            "shops": shops,
            "products": products,
            "default_memo_number": default_memo_number,
            "today": timezone.localdate(),
            **_dealer_context(group),
        },
    )

@login_required
def credit_memo_document(request, pk):
    credit = DealerCredit.objects.filter(pk=pk).select_related("group", "dealer").first()
    if not credit:
        messages.warning(request, "The requested credit memo was not found.")
        return redirect("dealer-list")
    if not credit.memo_attachment:
        messages.warning(request, "No document attachment found for this credit entry.")
        return redirect("dealer-detail", credit.dealer_id)

    try:
        file_handle = credit.memo_attachment.open("rb")
    except (FileNotFoundError, OSError):
        messages.error(request, "The requested memo document file could not be found on the server.")
        return redirect("dealer-detail", credit.dealer_id)

    content_type, _ = mimetypes.guess_type(credit.memo_attachment.name)
    content_type = content_type or "application/octet-stream"
    filename = Path(credit.memo_attachment.name).name
    response = FileResponse(file_handle, content_type=content_type)
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


@login_required
def dealer_statement(request, pk):
    group = _universal_group()
    dealer, error_redirect = _get_scoped_dealer(request, pk, group)
    if error_redirect:
        return error_redirect
    return render(request, "dealers/statement.html", {"dealer": dealer, "ledger": dealer_ledger(dealer), "due": dealer.current_due, **_dealer_context(group)})


def _json_safe_credit_chatbot_response(response):
    def convert(value):
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        if isinstance(value, date):
            return value.isoformat()
        if hasattr(value, "_meta"):
            fields = {
                "id": value.pk,
                "name": getattr(value, "name", ""),
                "phone": getattr(value, "phone", ""),
                "location": getattr(value, "location", "") or getattr(value, "address", ""),
            }
            if hasattr(value, "route") and getattr(value, "route", None):
                fields["route"] = value.route.route_name
            if hasattr(value, "group") and getattr(value, "group", None):
                fields["group"] = value.group.name
            return fields
        if isinstance(value, dict):
            return {key: convert(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [convert(item) for item in value]
        return value
    return convert(response)


@login_required
@require_POST
def dealer_payment_delete(request, pk):
    payment = get_object_or_404(DealerPayment.objects.select_related("dealer"), pk=pk)
    dealer = payment.dealer
    confirmation = (request.POST.get("confirm") or "").strip().lower()
    if confirmation not in ("delete", "confirm"):
        messages.error(request, "Payment deletion was cancelled because explicit confirmation was not provided.")
        return redirect("dealer-detail", dealer.pk)
    amount = payment.amount
    payment.delete()
    messages.success(request, f"Payment record of Tk. {amount:.2f} was deleted and the shop balance was recalculated.")
    return redirect("dealer-detail", dealer.pk)


@login_required
def credit_chatbot(request):
    if request.method == "POST":
        query = (request.POST.get("query") or request.POST.get("message") or "").strip()
        response = _run_credit_chatbot_query(query)
        if response["pdf_url"]:
            response["download_url"] = response["pdf_url"] + ("&download=1" if "?" in response["pdf_url"] else "?download=1")
        if request.headers.get("x-requested-with") == "XMLHttpRequest" or request.content_type == "application/json":
            from django.http import JsonResponse
            return JsonResponse(_json_safe_credit_chatbot_response(response))
        pdf_url = response["pdf_url"]
        pdf_download_url = None
        if pdf_url:
            pdf_download_url = pdf_url + ("&download=1" if "?" in pdf_url else "?download=1")
        return render(request, "dealers/chatbot.html", {"query": query, "answer": response["answer"], "rows": response["rows"], "row_type": response["row_type"], "pdf_url": pdf_url, "pdf_download_url": pdf_download_url, "suggestions": _credit_chatbot_suggestions(), **_dealer_context()})
    return render(request, "dealers/chatbot.html", {"suggestions": _credit_chatbot_suggestions(), **_dealer_context()})


def _credit_chatbot_suggestions():
    shops = list(Dealer.objects.filter(active=True).order_by("name").values_list("name", flat=True)[:4])
    routes = list(Route.objects.filter(active=True).order_by("route_name").values_list("route_name", flat=True).distinct()[:4])
    groups = list(Group.objects.filter(active=True).order_by("name").values_list("name", flat=True)[:4])
    suggestions = []
    for shop in shops:
        suggestions.extend([
            f"How much does {shop} currently owe us?",
            f"Show all payments received from {shop}.",
        ])
        if len(suggestions) >= 6:
            break
    for route in routes:
        suggestions.append(f"Show all shops with outstanding dues on {route}.")
        suggestions.append(f"Generate a route-wise outstanding dues PDF report for {route}.")
        if len(suggestions) >= 10:
            break
    for group_name in groups:
        suggestions.append(f"Show the total outstanding balance for {group_name}.")
        if len(suggestions) >= 12:
            break
    if not suggestions:
        suggestions = [
            "Show all shops with outstanding dues.",
            "Show the complete credit history of a shop.",
            "Show all payments received from a shop.",
            "Show all outstanding credit memos.",
        ]
    return suggestions


def _find_shop(query):
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9 .&'-]*", query)
    candidates = Dealer.objects.filter(active=True).only("id", "name")
    best = None
    for dealer in candidates:
        if dealer.name.lower() in query.lower():
            best = dealer
            break
    if best:
        return best
    for dealer in candidates:
        normalized = re.sub(r"[^a-z0-9]+", " ", dealer.name.lower()).strip()
        if len(normalized) >= 4 and normalized in re.sub(r"[^a-z0-9]+", " ", query.lower()):
            best = dealer
            break
    return best


def _run_credit_chatbot_query(query):
    query_lower = query.lower()
    shop = _find_shop(query)
    if shop:
        due = shop.current_due
        if any(word in query_lower for word in ("payment", "paid", "received")):
            payments = list(shop.payments.order_by("-payment_date", "-created_at"))
            rows = [{"date": p.payment_date, "amount": p.amount, "reference": p.reference, "method": p.get_method_display()} for p in payments]
            total = sum((p.amount for p in payments), Decimal("0"))
            return {"answer": f"{shop.name} has received payments totaling Tk. {total:.2f}.", "rows": rows, "row_type": "payment", "pdf_url": None}
        if "memo" in query_lower or "credit history" in query_lower or "credits" in query_lower:
            memos = list(shop.credit_memos.order_by("-date", "-created_at"))
            rows = [{"memo": "Credit Memo", "date": m.date, "amount": m.total_amount, "status": m.status} for m in memos]
            outstanding_memos = [m for m in memos if m.status == CreditMemo.FINALIZED and not m.credit_transaction_id]
            if "outstanding" in query_lower:
                return {"answer": f"{shop.name} has {len(outstanding_memos)} outstanding credit memo(s).", "rows": [r for r in rows if r["status"] == CreditMemo.FINALIZED], "row_type": "memo", "pdf_url": None}
                return {"answer": f"{shop.name} has {len(memos)} credit memo(s) and a current balance of Tk. {due:.2f}.", "rows": rows, "row_type": "memo", "pdf_url": None}
        if "owe" in query_lower or "outstanding" in query_lower or "balance" in query_lower or "due" in query_lower:
            return {"answer": f"{shop.name} currently owes us Tk. {due:.2f}.", "rows": [{"shop": shop.name, "due": due}], "row_type": "balance", "pdf_url": None}
        ledger = dealer_ledger(shop)
        rows = [{"date": e["date"], "type": e["type"], "debit": e["debit"], "credit": e["credit"], "balance": e["balance"], "memo": "Credit Memo" if e["internal_memo"] else "-"} for e in ledger]
        return {"answer": f"Complete credit history for {shop.name}. Current balance: Tk. {due:.2f}.", "rows": rows, "row_type": "ledger", "pdf_url": None}

    route = next((r for r in Route.objects.filter(active=True) if r.route_name.lower() in query_lower), None)
    group = next((g for g in Group.objects.filter(active=True) if g.name.lower() in query_lower), None)
    if route or group:
        dealers = Dealer.objects.filter(active=True).select_related("route", "group")
        if route:
            dealers = dealers.filter(route=route)
        if group:
            dealers = dealers.filter(Q(group=group) | Q(is_all_groups=True))
        due_rows = []
        total = Decimal("0")
        for dealer in dealers:
            due = dealer.current_due
            if due > 0:
                due_rows.append({"dealer": dealer, "due": due})
                total += due
        route_name = route.route_name if route else ""
        group_name = group.name if group else ""
        params = []
        if route_name:
            params.append(f"route={route_name}")
        if group_name:
            params.append(f"group={group_name}")
        pdf_url = "/credit/due-report/pdf/" + ("?" + "&".join(params) if params else "")
        if "total" in query_lower or "how much" in query_lower:
            scope = " ".join(x for x in (group_name, route_name) if x)
            return {"answer": f"The total outstanding balance for {scope or 'the selected scope'} is Tk. {total:.2f}.", "rows": due_rows, "row_type": "due", "pdf_url": pdf_url}
        return {"answer": f"Found {len(due_rows)} shop(s) with outstanding dues. Total: Tk. {total:.2f}.", "rows": due_rows, "row_type": "due", "pdf_url": pdf_url}

    return {"answer": "I could not match that query to a shop, route, or group. Try a suggested prompt or include a complete shop, route, or group name.", "rows": [], "row_type": "none", "pdf_url": None}


@login_required
def credit_due_report_pdf(request):
    route_name = (request.GET.get("route") or "").strip()
    group_name = (request.GET.get("group") or "").strip()
    user = getattr(request, "user", None)
    if user and user.is_authenticated and not user.is_superuser:
        dealers = Dealer.objects.filter(group__owner=user, active=True).select_related("route", "group")
    else:
        dealers = Dealer.objects.filter(active=True).select_related("route", "group")
    if route_name:
        dealers = dealers.filter(route__route_name__iexact=route_name)
    if group_name:
        try:
            matched_group = Group.objects.get(name__iexact=group_name)
            dealers = dealers.filter(Q(group=matched_group) | Q(is_all_groups=True))
        except Group.DoesNotExist:
            pass
    rows = []
    for dealer in dealers.order_by("name", "id"):
        due = dealer.current_due
        if due > 0:
            rows.append({"dealer": dealer, "due": due})
    pdf_bytes = generate_due_report_pdf(rows, route_name=route_name, group_name=group_name)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    disposition = "attachment" if request.GET.get("download") == "1" else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="Route-Due-Report.pdf"'
    return response


@login_required
def dealer_delete(request, pk):
    if request.method != "POST":
        messages.error(request, "Invalid request method. Shop deletion must be performed using POST.")
        return redirect("dealer-detail", pk=pk)

    group = _universal_group()
    dealer, error_redirect = _get_scoped_dealer(request, pk, group)
    if error_redirect:
        return error_redirect

    action = request.POST.get("action", "delete")

    if action == "activate":
        dealer.active = True
        dealer.save(update_fields=["active"])
        messages.success(request, f"Shop '{dealer.name}' has been reactivated.")
        return redirect("dealer-detail", dealer.pk)

    if action == "deactivate":
        dealer.active = False
        dealer.save(update_fields=["active"])
        messages.success(request, f"Shop '{dealer.name}' has been deactivated/archived safely. Historical financial records remain intact.")
        return redirect("dealer-detail", dealer.pk)

    # Permanent Delete Workflow: Verified Zero Due
    # 1. Server-side balance verification (never trust browser)
    current_due = dealer.current_due
    if current_due > Decimal("0.00"):
        messages.error(
            request,
            f"Cannot permanently delete '{dealer.name}'. The shop has an outstanding due balance of ৳{current_due:.2f}. You can only permanently delete a shop after the due becomes zero (0.00).",
        )
        return redirect("dealer-detail", dealer.pk)

    if current_due < Decimal("0.00"):
        messages.error(
            request,
            f"Cannot permanently delete '{dealer.name}'. The shop has an overpaid/credit balance of ৳{abs(current_due):.2f}. Please reconcile the balance to zero (0.00) first.",
        )
        return redirect("dealer-detail", dealer.pk)

    # 3. Shop with verified zero due: execute atomic permanent deletion
    shop_name = dealer.name
    shop_code = dealer.code
    try:
        with transaction.atomic():
            # Disconnect credit transaction link from credit memos before deletion
            dealer.credit_memos.update(credit_transaction=None)
            # Delete memos and child items
            dealer.credit_memos.all().delete()
            # Delete manual credits
            dealer.manual_credits.all().delete()
            # Delete payments
            dealer.payments.all().delete()
            # Unlink sales and stock transactions so inventory and sales remain intact
            dealer.sales_transactions.update(dealer=None)
            dealer.stock_transactions.update(dealer=None)
            if dealer.memo_image:
                try:
                    dealer.memo_image.delete(save=False)
                except Exception:
                    pass
            dealer.delete()

        messages.success(request, f"Shop '{shop_name}' ({shop_code}) with zero due was permanently deleted from the database.")
        return redirect("dealer-list")
    except ProtectedError as exc:
        messages.error(
            request,
            f"Cannot permanently delete '{shop_name}' because database integrity constraints protect related records: {exc}",
        )
        return redirect("dealer-detail", dealer.pk)
    except Exception as exc:
        messages.error(
            request,
            f"An unexpected error occurred while deleting '{shop_name}'. Deletion was aborted safely.",
        )
        return redirect("dealer-detail", dealer.pk)



@login_required
def legacy_credit_memo_list(request):
    # Direct navigation to legacy credit URLs redirects to the proper workflow
    return redirect("dealer-list")


@login_required
def legacy_credit_memo_create(request):
    shop_id = request.GET.get("shop", "").strip()
    if shop_id:
        return redirect(f"/credit/entry/?shop={shop_id}")
    return redirect("credit-entry")


@login_required
def memo_list(request):
    group = _universal_group()
    all_products_qs = (
        Product.objects.filter(active=True)
        .select_related("group", "category")
    )
    all_products = sort_products_canonical(all_products_qs, group=group)
    default_memo_number = f"MEMO-{timezone.localdate().strftime('%Y%m%d')}-001"

    return render(
        request,
        "dealers/memo_generator.html",
        {
            "all_products": all_products,
            "default_memo_number": default_memo_number,
            "today": timezone.localdate(),
            **_dealer_context(group),
        },
    )


@login_required
def transient_memo_pdf(request):
    """
    Generate an instant printable A4 PDF for an on-the-fly delivery memo without saving to database.
    """
    if request.method == "POST":
        customer_name = request.POST.get("customer_name", "").strip() or "General Customer"
        customer_phone = request.POST.get("customer_phone", "").strip()
        customer_address = request.POST.get("customer_address", "").strip()
        memo_number = ""
        memo_date_str = request.POST.get("date", "").strip()
        try:
            memo_date = date.fromisoformat(memo_date_str)
        except (ValueError, TypeError):
            memo_date = timezone.localdate()
        notes = request.POST.get("notes", "").strip()

        product_names = request.POST.getlist("product_name[]") or request.POST.getlist("product_name")
        units = request.POST.getlist("unit[]") or request.POST.getlist("unit")
        quantities = request.POST.getlist("quantity[]") or request.POST.getlist("quantity")
        unit_prices = request.POST.getlist("unit_price[]") or request.POST.getlist("unit_price")

        items = []
        subtotal = Decimal("0.00")
        max_len = max(len(product_names), len(quantities))
        for idx in range(max_len):
            p_name = product_names[idx].strip() if idx < len(product_names) else ""
            if not p_name:
                continue
            p_unit = units[idx].strip() if idx < len(units) else "PCS"
            try:
                qty = Decimal(quantities[idx]) if idx < len(quantities) else Decimal("1")
                price = Decimal(unit_prices[idx]) if idx < len(unit_prices) else Decimal("0")
            except (InvalidOperation, TypeError, ValueError):
                continue
            if qty <= 0:
                continue
            line_total = (qty * price).quantize(Decimal("0.01"))
            subtotal += line_total
            items.append(SimpleNamespace(
                product_name=p_name,
                product=None,
                display_ctn_pcs=f"{qty:g} {p_unit}",
                unit_price=price,
                total=line_total,
                sort_order=len(items) + 1,
                id=len(items) + 1,
            ))

        try:
            discount = Decimal(request.POST.get("discount") or 0)
            if discount < 0:
                discount = Decimal("0.00")
        except (InvalidOperation, TypeError):
            discount = Decimal("0.00")

        total_amount = max(subtotal - discount, Decimal("0.00")).quantize(Decimal("0.01"))

        memo_obj = SimpleNamespace(
            group=SimpleNamespace(name="AAFiA Enterprise"),
            credit_transaction_id=None,
            status="DELIVERY MEMO",
            memo_number=memo_number,
            date=memo_date,
            recipient_name=customer_name,
            recipient_phone=customer_phone,
            recipient_address=customer_address,
            dealer=None,
            notes=notes,
            subtotal=subtotal,
            discount=discount,
            total_amount=total_amount,
            items=items,
        )

        pdf_bytes = generate_memo_pdf(memo_obj)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="Credit-Memo.pdf"'
        return response

    return redirect("memo-generator")





@login_required
def memo_create(request):
    group = _universal_group()
    all_products_qs = (
        Product.objects.filter(active=True)
        .select_related("group", "category")
    )
    all_products = sort_products_canonical(all_products_qs, group=group)
    all_groups = list(Group.objects.filter(active=True).order_by("name"))
    dealers = Dealer.objects.filter(active=True).select_related("group").order_by("name")

    initial_memo_number = ""
    today = timezone.localdate()

    if request.method == "POST":
        dealer_id = request.POST.get("dealer_id", "").strip()
        customer_name = request.POST.get("customer_name", "").strip()
        customer_phone = request.POST.get("customer_phone", "").strip()
        customer_address = request.POST.get("customer_address", "").strip()
        memo_number = _internal_support_id("CREDIT-MEMO")
        memo_date_str = request.POST.get("date", "").strip() or today.isoformat()
        notes = request.POST.get("notes", "").strip()
        post_to_ledger = request.POST.get("post_to_ledger") in ("1", "true", "True", True, "on")

        try:
            memo_date = date.fromisoformat(memo_date_str)
        except ValueError:
            memo_date = today

        dealer = None
        if dealer_id:
            dealer = Dealer.objects.filter(pk=dealer_id).select_related("group").first()
            if not customer_name and dealer:
                customer_name = dealer.name
            if not customer_phone and dealer:
                customer_phone = dealer.phone or ""
            if not customer_address and dealer:
                customer_address = dealer.location or dealer.address or ""

        if not customer_name and not dealer:
            messages.error(request, "Please enter a Customer / Recipient name or select a shop.")
            return render(
                request,
                "dealers/memo_form.html",
                {
                    **_dealer_context(group),
                    "group": group,
                    "dealers": dealers,
                    "products": all_products,
                    "all_products": all_products,
                    "all_groups": all_groups,
                    "default_memo_number": memo_number,
                    "today": memo_date,
                },
            )

        product_ids = request.POST.getlist("product_id[]") or request.POST.getlist("product_id")
        product_names = request.POST.getlist("product_name[]") or request.POST.getlist("product_name")
        ctns = request.POST.getlist("ctn[]") or request.POST.getlist("ctn")
        pcss = request.POST.getlist("pcs[]") or request.POST.getlist("pcs")
        rate_bases = request.POST.getlist("rate_basis[]") or request.POST.getlist("rate_basis")
        units = request.POST.getlist("unit[]") or request.POST.getlist("unit")
        quantities = request.POST.getlist("quantity[]") or request.POST.getlist("quantity")
        unit_prices = request.POST.getlist("unit_price[]") or request.POST.getlist("unit_price")

        discount_raw = request.POST.get("discount", "0").strip() or "0"
        try:
            discount = Decimal(discount_raw).quantize(Decimal("0.01"))
            if discount < 0:
                discount = Decimal("0.00")
        except Exception:
            discount = Decimal("0.00")

        valid_items = []
        subtotal = Decimal("0.00")

        for idx in range(len(product_names)):
            p_name = product_names[idx].strip() if idx < len(product_names) else ""
            p_id = product_ids[idx].strip() if idx < len(product_ids) else ""
            p_unit = units[idx].strip() if idx < len(units) else "PCS"
            q_raw = quantities[idx].strip() if idx < len(quantities) else "0"
            u_raw = unit_prices[idx].strip() if idx < len(unit_prices) else "0"
            c_raw = ctns[idx].strip() if idx < len(ctns) else "0"
            pc_raw = pcss[idx].strip() if idx < len(pcss) else "0"

            if not p_name and not p_id:
                continue

            try:
                ctn_val = max(0, int(c_raw or 0))
            except Exception:
                ctn_val = 0
            try:
                pcs_val = max(0, int(pc_raw or 0))
            except Exception:
                pcs_val = 0

            matched_product = None
            if p_id:
                matched_product = all_products_qs.filter(pk=p_id).first()
                if matched_product and not p_name:
                    p_name = matched_product.name

            try:
                qty = Decimal(q_raw)
            except Exception:
                qty = Decimal("0")

            if qty <= 0 and (ctn_val > 0 or pcs_val > 0):
                per_ctn = matched_product.ctn_size if matched_product else 1
                qty = Decimal(ctn_val * per_ctn + pcs_val)

            if qty <= 0:
                continue

            try:
                unit_pr = Decimal(u_raw)
            except Exception:
                unit_pr = Decimal("0.00")

            r_basis = rate_bases[idx].strip().upper() if idx < len(rate_bases) else ""
            if r_basis not in ("CTN", "PCS"):
                if ctn_val > 0 and pcs_val == 0:
                    r_basis = "CTN"
                elif pcs_val > 0 and ctn_val == 0:
                    r_basis = "PCS"
                else:
                    r_basis = "CTN" if (matched_product and matched_product.ctn_size > 1) else "PCS"

            per_ctn = (matched_product.ctn_size if matched_product and matched_product.ctn_size else 1)
            if ctn_val == 0 and pcs_val == 0 and qty > 0:
                line_tot = (qty * unit_pr).quantize(Decimal("0.01"))
                if per_ctn > 1:
                    ctn_val = int(qty // per_ctn)
                    pcs_val = int(qty % per_ctn)
                else:
                    pcs_val = int(qty)
            elif r_basis == "CTN":
                ctn_part = Decimal(ctn_val) * unit_pr
                pcs_part = (Decimal(pcs_val) * (unit_pr / Decimal(per_ctn))) if per_ctn > 0 else Decimal("0.00")
                line_tot = (ctn_part + pcs_part).quantize(Decimal("0.01"))
            else:
                ctn_part = Decimal(ctn_val * per_ctn) * unit_pr
                pcs_part = Decimal(pcs_val) * unit_pr
                line_tot = (ctn_part + pcs_part).quantize(Decimal("0.01"))

            subtotal += line_tot
            valid_items.append(
                {
                    "product": matched_product,
                    "product_name": p_name or (matched_product.name if matched_product else "Item"),
                    "unit": p_unit or "PCS",
                    "ctn": ctn_val,
                    "pcs": pcs_val,
                    "rate_basis": r_basis,
                    "quantity": qty,
                    "unit_price": unit_pr,
                    "total": line_tot,
                    "sort_order": idx,
                }
            )

        if not valid_items:
            messages.error(request, "Please add at least one product with a valid quantity.")
            return render(
                request,
                "dealers/memo_form.html",
                {
                    **_dealer_context(group),
                    "group": group,
                    "dealers": dealers,
                    "products": all_products,
                    "all_products": all_products,
                    "all_groups": all_groups,
                    "default_memo_number": memo_number,
                    "today": memo_date,
                },
            )

        total_amount = max(Decimal("0.00"), subtotal - discount).quantize(Decimal("0.01"))


        with transaction.atomic():
            memo_group = dealer.group if dealer else group
            memo = CreditMemo.objects.create(
                group=memo_group,
                dealer=dealer,
                customer_name=customer_name,
                customer_phone=customer_phone,
                customer_address=customer_address,
                memo_number=memo_number,
                date=memo_date,
                status=CreditMemo.DRAFT,
                subtotal=subtotal,
                discount=discount,
                total_amount=total_amount,
                notes=notes,
            )
            for item in valid_items:
                CreditMemoItem.objects.create(
                    memo=memo,
                    product=item["product"],
                    product_name=item["product_name"],
                    unit=item["unit"],
                    ctn=item["ctn"],
                    pcs=item["pcs"],
                    rate_basis=item.get("rate_basis", "CTN"),
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    total=item["total"],
                    sort_order=item["sort_order"],
                )
            if post_to_ledger and dealer and total_amount > 0:
                memo.post_to_credit_ledger()

        messages.success(request, f"Memo '{memo.memo_number}' created successfully.")
        return redirect("memo-generator-detail", pk=memo.pk)

    prefill_shop_id = request.GET.get("shop", "").strip() or request.GET.get("dealer", "").strip()
    selected_shop = dealers.filter(pk=prefill_shop_id).first() if prefill_shop_id else None

    return render(
        request,
        "dealers/memo_form.html",
        {
            **_dealer_context(group),
            "group": group,
            "dealers": dealers,
            "selected_shop": selected_shop,
            "products": all_products,
            "all_products": all_products,
            "all_groups": all_groups,
            "default_memo_number": initial_memo_number,
            "today": today,
        },
    )


@login_required
def memo_detail(request, pk):
    group = _universal_group()
    memo = get_object_or_404(
        CreditMemo.objects.select_related("group", "dealer", "dealer__route", "credit_transaction").prefetch_related("items"),
        pk=pk,
    )

    return render(
        request,
        "dealers/memo_detail.html",
        {
            "memo": memo,
            "items": memo.items.all().order_by("sort_order", "id"),
            "dealer": memo.dealer,
            "enterprise_address": "Mokrobpur Bazar, Nangalkot, Cumilla",
            "proprietor": "Ariful Islam",
            "phone_number": "01815978808",
            **_dealer_context(group),
        },
    )


@login_required
@require_POST
def memo_delete(request, pk):
    memo = get_object_or_404(CreditMemo.objects.select_related("group", "dealer", "credit_transaction"), pk=pk)

    memo_num = memo.memo_number
    dealer = memo.dealer
    with transaction.atomic():
        if memo.credit_transaction:
            credit_tx = memo.credit_transaction
            # Decouple foreign key link before deleting to prevent cyclic/cascade issues
            memo.credit_transaction = None
            memo.save(update_fields=["credit_transaction"])
            credit_tx.delete()
        memo.delete()

    messages.success(request, f"Memo '{memo_num}' was deleted successfully.")

    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and next_url.startswith("/"):
        return redirect(next_url)
    if dealer:
        return redirect("dealer-detail", dealer.pk)
    return redirect("memo-generator")


@login_required
def memo_pdf(request, pk):
    memo = get_object_or_404(
        CreditMemo.objects.select_related("group", "dealer", "dealer__route", "credit_transaction").prefetch_related("items"),
        pk=pk,
    )

    pdf_bytes = generate_memo_pdf(memo)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="Credit-Memo-{memo.pk}.pdf"'
    return response


@login_required
def memo_edit(request, pk):
    return redirect("memo-detail", pk)


@login_required
def memo_post(request, pk):
    memo = get_object_or_404(
        CreditMemo.objects.select_related("group", "dealer", "credit_transaction"),
        pk=pk,
    )

    with transaction.atomic():
        if memo.status == CreditMemo.DRAFT:
            memo.post_to_credit_ledger()
            messages.success(request, f"Memo '{memo.memo_number}' was posted to {memo.dealer.name}'s credit ledger (৳ {memo.total_amount:.2f}).")
        else:
            messages.info(request, f"Memo '{memo.memo_number}' is already posted to the credit ledger.")
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and next_url.startswith("/"):
        return redirect(next_url)
    return redirect("memo-detail", pk)


@login_required
def memo_print(request, pk):
    return memo_detail(request, pk)


@login_required
@require_POST
def reset_group_credit(request):
    confirm_phrase = request.POST.get("confirm_phrase")
    if confirm_phrase is not None and confirm_phrase.strip() != "YES":
        messages.error(request, "Confirmation phrase must be 'YES' to clear credit data.")
        return redirect("dealer-list")

    user = getattr(request, "user", None)
    group = get_current_group(request)
    if user and user.is_authenticated and not user.is_superuser:
        dealers_qs = Dealer.objects.filter(group__owner=user)
        credits_qs = DealerCredit.objects.filter(group__owner=user)
        payments_qs = DealerPayment.objects.filter(group__owner=user)
        memos_qs = CreditMemo.objects.filter(group__owner=user)
    elif group:
        dealers_qs = Dealer.objects.filter(group=group)
        credits_qs = DealerCredit.objects.filter(group=group)
        payments_qs = DealerPayment.objects.filter(group=group)
        memos_qs = CreditMemo.objects.filter(group=group)
    else:
        dealers_qs = Dealer.objects.all()
        credits_qs = DealerCredit.objects.all()
        payments_qs = DealerPayment.objects.all()
        memos_qs = CreditMemo.objects.all()

    if not (dealers_qs.exists() or credits_qs.exists() or payments_qs.exists() or memos_qs.exists()):
        messages.info(request, "No credit management records found to clear.")
        return redirect("dealer-list")

    try:
        with transaction.atomic():
            from sales.models import SalesTransaction
            from inventory.models import StockTransaction

            # 1. Break cyclic link from CreditMemo to DealerCredit
            memos_qs.update(credit_transaction=None)
            # 2. Delete all credit memos (CreditMemoItem cascade automatically)
            memos_qs.delete()
            # 3. Delete manual credits
            credits_qs.delete()
            # 4. Delete payments
            payments_qs.delete()
            # 5. Unlink dealer from sales and stock transactions so inventory and sales remain intact
            if user and user.is_authenticated and not user.is_superuser:
                SalesTransaction.objects.filter(group__owner=user, dealer__isnull=False).update(dealer=None)
                StockTransaction.objects.filter(group__owner=user, dealer__isnull=False).update(dealer=None)
            elif group:
                SalesTransaction.objects.filter(group=group, dealer__isnull=False).update(dealer=None)
                StockTransaction.objects.filter(group=group, dealer__isnull=False).update(dealer=None)
            else:
                SalesTransaction.objects.filter(dealer__isnull=False).update(dealer=None)
                StockTransaction.objects.filter(dealer__isnull=False).update(dealer=None)
            # 6. Delete all dealers across the enterprise
            deleted_count, _ = dealers_qs.delete()

            messages.success(
                request,
                f"Successfully cleared all credit records and shops ({deleted_count} shops removed).",
            )
    except Exception as exc:
        messages.error(request, f"Failed to clear credit records: {exc}")

    return redirect("dealer-list")
