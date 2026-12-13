from datetime import date
from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse

from dealers.models import CreditMemo, CreditMemoItem, Dealer, DealerCredit, DealerPayment, Group, Route
from inventory.models import StockTransaction
from products.models import Category, Product, ProductPriceHistory
from sales.models import SalesItem, SalesTransaction


class BulkDataResetTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.group1 = Group.objects.create(name="Primary Group")
        self.group2 = Group.objects.create(name="Secondary Group")

        # Session for group 1
        session = self.client.session
        session["current_group_id"] = self.group1.pk
        session.save()

        # Category and Products
        self.cat1 = Category.objects.create(group=self.group1, name="Dairy")
        self.cat2 = Category.objects.create(group=self.group2, name="Snacks")

        self.prod1 = Product.objects.create(group=self.group1, category=self.cat1, name="Milk 500ml", selling_price=50)
        self.prod2 = Product.objects.create(group=self.group2, category=self.cat2, name="Biscuits", selling_price=30)

        # Routes and Dealers
        self.route1 = Route.objects.create(group=self.group1, route_name="Route 1", weekday=Route.SATURDAY)
        self.route2 = Route.objects.create(group=self.group2, route_name="Route 2", weekday=Route.SUNDAY)

        self.dealer1 = Dealer.objects.create(group=self.group1, route=self.route1, name="Shop One", code="SH-0001", opening_due=100)
        self.dealer2 = Dealer.objects.create(group=self.group2, route=self.route2, name="Shop Two", code="SH-0002", opening_due=200)

        # Sales
        self.sale1 = SalesTransaction.objects.create(group=self.group1, route=self.route1, dealer=self.dealer1, date=date.today(), invoice_number="INV-001")
        self.sale_item1 = SalesItem.objects.create(group=self.group1, transaction=self.sale1, product=self.prod1, order_quantity=10, sale_price_snapshot=50)

        self.sale2 = SalesTransaction.objects.create(group=self.group2, route=self.route2, dealer=self.dealer2, date=date.today(), invoice_number="INV-002")
        self.sale_item2 = SalesItem.objects.create(group=self.group2, transaction=self.sale2, product=self.prod2, order_quantity=5, sale_price_snapshot=30)

    # --- 1. Product Setup Reset Tests ---
    def test_product_reset_requires_yes_confirmation(self):
        url = reverse("product-reset")
        response = self.client.post(url, {"confirm_phrase": "NO"}, follow=True)
        self.assertContains(response, "Confirmation phrase must be &#x27;YES&#x27;")
        self.assertTrue(Product.objects.filter(pk=self.prod1.pk).exists())

    def test_product_reset_clears_only_active_group_products(self):
        # Create a memo item referencing prod1 to test protected FK handling
        memo = CreditMemo.objects.create(group=self.group1, dealer=self.dealer1, memo_number="MEMO-TEST-1", total_amount=100)
        CreditMemoItem.objects.create(memo=memo, product=self.prod1, product_name="Milk 500ml", quantity=2, unit_price=50, total=100)

        url = reverse("product-reset")
        response = self.client.post(url, {"confirm_phrase": "YES"}, follow=True)
        self.assertContains(response, "Successfully cleared all products")

        # Group 1 products must be deleted
        self.assertFalse(Product.objects.filter(group=self.group1).exists())
        # Group 2 products must remain untouched
        self.assertTrue(Product.objects.filter(group=self.group2).exists())
        self.assertEqual(Product.objects.filter(pk=self.prod2.pk).count(), 1)

    # --- 2. Monthly Summary (Sales) Reset Tests ---
    def test_sales_reset_requires_yes_confirmation(self):
        url = reverse("sales-reset")
        response = self.client.post(url, {"confirm_phrase": "invalid"}, follow=True)
        self.assertContains(response, "Confirmation phrase must be &#x27;YES&#x27;")
        self.assertTrue(SalesTransaction.objects.filter(pk=self.sale1.pk).exists())

    def test_sales_reset_clears_only_active_group_sales(self):
        url = reverse("sales-reset")
        response = self.client.post(url, {"confirm_phrase": "YES"}, follow=True)
        self.assertContains(response, "Successfully cleared all sales records")

        # Group 1 sales and items deleted
        self.assertFalse(SalesTransaction.objects.filter(group=self.group1).exists())
        self.assertFalse(SalesItem.objects.filter(group=self.group1).exists())

        # Group 2 sales and items untouched
        self.assertTrue(SalesTransaction.objects.filter(group=self.group2).exists())
        self.assertEqual(SalesTransaction.objects.filter(pk=self.sale2.pk).count(), 1)

    # --- 3. Credit Management Reset Tests ---
    def test_credit_reset_requires_yes_confirmation(self):
        url = reverse("credit-reset")
        response = self.client.post(url, {"confirm_phrase": "MAYBE"}, follow=True)
        self.assertContains(response, "Confirmation phrase must be &#x27;YES&#x27;")
        self.assertTrue(Dealer.objects.filter(pk=self.dealer1.pk).exists())

    def test_credit_reset_clears_universal_credit_data(self):
        # Create credit, payment, memo, and stock transaction linked to dealer1
        DealerCredit.objects.create(group=self.group1, dealer=self.dealer1, credit_date=date.today(), amount=500)
        DealerPayment.objects.create(group=self.group1, dealer=self.dealer1, payment_date=date.today(), amount=200)
        memo = CreditMemo.objects.create(group=self.group1, dealer=self.dealer1, memo_number="MEMO-CR-1", total_amount=300)
        CreditMemoItem.objects.create(memo=memo, product_name="Snap", quantity=1, unit_price=300, total=300)
        StockTransaction.objects.create(group=self.group1, dealer=self.dealer1, product=self.prod1, date=date.today(), transaction_type=StockTransaction.SALE, quantity=1)

        url = reverse("credit-reset")
        response = self.client.post(url, {"confirm_phrase": "YES"}, follow=True)
        self.assertContains(response, "Successfully cleared all credit records and shops")

        # All universal dealers, credits, payments, memos deleted
        self.assertFalse(Dealer.objects.exists())
        self.assertFalse(DealerCredit.objects.exists())
        self.assertFalse(DealerPayment.objects.exists())
        self.assertFalse(CreditMemo.objects.exists())

        # Sales and stock transactions in group 1 and group 2 are preserved with dealer unlinked (None)
        self.assertTrue(SalesTransaction.objects.filter(group=self.group1).exists())
        self.assertTrue(SalesTransaction.objects.filter(group=self.group2).exists())
        self.assertIsNone(SalesTransaction.objects.get(pk=self.sale1.pk).dealer)

