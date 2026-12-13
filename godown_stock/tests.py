from datetime import date
from decimal import Decimal
from django.utils import timezone

from django.test import TestCase
from django.urls import reverse

from dealers.models import Group
from products.models import Category, Product
from sales.models import SalesItem, SalesTransaction

from .models import GodownStockReceipt
from .services import stock_display, stock_history, stock_rows


class GodownStockTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Godown Test Product",
            category=Product.GHEE,
            ctn_size=24,
            trade_price=100,
            selling_price=100,
        )

    def balance_for_product(self):
        return stock_rows([self.product])[0]["balance_pieces"]

    def test_receipt_persists_total_pieces_and_formats_cartons(self):
        receipt = GodownStockReceipt.objects.create(
            product=self.product,
            received_ctn=2,
            received_pcs=5,
            reference="CH-01",
        )

        self.assertEqual(receipt.total_pieces, 53)
        self.assertEqual(self.balance_for_product(), Decimal("53"))
        self.assertEqual(stock_display(Decimal("28"), self.product.ctn_size), "1 CTN 4 PCS")

    def test_only_finalized_invoices_change_stock_and_returns_are_added_back(self):
        GodownStockReceipt.objects.create(product=self.product, received_ctn=2)
        finalized = SalesTransaction.objects.create(
            date=date(2026, 9, 28),
            invoice_number="GODOWN-FINAL",
            status=SalesTransaction.Status.FINALIZED,
        )
        item = SalesItem.objects.create(
            transaction=finalized,
            product=self.product,
            order_quantity=Decimal("1.25"),  # Daily Sales stores quantities in pieces.
        )
        pending = SalesTransaction.objects.create(
            date=date(2026, 9, 28),
            invoice_number="GODOWN-PENDING",
            status=SalesTransaction.Status.PENDING,
        )
        SalesItem.objects.create(transaction=pending, product=self.product, order_quantity=Decimal("1.00"))

        self.assertEqual(self.balance_for_product(), Decimal("46.75"))
        self.assertEqual(stock_display(self.balance_for_product(), self.product.ctn_size), "1 CTN 22.75 PCS")

        item.return_quantity = Decimal("0.42")
        item.save()

        self.assertEqual(self.balance_for_product(), Decimal("47.17"))
        movements = [event["movement"] for event in stock_history(self.product)]
        self.assertIn("Finalized dispatch", movements)
        self.assertIn("Finalized return", movements)
        self.assertNotIn("GODOWN-PENDING", [event["reference"] for event in stock_history(self.product)])


class BulkStockEntryTests(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name="Bulk Entry Group")
        self.category = Category.objects.create(group=self.group, name="Bulk Entry Category")
        self.product_one = Product.objects.create(name="Bulk Product One", group=self.group, category=self.category, ctn_size=24)
        self.product_two = Product.objects.create(name="Bulk Product Two", group=self.group, category=self.category, ctn_size=12)
        self.inactive_product = Product.objects.create(
            name="Inactive Bulk Product", group=self.group, category=self.category, ctn_size=6, active=False
        )
        self.other_group = Group.objects.create(name="Other Bulk Entry Group")
        self.other_category = Category.objects.create(group=self.other_group, name="Other Bulk Category")
        self.other_product = Product.objects.create(
            name="Other Group Bulk Product", group=self.other_group, category=self.other_category, ctn_size=8
        )
        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()
        self.url = reverse("godown-add-stock")

    def submission_data(self, token, rows, reference="BULK-RECEIPT-1", received_at="2026-10-20T12:00"):
        data = {
            "submission_token": token,
            "received_at": received_at,
            "reference": reference,
            "notes": "Bulk delivery",
            "receipts-TOTAL_FORMS": str(len(rows)),
            "receipts-INITIAL_FORMS": "0",
            "receipts-MIN_NUM_FORMS": "1",
            "receipts-MAX_NUM_FORMS": "1000",
        }
        for index, (product, cartons, pieces) in enumerate(rows):
            data.update(
                {
                    f"receipts-{index}-product": product.pk,
                    f"receipts-{index}-received_ctn": cartons,
                    f"receipts-{index}-received_pcs": pieces,
                }
            )
        return data

    def submission_token(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return response.context["submission_token"]

    def test_bulk_entry_saves_all_rows_uses_product_conversions_and_is_idempotent(self):
        data = self.submission_data(
            self.submission_token(),
            [(self.product_one, 2, 5), (self.product_two, 1, 3)],
        )

        response = self.client.post(self.url, data)

        self.assertRedirects(response, reverse("godown-stock"))
        receipts = list(GodownStockReceipt.objects.filter(group=self.group).order_by("product__name"))
        self.assertEqual([(receipt.product, receipt.total_pieces) for receipt in receipts], [(self.product_one, 53), (self.product_two, 15)])
        self.assertEqual(receipts[0].reference, "BULK-RECEIPT-1")

        repeated_response = self.client.post(self.url, data)

        self.assertRedirects(repeated_response, reverse("godown-stock"))
        self.assertEqual(GodownStockReceipt.objects.filter(group=self.group).count(), 2)

    def test_invalid_or_duplicate_rows_save_nothing(self):
        invalid_data = self.submission_data(
            self.submission_token(),
            [(self.product_one, 1, 0), (self.product_two, 0, self.product_two.ctn_size)],
        )

        invalid_response = self.client.post(self.url, invalid_data)

        self.assertEqual(invalid_response.status_code, 200)
        self.assertContains(invalid_response, "Partial pieces must be smaller")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())

        duplicate_data = self.submission_data(
            self.submission_token(),
            [(self.product_one, 1, 0), (self.product_one, 0, 2)],
        )

        duplicate_response = self.client.post(self.url, duplicate_data)

        self.assertEqual(duplicate_response.status_code, 200)
        self.assertContains(duplicate_response, "already included in another row")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())

    def test_bulk_entry_only_accepts_active_products_in_the_current_group(self):
        page = self.client.get(self.url)

        self.assertContains(page, self.product_one.name)
        self.assertNotContains(page, self.inactive_product.name)
        self.assertNotContains(page, self.other_product.name)

        inactive_data = self.submission_data(self.submission_token(), [(self.inactive_product, 1, 0)])
        inactive_response = self.client.post(self.url, inactive_data)

        self.assertEqual(inactive_response.status_code, 200)
        self.assertContains(inactive_response, "Select a valid choice")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())

        data = self.submission_data(self.submission_token(), [(self.other_product, 1, 0)])
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a valid choice")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())

    def test_bulk_entry_requires_a_challan_number_and_entry_date(self):
        missing_challan = self.submission_data(
            self.submission_token(),
            [(self.product_one, 1, 0)],
            reference="",
        )

        challan_response = self.client.post(self.url, missing_challan)

        self.assertEqual(challan_response.status_code, 200)
        self.assertContains(challan_response, "This field is required")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())

        missing_date = self.submission_data(
            self.submission_token(),
            [(self.product_one, 1, 0)],
            received_at="",
        )

        date_response = self.client.post(self.url, missing_date)

        self.assertEqual(date_response.status_code, 200)
        self.assertContains(date_response, "This field is required")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())

    def test_challan_history_groups_receipts_and_shows_their_products(self):
        challan = "CHALLAN-2026-100"
        response = self.client.post(
            self.url,
            self.submission_data(
                self.submission_token(),
                [(self.product_one, 2, 5), (self.product_two, 1, 3)],
                reference=challan,
            ),
        )
        self.assertRedirects(response, reverse("godown-stock"))
        foreign_receipt = GodownStockReceipt.objects.create(
            group=self.other_group,
            product=self.other_product,
            received_ctn=1,
            reference=challan,
        )

        history_response = self.client.get(reverse("godown-stock-history"))

        self.assertEqual(history_response.status_code, 200)
        challans = list(history_response.context["challans"])
        self.assertEqual(len(challans), 1)
        self.assertEqual(challans[0]["reference"], challan)
        self.assertEqual(challans[0]["entry_date"].isoformat(), "2026-10-20")
        self.assertEqual(challans[0]["product_count"], 2)
        self.assertEqual(challans[0]["total_pieces"], 68)
        self.assertContains(history_response, "2 products")
        self.assertContains(history_response, "68 PCS")

        detail_response = self.client.get(
            reverse("godown-stock-history-challan", args=[challans[0]["first_receipt_id"]])
        )

        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, challan)
        self.assertContains(detail_response, self.product_one.name)
        self.assertContains(detail_response, self.product_two.name)
        self.assertContains(detail_response, "2 CTN")
        self.assertContains(detail_response, "1 CTN")
        self.assertContains(detail_response, "53 PCS")
        self.assertContains(detail_response, "15 PCS")
        # Accessing another group's challan is safely redirected without leaking data
        foreign_response = self.client.get(reverse("godown-stock-history-challan", args=[foreign_receipt.pk]))
        self.assertRedirects(foreign_response, reverse("godown-stock-history"))

    def test_bulk_entry_ignores_completely_empty_unused_rows(self):
        token = self.submission_token()
        data = {
            "submission_token": token,
            "received_at": "2026-10-20T12:00",
            "reference": "CH-EMPTY-ROWS",
            "notes": "Testing blank rows",
            "receipts-TOTAL_FORMS": "3",
            "receipts-INITIAL_FORMS": "0",
            "receipts-MIN_NUM_FORMS": "0",
            "receipts-MAX_NUM_FORMS": "1000",
            "receipts-0-product": str(self.product_one.pk),
            "receipts-0-received_ctn": "2",
            "receipts-0-received_pcs": "0",
            "receipts-1-product": "",
            "receipts-1-received_ctn": "0",
            "receipts-1-received_pcs": "0",
            "receipts-2-product": "",
            "receipts-2-received_ctn": "",
            "receipts-2-received_pcs": "",
        }
        response = self.client.post(self.url, data)
        self.assertRedirects(response, reverse("godown-stock"))
        receipts = list(GodownStockReceipt.objects.filter(group=self.group))
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0].product, self.product_one)
        self.assertEqual(receipts[0].total_pieces, 48)

    def test_bulk_entry_rejects_row_with_quantity_but_no_product(self):
        token = self.submission_token()
        data = {
            "submission_token": token,
            "received_at": "2026-10-20T12:00",
            "reference": "CH-NO-PRODUCT",
            "notes": "Testing missing product",
            "receipts-TOTAL_FORMS": "2",
            "receipts-INITIAL_FORMS": "0",
            "receipts-MIN_NUM_FORMS": "0",
            "receipts-MAX_NUM_FORMS": "1000",
            "receipts-0-product": str(self.product_one.pk),
            "receipts-0-received_ctn": "2",
            "receipts-0-received_pcs": "0",
            "receipts-1-product": "",
            "receipts-1-received_ctn": "5",
            "receipts-1-received_pcs": "0",
        }
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please select a product for every stock-entry row containing a quantity.")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())

    def test_bulk_entry_rejects_selected_product_with_zero_quantity(self):
        token = self.submission_token()
        data = {
            "submission_token": token,
            "received_at": "2026-10-20T12:00",
            "reference": "CH-ZERO-QTY",
            "notes": "Testing zero quantity",
            "receipts-TOTAL_FORMS": "1",
            "receipts-INITIAL_FORMS": "0",
            "receipts-MIN_NUM_FORMS": "0",
            "receipts-MAX_NUM_FORMS": "1000",
            "receipts-0-product": str(self.product_one.pk),
            "receipts-0-received_ctn": "0",
            "receipts-0-received_pcs": "0",
        }
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter at least one carton or one piece.")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())


    def test_challan_and_product_history_group_isolation_and_error_handling(self):
        # 1. Challan opens successfully when accessed in its owning group
        challan_ref = "OWNING-CHALLAN-01"
        receipt = GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product_one,
            received_ctn=3,
            received_pcs=0,
            reference=challan_ref,
        )
        owning_response = self.client.get(reverse("godown-stock-history-challan", args=[receipt.pk]))
        self.assertEqual(owning_response.status_code, 200)
        self.assertContains(owning_response, challan_ref)
        self.assertContains(owning_response, self.product_one.name)

        # Product history opens successfully in its owning group
        product_history_response = self.client.get(reverse("godown-stock-history-product", args=[self.product_one.pk]))
        self.assertEqual(product_history_response.status_code, 200)
        self.assertContains(product_history_response, self.product_one.name)
        self.assertContains(product_history_response, challan_ref)

        # Inactive product's history can still be viewed in its owning group
        inactive_receipt = GodownStockReceipt.objects.create(
            group=self.group,
            product=self.inactive_product,
            received_ctn=1,
            received_pcs=0,
            reference="INACTIVE-CHALLAN",
        )
        inactive_history_response = self.client.get(reverse("godown-stock-history-product", args=[self.inactive_product.pk]))
        self.assertEqual(inactive_history_response.status_code, 200)
        self.assertContains(inactive_history_response, self.inactive_product.name)

        # 2. Accessing another group's challan from the wrong group is handled safely and does not leak data
        foreign_receipt = GodownStockReceipt.objects.create(
            group=self.other_group,
            product=self.other_product,
            received_ctn=5,
            received_pcs=0,
            reference="FOREIGN-CHALLAN-SECRET",
        )
        foreign_challan_response = self.client.get(reverse("godown-stock-history-challan", args=[foreign_receipt.pk]), follow=True)
        self.assertRedirects(foreign_challan_response, reverse("godown-stock-history"))
        self.assertNotContains(foreign_challan_response, "FOREIGN-CHALLAN-SECRET")
        self.assertNotContains(foreign_challan_response, self.other_product.name)
        self.assertContains(foreign_challan_response, self.other_group.name)

        # Accessing another group's product history from the wrong group does not leak data
        foreign_product_response = self.client.get(reverse("godown-stock-history-product", args=[self.other_product.pk]), follow=True)
        self.assertRedirects(foreign_product_response, reverse("godown-stock-history"))
        self.assertNotContains(foreign_product_response, "FOREIGN-CHALLAN-SECRET")
        self.assertContains(foreign_product_response, self.other_group.name)

        # 3. A missing product or invalid challan ID produces a graceful response instead of a DEBUG traceback
        missing_product_response = self.client.get(reverse("godown-stock-history-product", args=[999999]), follow=True)
        self.assertRedirects(missing_product_response, reverse("godown-stock-history"))
        self.assertContains(missing_product_response, "not found")

        missing_challan_response = self.client.get(reverse("godown-stock-history-challan", args=[999999]), follow=True)
        self.assertRedirects(missing_challan_response, reverse("godown-stock-history"))
        self.assertContains(missing_challan_response, "not found")

        # 4. Opening history and challan pages does not change stock quantities or create duplicate stock transactions
        initial_receipt_count = GodownStockReceipt.objects.count()
        self.client.get(reverse("godown-stock-history"))
        self.client.get(reverse("godown-stock-history-product", args=[self.product_one.pk]))
        self.client.get(reverse("godown-stock-history-challan", args=[receipt.pk]))
        self.assertEqual(GodownStockReceipt.objects.count(), initial_receipt_count)

    def test_bulk_entry_rejects_submission_with_only_empty_rows(self):
        token = self.submission_token()
        data = {
            "submission_token": token,
            "received_at": "2026-10-20T12:00",
            "reference": "CH-ALL-EMPTY",
            "notes": "Testing all empty",
            "receipts-TOTAL_FORMS": "2",
            "receipts-INITIAL_FORMS": "0",
            "receipts-MIN_NUM_FORMS": "0",
            "receipts-MAX_NUM_FORMS": "1000",
            "receipts-0-product": "",
            "receipts-0-received_ctn": "0",
            "receipts-0-received_pcs": "0",
            "receipts-1-product": "",
            "receipts-1-received_ctn": "",
            "receipts-1-received_pcs": "",
        }
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please add at least one product with a valid quantity.")
        self.assertFalse(GodownStockReceipt.objects.filter(group=self.group).exists())




from inventory.models import StockTransaction
from .services import stock_balances


class ResetAllGodownStockTests(TestCase):
    def setUp(self):
        self.group_a = Group.objects.create(name="Group A Alpha")
        self.cat_a = Category.objects.create(group=self.group_a, name="Dairy A")
        self.prod_a1 = Product.objects.create(
            name="Milk Alpha", group=self.group_a, category=self.cat_a, ctn_size=20, unit="bottle"
        )
        self.prod_a2 = Product.objects.create(
            name="Butter Alpha", group=self.group_a, category=self.cat_a, ctn_size=10, unit="pack"
        )
        # Receipts for Group A
        GodownStockReceipt.objects.create(
            group=self.group_a, product=self.prod_a1, received_ctn=5, received_pcs=0, reference="CH-ALPHA-01"
        )
        GodownStockReceipt.objects.create(
            group=self.group_a, product=self.prod_a2, received_ctn=3, received_pcs=4, reference="CH-ALPHA-02"
        )

        # Group B (foreign group)
        self.group_b = Group.objects.create(name="Group B Beta")
        self.cat_b = Category.objects.create(group=self.group_b, name="Foods B")
        self.prod_b = Product.objects.create(
            name="Snacks Beta", group=self.group_b, category=self.cat_b, ctn_size=15, unit="box"
        )
        GodownStockReceipt.objects.create(
            group=self.group_b, product=self.prod_b, received_ctn=10, received_pcs=0, reference="CH-BETA-01"
        )

        # Set session to Group A
        session = self.client.session
        session["current_group_id"] = self.group_a.pk
        session.save()

    def test_reset_button_and_dialog_rendered_on_stock_list_page(self):
        response = self.client.get(reverse("godown-stock"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="reset-stock-btn"')
        self.assertContains(response, "Reset All Stock")
        self.assertContains(response, "Set all product godown stock quantities to zero.")
        self.assertContains(response, 'id="reset-stock-dialog"')
        self.assertContains(response, "Reset All Godown Stock?")
        self.assertContains(
            response,
            "This action will set all godown stock quantities in the currently selected group to ZERO. "
            "Historical sales, challans, and product records must remain unchanged.",
        )
        self.assertContains(response, "To confirm this action, type YES in the box below.")
        self.assertContains(response, 'placeholder="Type YES to confirm"')
        self.assertContains(response, 'id="reset-confirm-input"')
        self.assertContains(response, "Cancel")
        self.assertContains(response, reverse("godown-reset-stock"))
        # Confirmation button is initially disabled
        self.assertContains(response, 'id="reset-dialog-confirm" disabled')

    def test_reset_with_invalid_confirmation_phrase_fails(self):
        # Initial balances check
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("100"))

        # Submit lowercase 'yes'
        response = self.client.post(
            reverse("godown-reset-stock"),
            data={"confirm_phrase": "yes"},
            follow=True,
        )
        self.assertRedirects(response, reverse("godown-stock"))
        self.assertContains(response, "Confirmation phrase must be &#x27;YES&#x27; to reset stock.")
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("100"))

        # Submit random phrase
        response = self.client.post(
            reverse("godown-reset-stock"),
            data={"confirm_phrase": "CONFIRM"},
            follow=True,
        )
        self.assertRedirects(response, reverse("godown-stock"))
        self.assertContains(response, "Confirmation phrase must be &#x27;YES&#x27; to reset stock.")
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("100"))

    def test_reset_with_valid_confirmation_phrase_succeeds(self):
        # Initial balance check
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("100"))

        # Submit 'YES' with surrounding whitespace
        response = self.client.post(
            reverse("godown-reset-stock"),
            data={"confirm_phrase": "  YES  "},
            follow=True,
        )
        self.assertRedirects(response, reverse("godown-stock"))
        self.assertContains(response, "Successfully reset godown stock to zero")
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("0"))

    def test_direct_get_request_to_reset_endpoint_rejected(self):
        response = self.client.get(reverse("godown-reset-stock"))
        self.assertEqual(response.status_code, 405)

    def test_reset_all_godown_stock_sets_quantities_to_zero_for_current_group_only(self):
        # Initial balances check
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("100"))
        self.assertEqual(stock_balances([self.prod_a2], self.group_a)[self.prod_a2.pk], Decimal("34"))
        self.assertEqual(stock_balances([self.prod_b], self.group_b)[self.prod_b.pk], Decimal("150"))

        # Execute POST reset for Group A
        response = self.client.post(reverse("godown-reset-stock"), follow=True)
        self.assertRedirects(response, reverse("godown-stock"))
        self.assertContains(response, "Successfully reset godown stock to zero")

        # Group A balances must be 0
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("0"))
        self.assertEqual(stock_balances([self.prod_a2], self.group_a)[self.prod_a2.pk], Decimal("0"))

        # Verify page shows "0 CTN 0 PCS" and "OUT OF STOCK"
        page_response = self.client.get(reverse("godown-stock"))
        self.assertContains(page_response, "0 CTN 0 bottle")
        self.assertContains(page_response, "0 CTN 0 pack")
        self.assertContains(page_response, "OUT OF STOCK")

        # Group B balances must remain completely unchanged
        self.assertEqual(stock_balances([self.prod_b], self.group_b)[self.prod_b.pk], Decimal("150"))

    def test_historical_challans_and_receipts_are_not_deleted_or_rewritten(self):
        receipt_a1 = GodownStockReceipt.objects.get(reference="CH-ALPHA-01")
        self.assertEqual(receipt_a1.received_ctn, 5)
        self.assertEqual(receipt_a1.total_pieces, 100)

        # Reset stock
        self.client.post(reverse("godown-reset-stock"))

        # Original receipts must still exist with exact original values
        receipt_a1.refresh_from_db()
        self.assertEqual(receipt_a1.received_ctn, 5)
        self.assertEqual(receipt_a1.total_pieces, 100)

        # Challan detail page must still be accessible and viewable
        challan_response = self.client.get(reverse("godown-stock-history-challan", args=[receipt_a1.pk]))
        self.assertEqual(challan_response.status_code, 200)
        self.assertContains(challan_response, "CH-ALPHA-01")
        self.assertContains(challan_response, "100 PCS")

    def test_stock_ledger_records_manual_bulk_stock_reset_adjustment(self):
        self.client.post(reverse("godown-reset-stock"))
        history = stock_history(self.prod_a1)
        movements = [e["movement"] for e in history]
        references = [e["reference"] for e in history]
        self.assertIn("Received", movements)
        self.assertIn("Stock adjustment", movements)
        self.assertIn("Manual bulk stock reset", references)
        self.assertEqual(history[-1]["balance_pieces"], Decimal("0"))

    def test_idempotent_when_stock_already_zero(self):
        # First reset zeroes out stock
        self.client.post(reverse("godown-reset-stock"))
        initial_adjustment_count = StockTransaction.objects.filter(group=self.group_a).count()

        # Second reset should detect that stock is already 0
        response = self.client.post(reverse("godown-reset-stock"), follow=True)
        self.assertRedirects(response, reverse("godown-stock"))
        self.assertContains(response, "already have zero godown stock")
        # No duplicate adjustment records created
        self.assertEqual(StockTransaction.objects.filter(group=self.group_a).count(), initial_adjustment_count)

    def test_subsequent_receipt_starts_from_zero_cleanly(self):
        # Reset to 0
        self.client.post(reverse("godown-reset-stock"))
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("0"))

        # Now add 2 CTN new stock (2 * 20 = 40 pieces)
        GodownStockReceipt.objects.create(
            group=self.group_a, product=self.prod_a1, received_ctn=2, received_pcs=0, reference="CH-NEW-01"
        )

        # Balance must now be exactly 40 pieces (starts cleanly from zero)
        self.assertEqual(stock_balances([self.prod_a1], self.group_a)[self.prod_a1.pk], Decimal("40"))

    def test_graceful_handling_empty_group(self):
        empty_group = Group.objects.create(name="Empty Group")
        session = self.client.session
        session["current_group_id"] = empty_group.pk
        session.save()

        response = self.client.post(reverse("godown-reset-stock"), follow=True)
        self.assertRedirects(response, reverse("godown-stock"))
        self.assertContains(response, "No products found in group")



class DeleteStockChallanAndValueTests(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name="Delete Test Group")
        self.category = Category.objects.create(group=self.group, name="Delete Category")
        self.product_one = Product.objects.create(
            name="Alpha Product",
            group=self.group,
            category=self.category,
            ctn_size=10,
            selling_price=50,
            trade_price=50,
        )
        self.product_two = Product.objects.create(
            name="Beta Product",
            group=self.group,
            category=self.category,
            ctn_size=20,
            selling_price=100,
            trade_price=100,
        )
        self.other_group = Group.objects.create(name="Foreign Group")
        self.other_category = Category.objects.create(group=self.other_group, name="Foreign Category")
        self.other_product = Product.objects.create(
            name="Foreign Product",
            group=self.other_group,
            category=self.other_category,
            ctn_size=10,
            selling_price=200,
        )
        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

    def test_delete_challan_removes_all_matching_receipts_and_recalculates_stock(self):
        r1 = GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product_one,
            received_ctn=5,
            received_pcs=0,
            reference="CH-DELETE-TEST",
        )
        r2 = GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product_two,
            received_ctn=2,
            received_pcs=5,
            reference="CH-DELETE-TEST",
        )
        self.assertEqual(stock_balances([self.product_one], self.group)[self.product_one.pk], Decimal("50"))
        self.assertEqual(stock_balances([self.product_two], self.group)[self.product_two.pk], Decimal("45"))

        stock_page = self.client.get(reverse("godown-stock"))
        self.assertContains(stock_page, "7000.00")
        self.assertContains(stock_page, "2500.00")
        self.assertContains(stock_page, "4500.00")

        delete_url = reverse("godown-stock-challan-delete", args=[r1.pk])
        response = self.client.post(delete_url, follow=True)
        self.assertRedirects(response, reverse("godown-stock-history"))
        self.assertContains(response, "was deleted successfully")

        self.assertFalse(GodownStockReceipt.objects.filter(reference="CH-DELETE-TEST").exists())

        self.assertEqual(stock_balances([self.product_one], self.group)[self.product_one.pk], Decimal("0"))
        self.assertEqual(stock_balances([self.product_two], self.group)[self.product_two.pk], Decimal("0"))

        updated_stock_page = self.client.get(reverse("godown-stock"))
        self.assertContains(updated_stock_page, "0.00")

    def test_delete_foreign_group_challan_is_rejected(self):
        foreign_receipt = GodownStockReceipt.objects.create(
            group=self.other_group,
            product=self.other_product,
            received_ctn=3,
            reference="CH-FOREIGN-TEST",
        )
        delete_url = reverse("godown-stock-challan-delete", args=[foreign_receipt.pk])
        response = self.client.post(delete_url, follow=True)
        self.assertRedirects(response, reverse("godown-stock-history"))
        self.assertContains(response, "Please switch to")
        self.assertTrue(GodownStockReceipt.objects.filter(pk=foreign_receipt.pk).exists())

    def test_delete_challan_get_request_method_not_allowed(self):
        r = GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product_one,
            received_ctn=1,
            reference="CH-GET-TEST",
        )
        delete_url = reverse("godown-stock-challan-delete", args=[r.pk])
        response = self.client.get(delete_url)
        self.assertEqual(response.status_code, 405)
        self.assertTrue(GodownStockReceipt.objects.filter(pk=r.pk).exists())

    def test_delete_nonexistent_challan_redirects_gracefully(self):
        delete_url = reverse("godown-stock-challan-delete", args=[999999])
        response = self.client.post(delete_url, follow=True)
        self.assertRedirects(response, reverse("godown-stock-history"))
        self.assertContains(response, "not found")


class GodownStockValueCalculationTests(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name="Stock Value Group")
        self.category = Category.objects.create(group=self.group, name="Dairy")
        # 1 CTN = 24 PCS, Selling price = 1200 Tk CTN rate
        self.product = Product.objects.create(
            group=self.group,
            category=self.category,
            name="Milk Drink 250ml",
            ctn_size=24,
            selling_price=1200,
            unit=Product.UNIT_CTN,
            active=True,
        )
        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

    def test_stock_value_calculated_ctn_wise_for_full_cartons(self):
        GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product,
            received_ctn=2,
            received_pcs=0,
            reference="RC-1",
        )
        rows = stock_rows([self.product])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["balance_pieces"], Decimal("48"))
        # 48 pcs / 24 = 2 CTN. 2 * 1200 = 2400.00
        self.assertEqual(rows[0]["stock_value"], Decimal("2400.00"))

    def test_stock_value_calculated_ctn_wise_for_fractional_cartons(self):
        GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product,
            received_ctn=1,
            received_pcs=12,  # 36 pcs total = 1.5 CTN
            reference="RC-2",
        )
        rows = stock_rows([self.product])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["balance_pieces"], Decimal("36"))
        # (36 / 24) * 1200 = 1800.00
        self.assertEqual(rows[0]["stock_value"], Decimal("1800.00"))

    def test_godown_stock_view_displays_ctn_rate_and_ctn_totals(self):
        GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product,
            received_ctn=2,
            received_pcs=6,
            reference="RC-3",
        )
        response = self.client.get(reverse("godown-stock"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_cartons"], 2)
        self.assertEqual(response.context["total_loose_pcs"], 6)
        self.assertEqual(response.context["total_pieces"], Decimal("54"))
        # 54 / 24 * 1200 = 2700.00
        self.assertEqual(response.context["total_stock_value"], Decimal("2700.00"))
        self.assertContains(response, "Unit Price")
        self.assertContains(response, "2 CTN 6 PCS")

    def test_stock_reset_then_add_stock_in_same_minute_is_counted_cleanly(self):
        # 1. User has initial stock
        GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product,
            received_ctn=2,
            received_pcs=0,
            reference="INITIAL-01",
        )
        self.assertEqual(stock_rows([self.product])[0]["balance_pieces"], Decimal("48"))

        # 2. User clicks 'Reset All Stock'
        self.client.post(reverse("godown-reset-stock"))
        self.assertEqual(stock_rows([self.product])[0]["balance_pieces"], Decimal("0"))

        # 3. User adds new stock via UI (which truncates seconds to :00)
        now = timezone.now().replace(second=0, microsecond=0)
        GodownStockReceipt.objects.create(
            group=self.group,
            product=self.product,
            received_at=now,
            received_ctn=3,
            received_pcs=0,
            reference="NEW-AFTER-RESET-01",
        )

        # 4. Must be counted immediately and accurately!
        rows = stock_rows([self.product])
        self.assertEqual(rows[0]["balance_pieces"], Decimal("72"))
        self.assertEqual(rows[0]["current_stock"], "3 CTN 0 PCS")
        # 3 CTN * 1200 = 3600.00
        self.assertEqual(rows[0]["stock_value"], Decimal("3600.00"))

    def test_stock_value_calculated_pcs_wise(self):
        nzd_group = Group.objects.create(name="New Zealand Dairy Products")
        nzd_cat = Category.objects.create(group=nzd_group, name="Dairy NZD")
        diploma = Product.objects.create(
            group=nzd_group,
            category=nzd_cat,
            name="Diploma 1kg",
            ctn_size=12,
            selling_price=893,
            unit=Product.UNIT_PCS,
            active=True,
        )
        GodownStockReceipt.objects.create(
            group=nzd_group,
            product=diploma,
            received_ctn=1,
            received_pcs=0,
            reference="NZD-RC-1",
        )
        rows = stock_rows([diploma])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["balance_pieces"], Decimal("12"))
        # 12 pcs * 893 = 10716.00
        self.assertEqual(rows[0]["stock_value"], Decimal("10716.00"))
        self.assertEqual(rows[0]["unit_label"], "PCS")
        self.assertFalse(rows[0]["is_ctn_unit"])
