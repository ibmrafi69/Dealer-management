from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase

from dealers.models import Group, Route
from godown_stock.models import GodownStockReceipt
from godown_stock.services import stock_rows
from dealers.models import Dealer
from sales.models import SalesItem, SalesTransaction

from .models import Product


class ExcelProductImportTests(TestCase):
    def test_workspace_pages_share_the_persistent_sidebar_toggle(self):
        for path in ("/dashboard/", "/product-setup/", "/daily-sales/", "/daily-summary/", "/reports/monthly/"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertContains(response, 'id="app-sidebar"')
            self.assertContains(response, 'class="sidebar-toggle"')
            self.assertContains(response, 'src="/static/js/sidebar.js"')

        sidebar_script = (Path(settings.BASE_DIR) / "static" / "js" / "sidebar.js").read_text(encoding="utf-8")
        self.assertIn("localStorage", sidebar_script)

    def test_imports_new_zealand_dairy_product_master(self):
        call_command("import_excel_products")
        product = Product.objects.get(name="Diploma 1kg")
        self.assertEqual(product.group.name, "New Zealand Dairy")
        self.assertEqual(Product.objects.filter(group=product.group).count(), 138)
        self.assertEqual(product.category.name, "Milk")
        self.assertEqual(product.ctn_size, 12)
        self.assertEqual(product.dealer_price, Decimal("871.17"))
        self.assertEqual(product.trade_price, Decimal("893"))
        self.assertEqual(product.selling_price, Decimal("893"))

    def test_imports_gold_mark_products(self):
        Group.objects.get_or_create(name="Gold mark")
        call_command("import_gold_mark_products")
        gm_group = Group.objects.get(name="Gold mark")
        self.assertEqual(Product.objects.filter(group=gm_group).count(), 61)
        product_first = Product.objects.get(group=gm_group, name="Tuffy Milk cake 72")
        self.assertEqual(product_first.category.name, "Cake")
        self.assertEqual(product_first.ctn_size, 72)
        self.assertEqual(product_first.selling_price, Decimal("292.00"))
        self.assertEqual(product_first.reference_dealer_price, Decimal("4.00"))
        self.assertEqual(product_first.unit, "CTN")
        self.assertEqual(product_first.dealer_price, Decimal("275.50"))
        self.assertEqual(product_first.trade_price, Decimal("292.03"))

        product_saline = Product.objects.get(group=gm_group, name="Tasty  Saline 6gm 5T (10 single)")
        self.assertEqual(product_saline.category.name, "Pow.drink")
        self.assertEqual(product_saline.ctn_size, 240)
        self.assertEqual(product_saline.selling_price, Decimal("935.00"))
        self.assertEqual(product_saline.reference_dealer_price, Decimal("94.00"))
        self.assertEqual(product_saline.unit, "CTN")

        # Verify idempotency
        call_command("import_gold_mark_products")
        self.assertEqual(Product.objects.filter(group=gm_group).count(), 61)

    def test_product_setup_add_edit_price_history_and_deactivate(self):
        payload = {
            "name": "UI Workflow Product",
            "category": "Milk",
            "ctn_size": "12",
            "unit": "CTN",
            "dealer_price": "800",
            "trade_price": "850",
            "selling_price": "893",
            "foc": "0",
            "reference_dealer_price": "9000",
            "markup_price": "9225",
            "product_lab": "5",
        }
        response = self.client.post("/product-setup/", payload)
        self.assertEqual(response.status_code, 302, response.content.decode())
        product = Product.objects.get(name="UI Workflow Product")
        response = self.client.post(f"/products/setup/{product.id}/edit/", {**payload, "selling_price": "900"})
        self.assertEqual(response.status_code, 302)
        product.refresh_from_db()
        self.assertEqual(product.selling_price, Decimal("900.00"))
        self.assertEqual(product.price_history.get().new_price, Decimal("900.00"))

        response = self.client.post("/product-setup/", {"action": "toggle", "product_id": product.id})
        self.assertEqual(response.status_code, 302)
        product.refresh_from_db()
        self.assertFalse(product.active)
        self.assertNotIn(b"UI Workflow Product", self.client.get("/daily-sales/").content)

    def test_search_category_status_and_pagination_filters(self):
        call_command("import_excel_products")
        response = self.client.get("/product-setup/?q=diploma&category=Milk&status=active")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Diploma 1kg")
        self.assertNotContains(response, "Doodles 33gm")
        response = self.client.get("/product-setup/?q=milk")
        self.assertEqual(response.status_code, 200)
        response = self.client.get("/product-setup/?status=inactive")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status_filter"], "inactive")
        response = self.client.get("/product-setup/?q=diploma&page=2")
        self.assertEqual(response.status_code, 200)
        self.assertIn("q=diploma", response.context["filter_query"])

    def test_unused_product_can_be_deleted(self):
        product = Product.objects.create(name="Unused Product", selling_price=10)
        response = self.client.post("/product-setup/", {"action": "delete", "product_id": product.id})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Product.objects.filter(pk=product.id).exists())

    def test_referenced_product_is_deleted_with_historical_snapshots_intact(self):
        from godown_stock.models import GodownStockReceipt
        from inventory.models import Damage, StockTransaction
        dealer = Dealer.objects.create(name="History Dealer", code="HIST")
        product = Product.objects.create(name="Referenced Product", category=Product.MILK, ctn_size=12, dealer_price=8, trade_price=10, selling_price=10)
        product.selling_price = Decimal("12")
        product.save()
        price_history = product.price_history.get()
        sale = SalesTransaction.objects.create(dealer=dealer, date="2026-09-26", invoice_number="HIST-1")
        item = SalesItem.objects.create(transaction=sale, product=product, order_quantity=1)
        damage = Damage.objects.create(date=sale.date, product=product, quantity=1, related_transaction=sale)
        stock_transaction = StockTransaction.objects.create(product=product, dealer=dealer, date=sale.date, transaction_type=StockTransaction.SALE, quantity=-1, reference=sale.invoice_number)
        receipt = GodownStockReceipt.objects.create(product=product, received_ctn=1)
        old_product_id = product.id
        response = self.client.post("/product-setup/", {"action": "delete", "product_id": old_product_id})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Product.objects.filter(pk=old_product_id).exists())
        item.refresh_from_db()
        self.assertIsNone(item.product)
        self.assertEqual(item.product_id_snapshot, old_product_id)
        self.assertEqual(item.product_name_snapshot, "Referenced Product")
        damage.refresh_from_db()
        self.assertIsNone(damage.product)
        self.assertEqual(damage.product_id_snapshot, old_product_id)
        stock_transaction.refresh_from_db()
        self.assertIsNone(stock_transaction.product)
        self.assertEqual(stock_transaction.product_id_snapshot, old_product_id)
        receipt.refresh_from_db()
        self.assertIsNone(receipt.product)
        self.assertEqual(receipt.product_id_snapshot, old_product_id)
        price_history.refresh_from_db()
        self.assertIsNone(price_history.product)
        self.assertEqual(price_history.product_id_snapshot, old_product_id)
        self.assertEqual(price_history.product_name_snapshot, "Referenced Product")
        self.assertNotContains(self.client.get("/daily-sales/"), "Referenced Product")
        self.assertContains(self.client.get("/daily-summary/?date=2026-09-26"), "Referenced Product")
        # The deletion confirmation intentionally keeps the product name in a
        # one-time message, so assert against an actual stock-table cell.
        self.assertNotContains(
            self.client.get("/godown-stock/"),
            "<strong>Referenced Product</strong>",
            html=True,
        )
        replacement = Product.objects.create(name="Referenced Product", category=Product.MILK, ctn_size=12, selling_price=10)
        self.assertNotEqual(replacement.id, old_product_id)
        self.assertContains(self.client.get("/daily-sales/"), "Referenced Product")

    def test_price_change_preserves_historical_sales_snapshot(self):
        dealer = Dealer.objects.create(name="Snapshot Dealer", code="SNAP")
        product = Product.objects.create(name="Snapshot Product", selling_price=893, trade_price=893)
        old_sale = SalesTransaction.objects.create(dealer=dealer, date="2026-09-26", invoice_number="OLD-1")
        old_item = SalesItem.objects.create(transaction=old_sale, product=product, order_quantity=1)

        product.selling_price = Decimal("900")
        product.save()

        new_sale = SalesTransaction.objects.create(dealer=dealer, date="2026-09-27", invoice_number="NEW-1")
        new_item = SalesItem.objects.create(transaction=new_sale, product=product, order_quantity=1)

        old_item.refresh_from_db()
        self.assertEqual(old_item.sale_price_snapshot, Decimal("893.00"))
        self.assertEqual(old_item.unit_price, Decimal("893.00"))
        self.assertEqual(new_item.sale_price_snapshot, Decimal("900.00"))
        self.assertEqual(new_item.unit_price, Decimal("900.00"))
        self.assertEqual(product.price_history.count(), 1)
        self.assertEqual(product.price_history.first().price_type, "SALE_PRICE")



class BDFoodsProductTests(TestCase):
    def setUp(self):
        self.group = Group.objects.get(name="BD Foods")

    def test_reference_products_are_seeded_with_configured_units_and_prices(self):
        self.assertEqual(self.group.products.count(), 18)
        product = self.group.products.get(name="Potato crekars 15gm")
        self.assertEqual(product.unit, "CTN")
        chutney = self.group.products.get(name="BD Tamarind Chutney")
        self.assertEqual(chutney.unit, "CTN")

    def test_reference_calculations_use_saved_sale_and_return_prices(self):
        potato = self.group.products.get(name="Potato crekars 15gm")
        sale = SalesTransaction.objects.create(group=self.group, date="2026-10-01", invoice_number="BD-CALC-1")
        item = SalesItem.objects.create(group=self.group, transaction=sale, product=potato, order_quantity=36)
        self.assertEqual(item.sale_quantity, Decimal("36.00"))
        self.assertEqual(item.sale_value, Decimal("22680.00"))

        chutney = self.group.products.get(name="BD Tamarind Chutney")
        return_sale = SalesTransaction.objects.create(group=self.group, date="2026-10-01", invoice_number="BD-CALC-2")
        returned = SalesItem.objects.create(group=self.group, transaction=return_sale, product=chutney, order_quantity=12, return_quantity=12)
        self.assertEqual(returned.return_value, Decimal("564.00"))
        self.assertEqual(returned.sale_quantity, Decimal("0.00"))

    def test_bd_products_start_with_zero_stock_and_nzd_catalog_is_unchanged(self):
        product = self.group.products.get(name="BD Jhal Chanachur 150 gm")
        self.assertEqual(stock_rows([product])[0]["balance_pieces"], Decimal("0"))
        self.assertTrue(Group.objects.get(name="New Zealand Dairy").active)


class DashboardTests(TestCase):
    def setUp(self):
        self.nzd = Group.objects.get(name="New Zealand Dairy")
        self.bd = Group.objects.get(name="BD Foods")
        self.nzd_route = Route.objects.create(group=self.nzd, route_name="Dashboard NZD", weekday=Route.MONDAY)
        self.bd_route = Route.objects.create(group=self.bd, route_name="Dashboard BD", weekday=Route.MONDAY)
        self.nzd_product = Product.objects.create(group=self.nzd, name="Dashboard NZD Product", category=Product.MILK, selling_price=100)
        self.bd_product = self.bd.products.get(name="Potato crekars 15gm")

    def switch_to(self, group):
        response = self.client.post("/groups/switch/", {"group_id": group.pk, "next": "/dashboard/"})
        self.assertEqual(response.status_code, 302)

    def create_sale(self, group, route, product, invoice, sale_date, status=SalesTransaction.Status.FINALIZED, quantity=1):
        transaction = SalesTransaction.objects.create(group=group, route=route, date=sale_date, invoice_number=invoice, status=status)
        SalesItem.objects.create(group=group, transaction=transaction, product=product, order_quantity=quantity)
        return transaction

    def test_dashboard_is_group_and_month_specific_and_excludes_pending(self):
        self.create_sale(self.nzd, self.nzd_route, self.nzd_product, "NZD-DASH-SEP", "2026-09-15", quantity=3)
        self.create_sale(self.nzd, self.nzd_route, self.nzd_product, "NZD-DASH-PENDING", "2026-09-16", status=SalesTransaction.Status.PENDING, quantity=9)
        bd_sale = self.create_sale(self.bd, self.bd_route, self.bd_product, "BD-DASH-OCT", "2026-10-01", quantity=2)
        second_product = Product.objects.create(group=self.bd, name="Dashboard BD Second", category=Product.MILK, selling_price=5)
        SalesItem.objects.create(group=self.bd, transaction=bd_sale, product=second_product, order_quantity=4)

        self.switch_to(self.nzd)
        september = self.client.get("/dashboard/?year=2026&month=9")
        self.assertEqual(september.context["monthly"]["orders"], 1)
        self.assertEqual(september.context["monthly"]["sales"], Decimal("300.00"))
        self.assertContains(september, "NZD-DASH-SEP")
        self.assertNotContains(september, "BD-DASH-OCT")
        self.assertEqual(len(september.context["sales_trend"]), 30)

        self.switch_to(self.bd)
        october = self.client.get("/dashboard/?year=2026&month=10")
        self.assertEqual(october.context["monthly"]["orders"], 1)
        self.assertEqual(october.context["monthly"]["sales"], Decimal("1280.00"))
        self.assertContains(october, "BD-DASH-OCT")
        self.assertNotContains(october, "NZD-DASH-SEP")
        self.assertEqual(len(october.context["sales_trend"]), 31)
        self.assertEqual(october.context["top_products"][0]["quantity"], Decimal("4.00"))

    def test_dashboard_stock_overview_uses_existing_stock_rows(self):
        GodownStockReceipt.objects.create(group=self.bd, product=self.bd_product, received_ctn=1)
        self.switch_to(self.bd)
        response = self.client.get("/dashboard/?year=2026&month=10")
        self.assertEqual(response.context["active_product_count"], self.bd.products.filter(active=True).count())
        self.assertEqual(response.context["in_stock_count"], 1)
        self.assertEqual(response.context["out_of_stock_count"], self.bd.products.filter(active=True).count() - 1)
from django.test import TestCase

# Create your tests here.

from django.core.exceptions import ValidationError
from products.models import next_product_code

class ProductCodeTests(TestCase):
    def setUp(self):
        from products.models import Category
        self.group1, _ = Group.objects.get_or_create(name="Group 1")
        self.group2, _ = Group.objects.get_or_create(name="Group 2")
        self.cat1 = Category.objects.create(group=self.group1, name="General")
        self.cat2 = Category.objects.create(group=self.group2, name="General")

    def test_next_product_code_and_group_isolation(self):
        self.assertEqual(next_product_code(self.group1), "101")
        p1 = Product.objects.create(group=self.group1, category=self.cat1, name="Item A", code="101")
        self.assertEqual(next_product_code(self.group1), "102")

        # Group 2 has its own sequence
        self.assertEqual(next_product_code(self.group2), "101")
        p2 = Product.objects.create(group=self.group2, category=self.cat2, name="Item B", code="101")
        self.assertEqual(p1.code, p2.code)
        self.assertNotEqual(p1.group, p2.group)

    def test_unique_product_code_per_group_validation(self):
        Product.objects.create(group=self.group1, category=self.cat1, name="Item 1", code="101")
        duplicate = Product(group=self.group1, category=self.cat1, name="Item 2", code="101")
        with self.assertRaises(ValidationError):
            duplicate.full_clean()

    def test_str_includes_product_code(self):
        p = Product.objects.create(group=self.group1, category=self.cat1, name="Super Milk", code="105")
        self.assertEqual(str(p), "[105] Super Milk")

    def test_product_setup_context_and_search_by_code(self):
        Product.objects.create(group=self.group1, category=self.cat1, name="Super Milk", code="105")
        self.client.post("/groups/switch/", {"group_id": self.group1.pk, "next": "/product-setup/"})
        response = self.client.get("/product-setup/?q=105")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Super Milk")
        self.assertContains(response, "105")


from products.models import natural_sort_key, product_sort_key, Category


class ProductNaturalSortingTests(TestCase):
    def setUp(self):
        self.group, _ = Group.objects.get_or_create(name="Sort Test Group")
        self.cat_dairy = Category.objects.create(group=self.group, name="A - DAIRY PRODUCTS")
        self.cat_noodles = Category.objects.create(group=self.group, name="B - NOODLES ITEM")
        self.client.post("/groups/switch/", {"group_id": self.group.pk, "next": "/product-setup/"})

    def test_natural_sort_key_alphanumeric_and_numeric_order(self):
        # Explicitly verify A10 comes after A2 and A6
        self.assertLess(natural_sort_key("A2"), natural_sort_key("A10"))
        self.assertLess(natural_sort_key("A6"), natural_sort_key("A10"))
        self.assertLess(natural_sort_key("A10"), natural_sort_key("A20"))

        codes = ["A6", "A1", "A5", "A4", "A2", "A10", "A11", "A20", "A3"]
        sorted_codes = sorted(codes, key=natural_sort_key)
        self.assertEqual(
            sorted_codes,
            ["A1", "A2", "A3", "A4", "A5", "A6", "A10", "A11", "A20"],
        )

        numeric_codes = ["100", "2", "10", "1", "20"]
        self.assertEqual(
            sorted(numeric_codes, key=natural_sort_key),
            ["1", "2", "10", "20", "100"],
        )

        # Blank code sorts to the end
        self.assertLess(natural_sort_key("A1"), natural_sort_key(""))
        self.assertLess(natural_sort_key("A1"), natural_sort_key(None))

    def test_product_setup_two_level_sorting_dairy_category(self):
        # Create dairy products out of order matching the problem statement:
        # A6, A1, A5, A4, A2, plus A10 to test natural sorting
        p_a6 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A6", name="Diploma 100gm", selling_price=50)
        p_a1 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A1", name="Diploma 1kg", selling_price=800)
        p_a5 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A5", name="Diploma 200gm", selling_price=120)
        p_a4 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A4", name="Diploma 400gm", selling_price=240)
        p_a2 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A2", name="Diploma 500gm", selling_price=450)
        p_a10 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A10", name="FarmLand 500gm", selling_price=400)

        # Create noodles products
        p_b2 = Product.objects.create(group=self.group, category=self.cat_noodles, code="B2", name="Doodles Instant", selling_price=20)
        p_b1 = Product.objects.create(group=self.group, category=self.cat_noodles, code="B1", name="Doodles 33gm", selling_price=10)
        p_b10 = Product.objects.create(group=self.group, category=self.cat_noodles, code="B10", name="TOM YUM SHRIMP", selling_price=40)

        response = self.client.get("/product-setup/")
        self.assertEqual(response.status_code, 200)

        displayed_codes = [p.code for p in response.context["products"]]
        expected_order = ["A1", "A2", "A4", "A5", "A6", "A10", "B1", "B2", "B10"]
        self.assertEqual(displayed_codes, expected_order)

    def test_sorting_with_search_filter(self):
        p_a6 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A6", name="Diploma 100gm", selling_price=50)
        p_a1 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A1", name="Diploma 1kg", selling_price=800)
        p_a5 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A5", name="Diploma 200gm", selling_price=120)
        p_a4 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A4", name="Diploma 400gm", selling_price=240)
        p_a2 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A2", name="Diploma 500gm", selling_price=450)
        p_b1 = Product.objects.create(group=self.group, category=self.cat_noodles, code="B1", name="Doodles 33gm", selling_price=10)

        # Search for diploma
        response = self.client.get("/product-setup/?q=diploma")
        self.assertEqual(response.status_code, 200)
        displayed_codes = [p.code for p in response.context["products"]]
        self.assertEqual(displayed_codes, ["A1", "A2", "A4", "A5", "A6"])

    def test_sorting_with_category_filter(self):
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A6", name="Diploma 100gm", selling_price=50)
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A1", name="Diploma 1kg", selling_price=800)
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A2", name="Diploma 500gm", selling_price=450)
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A10", name="FarmLand 500gm", selling_price=400)
        Product.objects.create(group=self.group, category=self.cat_noodles, code="B1", name="Doodles 33gm", selling_price=10)

        response = self.client.get("/product-setup/?category=A - DAIRY PRODUCTS")
        self.assertEqual(response.status_code, 200)
        displayed_codes = [p.code for p in response.context["products"]]
        self.assertEqual(displayed_codes, ["A1", "A2", "A6", "A10"])

    def test_sorting_with_status_filter(self):
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A6", name="Diploma 100gm", selling_price=50, active=True)
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A1", name="Diploma 1kg", selling_price=800, active=False)
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A2", name="Diploma 500gm", selling_price=450, active=True)
        Product.objects.create(group=self.group, category=self.cat_dairy, code="A10", name="FarmLand 500gm", selling_price=400, active=True)

        response = self.client.get("/product-setup/?status=active")
        self.assertEqual(response.status_code, 200)
        displayed_codes = [p.code for p in response.context["products"]]
        self.assertEqual(displayed_codes, ["A2", "A6", "A10"])

    def test_sorting_with_pagination(self):
        # Create 25 products in category A: A1..A25
        for i in range(1, 26):
            Product.objects.create(
                group=self.group,
                category=self.cat_dairy,
                code=f"A{i}",
                name=f"Dairy Product {i}",
                selling_price=100,
            )

        # Page 1 (first 20 products): A1, A2, A3 ... A20
        page1 = self.client.get("/product-setup/?page=1")
        self.assertEqual(page1.status_code, 200)
        page1_codes = [p.code for p in page1.context["products"]]
        expected_page1 = [f"A{i}" for i in range(1, 21)]
        self.assertEqual(page1_codes, expected_page1)

        # Page 2 (next 5 products): A21, A22, A23, A24, A25
        page2 = self.client.get("/product-setup/?page=2")
        self.assertEqual(page2.status_code, 200)
        page2_codes = [p.code for p in page2.context["products"]]
        expected_page2 = [f"A{i}" for i in range(21, 26)]
        self.assertEqual(page2_codes, expected_page2)


class ProductDeletionTests(TestCase):
    def setUp(self):
        from products.models import Category
        self.group = Group.objects.create(name="Test Group", active=True)
        self.category = Category.objects.create(group=self.group, name="General")
        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

    def test_edit_product_with_browser_form_payload(self):
        product = Product.objects.create(
            group=self.group,
            category=self.category,
            code="EDIT1",
            name="Editable Product",
            ctn_size=12,
            unit="CTN",
            dealer_price=Decimal("100"),
            selling_price=Decimal("120"),
            product_lab=Decimal("5"),
        )

        response = self.client.post(
            f"/products/setup/{product.pk}/edit/",
            {
                "code": "EDIT1",
                "category": str(self.category.pk),
                "name": "Edited Product",
                "is_dairy": "0",
                "unit": "CTN",
                "ctn_size": "12",
                "dealer_price": "110.50",
                "selling_price": "125.75",
                "product_lab": "6.5",
            },
        )

        self.assertEqual(response.status_code, 302)
        product.refresh_from_db()
        self.assertEqual(product.name, "Edited Product")
        self.assertEqual(product.dealer_price, Decimal("110.50"))
        self.assertEqual(product.selling_price, Decimal("125.75"))
        self.assertEqual(product.product_lab, Decimal("6.50"))

    def test_delete_product_via_product_setup_post(self):
        product = Product.objects.create(group=self.group, category=self.category, code="DEL1", name="Delete Me 1", selling_price=10)
        res = self.client.post("/product-setup/", {"action": "delete", "product_id": product.pk}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertContains(res, "Delete Me 1 was deleted successfully.")

    def test_delete_product_via_dedicated_endpoint(self):
        product = Product.objects.create(group=self.group, category=self.category, code="DEL2", name="Delete Me 2", selling_price=20)
        res = self.client.post(f"/products/setup/{product.pk}/delete/", follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertContains(res, "Delete Me 2 was deleted successfully.")

    def test_delete_product_referenced_in_credit_memo(self):
        from dealers.models import CreditMemo, CreditMemoItem
        product = Product.objects.create(group=self.group, category=self.category, code="MEMO_P", name="Memo Product", selling_price=50)
        memo = CreditMemo.objects.create(group=self.group, memo_number="TEST-M1", customer_name="Test Customer")
        memo_item = CreditMemoItem.objects.create(
            memo=memo,
            product=product,
            product_name=product.name,
            unit="PCS",
            pcs=5,
            quantity=5,
            unit_price=Decimal("50.00"),
            total=Decimal("250.00"),
        )
        memo.subtotal = Decimal("250.00")
        memo.total_amount = Decimal("250.00")
        memo.save()

        # Delete product
        res = self.client.post("/product-setup/", {"action": "delete", "product_id": product.pk}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        memo_item.refresh_from_db()
        self.assertIsNone(memo_item.product)
        self.assertEqual(memo_item.product_name, "Memo Product")
        self.assertEqual(memo_item.total, Decimal("250.00"))

    def test_delete_product_from_edit_view(self):
        product = Product.objects.create(group=self.group, category=self.category, code="DEL_EDIT", name="Delete From Edit", selling_price=30)
        res = self.client.post(f"/products/setup/{product.pk}/edit/", {"action": "delete", "product_id": product.pk}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertContains(res, "Delete From Edit was deleted successfully.")

    def test_profit_margin_policy_box_and_rules(self):
        from products.models import Category
        # 1. Page renders Product Profit (%) input and Profit % table header, without separate policy box
        res = self.client.get("/product-setup/")
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, "PROFIT MARGIN POLICY")
        self.assertContains(res, "Product Profit (%)")
        self.assertContains(res, "Profit %")

        # 2. Check rules on models
        group_nzd = Group.objects.get_or_create(name="New Zealand Dairy")[0]
        cat_dairy = Category.objects.get_or_create(group=group_nzd, name="Dairy Products")[0]
        cat_nondairy = Category.objects.get_or_create(group=group_nzd, name="Biscuits")[0]

        p_dairy = Product(group=group_nzd, category=cat_dairy, name="Dairy Milk", dealer_price=100)
        self.assertEqual(p_dairy.profit_percentage, Decimal("2.5"))
        self.assertEqual(p_dairy.profit_percentage_display, "2.5%")
        self.assertEqual(p_dairy.calculated_profit_amount, Decimal("2.50"))

        p_nondairy = Product(group=group_nzd, category=cat_nondairy, name="Toast Biscuit", dealer_price=100)
        self.assertEqual(p_nondairy.profit_percentage, Decimal("5.0"))
        self.assertEqual(p_nondairy.profit_percentage_display, "5%")
        self.assertEqual(p_nondairy.calculated_profit_amount, Decimal("5.00"))

        group_gm = Group.objects.get_or_create(name="Gold mark")[0]
        cat_gm = Category.objects.get_or_create(group=group_gm, name="Cake")[0]
        p_gm = Product(group=group_gm, category=cat_gm, name="GM Cake", dealer_price=100)
        self.assertEqual(p_gm.profit_percentage, Decimal("6.0"))
        self.assertEqual(p_gm.profit_percentage_display, "6%")
        self.assertEqual(p_gm.calculated_profit_amount, Decimal("6.00"))

        group_bdf = Group.objects.get_or_create(name="BD Foods")[0]
        cat_bdf_chips = Category.objects.get_or_create(group=group_bdf, name="Crackers Item")[0]
        cat_bdf_other = Category.objects.get_or_create(group=group_bdf, name="Chanachur Item")[0]

        p_bdf_chip = Product(group=group_bdf, category=cat_bdf_chips, name="Potato Crekars", dealer_price=100)
        self.assertEqual(p_bdf_chip.profit_percentage, Decimal("5.0"))
        self.assertEqual(p_bdf_chip.profit_percentage_display, "5%")

        p_bdf_other = Product(group=group_bdf, category=cat_bdf_other, name="BD Chanachur", dealer_price=100)
        self.assertEqual(p_bdf_other.profit_percentage, Decimal("6.0"))
        self.assertEqual(p_bdf_other.profit_percentage_display, "6%")

    def test_category_management_dairy_and_profit_margins(self):
        from products.models import Category
        group_nzd = Group.objects.get_or_create(name="New Zealand Dairy")[0]
        session = self.client.session
        session["current_group_id"] = group_nzd.pk
        session.save()
        # 1. View category management page
        res = self.client.get("/products/categories/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Manage Categories")
        self.assertContains(res, "Line Type")
        self.assertContains(res, "Profit Margin")

        # 2. Create dairy category
        res = self.client.post("/products/categories/", {
            "action": "create_category",
            "category_name": "Premium Cheeses",
            "is_dairy": "1",
            "profit_percentage": "2.5",
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        cat = Category.objects.get(group=group_nzd, name="Premium Cheeses")
        self.assertTrue(cat.is_dairy)
        self.assertEqual(cat.line_type_display, "Dairy")
        self.assertEqual(cat.profit_percentage, Decimal("2.50"))
        self.assertEqual(cat.profit_percentage_display, "2.5%")

        # 3. Create product in that category - inherits dairy and 2.5%
        p = Product.objects.create(
            group=group_nzd,
            category=cat,
            name="Cheddar Cheese 200g",
            dealer_price=Decimal("150.00"),
        )
        self.assertTrue(p.is_dairy)
        self.assertEqual(p.profit_percentage, Decimal("2.5"))

        # 4. Toggle dairy action on category
        res = self.client.post("/products/categories/", {
            "action": "toggle_dairy",
            "category_id": cat.id,
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        cat.refresh_from_db()
        self.assertFalse(cat.is_dairy)
        self.assertEqual(cat.profit_percentage, Decimal("5.00"))
        p.refresh_from_db()
        self.assertFalse(p.is_dairy)
        self.assertEqual(p.product_lab, Decimal("5.00"))

        # 5. Edit category and sync products
        res = self.client.post("/products/categories/", {
            "action": "edit_category",
            "category_id": cat.id,
            "category_name": "Artisan Cheeses",
            "is_dairy": "1",
            "profit_percentage": "3.5",
            "sync_products": "1",
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        cat.refresh_from_db()
        self.assertEqual(cat.name, "Artisan Cheeses")
        self.assertTrue(cat.is_dairy)
        self.assertEqual(cat.profit_percentage, Decimal("3.50"))
        p.refresh_from_db()
        self.assertTrue(p.is_dairy)
        self.assertEqual(p.product_lab, Decimal("3.50"))

    def test_product_edit_form_saving_and_validation(self):
        group = Group.objects.get(name="New Zealand Dairy")
        session = self.client.session
        session["current_group_id"] = group.id
        session.save()

        # Create a product to edit
        p = Product.objects.create(
            group=group,
            code="999",
            name="Original Biscuit Product",
            category=Product.objects.filter(group=group).first().category,
            ctn_size=24,
            dealer_price=Decimal("500.00"),
            selling_price=Decimal("550.00"),
            product_lab=Decimal("5.00"),
            unit="CTN",
        )

        # 1. Successful edit via product_edit view
        edit_payload = {
            "code": "999",
            "name": "Updated Biscuit Product",
            "category": str(p.category.id),
            "unit": "PCS",
            "ctn_size": "48",
            "dealer_price": "520.50",
            "selling_price": "580.00",
            "product_lab": "5.5",
            "is_dairy": "0",
        }
        res = self.client.post(f"/products/setup/{p.id}/edit/", edit_payload)
        self.assertEqual(res.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.name, "Updated Biscuit Product")
        self.assertEqual(p.unit, "PCS")
        self.assertEqual(p.ctn_size, 48)
        self.assertEqual(p.dealer_price, Decimal("520.50"))
        self.assertEqual(p.selling_price, Decimal("580.00"))
        self.assertEqual(p.product_lab, Decimal("5.50"))

        # 2. Formatted price with commas & currency
        edit_payload["dealer_price"] = "1,250.00"
        edit_payload["selling_price"] = "৳ 1,350.00"
        res = self.client.post(f"/products/setup/{p.id}/edit/", edit_payload)
        self.assertEqual(res.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.dealer_price, Decimal("1250.00"))
        self.assertEqual(p.selling_price, Decimal("1350.00"))

        # 3. Clean validation error display on duplicate code
        other_prod = Product.objects.filter(group=group).exclude(pk=p.pk).first()
        if other_prod and other_prod.code:
            edit_payload["code"] = other_prod.code
            res = self.client.post(f"/products/setup/{p.id}/edit/", edit_payload)
            self.assertEqual(res.status_code, 200)
            self.assertIn("already exists", res.content.decode("utf-8"))



