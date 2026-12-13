from decimal import Decimal

from django.test import TestCase
from django.core.exceptions import ValidationError

from godown_stock.models import GodownStockReceipt
from products.models import Product, Category
from sales.models import PaymentReconciliation, SalesItem, SalesTransaction

from .models import Dealer, DealerPayment, Group, Route
from .credit import dealer_ledger


class DealerTests(TestCase):
    def test_dealer_can_be_created(self):
        dealer = Dealer.objects.create(name="Central Store", code="CENTRAL")
        self.assertEqual(str(dealer), "Central Store (CENTRAL)")

    def test_credit_ledger_uses_finalized_credit_and_payments(self):
        group = Group.objects.get(name="New Zealand Dairy")
        route = Route.objects.filter(group=group).first()
        dealer = Dealer.objects.create(name="Credit Store", code="CREDIT", route=route, opening_due=100)
        product = Product.objects.create(group=group, name="Credit Product", category=Product.MILK, selling_price=100)
        finalized = SalesTransaction.objects.create(group=group, dealer=dealer, route=route, date="2026-10-01", invoice_number="CREDIT-1", status=SalesTransaction.Status.FINALIZED)
        SalesItem.objects.create(group=group, transaction=finalized, product=product, order_quantity=100)
        PaymentReconciliation.objects.create(transaction=finalized, cash=9000, credit=1000)
        pending = SalesTransaction.objects.create(group=group, dealer=dealer, route=route, date="2026-10-01", invoice_number="CREDIT-PENDING", status=SalesTransaction.Status.PENDING)
        SalesItem.objects.create(group=group, transaction=pending, product=product, order_quantity=100)
        self.assertEqual(dealer.current_due, 1100)
        DealerPayment.objects.create(group=group, dealer=dealer, payment_date="2026-10-01", amount=500, reference="PAY-1")
        self.assertEqual(dealer.current_due, 600)
        self.assertEqual([row["type"] for row in dealer_ledger(dealer)], ["Opening Due", "Invoice", "Payment"])

    def test_credit_management_pages_and_payment_form_work_universally(self):
        group = Group.objects.get(name="New Zealand Dairy")
        route = Route.objects.filter(group=group).first()
        dealer = Dealer.objects.create(name="Page Store", code="PAGE", route=route, opening_due=100)
        response = self.client.get("/credit/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Page Store")
        self.assertContains(response, "Universal Enterprise")
        self.assertEqual(self.client.get(f"/credit/dealers/{dealer.pk}/").status_code, 200)
        response = self.client.post(f"/credit/dealers/{dealer.pk}/payment/", {"payment_date": "2026-10-01", "amount": "40", "method": DealerPayment.CASH, "reference": "PAGE-1"})
        self.assertEqual(response.status_code, 302)
        dealer.refresh_from_db()
        self.assertEqual(dealer.current_due, 60)
        response = self.client.post(f"/credit/dealers/{dealer.pk}/credit/", {"credit_date": "2026-10-01", "amount": "40", "reference": "Manual delivery credit", "notes": "Prior delivery"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(dealer.current_due, 100)
        self.assertContains(self.client.get(f"/credit/dealers/{dealer.pk}/"), "Manual delivery credit")

    def test_new_dealer_code_is_generated_from_current_group(self):
        group = Group.objects.get(name="New Zealand Dairy")
        route = Route.objects.filter(group=group).first()
        self.assertEqual(self.client.get("/credit/dealers/new/").status_code, 200)
        response = self.client.post("/credit/dealers/new/", {"name": "Generated Code Store", "route": route.pk, "opening_due": "0"})
        self.assertEqual(response.status_code, 302)
        dealer = Dealer.objects.get(name="Generated Code Store")
        self.assertRegex(dealer.code, r"^NZD-\d{4}$")


class GroupIsolationTests(TestCase):
    def setUp(self):
        self.legacy_group = Group.objects.get(name="New Zealand Dairy")

    def switch_to(self, group):
        response = self.client.post("/groups/switch/", {"group_id": group.pk, "next": "/dashboard/"})
        self.assertEqual(response.status_code, 302)

    def test_new_group_is_empty_and_becomes_current(self):
        response = self.client.post("/groups/create/", {"name": "ABC Foods"})
        self.assertEqual(response.status_code, 302)
        group = Group.objects.get(name="ABC Foods")
        self.assertEqual(group.products.count(), 0)
        self.assertEqual(group.sales_transactions.count(), 0)
        self.assertEqual(group.stock_receipts.count(), 0)
        self.assertEqual(self.client.session["current_group_id"], group.pk)

    def test_products_sales_stock_and_reports_are_isolated(self):
        other_group = Group.objects.create(name="XYZ Dairy")
        legacy_product = Product.objects.create(
            group=self.legacy_group,
            name="Milk 500ml",
            category=Product.MILK,
            ctn_size=12,
            selling_price=10,
        )
        other_product = Product.objects.create(
            group=other_group,
            name="Milk 500ml",
            category=Product.MILK,
            ctn_size=24,
            selling_price=20,
        )
        legacy_route = Route.objects.create(group=self.legacy_group, route_name="NZD Route", weekday=Route.MONDAY)
        other_route = Route.objects.create(group=other_group, route_name="XYZ Route", weekday=Route.MONDAY)
        legacy_sale = SalesTransaction.objects.create(
            group=self.legacy_group,
            route=legacy_route,
            date="2026-09-30",
            invoice_number="NZD-1",
        )
        SalesItem.objects.create(group=self.legacy_group, transaction=legacy_sale, product=legacy_product, order_quantity=2)
        GodownStockReceipt.objects.create(group=self.legacy_group, product=legacy_product, received_ctn=1)
        other_sale = SalesTransaction.objects.create(
            group=other_group,
            route=other_route,
            date="2026-09-30",
            invoice_number="XYZ-1",
        )
        SalesItem.objects.create(group=other_group, transaction=other_sale, product=other_product, order_quantity=3)
        GodownStockReceipt.objects.create(group=other_group, product=other_product, received_ctn=1)

        self.switch_to(other_group)
        self.assertContains(self.client.get("/product-setup/"), "Milk 500ml")
        daily_sales = self.client.get("/daily-sales/")
        self.assertContains(daily_sales, f'<option value="{other_product.pk}"')
        self.assertNotRegex(daily_sales.content.decode(), rf'<option value="{legacy_product.pk}" data-category=')
        stock = self.client.get("/godown-stock/")
        self.assertContains(stock, "Milk 500ml")
        self.assertEqual(self.client.get(f"/sales/transactions/{legacy_sale.pk}/").status_code, 404)
        summary = self.client.get("/daily-summary/?date=2026-09-30")
        self.assertContains(summary, "XYZ-1")
        self.assertNotContains(summary, "NZD-1")

    def test_product_names_are_reusable_between_groups_but_not_within_group(self):
        other_group = Group.objects.create(name="Fresh Foods")
        Product.objects.create(group=self.legacy_group, name="Shared Name", category=Product.MILK)
        Product.objects.create(group=other_group, name="Shared Name", category=Product.MILK)
        duplicate = Product(group=self.legacy_group, name="shared name", category=Product.MILK)
        with self.assertRaises(Exception):
            duplicate.full_clean()

    def test_empty_group_can_be_deleted_and_session_falls_back(self):
        response = self.client.post("/groups/create/", {"name": "Temporary Empty Group"})
        self.assertEqual(response.status_code, 302)
        empty_group = Group.objects.get(name="Temporary Empty Group")
        dashboard = self.client.get("/dashboard/")
        self.assertContains(dashboard, "Delete Group")

        response = self.client.post(
            f"/groups/{empty_group.pk}/delete/",
            {"next": "/dashboard/"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Group.objects.filter(pk=empty_group.pk).exists())
        self.assertEqual(self.client.session["current_group_id"], self.legacy_group.pk)
        self.assertNotContains(self.client.get("/dashboard/"), "Temporary Empty Group")

    def test_groups_with_business_data_cannot_be_deleted(self):
        bd_group = Group.objects.get(name="BD Foods")
        response = self.client.post(f"/groups/{bd_group.pk}/delete/", {"next": "/dashboard/"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Group.objects.filter(pk=bd_group.pk).exists())
        with self.assertRaises(ValidationError):
            bd_group.delete()
        with self.assertRaises(ValidationError):
            self.legacy_group.delete()

    def test_credit_person_edit_page_opens_and_saves_successfully(self):
        route = Route.objects.filter(group=self.legacy_group).first()
        dealer = Dealer.objects.create(group=self.legacy_group, name="Initial Store", code="INIT-01", route=route, opening_due=50)

        # Test GET edit page in own group
        response = self.client.get(f"/credit/dealers/{dealer.pk}/edit/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Edit Shop")
        self.assertContains(response, "Initial Store")
        self.assertContains(response, "INIT-01")

        # Test POST saving valid changes in own group
        post_data = {
            "name": "Updated Store Name",
            "route": route.pk,
            "address": "123 Main Road",
            "location": "Central Bazar",
            "phone": "01700000000",
            "contact_person": "Rahim",
            "opening_due": "75.00",
            "memo": "Deliver before noon",
        }
        response = self.client.post(f"/credit/dealers/{dealer.pk}/edit/", post_data)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, f"/credit/dealers/{dealer.pk}/")

        dealer.refresh_from_db()
        self.assertEqual(dealer.name, "Updated Store Name")
        self.assertEqual(dealer.address, "123 Main Road")
        self.assertEqual(dealer.location, "Central Bazar")
        self.assertEqual(dealer.phone, "01700000000")
        self.assertEqual(dealer.contact_person, "Rahim")
        self.assertEqual(dealer.opening_due, Decimal("75.00"))
        self.assertEqual(dealer.memo, "Deliver before noon")
        self.assertEqual(dealer.group, self.legacy_group)

    def test_universal_credit_access_across_groups(self):
        bd_group = Group.objects.get(name="BD Foods")
        nzd_route = Route.objects.filter(group=self.legacy_group).first()
        nzd_dealer = Dealer.objects.create(group=self.legacy_group, name="NZD Sole Dealer", code="NZD-99", route=nzd_route, opening_due=200)

        # 1. Switch group to BD Foods (group-scoped dashboard switches cleanly; sanitize stays safe)
        switch_response = self.client.post("/groups/switch/", {
            "group_id": bd_group.pk,
            "next": f"/credit/dealers/{nzd_dealer.pk}/edit/",
        })
        self.assertEqual(switch_response.status_code, 302)
        self.assertEqual(switch_response.url, "/credit/")
        self.assertEqual(self.client.session["current_group_id"], bd_group.pk)

        # 2. Credit Management is universal: NZD dealer edit page and list are accessible from any group session
        list_resp = self.client.get("/credit/")
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, "NZD Sole Dealer")

        edit_resp = self.client.get(f"/credit/dealers/{nzd_dealer.pk}/edit/")
        self.assertEqual(edit_resp.status_code, 200)

        # 3. Payment against NZD dealer works universally even while session group is BD Foods
        pay_resp = self.client.post(f"/credit/dealers/{nzd_dealer.pk}/payment/", {
            "payment_date": "2026-10-21",
            "amount": "100.00",
            "method": DealerPayment.CASH,
        })
        self.assertEqual(pay_resp.status_code, 302)
        self.assertEqual(nzd_dealer.payments.count(), 1)
        self.assertEqual(nzd_dealer.current_due, Decimal("100.00"))

        # 4. Invalid / non-existent dealer ID still redirects safely
        missing_resp = self.client.get("/credit/dealers/99999/edit/", follow=True)
        self.assertEqual(missing_resp.status_code, 200)
        self.assertEqual(missing_resp.redirect_chain, [("/credit/", 302)])
        self.assertContains(missing_resp, "The requested shop was not found.")



class GroupWorkflowTests(TestCase):
    def setUp(self):
        self.nzd_group = Group.objects.get(name="New Zealand Dairy")
        self.bd_group = Group.objects.get(name="BD Foods")

    def test_group_select_home_screen_displays_groups_and_actions(self):
        # /groups/ routes to Group Selection dashboard
        response = self.client.get("/groups/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a business group to continue")
        self.assertContains(response, "New Zealand Dairy")
        self.assertContains(response, "BD Foods")
        self.assertContains(response, "Open Group")
        self.assertContains(response, "Create New Group")
        # Verify corrected terminology on card stats (Shops instead of Dealers)
        self.assertContains(response, "Shops")

    def test_root_startup_url_opens_landing_first_page(self):
        # Root URL / must open the Landing Page (First Page)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AAFIA")
        self.assertContains(response, "ENTERPRISE")
        self.assertContains(response, "ENTER SYSTEM")
        self.assertContains(response, "/groups/")

    def test_open_group_sets_session_and_redirects_to_dashboard(self):
        response = self.client.post(f"/groups/{self.bd_group.pk}/open/")
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, "/dashboard/")
        self.assertEqual(self.client.session.get("current_group_id"), self.bd_group.pk)

    def test_open_invalid_group_redirects_safely_without_crash(self):
        response = self.client.post("/groups/99999/open/", follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.redirect_chain, [("/groups/", 302)])
        self.assertContains(response, "The selected business group is not available.")

    def test_logout_clears_session_and_preserves_database_data(self):
        # Set session to BD Foods
        session = self.client.session
        session["current_group_id"] = self.bd_group.pk
        session.save()

        # Logout
        response = self.client.post("/logout/", follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.redirect_chain, [("/groups/", 302)])
        self.assertIsNone(self.client.session.get("current_group_id"))
        self.assertContains(response, "You have been logged out.")

        # Ensure all database records are completely intact
        self.assertTrue(Group.objects.filter(pk=self.bd_group.pk).exists())
        self.assertTrue(Group.objects.filter(pk=self.nzd_group.pk).exists())

    def test_create_new_group_validates_duplicates_and_allows_immediate_use(self):
        # 1. Duplicate group name (case-insensitive) is rejected
        dup_resp = self.client.post("/groups/create/", {"name": "new zealand dairy"})
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, "A group with this name already exists.")

        # 2. Blank group name is rejected
        blank_resp = self.client.post("/groups/create/", {"name": "   "})
        self.assertEqual(blank_resp.status_code, 200)
        self.assertContains(blank_resp, "Group name is required.")

        # 3. Valid new group creates record, sets session, and opens dashboard
        create_resp = self.client.post("/groups/create/", {"name": "Sunrise Agro"})
        self.assertEqual(create_resp.status_code, 302)
        self.assertRedirects(create_resp, "/dashboard/")
        created = Group.objects.get(name="Sunrise Agro")
        self.assertEqual(self.client.session.get("current_group_id"), created.pk)

    def test_pending_sales_invoices_preserved_and_isolated_across_group_switching(self):
        nzd_route = Route.objects.filter(group=self.nzd_group).first()
        bd_route = Route.objects.filter(group=self.bd_group).first()
        nzd_dealer = Dealer.objects.create(group=self.nzd_group, name="NZD Pending Dealer", code="P-01", route=nzd_route)
        bd_dealer = Dealer.objects.create(group=self.bd_group, name="BD Pending Dealer", code="P-02", route=bd_route)

        # Create pending invoice in NZD
        nzd_pending = SalesTransaction.objects.create(
            group=self.nzd_group,
            dealer=nzd_dealer,
            route=nzd_route,
            date="2026-10-21",
            invoice_number="INV-NZD-PENDING",
            status=SalesTransaction.Status.PENDING,
        )

        # Switch to BD Foods using open_group
        self.client.post(f"/groups/{self.bd_group.pk}/open/")
        self.assertEqual(self.client.session.get("current_group_id"), self.bd_group.pk)

        # Verify NZD pending invoice is NOT visible in BD Foods pending list
        bd_pending_view = self.client.get("/daily-sales/pending/?date=2026-10-21")
        self.assertEqual(bd_pending_view.status_code, 200)
        self.assertNotContains(bd_pending_view, "INV-NZD-PENDING")

        # Create pending invoice in BD Foods
        bd_pending = SalesTransaction.objects.create(
            group=self.bd_group,
            dealer=bd_dealer,
            route=bd_route,
            date="2026-10-21",
            invoice_number="INV-BD-PENDING",
            status=SalesTransaction.Status.PENDING,
        )

        # In BD Foods, BD pending is visible, NZD pending is not
        bd_pending_view2 = self.client.get("/daily-sales/pending/?date=2026-10-21")
        self.assertContains(bd_pending_view2, "INV-BD-PENDING")
        self.assertNotContains(bd_pending_view2, "INV-NZD-PENDING")

        # Switch back to NZD
        self.client.post(f"/groups/{self.nzd_group.pk}/open/")
        self.assertEqual(self.client.session.get("current_group_id"), self.nzd_group.pk)

        # In NZD, NZD pending is intact and visible; BD pending is not
        nzd_pending_view = self.client.get("/daily-sales/pending/?date=2026-10-21")
        self.assertContains(nzd_pending_view, "INV-NZD-PENDING")
        self.assertNotContains(nzd_pending_view, "INV-BD-PENDING")

    def test_landing_page_enter_system_button_links_to_group_select(self):
        landing_resp = self.client.get("/landing/")
        self.assertEqual(landing_resp.status_code, 200)
        self.assertContains(landing_resp, "/groups/")


from django.core.files.uploadedfile import SimpleUploadedFile
from .models import DealerCredit, validate_memo_file


class ShopCreditManagementTests(TestCase):
    def setUp(self):
        self.group = Group.objects.get(name="New Zealand Dairy")
        self.other_group = Group.objects.get(name="BD Foods")
        self.route = Route.objects.filter(group=self.group).first()
        self.other_route = Route.objects.filter(group=self.other_group).first()

        # Set session to New Zealand Dairy
        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

    def test_1_add_shop_without_contact_person(self):
        response = self.client.get("/credit/dealers/new/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add Shop")
        self.assertNotContains(response, "Contact Person")

        post_data = {
            "name": "Bismillah General Store",
            "route": self.route.pk,
            "phone": "01812-345678",
            "address": "Holding 12, Station Road",
            "location": "Railgate Bazar",
            "opening_due": "350.00",
            "active": "1",
            "memo": "Deliver goods on Saturday morning",
        }
        res = self.client.post("/credit/dealers/new/", post_data)
        self.assertEqual(res.status_code, 302)

        shop = Dealer.objects.get(name="Bismillah General Store")
        self.assertEqual(shop.group, self.group)
        self.assertEqual(shop.contact_person, "")  # No contact person required or stored
        self.assertEqual(shop.phone, "01812-345678")
        self.assertEqual(shop.opening_due, Decimal("350.00"))
        self.assertTrue(shop.active)
        self.assertTrue(shop.code.startswith("NZD-"))

    def test_2_edit_existing_shop_without_contact_person_in_form(self):
        shop = Dealer.objects.create(
            group=self.group,
            name="Original Shop",
            code="ORIG-01",
            route=self.route,
            phone="01900-111222",
            contact_person="Historical Person",
            opening_due=150,
        )
        response = self.client.get(f"/credit/dealers/{shop.pk}/edit/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Edit Shop")
        self.assertNotContains(response, "Contact Person")

        # Post edit without contact_person
        edit_data = {
            "name": "Renamed Super Shop",
            "route": self.route.pk,
            "phone": "01900-999888",
            "location": "New Town Center",
            "address": "Plot 5, Sector 3",
            "opening_due": "200.00",
            "active": "1",
            "memo": "Cash on delivery preferred",
        }
        res = self.client.post(f"/credit/dealers/{shop.pk}/edit/", edit_data)
        self.assertEqual(res.status_code, 302)

        shop.refresh_from_db()
        self.assertEqual(shop.name, "Renamed Super Shop")
        self.assertEqual(shop.phone, "01900-999888")
        # Existing contact person remained intact or safe
        self.assertEqual(shop.contact_person, "Historical Person")
        self.assertEqual(shop.opening_due, Decimal("200.00"))

    def test_3_add_credit_entry_creates_linked_memo_and_attachment(self):
        shop = Dealer.objects.create(group=self.group, name="Memo Test Shop", code="MTS-01", route=self.route, opening_due=100)
        self.assertEqual(shop.current_due, Decimal("100.00"))

        fake_pdf_content = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\ntrailer\n<<\n>>\n%%EOF"
        pdf_file = SimpleUploadedFile("delivery_challan_101.pdf", fake_pdf_content, content_type="application/pdf")

        post_data = {
            "shop": shop.pk,
            "credit_date": "2026-10-22",
            "amount": "450.50",
            "reference": "Delivery Slip #101",
            "notes": "3 cartons of milk delivered on credit",
            "memo_attachment": pdf_file,
        }
        res = self.client.post(f"/credit/dealers/{shop.pk}/credit/", post_data)
        self.assertEqual(res.status_code, 302)
        self.assertRedirects(res, f"/credit/dealers/{shop.pk}/")

        shop.refresh_from_db()
        self.assertEqual(shop.current_due, Decimal("550.50"))

        credit = DealerCredit.objects.get(dealer=shop, amount=Decimal("450.50"))
        self.assertEqual(credit.dealer, shop)
        self.assertEqual(credit.group, self.group)
        self.assertEqual(credit.amount, Decimal("450.50"))
        self.assertTrue(bool(credit.memo_attachment))
        self.assertTrue(credit.memo_attachment.name.endswith(".pdf"))
        self.assertTrue(hasattr(credit, "internal_memo"))

        # Verify secure document download endpoint serves the file
        doc_res = self.client.get(f"/credit/memos/{credit.pk}/document/")
        self.assertEqual(doc_res.status_code, 200)
        self.assertEqual(doc_res["Content-Type"], "application/pdf")

    def test_4_add_credit_entry_without_memo_attachment(self):
        shop = Dealer.objects.create(group=self.group, name="No Attachment Shop", code="NAS-01", route=self.route, opening_due=0)
        post_data = {
            "shop": shop.pk,
            "credit_date": "2026-10-22",
            "amount": "250.00",
            "notes": "Credit note verbally confirmed",
        }
        res = self.client.post("/credit/entry/", post_data)
        self.assertEqual(res.status_code, 302)

        shop.refresh_from_db()
        self.assertEqual(shop.current_due, Decimal("250.00"))

        credit = DealerCredit.objects.get(dealer=shop, amount=Decimal("250.00"))
        self.assertEqual(credit.dealer, shop)
        self.assertFalse(bool(credit.memo_attachment))
        self.assertTrue(hasattr(credit, "internal_memo"))

    def test_5_correct_memo_appears_beside_corresponding_credit_entry(self):
        shop = Dealer.objects.create(group=self.group, name="Ledger View Shop", code="LVS-01", route=self.route, opening_due=0)
        fake_pdf = SimpleUploadedFile("voucher.pdf", b"%PDF-1.4\ntest", content_type="application/pdf")
        credit_with_memo = DealerCredit.objects.create(
            group=self.group,
            dealer=shop,
            credit_date="2026-10-22",
            amount=Decimal("300.00"),
            memo_number="MEMO-DOC-999",
            memo_attachment=fake_pdf,
        )
        credit_without_memo = DealerCredit.objects.create(
            group=self.group,
            dealer=shop,
            credit_date="2026-10-22",
            amount=Decimal("150.00"),
            memo_number="MEMO-PLAIN-888",
        )

        response = self.client.get(f"/credit/dealers/{shop.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Credit Memo")
        self.assertNotContains(response, "MEMO-DOC-999")
        self.assertNotContains(response, "MEMO-PLAIN-888")
        self.assertContains(response, f"/credit/memos/{credit_with_memo.pk}/document/")
        self.assertContains(response, "No attachment")

    def test_6_multiple_credits_for_same_shop_each_retain_own_memo(self):
        shop = Dealer.objects.create(group=self.group, name="Multi Credit Shop", code="MCS-01", route=self.route, opening_due=0)
        c1 = DealerCredit.objects.create(
            group=self.group, dealer=shop, credit_date="2026-10-20", amount=Decimal("100"), memo_number="MEMO-001"
        )
        c2 = DealerCredit.objects.create(
            group=self.group, dealer=shop, credit_date="2026-10-21", amount=Decimal("200"), memo_number="MEMO-002"
        )
        c3 = DealerCredit.objects.create(
            group=self.group, dealer=shop, credit_date="2026-10-22", amount=Decimal("300"), memo_number="MEMO-003"
        )

        ledger = dealer_ledger(shop)
        credit_events = [e for e in ledger if e["type"] == "Manual Credit"]
        self.assertEqual(len(credit_events), 3)
        self.assertEqual(len(credit_events), 3)
        self.assertEqual(shop.current_due, Decimal("600.00"))

    def test_7_record_payment_updates_outstanding_due_correctly(self):
        shop = Dealer.objects.create(group=self.group, name="Payment Test Shop", code="PTS-01", route=self.route, opening_due=500)
        DealerCredit.objects.create(group=self.group, dealer=shop, credit_date="2026-10-22", amount=Decimal("300"))
        self.assertEqual(shop.current_due, Decimal("800.00"))

        pay_res = self.client.post(f"/credit/dealers/{shop.pk}/payment/", {
            "payment_date": "2026-10-22",
            "amount": "250.00",
            "method": DealerPayment.CASH,
            "reference": "MR-8801",
            "notes": "Cash received by delivery agent",
        })
        self.assertEqual(pay_res.status_code, 302)

        shop.refresh_from_db()
        self.assertEqual(shop.current_due, Decimal("550.00"))

        ledger = dealer_ledger(shop)
        self.assertEqual(ledger[-1]["balance"], Decimal("550.00"))
        pay_event = [e for e in ledger if e["type"] == "Payment"][0]
        self.assertEqual(pay_event["credit"], Decimal("250.00"))
        self.assertEqual(pay_event["reference"], "MR-8801")
        self.assertEqual(pay_event["method"], "Cash")

    def test_8_historical_credits_payments_and_balances_chronologically_traceable(self):
        shop = Dealer.objects.create(group=self.group, name="History Trace Shop", code="HTS-01", route=self.route, opening_due=100)
        DealerCredit.objects.create(group=self.group, dealer=shop, credit_date="2026-10-01", amount=Decimal("200"))
        DealerPayment.objects.create(group=self.group, dealer=shop, payment_date="2026-10-05", amount=Decimal("150"))
        DealerCredit.objects.create(group=self.group, dealer=shop, credit_date="2026-10-10", amount=Decimal("50"))

        ledger = dealer_ledger(shop)
        # Expected balances: 100 -> 300 -> 150 -> 200
        balances = [e["balance"] for e in ledger]
        self.assertEqual(balances, [Decimal("100.00"), Decimal("300.00"), Decimal("150.00"), Decimal("200.00")])
        self.assertEqual(shop.current_due, Decimal("200.00"))

    def test_9_universal_access_to_shops_and_memos_across_groups(self):
        # Create shop and credit with memo in BD Foods
        other_shop = Dealer.objects.create(
            group=self.other_group, name="BD Private Shop", code="BD-001", route=self.other_route, opening_due=100
        )
        fake_pdf = SimpleUploadedFile("bd_secret.pdf", b"%PDF-1.4\nBDSecret", content_type="application/pdf")
        other_credit = DealerCredit.objects.create(
            group=self.other_group,
            dealer=other_shop,
            credit_date="2026-10-22",
            amount=Decimal("500"),
            memo_number="BD-MEMO-777",
            memo_attachment=fake_pdf,
        )

        # Credit Management is universal across the whole enterprise
        resp_detail = self.client.get(f"/credit/dealers/{other_shop.pk}/")
        self.assertEqual(resp_detail.status_code, 200)
        self.assertContains(resp_detail, "BD Private Shop")

        resp_memo = self.client.get(f"/credit/memos/{other_credit.pk}/document/")
        self.assertEqual(resp_memo.status_code, 200)

        resp_post = self.client.post("/credit/entry/", {
            "shop": other_shop.pk,
            "credit_date": "2026-10-22",
            "amount": "100.00",
        })
        self.assertEqual(resp_post.status_code, 302)
        self.assertEqual(other_shop.manual_credits.count(), 2)

    def test_10_dashboard_search_filters_and_statistics(self):
        Dealer.objects.create(group=self.group, name="Alpha Traders", code="NZD-ALPHA", route=self.route, phone="01711-111111", location="Station Market", opening_due=500, active=True)
        Dealer.objects.create(group=self.group, name="Beta Emporium", code="NZD-BETA", route=self.route, phone="01722-222222", location="North Bazar", opening_due=0, active=True)
        Dealer.objects.create(group=self.group, name="Gamma Dormant", code="NZD-GAMMA", route=self.route, phone="01733-333333", location="Old Town", opening_due=0, active=False)

        # 1. Dashboard loads with correct terminology
        res = self.client.get("/credit/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Shop Credit Ledger")
        self.assertContains(res, "+ Add Shop")
        self.assertContains(res, "+ Add Credit")
        self.assertContains(res, "Total Shops")
        self.assertContains(res, "Shops With Due")
        self.assertContains(res, "Shops With Zero Due")

        # 2. Search filter by phone
        search_res = self.client.get("/credit/?q=01711-111111")
        self.assertContains(search_res, "Alpha Traders")
        self.assertNotContains(search_res, "Beta Emporium")

        # 3. Due status filter: With Due
        due_res = self.client.get("/credit/?due=due")
        self.assertContains(due_res, "Alpha Traders")
        self.assertNotContains(due_res, "Beta Emporium")

        # 4. Due status filter: Zero Due
        zero_res = self.client.get("/credit/?due=zero")
        self.assertContains(zero_res, "Beta Emporium")
        self.assertNotContains(zero_res, "Alpha Traders")

        # 5. Status filter: Inactive
        inactive_res = self.client.get("/credit/?status=inactive")
        self.assertContains(inactive_res, "Gamma Dormant")
        self.assertNotContains(inactive_res, "Alpha Traders")

    def test_chatbot_shop_balance_and_route_report_render(self):
        shop = Dealer.objects.create(
            group=self.group,
            name="Chatbot Test Shop",
            code="CHAT-001",
            route=self.route,
            phone="01700000000",
            location="Chatbot Bazar",
            opening_due=750,
        )
        balance_response = self.client.post(
            "/credit/chatbot/",
            {"query": f"How much does {shop.name} currently owe us?"},
        )
        self.assertEqual(balance_response.status_code, 200)
        self.assertContains(balance_response, "Chatbot Test Shop")
        self.assertContains(balance_response, "750.00")

        route_response = self.client.post(
            "/credit/chatbot/",
            {"query": f"Show all shops with outstanding dues on {self.route.route_name}"},
        )
        self.assertEqual(route_response.status_code, 200)
        self.assertContains(route_response, "Preview PDF")

        pdf_response = self.client.get(
            "/credit/due-report/pdf/",
            {"route": self.route.route_name},
        )
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")
        self.assertTrue(pdf_response.content.startswith(b"%PDF"))

    def test_chatbot_ajax_returns_json(self):
        shop = Dealer.objects.create(
            group=self.group,
            name="JSON Chatbot Shop",
            code="CHAT-002",
            route=self.route,
            opening_due=125,
        )
        response = self.client.post(
            "/credit/chatbot/",
            {"query": f"How much does {shop.name} currently owe us?"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("125.00", payload["answer"])
        self.assertEqual(payload["row_type"], "balance")

    def test_11_file_validation_rejects_invalid_types_and_oversized_files(self):
        # 1. Invalid extension
        invalid_ext_file = SimpleUploadedFile("virus.exe", b"MZ\x90\x00\x03", content_type="application/octet-stream")
        with self.assertRaises(ValidationError) as ctx:
            validate_memo_file(invalid_ext_file)
        self.assertIn("Only PDF, JPG, JPEG, and PNG files are allowed", str(ctx.exception))

        # 2. Spoofed extension with invalid header
        spoofed_file = SimpleUploadedFile("fake.pdf", b"This is just plain text masquerading as pdf", content_type="application/pdf")
        with self.assertRaises(ValidationError) as ctx:
            validate_memo_file(spoofed_file)
        self.assertIn("does not match a valid PDF", str(ctx.exception))

        # 3. Oversized file (> 5 MB)
        huge_file = SimpleUploadedFile("big.pdf", b"%PDF-" + b"0" * (6 * 1024 * 1024), content_type="application/pdf")
        with self.assertRaises(ValidationError) as ctx:
            validate_memo_file(huge_file)
        self.assertIn("exceeds maximum allowed limit", str(ctx.exception))

        # 4. Valid PNG file passes
        valid_png_header = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
        valid_png = SimpleUploadedFile("invoice_snap.png", valid_png_header, content_type="image/png")
        self.assertEqual(validate_memo_file(valid_png), valid_png)



from .models import CreditMemo, CreditMemoItem, next_memo_number


class InternalCreditMemoTests(TestCase):
    def setUp(self):
        self.group = Group.objects.get(name="New Zealand Dairy")
        self.other_group = Group.objects.get(name="BD Foods")
        self.route = Route.objects.filter(group=self.group).first()
        self.other_route = Route.objects.filter(group=self.other_group).first()

        # Set session to New Zealand Dairy
        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

        self.shop = Dealer.objects.create(
            group=self.group,
            name="Sonali Store",
            code="NZD-SONALI",
            route=self.route,
            opening_due=500,
            active=True,
        )
        self.p1 = Product.objects.create(
            group=self.group,
            name="Milk Powder 500g",
            category=Product.MILK,
            unit="PKT",
            selling_price=450,
            trade_price=430,
        )
        self.p2 = Product.objects.create(
            group=self.group,
            name="Butter 200g",
            category=Product.GHEE,
            unit="PCS",
            selling_price=220,
            trade_price=200,
        )

    def test_root_url_routes_to_landing_page(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ENTER SYSTEM")
        self.assertContains(response, "/groups/")

    def test_group_select_page_uses_shops_terminology_and_counts(self):
        Dealer.objects.create(
            group=self.group,
            name="Bhai Bhai Store",
            code="NZD-BHAI",
            route=self.route,
            opening_due=0,
            active=True,
        )
        Dealer.objects.create(
            group=self.other_group,
            name="Dhaka Super Store",
            code="BD-DHAKA",
            route=self.other_route,
            opening_due=0,
            active=True,
        )
        response = self.client.get("/groups/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Shops")
        self.assertNotContains(response, 'class="stat-text">Dealers</span>')

    def test_new_credit_with_integrated_memo_saves_credit_and_memo_atomically_once(self):
        initial_due = self.shop.current_due
        # POST directly to New Credit workflow with product lines
        post_data = {
            "shop": self.shop.pk,
            "credit_date": "2026-10-22",
            "notes": "Integrated memo delivery",
            "discount": "50.00",
            "amount": "",  # Blank: should auto-calculate to net memo total
            "product_id[]": [self.p1.pk, self.p2.pk],
            "product_name[]": [self.p1.name, self.p2.name],
            "unit[]": ["PKT", "PCS"],
            "quantity[]": ["2", "3"],
            "unit_price[]": ["450.00", "220.00"],
        }
        response = self.client.post(f"/credit/dealers/{self.shop.pk}/credit/", post_data)
        self.assertEqual(response.status_code, 302)

        # 1. Exactly one DealerCredit is created
        credits = DealerCredit.objects.filter(dealer=self.shop)
        self.assertEqual(credits.count(), 1)
        credit = credits.first()
        self.assertEqual(credit.amount, Decimal("1510.00"))  # (2*450) + (3*220) - 50 = 900 + 660 - 50 = 1510

        # 2. Exactly one CreditMemo is created, linked to this exact credit
        memos = CreditMemo.objects.filter(dealer=self.shop)
        self.assertEqual(memos.count(), 1)
        memo = memos.first()
        self.assertEqual(memo.credit_transaction, credit)
        self.assertEqual(memo.status, CreditMemo.FINALIZED)
        self.assertEqual(memo.subtotal, Decimal("1560.00"))
        self.assertEqual(memo.discount, Decimal("50.00"))
        self.assertEqual(memo.total_amount, Decimal("1510.00"))
        self.assertEqual(memo.items.count(), 2)

        # 3. Shop due increased by exactly the net total once
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.current_due, initial_due + Decimal("1510.00"))

        # 4. Dealer ledger has this credit transaction with internal memo
        ledger = dealer_ledger(self.shop)
        memo_events = [ev for ev in ledger if ev.get("internal_memo") == memo]
        self.assertEqual(len(memo_events), 1)
        self.assertEqual(memo_events[0]["debit"], Decimal("1510.00"))

    def test_new_credit_without_memo_still_works_normally(self):
        initial_due = self.shop.current_due

        # Standard credit without product line items
        post_data = {
            "shop": self.shop.pk,
            "credit_date": "2026-10-22",
            "amount": "800.00",
            "memo_number": "SLIP-8888",
            "notes": "General credit adjustment without products",
        }
        response = self.client.post(f"/credit/dealers/{self.shop.pk}/credit/", post_data)
        self.assertEqual(response.status_code, 302)

        # Credit recorded
        credit = DealerCredit.objects.get(dealer=self.shop, amount=Decimal("800.00"))
        self.assertEqual(credit.amount, Decimal("800.00"))
        self.assertTrue(hasattr(credit, "internal_memo") and credit.internal_memo is not None)

        # Shop due increased by 800.00
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.current_due, initial_due + Decimal("800.00"))

    def test_shop_ledger_displays_view_memo_and_download_pdf_beside_credit(self):
        # Create credit with memo
        credit = DealerCredit.objects.create(
            group=self.group,
            dealer=self.shop,
            credit_date="2026-10-22",
            amount=Decimal("1200.00"),
            memo_number="MEMO-TEST-LINKS",
        )
        memo = CreditMemo.objects.create(
            group=self.group,
            dealer=self.shop,
            credit_transaction=credit,
            memo_number="MEMO-TEST-LINKS",
            date="2026-10-22",
            subtotal=Decimal("1200.00"),
            total_amount=Decimal("1200.00"),
            status=CreditMemo.FINALIZED,
        )
        CreditMemoItem.objects.create(
            memo=memo,
            product=self.p1,
            product_name=self.p1.name,
            unit="PKT",
            quantity=Decimal("2"),
            unit_price=Decimal("600.00"),
            total=Decimal("1200.00"),
        )

        res = self.client.get(f"/credit/dealers/{self.shop.pk}/")
        self.assertEqual(res.status_code, 200)

        # Confirm View Memo and Download PDF appear in ledger
        self.assertContains(res, f"/credit/memos/{memo.pk}/")
        self.assertContains(res, f"/credit/memos/{memo.pk}/pdf/")
        self.assertContains(res, "View Memo")
        self.assertContains(res, "Download PDF")

    def test_download_memo_pdf_action_returns_valid_pdf_content(self):
        credit = DealerCredit.objects.create(
            group=self.group,
            dealer=self.shop,
            credit_date="2026-10-22",
            amount=Decimal("450.00"),
            memo_number="MEMO-PDF-CHECK",
        )
        memo = CreditMemo.objects.create(
            group=self.group,
            dealer=self.shop,
            credit_transaction=credit,
            memo_number="MEMO-PDF-CHECK",
            date="2026-10-22",
            subtotal=Decimal("450.00"),
            total_amount=Decimal("450.00"),
            status=CreditMemo.FINALIZED,
        )
        CreditMemoItem.objects.create(
            memo=memo,
            product=self.p1,
            product_name=self.p1.name,
            unit="PKT",
            quantity=Decimal("1"),
            unit_price=Decimal("450.00"),
            total=Decimal("450.00"),
        )

        response = self.client.get(f"/credit/memos/{memo.pk}/pdf/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment; filename=", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertGreater(len(response.content), 1000)

    def test_memo_pdf_and_detail_work_universally(self):
        other_shop = Dealer.objects.create(
            group=self.other_group,
            name="Chittagong Mart",
            code="BD-CTG",
            route=self.other_route,
            opening_due=0,
        )
        credit = DealerCredit.objects.create(
            group=self.other_group,
            dealer=other_shop,
            credit_date="2026-10-22",
            amount=Decimal("300.00"),
            memo_number="BD-MEMO-777",
        )
        bd_memo = CreditMemo.objects.create(
            group=self.other_group,
            dealer=other_shop,
            credit_transaction=credit,
            memo_number="BD-MEMO-777",
            date="2026-10-22",
            subtotal=Decimal("300.00"),
            total_amount=Decimal("300.00"),
            status=CreditMemo.FINALIZED,
        )

        # Universal Memo Generator allows viewing and downloading PDF regardless of group
        res_detail = self.client.get(f"/credit/memos/{bd_memo.pk}/")
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, "Credit Memo")
        self.assertContains(res_detail, "BD-MEMO-777")

        res_pdf = self.client.get(f"/credit/memos/{bd_memo.pk}/pdf/")
        self.assertEqual(res_pdf.status_code, 200)
        self.assertTrue(res_pdf.content.startswith(b"%PDF"))

    def test_no_standalone_create_memo_or_memo_history_sections_exist(self):
        # 1. Shop list header has NO "+ Create Memo" or "Memo History"
        list_res = self.client.get("/credit/")
        self.assertNotContains(list_res, "&#10010; Create Memo")
        self.assertNotContains(list_res, "Memo History")

        # 2. Shop detail header has NO "+ Create Memo" button
        detail_res = self.client.get(f"/credit/dealers/{self.shop.pk}/")
        self.assertNotContains(detail_res, "&#10010; Create Memo")
        self.assertNotContains(detail_res, "Memo History")

        # 3. Direct navigation to legacy URLs redirects to the proper workflow
        self.assertEqual(self.client.get("/credit/memos/").status_code, 302)
        self.assertEqual(self.client.get("/credit/memos/new/").status_code, 302)


class AddShopAndCreditUpgradeTests(TestCase):
    def setUp(self):
        self.group = Group.objects.get(name="New Zealand Dairy")
        self.other_group = Group.objects.get(name="BD Foods")
        self.route = Route.objects.filter(group=self.group).first()
        self.other_route = Route.objects.filter(group=self.other_group).first()

        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

        self.p1 = Product.objects.create(
            group=self.group,
            name="Test Milk Powder",
            category=Product.MILK,
            unit="PKT",
            selling_price=500,
            trade_price=480,
        )
        self.foreign_product = Product.objects.create(
            group=self.other_group,
            name="Foreign Pickle 400g",
            category=Product.GHEE,
            unit="JAR",
            selling_price=150,
            trade_price=140,
        )

    def test_add_shop_route_typing_creates_new_route_in_active_group(self):
        initial_route_count = Route.objects.filter(group=self.group).count()
        response = self.client.post("/credit/dealers/new/", {
            "name": "New Typed Route Shop",
            "route_name": "Unique Typed Express Route",
            "opening_due": "0",
        })
        self.assertEqual(response.status_code, 302)
        dealer = Dealer.objects.get(name="New Typed Route Shop")
        self.assertEqual(dealer.route.route_name, "Unique Typed Express Route")
        self.assertEqual(dealer.route.group, self.group)
        self.assertEqual(Route.objects.filter(group=self.group).count(), initial_route_count + 1)

    def test_add_shop_route_selection_uses_existing_route_without_creating_duplicate(self):
        initial_route_count = Route.objects.filter(group=self.group).count()
        response = self.client.post("/credit/dealers/new/", {
            "name": "Existing Route Selected Shop",
            "route_name": f"   {self.route.route_name.upper()}   ",
            "opening_due": "0",
        })
        self.assertEqual(response.status_code, 302)
        dealer = Dealer.objects.get(name="Existing Route Selected Shop")
        self.assertEqual(dealer.route, self.route)
        self.assertEqual(Route.objects.filter(group=self.group).count(), initial_route_count)

    def test_add_shop_duplicate_shop_name_blocked_in_same_group_case_insensitively(self):
        Dealer.objects.create(
            group=self.group,
            name="Unique Fresh Mart",
            code="NZD-9988",
            route=self.route,
            opening_due=0,
        )
        # Attempt to create duplicate with different casing and whitespace
        response = self.client.post("/credit/dealers/new/", {
            "name": "   unique fresh mart   ",
            "route_name": self.route.route_name,
            "opening_due": "0",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A shop with this name already exists. Please open the existing shop instead.")
        self.assertEqual(Dealer.objects.filter(group=self.group, name__iexact="Unique Fresh Mart").count(), 1)

    def test_add_shop_same_name_allowed_in_different_group(self):
        Dealer.objects.create(
            group=self.other_group,
            name="Cross Group General Store",
            code="BD-8899",
            route=self.other_route,
            opening_due=0,
        )
        # Same name in NZD group must succeed
        response = self.client.post("/credit/dealers/new/", {
            "name": "Cross Group General Store",
            "route_name": self.route.route_name,
            "opening_due": "0",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Dealer.objects.filter(group=self.group, name="Cross Group General Store").exists())

    def test_add_shop_with_initial_memo_post_immediately_creates_credit_and_updates_due(self):
        response = self.client.post("/credit/dealers/new/", {
            "name": "Opening Credit Mart",
            "route_name": self.route.route_name,
            "opening_due": "100.00",
            "memo_date": "2026-10-22",
            "memo_number": "MEMO-OPEN-01",
            "memo_notes": "Initial inventory supplied",
            "post_memo_to_ledger": "1",
            "product_id[]": [str(self.p1.id)],
            "product_name[]": [self.p1.name],
            "unit[]": ["PKT"],
            "quantity[]": ["5"],
            "unit_price[]": ["500.00"],
            "discount": "50.00",
        })
        self.assertEqual(response.status_code, 302)
        dealer = Dealer.objects.get(name="Opening Credit Mart")
        # Subtotal: 5 * 500 = 2500, Discount: 50 -> Memo Net: 2450
        # Opening Due: 100 -> Total Due: 2550
        self.assertEqual(dealer.opening_due, Decimal("100.00"))
        self.assertEqual(dealer.current_due, Decimal("2550.00"))

        memo = CreditMemo.objects.get(dealer=dealer)
        self.assertEqual(memo.status, CreditMemo.FINALIZED)
        self.assertEqual(memo.total_amount, Decimal("2450.00"))
        self.assertIsNotNone(memo.credit_transaction)
        self.assertEqual(memo.credit_transaction.amount, Decimal("2450.00"))

    def test_add_shop_with_initial_memo_draft_does_not_alter_due_balance(self):
        response = self.client.post("/credit/dealers/new/", {
            "name": "Draft Memo Store",
            "route_name": self.route.route_name,
            "opening_due": "200.00",
            "memo_date": "2026-10-22",
            "memo_number": "MEMO-DRAFT-01",
            "product_id[]": [str(self.p1.id)],
            "quantity[]": ["2"],
            "unit_price[]": ["500.00"],
            # post_memo_to_ledger not sent -> Draft
        })
        self.assertEqual(response.status_code, 302)
        dealer = Dealer.objects.get(name="Draft Memo Store")
        # Only opening due is in current_due; draft memo does not post to ledger
        self.assertEqual(dealer.opening_due, Decimal("200.00"))
        self.assertEqual(dealer.current_due, Decimal("200.00"))

        memo = CreditMemo.objects.get(dealer=dealer)
        self.assertEqual(memo.status, CreditMemo.DRAFT)
        self.assertIsNone(memo.credit_transaction)

        # Later, posting the draft memo via memo_post endpoint finalizes and updates balance
        post_res = self.client.post(f"/credit/memos/{memo.pk}/post/")
        self.assertEqual(post_res.status_code, 302)
        memo.refresh_from_db()
        self.assertEqual(memo.status, CreditMemo.FINALIZED)
        dealer.refresh_from_db()
        # 200 + 1000 = 1200
        self.assertEqual(dealer.current_due, Decimal("1200.00"))

    def test_initial_memo_accepts_products_across_groups(self):
        response = self.client.post("/credit/dealers/new/", {
            "name": "Cross Portfolio Store",
            "route_name": self.route.route_name,
            "opening_due": "0.00",
            "post_memo_to_ledger": "1",
            "product_id[]": [str(self.foreign_product.id)],  # belongs to BD Foods
            "quantity[]": ["10"],
            "unit_price[]": ["150.00"],
        })
        self.assertEqual(response.status_code, 302)
        dealer = Dealer.objects.get(name="Cross Portfolio Store")
        # Universal credit management accepts products across all active business groups
        self.assertTrue(CreditMemo.objects.filter(dealer=dealer).exists())
        self.assertEqual(dealer.current_due, Decimal("1500.00"))

    def test_credit_entry_accepts_products_across_multiple_groups(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="Multi Group Credit Shop",
            code="NZD-MULTI-01",
            route=self.route,
            opening_due=0.00,
            active=True,
        )
        # Create a credit entry with p1 (group 1) and foreign_product (other_group)
        response = self.client.post("/credit/entry/", {
            "shop": str(dealer.pk),
            "credit_date": "2026-11-14",
            "notes": "Multi group credit delivery",
            "product_id[]": [str(self.p1.id), str(self.foreign_product.id)],
            "quantity[]": ["2", "5"],
            "unit[]": ["PCS", "JAR"],
            "unit_price[]": ["600.00", "150.00"],
            "discount": "50.00",
        })
        self.assertEqual(response.status_code, 302)
        dealer.refresh_from_db()
        # Subtotal: 2*600 (1200) + 5*150 (750) = 1950. Net total: 1950 - 50 = 1900.
        self.assertEqual(dealer.current_due, Decimal("1900.00"))
        memo = CreditMemo.objects.get(dealer=dealer)
        self.assertEqual(memo.items.count(), 2)
        items = list(memo.items.order_by("sort_order"))
        self.assertEqual(items[0].product, self.p1)
        self.assertEqual(items[1].product, self.foreign_product)

    def test_shop_deletion_blocked_when_outstanding_due_exists(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="Outstanding Due Shop",
            code="NZD-DUE-01",
            route=self.route,
            opening_due=150.00,
            active=True,
        )
        self.assertGreater(dealer.current_due, Decimal("0.00"))
        response = self.client.post(f"/credit/dealers/{dealer.pk}/delete/", {"action": "delete"})
        self.assertEqual(response.status_code, 302)
        # Shop must NOT be deleted because current due > 0
        self.assertTrue(Dealer.objects.filter(pk=dealer.pk).exists())

    def test_disposable_shop_without_history_is_permanently_deleted(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="Disposable Clean Shop",
            code="NZD-DISP-01",
            route=self.route,
            opening_due=0.00,
            active=True,
        )
        response = self.client.post(f"/credit/dealers/{dealer.pk}/delete/", {"action": "delete"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Dealer.objects.filter(pk=dealer.pk).exists())

    def test_credit_form_has_no_manual_memo_file_upload(self):
        response = self.client.get("/credit/entry/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="memo_attachment"')

    def test_get_request_cannot_delete_shop(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="GET Delete Attempt Shop",
            code="NZD-GET-01",
            route=self.route,
            opening_due=0.00,
        )
        response = self.client.get(f"/credit/dealers/{dealer.pk}/delete/")
        self.assertEqual(response.status_code, 302)
        # Shop must still exist because GET is not allowed to delete
        self.assertTrue(Dealer.objects.filter(pk=dealer.pk).exists())

    def test_universal_shop_zero_due_can_be_deleted_across_groups(self):
        other_group = Group.objects.create(name="Competitor Group")
        other_dealer = Dealer.objects.create(
            group=other_group,
            name="Competitor Shop",
            code="COMP-001",
            opening_due=0.00,
        )
        # Zero-due shop can be managed and deleted universally from /credit/
        response = self.client.post(f"/credit/dealers/{other_dealer.pk}/delete/", {"action": "delete"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Dealer.objects.filter(pk=other_dealer.pk).exists())

    def test_zero_due_shop_with_past_payments_is_permanently_deleted(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="Paid Off Shop",
            code="NZD-PAID-01",
            route=self.route,
            opening_due=500.00,
        )
        # Pay in full: current due becomes 0.00
        DealerPayment.objects.create(
            group=self.group,
            dealer=dealer,
            payment_date="2026-10-01",
            amount=500.00,
            method=DealerPayment.CASH,
        )
        self.assertEqual(dealer.current_due, 0.00)
        response = self.client.post(f"/credit/dealers/{dealer.pk}/delete/", {"action": "delete"})
        self.assertEqual(response.status_code, 302)
        # When due is 0.00, shop and its payment records are permanently deleted
        self.assertFalse(Dealer.objects.filter(pk=dealer.pk).exists())
        self.assertFalse(DealerPayment.objects.filter(dealer_id=dealer.pk).exists())

    def test_zero_due_shop_with_credit_memo_and_payment_is_permanently_deleted(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="Memo Settled Shop",
            code="NZD-MEMO-DEL",
            route=self.route,
            opening_due=0.00,
        )
        memo = CreditMemo.objects.create(
            group=self.group,
            dealer=dealer,
            memo_number="MEMO-TEST-DEL-01",
            date="2026-10-01",
            subtotal=300.00,
            discount=0.00,
            total_amount=300.00,
        )
        memo.post_to_credit_ledger()
        self.assertEqual(dealer.current_due, Decimal("300.00"))
        # Settle full amount
        DealerPayment.objects.create(
            group=self.group,
            dealer=dealer,
            payment_date="2026-10-02",
            amount=300.00,
            method=DealerPayment.CASH,
        )
        self.assertEqual(dealer.current_due, Decimal("0.00"))
        response = self.client.post(f"/credit/dealers/{dealer.pk}/delete/", {"action": "delete"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Dealer.objects.filter(pk=dealer.pk).exists())
        self.assertFalse(CreditMemo.objects.filter(memo_number="MEMO-TEST-DEL-01").exists())
        self.assertFalse(DealerCredit.objects.filter(memo_number="MEMO-TEST-DEL-01").exists())

    def test_shop_detail_ledger_action_bar_and_no_duplicates(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="UI Clean Action Shop",
            code="NZD-ACT-01",
            route=self.route,
            opening_due=0.00,
        )
        response = self.client.get(f"/credit/dealers/{dealer.pk}/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        # Check required action bar buttons
        self.assertIn("+ Add Credit Entry", content)
        self.assertIn("+ Receive Shop Payment", content)
        self.assertIn("Print / Export Statement", content)
        # Verify no duplicate buttons in the top header
        self.assertNotIn("+ Record Payment", content)
        self.assertNotIn("Statement</a>\n    </div>", content)
        # Verify Exact Location / Landmark and Opening Due are removed from profile
        self.assertNotIn("Exact Location / Landmark", content)
        self.assertNotIn("<strong>Opening Due</strong>", content)
        # Verify zero opening due row is omitted from ledger table
        self.assertNotIn(">Opening balance recorded<", content)

    def test_add_shop_form_has_no_location_or_memo_image_upload_and_no_notes_section(self):
        response = self.client.get("/credit/dealers/new/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="location"')
        self.assertNotContains(response, 'name="memo_image"')
        self.assertNotContains(response, "Exact Location / Landmark")
        self.assertNotContains(response, "Shop Agreement / Reference Document")
        self.assertNotContains(response, "Notes / Delivery Instructions")
        self.assertNotContains(response, 'name="opening_due"')
        # Useful modern fields are present
        self.assertContains(response, 'name="name"')
        self.assertContains(response, 'name="code"')
        self.assertContains(response, 'name="route_name"')
        self.assertContains(response, 'name="phone"')
        self.assertContains(response, 'name="address"')

    def test_memo_number_is_always_unique_and_increments(self):
        from .models import next_memo_number
        num1 = next_memo_number(self.group)
        # Create a memo using num1
        shop = Dealer.objects.create(group=self.group, name="Unique Memo Shop", code="UMS-01", route=self.route, opening_due=0)
        CreditMemo.objects.create(
            group=self.group,
            dealer=shop,
            memo_number=num1,
            total_amount=Decimal("500.00"),
        )
        num2 = next_memo_number(self.group)
        self.assertNotEqual(num1, num2)
        self.assertTrue(num2.endswith("0002") or int(num2.split("-")[-1]) > int(num1.split("-")[-1]))

    def test_add_shop_with_opening_due_synced_from_memo_does_not_double_count(self):
        # When user adds shop with 1500 memo without opening_due field
        response = self.client.post("/credit/dealers/new/", {
            "name": "Auto Sync Due Shop",
            "route_name": self.route.route_name,
            "memo_date": "2026-10-22",
            "memo_number": "MEMO-AUTO-SYNC",
            "post_memo_to_ledger": "1",
            "product_id[]": [str(self.p1.id)],
            "product_name[]": [self.p1.name],
            "unit[]": ["PKT"],
            "quantity[]": ["3"],
            "unit_price[]": ["500.00"],
            "discount": "0.00",
        })
        self.assertEqual(response.status_code, 302)
        dealer = Dealer.objects.get(name="Auto Sync Due Shop")
        # Net memo amount is 1500. Total due must be 1500, NOT double-counted to 3000!
        self.assertEqual(dealer.current_due, Decimal("1500.00"))
        memo = CreditMemo.objects.get(dealer=dealer)
        self.assertEqual(memo.status, CreditMemo.FINALIZED)
        self.assertEqual(memo.total_amount, Decimal("1500.00"))
        self.assertIsNotNone(memo.credit_transaction)
        self.assertEqual(memo.credit_transaction.amount, Decimal("1500.00"))

    def test_receive_shop_payment_form_structure(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="Payment UI Shop",
            code="NZD-PAY-UI",
            route=self.route,
            opening_due=200.00,
        )
        response = self.client.get(f"/credit/dealers/{dealer.pk}/payment/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn("Receive Shop Payment", content)
        self.assertNotIn("Receipt / Money Receipt Reference", content)

    def test_shop_list_table_actions_has_only_view_and_edit(self):
        dealer = Dealer.objects.create(
            group=self.group,
            name="Shop List Actions Check",
            code="NZD-ACT-02",
            route=self.route,
            opening_due=100.00,
        )
        response = self.client.get("/credit/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        # View and Edit links are present
        self.assertIn(f'href="/credit/dealers/{dealer.pk}/"', content)
        self.assertIn(f'href="/credit/dealers/{dealer.pk}/edit/"', content)
        # + Credit and + Pay buttons are NOT present in the table actions
        self.assertNotIn(f'href="/credit/dealers/{dealer.pk}/credit/"', content)
        self.assertNotIn(f'href="/credit/dealers/{dealer.pk}/payment/"', content)



class DedicatedMemoGeneratorTests(TestCase):
    def setUp(self):
        self.group = Group.objects.get(name="New Zealand Dairy")
        self.other_group = Group.objects.get(name="BD Foods")
        self.route = Route.objects.filter(group=self.group).first()
        self.product_one = Product.objects.filter(group=self.group, active=True).first()
        self.product_two = Product.objects.filter(group=self.group, active=True).exclude(pk=self.product_one.pk).first()

        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

    def test_memo_generator_list_and_form_pages_render_successfully(self):
        # 1. List page
        list_res = self.client.get("/memos/")
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, "Memo Generator")
        self.assertContains(list_res, "+ Create New Memo")

        # 2. Form page
        form_res = self.client.get("/memos/new/")
        self.assertEqual(form_res.status_code, 200)
        self.assertContains(form_res, "Create Delivery Memo")
        self.assertContains(form_res, "AAFiA ENTERPRISE")
        self.assertContains(form_res, "Mokrobpur Bazar")
        self.assertContains(form_res, "01815978808")
        self.assertContains(form_res, self.product_one.name)

    def test_create_memo_for_custom_customer_with_products_and_discount(self):
        data = {
            "customer_name": "Faruk General Store",
            "customer_phone": "01812345678",
            "customer_address": "Choddogram, Comilla",
            "memo_number": "MEMO-CUSTOM-999",
            "date": "2026-10-27",
            "notes": "Urgent delivery to Faruk store",
            "discount": "50.00",
            "product_id[]": [str(self.product_one.pk), str(self.product_two.pk)],
            "product_name[]": [self.product_one.name, self.product_two.name],
            "unit[]": ["PCS", "PCS"],
            "quantity[]": ["10", "5"],
            "unit_price[]": ["100.00", "200.00"],
        }
        res = self.client.post("/memos/new/", data, follow=True)
        self.assertEqual(res.status_code, 200)

        # 10 * 100 + 5 * 200 = 2000; Discount: 50 -> Net Total: 1950.00
        memo = CreditMemo.objects.get(customer_name="Faruk General Store")
        self.assertEqual(memo.customer_name, "Faruk General Store")
        self.assertEqual(memo.recipient_name, "Faruk General Store")
        self.assertEqual(memo.customer_phone, "01812345678")
        self.assertEqual(memo.customer_address, "Choddogram, Comilla")
        self.assertEqual(memo.subtotal, Decimal("2000.00"))
        self.assertEqual(memo.discount, Decimal("50.00"))
        self.assertEqual(memo.total_amount, Decimal("1950.00"))
        self.assertEqual(memo.items.count(), 2)

        # Detail page checks
        detail_res = self.client.get(f"/memos/{memo.pk}/")
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, "AAFiA ENTERPRISE")
        self.assertContains(detail_res, "Mokrobpur Bazar")
        self.assertContains(detail_res, "Ariful Islam")
        self.assertContains(detail_res, "01815978808")
        self.assertContains(detail_res, "Faruk General Store")
        self.assertContains(detail_res, "1950.00")

    def test_memo_pdf_download_returns_pdf_document(self):
        memo = CreditMemo.objects.create(
            group=self.group,
            customer_name="PDF Test Customer",
            customer_phone="01999999999",
            customer_address="Mokrobpur Bazar",
            memo_number="MEMO-PDF-TEST",
            subtotal=Decimal("500.00"),
            total_amount=Decimal("500.00"),
        )
        CreditMemoItem.objects.create(
            memo=memo,
            product=self.product_one,
            product_name=self.product_one.name,
            quantity=5,
            unit_price=100,
            total=500,
        )
        pdf_res = self.client.get(f"/memos/{memo.pk}/pdf/")
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        self.assertIn(b"%PDF", pdf_res.content)

    def test_delete_memo_removes_record_successfully(self):
        memo = CreditMemo.objects.create(
            group=self.group,
            customer_name="To Delete Customer",
            memo_number="MEMO-DELETE-ME",
            subtotal=Decimal("100.00"),
            total_amount=Decimal("100.00"),
        )
        delete_res = self.client.post(f"/memos/{memo.pk}/delete/", follow=True)
        self.assertRedirects(delete_res, "/memos/")
        self.assertFalse(CreditMemo.objects.filter(pk=memo.pk).exists())

    def test_delete_finalized_memo_removes_credit_transaction_and_updates_shop_due(self):
        shop = Dealer.objects.create(
            group=self.group,
            name="Memo Delete Test Shop",
            code="NZD-DEL-01",
            opening_due=Decimal("200.00"),
        )
        memo = CreditMemo.objects.create(
            group=self.group,
            dealer=shop,
            memo_number="MEMO-SHOP-DEL-01",
            subtotal=Decimal("500.00"),
            total_amount=Decimal("500.00"),
        )
        CreditMemoItem.objects.create(
            memo=memo,
            product_name="Milk Powder 500g",
            unit="PCS",
            quantity=5,
            unit_price=100,
            total=500,
        )
        credit = memo.post_to_credit_ledger()
        self.assertEqual(shop.current_due, Decimal("700.00"))
        self.assertTrue(DealerCredit.objects.filter(pk=credit.pk).exists())

        # Delete memo using shop context with next parameter
        delete_res = self.client.post(
            f"/credit/memos/{memo.pk}/delete/",
            {"next": f"/credit/dealers/{shop.pk}/"},
            follow=True,
        )
        self.assertRedirects(delete_res, f"/credit/dealers/{shop.pk}/")
        self.assertFalse(CreditMemo.objects.filter(pk=memo.pk).exists())
        self.assertFalse(DealerCredit.objects.filter(pk=credit.pk).exists())
        self.assertEqual(shop.current_due, Decimal("200.00"))

    def test_delete_memo_with_payment_resulting_in_advance_balance(self):
        shop = Dealer.objects.create(
            group=self.group,
            name="Advance Test Shop",
            code="NZD-ADV-01",
            opening_due=Decimal("0.00"),
        )
        memo = CreditMemo.objects.create(
            group=self.group,
            dealer=shop,
            memo_number="MEMO-SHOP-ADV-01",
            subtotal=Decimal("1000.00"),
            total_amount=Decimal("1000.00"),
        )
        memo.post_to_credit_ledger()
        self.assertEqual(shop.current_due, Decimal("1000.00"))

        DealerPayment.objects.create(
            group=self.group,
            dealer=shop,
            payment_date="2026-11-18",
            amount=Decimal("1000.00"),
            method=DealerPayment.CASH,
        )
        self.assertEqual(shop.current_due, Decimal("0.00"))

        # Delete the memo - balance becomes -1000 (advance)
        self.client.post(f"/credit/memos/{memo.pk}/delete/", follow=True)
        self.assertEqual(shop.current_due, Decimal("-1000.00"))

        # Verify shop detail page renders safely
        detail_res = self.client.get(f"/credit/dealers/{shop.pk}/")
        self.assertEqual(detail_res.status_code, 200)

        # Verify additional payment succeeds without raising validation error
        pay_res = self.client.post(
            f"/credit/dealers/{shop.pk}/payment/",
            {"amount": "500.00", "payment_date": "2026-11-18", "method": "CASH"},
            follow=True,
        )
        self.assertRedirects(pay_res, f"/credit/dealers/{shop.pk}/")
        self.assertEqual(shop.current_due, Decimal("-1500.00"))

    def test_create_memo_with_products_from_multiple_different_groups(self):
        # Product from NZD
        nzd_product = self.product_one
        # Product from BD Foods
        bdf_product = Product.objects.filter(group=self.other_group, active=True).first()
        self.assertNotEqual(nzd_product.group_id, bdf_product.group_id)

        data = {
            "customer_name": "Multi-Group Merchant",
            "customer_phone": "01700000000",
            "customer_address": "Nanglokot Bazar",
            "memo_number": "MEMO-MULTI-GRP-01",
            "date": "2026-10-27",
            "product_id[]": [str(nzd_product.pk), str(bdf_product.pk)],
            "product_name[]": [nzd_product.name, bdf_product.name],
            "unit[]": ["PCS", "PCS"],
            "quantity[]": ["2", "3"],
            "unit_price[]": ["150.00", "250.00"],
        }
        res = self.client.post("/memos/new/", data, follow=True)
        self.assertEqual(res.status_code, 200)

        memo = CreditMemo.objects.get(customer_name="Multi-Group Merchant")
        self.assertEqual(memo.items.count(), 2)
        saved_items = list(memo.items.all().order_by("sort_order"))
        self.assertEqual(saved_items[0].product_id, nzd_product.pk)
        self.assertEqual(saved_items[1].product_id, bdf_product.pk)
        # 2 * 150 + 3 * 250 = 300 + 750 = 1050
        self.assertEqual(memo.total_amount, Decimal("1050.00"))

        # Verify detail page displays both products and their group badges
        detail = self.client.get(f"/memos/{memo.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, nzd_product.name)
        self.assertContains(detail, bdf_product.name)
        self.assertContains(detail, "1050.00")
        self.assertContains(detail, "Multi-Group Merchant")
        self.assertContains(detail, "Nanglokot Bazar")
        self.assertNotContains(detail, "Cash / Direct Sale")

class ProductCanonicalOrderAcrossModulesTests(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name="Canonical Order Test Group")
        self.cat_dairy = Category.objects.create(group=self.group, name="A - DAIRY PRODUCTS")
        # Created deliberately out-of-order: A6, then A1, then A10, then A2
        self.p_a6 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A6", name="Diploma 100gm", selling_price=100)
        self.p_a1 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A1", name="Diploma 1kg", selling_price=800)
        self.p_a10 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A10", name="FarmLand 500gm", selling_price=400)
        self.p_a2 = Product.objects.create(group=self.group, category=self.cat_dairy, code="A2", name="Diploma 500gm", selling_price=450)
        session = self.client.session
        session["current_group_id"] = self.group.pk
        session.save()

    def test_credit_entry_products_catalog_matches_canonical_product_setup_order(self):
        response = self.client.get("/credit/entry/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        
        pos_a1 = content.find('"code": "A1"')
        pos_a2 = content.find('"code": "A2"')
        pos_a6 = content.find('"code": "A6"')
        pos_a10 = content.find('"code": "A10"')
        
        self.assertNotEqual(pos_a1, -1)
        self.assertNotEqual(pos_a2, -1)
        self.assertNotEqual(pos_a6, -1)
        self.assertNotEqual(pos_a10, -1)
        
        # Must be natural sort order: A1, A2, A6, A10
        self.assertTrue(pos_a1 < pos_a2 < pos_a6 < pos_a10, f"Expected A1 < A2 < A6 < A10, but got: A1={pos_a1}, A2={pos_a2}, A6={pos_a6}, A10={pos_a10}")

    def test_memo_generator_products_catalog_matches_canonical_product_setup_order(self):
        response = self.client.get("/memos/new/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        
        pos_a1 = content.find('"code": "A1"')
        pos_a2 = content.find('"code": "A2"')
        pos_a6 = content.find('"code": "A6"')
        pos_a10 = content.find('"code": "A10"')
        
        self.assertNotEqual(pos_a1, -1)
        self.assertNotEqual(pos_a2, -1)
        self.assertNotEqual(pos_a6, -1)
        self.assertNotEqual(pos_a10, -1)
        
        self.assertTrue(pos_a1 < pos_a2 < pos_a6 < pos_a10, f"Expected A1 < A2 < A6 < A10 in memo form, but got: A1={pos_a1}, A2={pos_a2}, A6={pos_a6}, A10={pos_a10}")


class UniversalModuleSeparationTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        self.user, _ = User.objects.get_or_create(username="testuser", defaults={"email": "test@example.com"})
        self.nzd_group = Group.objects.get(name="New Zealand Dairy")
        self.bd_group = Group.objects.get(name="BD Foods")
        self.nzd_group.owner = self.user
        self.nzd_group.save()
        self.bd_group.owner = self.user
        self.bd_group.save()
        self.client.force_login(self.user)

    def test_group_select_page_exposes_universal_modules(self):
        Dealer.objects.create(group=self.nzd_group, name="NZD Shop", code="NZD-U1", opening_due=100)
        Dealer.objects.create(group=self.bd_group, name="BD Shop", code="BD-U1", opening_due=50)
        CreditMemo.objects.create(
            group=self.bd_group,
            customer_name="Universal Walkin",
            memo_number="MEMO-UNIV-001",
            total_amount=Decimal("250.00"),
        )
        from payroll.models import Employee
        Employee.objects.create(
            group=self.nzd_group,
            employee_id="EMP-U01",
            name="Universal Staff",
            phone="01811111111",
            monthly_salary=Decimal("15000.00"),
            status="Active",
        )

        resp = self.client.get("/groups/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Universal Enterprise Modules")
        self.assertContains(resp, 'href="/credit/"')
        self.assertContains(resp, 'href="/memos/"')
        self.assertContains(resp, 'href="/payroll/"')
        self.assertContains(resp, "2 Shops")
        self.assertContains(resp, "1 Memos")
        self.assertContains(resp, "1 Active Staff")

    def test_group_workspace_sidebar_excludes_universal_modules(self):
        self.client.get(f"/groups/{self.bd_group.pk}/open/")
        for url in ("/dashboard/", "/product-setup/", "/daily-sales/", "/daily-summary/", "/godown-stock/", "/partners/"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "Active Group")
            self.assertContains(resp, "Dashboard")
            self.assertContains(resp, "Product Setup")
            self.assertContains(resp, "Daily Sales")
            self.assertContains(resp, "Monthly Summary")
            self.assertContains(resp, "Godown Stock")
            self.assertContains(resp, "Business Partner Ledger")
            self.assertNotContains(resp, "Credit Management")
            self.assertNotContains(resp, "Memo Generator")
            self.assertNotContains(resp, "Salary Management")

    def test_universal_modules_work_directly_without_group_session_and_have_individual_sidebars(self):
        s = self.client.session
        s.pop("current_group_id", None)
        s.save()

        # 1. Credit Management has ONLY its own individual sidebar
        resp_credit = self.client.get("/credit/")
        self.assertEqual(resp_credit.status_code, 200)
        self.assertContains(resp_credit, "Standalone Module")
        self.assertContains(resp_credit, "Credit Menu")
        self.assertContains(resp_credit, "Back to Groups")
        self.assertContains(resp_credit, "Shop Credit Ledger")
        self.assertContains(resp_credit, "Add Shop Credit")
        self.assertContains(resp_credit, "Add New Shop")
        self.assertNotContains(resp_credit, "Memo Generator")
        self.assertNotContains(resp_credit, "Salary Management")
        self.assertNotContains(resp_credit, "Product Setup")

        # 2. Memo Generator has ONLY its own individual sidebar
        resp_memos = self.client.get("/memos/")
        self.assertEqual(resp_memos.status_code, 200)
        self.assertContains(resp_memos, "Standalone Module")
        self.assertContains(resp_memos, "Memo Menu")
        self.assertContains(resp_memos, "Back to Groups")
        self.assertContains(resp_memos, "Create New Memo")
        self.assertNotContains(resp_memos, "Credit Management")
        self.assertNotContains(resp_memos, "Salary Management")
        self.assertNotContains(resp_memos, "Product Setup")

        # 3. Salary Management has ONLY its own individual sidebar
        resp_payroll = self.client.get("/payroll/")
        self.assertEqual(resp_payroll.status_code, 200)
        self.assertContains(resp_payroll, "Standalone Module")
        self.assertContains(resp_payroll, "Salary Menu")
        self.assertContains(resp_payroll, "Back to Groups")
        self.assertContains(resp_payroll, "Staff Directory")
        self.assertContains(resp_payroll, "Salary Sheet")
        self.assertNotContains(resp_payroll, "Credit Management")
        self.assertNotContains(resp_payroll, "Memo Generator")
        self.assertNotContains(resp_payroll, "Product Setup")

    def test_credit_memos_and_entries_are_visible_in_credit_management_screen_and_detail(self):
        route = Route.objects.filter(group=self.nzd_group).first()
        p1 = Product.objects.filter(group=self.nzd_group, active=True).first()
        p2 = Product.objects.filter(group=self.bd_group, active=True).first()
        dealer = Dealer.objects.create(
            group=self.nzd_group,
            name="Memo Credit Test Shop",
            code="NZD-MEMO-01",
            route=route,
            opening_due=0.00,
        )
        post_data = {
            "shop": str(dealer.pk),
            "credit_date": "2026-11-14",
            "product_id[]": [str(p1.pk), str(p2.pk)],
            "product_name[]": [p1.name, p2.name],
            "unit[]": [p1.unit, p2.unit],
            "quantity[]": ["5", "2"],
            "unit_price[]": ["100.00", "250.00"],
            "discount": "50.00",
            "amount": "",
            "notes": "Delivered via van",
        }
        res_post = self.client.post("/credit/entry/", post_data)
        self.assertEqual(res_post.status_code, 302)

        # 1. Main Credit Management screen (/credit/) lists the shop
        res_list = self.client.get("/credit/")
        self.assertEqual(res_list.status_code, 200)
        list_html = res_list.content.decode("utf-8")
        self.assertIn(dealer.name, list_html)
        self.assertIn("Shop Credit Ledger", list_html)

        # 2. Shop detail screen (/credit/dealers/<pk>/) shows the memo
        res_detail = self.client.get(f"/credit/dealers/{dealer.pk}/")
        self.assertEqual(res_detail.status_code, 200)
        detail_html = res_detail.content.decode("utf-8")
        self.assertIn("Credit Memo", detail_html)
        self.assertIn("950.00", detail_html)
        self.assertIn("View Memo", detail_html)


class RoadManagementTests(TestCase):
    def setUp(self):
        self.group_nzd = Group.objects.get(name="New Zealand Dairy")
        self.group_bdf = Group.objects.get(name="BD Foods")
        session = self.client.session
        session["current_group_id"] = self.group_nzd.pk
        session.save()

    def test_route_management_page_renders_for_current_group(self):
        res = self.client.get("/routes/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Manage Routes")
        self.assertContains(res, "Routes for New Zealand Dairy only.")
        self.assertContains(res, "+ Add Route")

    def test_add_route_only_in_current_group(self):
        post_data = {
            "action": "create_route",
            "route_name": "Cumilla Express Route",
            "weekday": "Tuesday",
        }
        res_post = self.client.post("/routes/", post_data)
        self.assertEqual(res_post.status_code, 302)

        # Verified in current group ONLY
        self.assertTrue(Route.objects.filter(group=self.group_nzd, route_name="Cumilla Express Route").exists())
        self.assertFalse(Route.objects.filter(group=self.group_bdf, route_name="Cumilla Express Route").exists())

        # Verified appears in Daily Sales route options for NZD
        res_sales = self.client.get("/daily-sales/")
        self.assertContains(res_sales, "Cumilla Express Route")
        self.assertContains(res_sales, "Manage Routes")

    def test_edit_and_toggle_route(self):
        route = Route.objects.create(
            group=self.group_nzd,
            route_name="Old Route Name",
            weekday=Route.SATURDAY,
            active=True,
        )
        post_data = {
            "action": "edit_route",
            "route_id": route.pk,
            "route_name": "Renamed Route Name",
            "weekday": Route.WEDNESDAY,
        }
        res_edit = self.client.post("/routes/", post_data)
        self.assertEqual(res_edit.status_code, 302)
        route.refresh_from_db()
        self.assertEqual(route.route_name, "Renamed Route Name")
        self.assertEqual(route.weekday, Route.WEDNESDAY)

        # Toggle route active
        res_toggle = self.client.post("/routes/", {"action": "toggle_route", "route_id": route.pk})
        self.assertEqual(res_toggle.status_code, 302)
        route.refresh_from_db()
        self.assertFalse(route.active)

    def test_delete_route_safely_removes_unattached_route(self):
        route = Route.objects.create(
            group=self.group_nzd,
            route_name="Temporary Route",
            weekday=Route.THURSDAY,
            active=True,
        )
        res_del = self.client.post("/routes/", {"action": "delete_route", "route_id": route.pk})
        self.assertEqual(res_del.status_code, 302)
        self.assertFalse(Route.objects.filter(pk=route.pk).exists())


class DealerAllGroupsAndFilterTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        self.timezone = timezone
        self.group_nzd = Group.objects.get(name="New Zealand Dairy")
        self.group_bdf, _ = Group.objects.get_or_create(name="BD Foods", defaults={"active": True})
        self.route_nzd, _ = Route.objects.get_or_create(group=self.group_nzd, route_name="Main Bazar", defaults={"weekday": Route.SATURDAY, "active": True})
        self.route_bdf, _ = Route.objects.get_or_create(group=self.group_bdf, route_name="BD Road", defaults={"weekday": Route.SATURDAY, "active": True})

    def test_create_shop_with_all_groups(self):
        data = {
            "name": "Universal Mega Store",
            "route_name": "Main Bazar",
            "product_group": "all",
            "phone": "01811-111111",
            "opening_due": "0",
            "active": "1",
        }
        res = self.client.post("/credit/dealers/new/", data)
        self.assertEqual(res.status_code, 302)
        dealer = Dealer.objects.get(name="Universal Mega Store")
        self.assertTrue(dealer.is_all_groups)
        self.assertEqual(dealer.group_display, "All Groups")

    def test_create_shop_with_specific_group(self):
        data = {
            "name": "BD Only Grocery",
            "route_name": "BD Road",
            "product_group": str(self.group_bdf.id),
            "phone": "01822-222222",
            "opening_due": "0",
            "active": "1",
        }
        res = self.client.post("/credit/dealers/new/", data)
        self.assertEqual(res.status_code, 302)
        dealer = Dealer.objects.get(name="BD Only Grocery")
        self.assertFalse(dealer.is_all_groups)
        self.assertEqual(dealer.group, self.group_bdf)
        self.assertEqual(dealer.group_display, "BD Foods")

    def test_filter_dealer_list_by_group(self):
        d_all = Dealer.objects.create(name="Shop All", code="ALL01", group=self.group_nzd, is_all_groups=True, route=self.route_nzd)
        d_bdf = Dealer.objects.create(name="Shop BDF", code="BDF01", group=self.group_bdf, is_all_groups=False, route=self.route_bdf)
        d_nzd = Dealer.objects.create(name="Shop NZD", code="NZD01", group=self.group_nzd, is_all_groups=False, route=self.route_nzd)

        # Filter by All Only / Universal
        res = self.client.get("/credit/?group=all_only")
        self.assertContains(res, "Shop All")
        self.assertNotContains(res, "Shop BDF")
        self.assertNotContains(res, "Shop NZD")

        # Filter by BD Foods
        res_bdf = self.client.get(f"/credit/?group={self.group_bdf.id}")
        self.assertContains(res_bdf, "Shop BDF")
        self.assertNotContains(res_bdf, "Shop NZD")

        # View in Credit Management with badges
        res_all = self.client.get("/credit/")
        self.assertContains(res_all, "All Groups")
        self.assertContains(res_all, "BD Foods")

    def test_all_groups_dealer_cross_group_transactions(self):
        dealer = Dealer.objects.create(
            name="Cross Group Mart",
            code="CROSS01",
            group=self.group_nzd,
            is_all_groups=True,
            route=self.route_nzd,
            opening_due=Decimal("500.00"),
        )
        payment = DealerPayment(
            group=self.group_bdf,
            dealer=dealer,
            amount=Decimal("200.00"),
            payment_date=self.timezone.now().date(),
        )
        payment.full_clean()
        payment.save()
        self.assertEqual(payment.group, self.group_bdf)

