from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.db import transaction
from django.utils import timezone

from dealers.context import get_current_group
from dealers.models import Dealer
from godown_stock.services import stock_rows
from sales.models import SalesTransaction

from .models import Category, Product, ProductPriceHistory, next_product_code, natural_sort_key, product_sort_key, sort_products_canonical
from dealers.models import CreditMemoItem


def _category_for_group(group, value):
	if not value:
		return None
	value_str = str(value).strip()
	if value_str.isdigit():
		cat = Category.objects.filter(pk=int(value_str), group=group).first()
		if cat:
			return cat
	return Category.objects.filter(group=group, name__iexact=value_str).first()


def _decimal_post_value(value):
	if value is None:
		return Decimal("0")
	s = str(value).strip().replace(",", "").replace("৳", "").replace("Tk", "").replace("tk", "").replace("$", "").strip()
	try:
		return Decimal(s) if s else Decimal("0")
	except (InvalidOperation, TypeError, ValueError):
		return Decimal("0")


def home(request):
	return render(request, "home.html")


@login_required
def dashboard(request):
	group = get_current_group(request)
	today = timezone.localdate()
	try:
		selected_month = int(request.GET.get("month", today.month))
		selected_year = int(request.GET.get("year", today.year))
		if not 1 <= selected_month <= 12 or not 1 <= selected_year <= 9999:
			raise ValueError
	except (TypeError, ValueError):
		selected_month, selected_year = today.month, today.year

	base_transactions = SalesTransaction.objects.filter(group=group, status=SalesTransaction.Status.FINALIZED)
	month_transactions = list(
		base_transactions.filter(date__year=selected_year, date__month=selected_month)
		.select_related("route", "dealer", "reconciliation")
		.prefetch_related("items__product", "damages")
		.order_by("-date", "-created_at", "-pk")
	)
	today_transactions = list(
		base_transactions.filter(date=today)
		.select_related("route", "dealer", "reconciliation")
		.prefetch_related("items__product", "damages")
	)

	def metrics(transactions):
		returns = sum((sale.return_total for sale in transactions), Decimal("0"))
		damage = sum((sale.damage_total for sale in transactions), Decimal("0"))
		profit = sum((sale.total_profit for sale in transactions), Decimal("0"))
		expenses = sum((getattr(getattr(sale, "reconciliation", None), "expenses", Decimal("0")) for sale in transactions), Decimal("0"))
		return {
			"sales": sum((sale.sale_total for sale in transactions), Decimal("0")),
			"orders": len({sale.invoice_number for sale in transactions}),
			"returns": returns,
			"damage": damage,
			"total_returns_damage": returns + damage,
			"discount": sum((sale.total_discount for sale in transactions), Decimal("0")),
			"expenses": expenses,
			"cash": sum((getattr(getattr(sale, "reconciliation", None), "cash", Decimal("0")) for sale in transactions), Decimal("0")),
			"shortage": sum((getattr(getattr(sale, "reconciliation", None), "shortage", sale.net_sale) for sale in transactions), Decimal("0")),
			"net": sum((sale.net_sale for sale in transactions), Decimal("0")),
			"profit": profit,
			"final_profit": profit - expenses,
			"dairy_sales": sum((sale.dairy_sale_total for sale in transactions), Decimal("0")),
			"dairy_profit": sum((sale.dairy_profit_total for sale in transactions), Decimal("0")),
			"nondairy_sales": sum((sale.nondairy_sale_total for sale in transactions), Decimal("0")),
			"nondairy_profit": sum((sale.nondairy_profit_total for sale in transactions), Decimal("0")),
		}

	days_in_month = monthrange(selected_year, selected_month)[1]
	daily_sales = defaultdict(lambda: Decimal("0"))
	daily_orders = defaultdict(set)
	for sale in month_transactions:
		daily_sales[sale.date.day] += sale.sale_total
		daily_orders[sale.date.day].add(sale.invoice_number)
	max_sales = max(daily_sales.values(), default=Decimal("0"))
	max_orders = max((len(order_numbers) for order_numbers in daily_orders.values()), default=0)
	sales_trend = [
		{"day": day, "value": daily_sales[day], "percent": float(daily_sales[day] / max_sales * 100) if max_sales else 0}
		for day in range(1, days_in_month + 1)
	]
	order_trend = [
		{"day": day, "value": len(daily_orders[day]), "percent": (len(daily_orders[day]) / max_orders * 100) if max_orders else 0}
		for day in range(1, days_in_month + 1)
	]

	active_products = sort_products_canonical(Product.objects.filter(group=group, active=True).select_related("category"), group=group)
	product_code_map = {p.id: p.code for p in active_products}
	product_map = {p.id: p for p in active_products}

	top_products = defaultdict(lambda: {"code": "", "name": "", "category": "", "unit": "unit", "quantity": Decimal("0")})
	for sale in month_transactions:
		for item in sale.items.all():
			key = item.product_id_snapshot if item.product_id_snapshot is not None else item.product_id
			row = top_products[key]
			p = item.product if item.product_id else product_map.get(key)
			code = getattr(p, "code", "") if p else product_code_map.get(key, "")
			row["code"] = code or ""
			row["name"] = item.product_name_snapshot or (p.name if p else "Historical product")
			row["category"] = item.category_snapshot or (p.category.name if p and p.category_id else "")
			row["unit"] = p.unit if p else "unit"
			row["quantity"] += item.sale_quantity
	top_products = sorted([row for row in top_products.values() if row["quantity"] > 0], key=lambda row: row["quantity"], reverse=True)
	stock = stock_rows(active_products)
	low_stock = [row for row in stock if 0 < row["balance_pieces"] <= row["product"].ctn_size][:8]
	out_of_stock = [row for row in stock if row["balance_pieces"] <= 0][:8]
	recent_invoices = [
		{
			"id": sale.pk,
			"date": sale.date,
			"invoice": sale.invoice_number,
			"route": sale.route_display if sale.route_id or sale.dealer_id else "-",
			"total": sale.sale_total,
			"status": sale.get_status_display(),
		}
		for sale in month_transactions[:8]
	]
	years = set(base_transactions.values_list("date__year", flat=True))
	years.add(today.year)
	return render(request, "dashboard.html", {
		"today": metrics(today_transactions),
		"monthly": metrics(month_transactions),
		"today_date": today,
		"current_month": selected_month,
		"current_year": selected_year,
		"month_options": [(number, date(2000, number, 1).strftime("%B")) for number in range(1, 13)],
		"year_options": sorted(years),
		"sales_trend": sales_trend,
		"order_trend": order_trend,
		"top_products": top_products,
		"active_product_count": len(active_products),
		"in_stock_count": sum(1 for row in stock if row["balance_pieces"] > 0),
		"out_of_stock_count": sum(1 for row in stock if row["balance_pieces"] <= 0),
		"low_stock": low_stock,
		"out_of_stock": out_of_stock,
		"recent_invoices": recent_invoices,
	})


@login_required
def product_list(request):
	group = get_current_group(request)
	categories = Category.objects.filter(group=group).order_by("name", "id")
	products = sort_products_canonical(
		Product.objects.filter(group=group).select_related("category"),
		group=group,
	)
	context = {"products": products, "categories": categories.filter(active=True)}
	if request.method == "POST":
		product = Product(
			group=group,
			code=request.POST.get("code", "").strip() or next_product_code(group),
			name=request.POST.get("name", "").strip(),
			category=request.POST.get("category", "").strip(),
			ctn_size=request.POST.get("ctn_size") or 1,
			dealer_price=request.POST.get("dealer_price") or 0,
			trade_price=request.POST.get("trade_price") or request.POST.get("selling_price") or 0,
			selling_price=request.POST.get("selling_price") or 0,
			unit=request.POST.get("unit", "PCS" if (group and "new zealand" in getattr(group, "name", "").lower()) else "CTN").strip().upper(),
		)
		product.category = _category_for_group(group, request.POST.get("category"))
		try:
			product.full_clean()
			product.save()
		except Exception as exc:
			return render(request, "products/list.html", {**context, "error": str(exc)})
		return redirect("product-list")
	return render(request, "products/list.html", context)


def _product_setup_context(request, group, editing=None, error=None):
	categories = Category.objects.filter(group=group).order_by("name", "id")
	active_categories = categories.filter(active=True)
	query = request.GET.get("q", "").strip()
	category_filter = request.GET.get("category", "").strip()
	status_filter = request.GET.get("status", "").strip()
	category_order = {category_id: index for index, category_id in enumerate(categories.values_list("id", flat=True))}
	products = Product.objects.filter(group=group).select_related("category")
	if query:
		products = products.filter(Q(name__icontains=query) | Q(code__icontains=query) | Q(category__name__icontains=query))
	if category_filter:

		if category_filter.isdigit():

			products = products.filter(category_id=category_filter)

		else:

			products = products.filter(category__name__iexact=category_filter)
	if status_filter in ("active", "inactive"):
		products = products.filter(active=status_filter == "active")
	products = products.distinct()
	products = sort_products_canonical(products, group=group)
	page_obj = Paginator(products, 20).get_page(request.GET.get("page"))
	filter_params = request.GET.copy()
	filter_params.pop("page", None)
	suggested_code = next_product_code(group)
	is_nzd = group and "new zealand" in getattr(group, "name", "").lower()
	default_unit = "PCS" if is_nzd else "CTN"
	grp_lower = (getattr(group, "name", "") or "").lower()
	if "new zealand" in grp_lower:
		default_profit_pct = "5"
	elif "gold" in grp_lower:
		default_profit_pct = "6"
	elif "bd" in grp_lower:
		default_profit_pct = "6"
	else:
		default_profit_pct = "5"
	context = {
		"current_group": group,
		"default_unit": default_unit,
		"default_profit_pct": default_profit_pct,
		"products": page_obj.object_list,
		"page_obj": page_obj,
		"query": query,
		"category_filter": category_filter,
		"status_filter": status_filter,
		"categories": categories,
		"active_categories": active_categories,
		"filter_query": filter_params.urlencode(),
		"suggested_code": suggested_code,
		"editing": editing,
		"history": editing.price_history.all() if (editing and getattr(editing, "pk", None)) else None,
	}
	if error:
		context["error"] = error
	return context


@login_required
def product_setup(request):
	group = get_current_group(request)
	context = _product_setup_context(request, group)
	if request.method == "POST":
		action = request.POST.get("action")
		if action in ("toggle", "delete"):
			product_id = request.POST.get("product_id")
			try:
				product = Product.objects.get(pk=product_id, group=group)
			except Product.DoesNotExist:
				messages.error(request, "Product not found or does not belong to the active business group.")
				return redirect("product-setup")

			if action == "delete":
				product_name = product.name
				try:
					product.delete()
					messages.success(request, f"{product_name} was deleted successfully.")
				except Exception as exc:
					messages.error(request, f"Could not delete {product_name}: {exc}")
			else:
				product.active = not product.active
				product.save(update_fields=["active"])
				messages.success(request, f"{product.name} was {'reactivated' if product.active else 'deactivated'}.")
			return redirect("product-setup")
		is_nzd = group and "new zealand" in getattr(group, "name", "").lower()
		unit_val = request.POST.get("unit", "").strip().upper()
		if unit_val not in ("PCS", "CTN"):
			unit_val = "PCS" if is_nzd else "CTN"
		is_dairy_val = request.POST.get("is_dairy") in ("1", "true", "True")
		product_id = request.POST.get("product_id")
		if product_id:
			try:
				product = Product.objects.get(pk=product_id, group=group)
			except Product.DoesNotExist:
				messages.error(request, "Product not found or does not belong to the active business group.")
				return redirect("product-setup")

			if "code" in request.POST:
				product.code = request.POST.get("code", "").strip()
			if "name" in request.POST:
				product.name = request.POST.get("name", "").strip()
			if "category" in request.POST:
				new_cat = _category_for_group(group, request.POST.get("category"))
				if new_cat:
					product.category = new_cat
			if "unit" in request.POST:
				u_val = request.POST.get("unit", product.unit).strip().upper()
				product.unit = u_val if u_val in ("PCS", "CTN") else product.unit_display
			if "ctn_size" in request.POST:
				try:
					product.ctn_size = max(1, int(request.POST.get("ctn_size") or 1))
				except (TypeError, ValueError):
					product.ctn_size = 1
			if "dealer_price" in request.POST:
				product.dealer_price = _decimal_post_value(request.POST.get("dealer_price"))
			if "selling_price" in request.POST:
				product.selling_price = _decimal_post_value(request.POST.get("selling_price"))
			if "product_lab" in request.POST:
				product.product_lab = _decimal_post_value(request.POST.get("product_lab"))
			if "is_dairy" in request.POST:
				product.is_dairy = request.POST.get("is_dairy") in ("1", "true", "True")
			if "reference_dealer_price" in request.POST:
				product.reference_dealer_price = _decimal_post_value(request.POST.get("reference_dealer_price"))
			if "trade_price" in request.POST:
				product.trade_price = _decimal_post_value(request.POST.get("trade_price"))
			elif not product.trade_price or product.trade_price <= 0:
				product.trade_price = product.selling_price or product.dealer_price
			if "foc" in request.POST:
				product.foc = _decimal_post_value(request.POST.get("foc"))
		else:
			product = Product(
				group=group,
				code=request.POST.get("code", "").strip() or next_product_code(group),
				name=request.POST.get("name", "").strip(),
				category=_category_for_group(group, request.POST.get("category")),
				ctn_size=int(request.POST.get("ctn_size") or 1),
				dealer_price=_decimal_post_value(request.POST.get("dealer_price")),
				trade_price=_decimal_post_value(request.POST.get("trade_price") or request.POST.get("selling_price")),
				foc=_decimal_post_value(request.POST.get("foc")),
				selling_price=_decimal_post_value(request.POST.get("selling_price")),
				reference_dealer_price=_decimal_post_value(request.POST.get("reference_dealer_price")),
				markup_price=_decimal_post_value(request.POST.get("markup_price")),
				product_lab=_decimal_post_value(request.POST.get("product_lab")),
				is_dairy=is_dairy_val,
				unit=unit_val,
			)

		if (not product.markup_price or Decimal(str(product.markup_price or 0)) <= 0) and product.dealer_price and Decimal(str(product.dealer_price or 0)) > 0:
			product.markup_price = (Decimal(str(product.dealer_price)) * (Decimal("1") + product.profit_percentage / Decimal("100"))).quantize(Decimal("0.01"))
		try:
			product.full_clean()
			product.save()
		except ValidationError as exc:
			if hasattr(exc, "message_dict"):
				err_lines = [f"{k.capitalize()}: {', '.join(v) if isinstance(v, list) else v}" for k, v in exc.message_dict.items()]
				error_msg = "; ".join(err_lines)
			elif hasattr(exc, "messages"):
				error_msg = "; ".join(exc.messages)
			else:
				error_msg = str(exc)
			context = _product_setup_context(request, group, editing=product if product.pk else None, error=error_msg)
			return render(request, "products/setup.html", context)
		except Exception as exc:
			context = _product_setup_context(request, group, editing=product if product.pk else None, error=str(exc))
			return render(request, "products/setup.html", context)
		messages.success(request, f"{product.name} was {'updated' if product_id else 'added'} successfully.")
		return redirect("product-setup")
	return render(request, "products/setup.html", context)


@login_required
def category_management(request):
	group = get_current_group(request)
	categories = Category.objects.filter(group=group).annotate(product_count=Count("products")).order_by("name", "id")
	grp_name = (group.name or "").lower() if group else ""
	if "new zealand" in grp_name or "nzd" in grp_name:
		default_cat_profit = Decimal("5.00")
	elif "gold" in grp_name:
		default_cat_profit = Decimal("6.00")
	elif "bd" in grp_name:
		default_cat_profit = Decimal("5.00")
	else:
		default_cat_profit = Decimal("5.00")

	context = {
		"categories": categories,
		"current_group": group,
		"default_cat_profit": default_cat_profit,
	}
	if request.method == "POST":
		action = request.POST.get("action")
		try:
			if action == "create_category":
				cat_name = request.POST.get("category_name", "").strip()
				is_dairy = request.POST.get("is_dairy") in ("1", "true", "True")
				profit_val = request.POST.get("profit_percentage")
				category = Category(group=group, name=cat_name, is_dairy=is_dairy)
				if profit_val:
					try:
						category.profit_percentage = Decimal(str(profit_val))
					except Exception:
						pass
				category.save()
				messages.success(request, f"Category '{category.name}' ({category.line_type_display}, {category.profit_percentage_display} profit) was created.")
			elif action in ("edit_category", "toggle_category", "toggle_dairy", "delete_category"):
				category = get_object_or_404(Category, pk=request.POST.get("category_id"), group=group)
				if action == "edit_category":
					category.name = request.POST.get("category_name", "").strip()
					if "is_dairy" in request.POST:
						category.is_dairy = request.POST.get("is_dairy") in ("1", "true", "True")
					if request.POST.get("profit_percentage"):
						try:
							category.profit_percentage = Decimal(str(request.POST.get("profit_percentage")))
						except Exception:
							pass
					category.save()
					if request.POST.get("sync_products") in ("1", "true", "True", "on"):
						cnt = Product.objects.filter(category=category).update(
							is_dairy=category.is_dairy,
							product_lab=category.profit_percentage
						)
						messages.success(request, f"Category '{category.name}' updated and {cnt} products synced.")
					else:
						messages.success(request, f"Category '{category.name}' updated.")
				elif action == "toggle_dairy":
					category.is_dairy = not category.is_dairy
					if "new zealand" in grp_name or "nzd" in grp_name:
						category.profit_percentage = Decimal("2.50") if category.is_dairy else Decimal("5.00")
					category.save()
					cnt = Product.objects.filter(category=category).update(
						is_dairy=category.is_dairy,
						product_lab=category.profit_percentage
					)
					messages.success(request, f"'{category.name}' switched to {category.line_type_display} ({category.profit_percentage_display} profit, {cnt} products synced).")
				elif action == "toggle_category":
					category.active = not category.active
					category.save(update_fields=["active"])
					messages.success(request, f"{category.name} was {'activated' if category.active else 'deactivated'}.")
				else:
					if category.products.exists():
						raise ValidationError("Cannot delete category with existing products. Move or delete products first.")
					cat_name = category.name
					category.delete()
					messages.success(request, f"Category '{cat_name}' deleted.")
		except Exception as exc:
			context["error"] = str(exc)
			return render(request, "products/category_management.html", context)
		return redirect("category-management")
	return render(request, "products/category_management.html", context)


@login_required
def product_edit(request, pk):
	product = get_object_or_404(Product, pk=pk)
	if getattr(request, "user", None) and request.user.is_authenticated and product.group and product.group.owner_id and product.group.owner != request.user and not request.user.is_superuser:
		raise Http404("Product not found in your business workspace.")
	group = product.group
	request.session["current_group_id"] = group.id
	if request.method == "POST":
		action = request.POST.get("action")
		if action in ("toggle", "delete"):
			product_id = request.POST.get("product_id") or pk
			try:
				target_prod = Product.objects.get(pk=product_id, group=group)
				if action == "delete":
					product_name = target_prod.name
					target_prod.delete()
					messages.success(request, f"{product_name} was deleted successfully.")
				else:
					target_prod.active = not target_prod.active
					target_prod.save(update_fields=["active"])
					messages.success(request, f"{target_prod.name} was {'reactivated' if target_prod.active else 'deactivated'}.")
			except Exception as exc:
				messages.error(request, f"Action failed: {exc}")
			return redirect("product-setup")

		post = request.POST
		if "code" in post:
			product.code = post.get("code", "").strip()
		if "name" in post:
			product.name = post.get("name", "").strip()
		if "category" in post:
			new_cat = _category_for_group(group, post.get("category"))
			if new_cat:
				product.category = new_cat
		if "unit" in post:
			u_val = post.get("unit", product.unit).strip().upper()
			product.unit = u_val if u_val in ("PCS", "CTN") else product.unit_display
		if "ctn_size" in post:
			try:
				product.ctn_size = max(1, int(post.get("ctn_size") or 1))
			except (TypeError, ValueError):
				product.ctn_size = 1
		if "dealer_price" in post:
			product.dealer_price = _decimal_post_value(post.get("dealer_price"))
		if "selling_price" in post:
			product.selling_price = _decimal_post_value(post.get("selling_price"))
		if "product_lab" in post:
			product.product_lab = _decimal_post_value(post.get("product_lab"))
		if "is_dairy" in post:
			product.is_dairy = post.get("is_dairy") in ("1", "true", "True")
		if "reference_dealer_price" in post:
			product.reference_dealer_price = _decimal_post_value(post.get("reference_dealer_price"))
		if "trade_price" in post:
			product.trade_price = _decimal_post_value(post.get("trade_price"))
		elif not product.trade_price or product.trade_price <= 0:
			product.trade_price = product.selling_price or product.dealer_price
		if "foc" in post:
			product.foc = _decimal_post_value(post.get("foc"))

		if "markup_price" in post and _decimal_post_value(post.get("markup_price")) > 0:
			product.markup_price = _decimal_post_value(post.get("markup_price"))
		elif (not product.markup_price or Decimal(str(product.markup_price or 0)) <= 0) and product.dealer_price and Decimal(str(product.dealer_price or 0)) > 0:
			product.markup_price = (Decimal(str(product.dealer_price)) * (Decimal("1") + product.profit_percentage / Decimal("100"))).quantize(Decimal("0.01"))

		try:
			product.full_clean()
			product.save()
		except ValidationError as exc:
			if hasattr(exc, "message_dict"):
				err_lines = [f"{k.capitalize()}: {', '.join(v) if isinstance(v, list) else v}" for k, v in exc.message_dict.items()]
				error_msg = "; ".join(err_lines)
			elif hasattr(exc, "messages"):
				error_msg = "; ".join(exc.messages)
			else:
				error_msg = str(exc)
			context = _product_setup_context(request, group, editing=product, error=error_msg)
			return render(request, "products/setup.html", context)
		except Exception as exc:
			context = _product_setup_context(request, group, editing=product, error=str(exc))
			return render(request, "products/setup.html", context)

		messages.success(request, f"{product.name} was updated successfully.")
		return redirect("product-setup")
	context = _product_setup_context(request, group, editing=product)
	return render(request, "products/setup.html", context)


@login_required
@require_POST
def product_delete(request, pk):
	group = get_current_group(request)
	product = get_object_or_404(Product, pk=pk, group=group)
	product_name = product.name
	try:
		product.delete()
		messages.success(request, f"{product_name} was deleted successfully.")
	except Exception as exc:
		messages.error(request, f"Could not delete {product_name}: {exc}")
	return redirect("product-setup")


@login_required
@require_POST
def reset_group_products(request):
	group = get_current_group(request)
	if not group:
		messages.error(request, "No active business group selected.")
		return redirect("product-setup")

	confirm_phrase = request.POST.get("confirm_phrase")
	if confirm_phrase is not None and confirm_phrase.strip() != "YES":
		messages.error(request, "Confirmation phrase must be 'YES' to clear product data.")
		return redirect("product-setup")

	products = Product.objects.filter(group=group)
	if not products.exists():
		messages.info(request, f"No products found to clear in '{group.name}'.")
		return redirect("product-setup")

	try:
		with transaction.atomic():
			CreditMemoItem.objects.filter(product__group=group).update(product=None)
			ProductPriceHistory.objects.filter(group=group).delete()
			deleted_count, _ = Product.objects.filter(group=group).delete()
			messages.success(
				request,
				f"Successfully cleared all products ({deleted_count} removed) for '{group.name}'.",
			)
	except Exception as exc:
		messages.error(request, f"Failed to clear products: {exc}")

	return redirect("product-setup")
