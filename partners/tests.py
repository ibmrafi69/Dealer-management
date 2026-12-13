from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from dealers.models import Group, Dealer
from partners.models import BusinessPartner, PartnerTransaction
from partners.pdf import generate_partner_ledger_pdf
from partners.services import (
    format_signed_currency,
    get_monthly_ledger_list,
    get_partner_current_balance,
    get_partner_monthly_statement,
)


class SimplifiedPartnerLedgerTests(TestCase):
    def setUp(self):
        self.group_a = Group.objects.create(name="New Zealand Group", active=True)
        self.group_b = Group.objects.create(name="Gold Mark Group", active=True)

        self.partner_a = BusinessPartner.objects.create(
            group=self.group_a,
            name="100486 Company",
            code="100486",
            phone="Mokrabpur Bazar, Nangalkot,Comilla",
            address="Aafia EnterpriseAriful Islam",
        )

        self.client = Client()

    def _set_active_group(self, group):
        session = self.client.session
        session["current_group_id"] = group.id
        session.save()

    # 1. Company setup (no opening balance logic)
    def test_company_setup(self):
        self.assertEqual(self.partner_a.code, "100486")
        self.assertEqual(self.partner_a.name, "100486 Company")
        self.assertEqual(get_partner_current_balance(self.partner_a), Decimal("0.00"))

    # 2. Debit (+) and Credit (-) transaction logic without opening balance
    def test_debit_and_credit_formula_no_opening_balance(self):
        # Row 1: Payment Credit 300,000 -> Running balance -300,000.00
        PartnerTransaction.objects.create(
            group=self.group_a,
            partner=self.partner_a,
            date=date(2026, 7, 8),
            document_number="2000000268",
            document_type=PartnerTransaction.DocType.PAYMENT,
            narration="Nangalkot",
            debit=Decimal("0.00"),
            credit=Decimal("300000.00"),
            bank_cash="Pubali Bank Limited",
        )
        # Row 2: Invoice Debit 300,372 -> Running balance +372.00
        PartnerTransaction.objects.create(
            group=self.group_a,
            partner=self.partner_a,
            date=date(2026, 7, 8),
            document_number="9400000328",
            document_type=PartnerTransaction.DocType.INVOICE,
            debit=Decimal("300372.00"),
            credit=Decimal("0.00"),
        )

        stmt = get_partner_monthly_statement(self.partner_a, 2026, 7)
        # Verify no opening balance row exists in the transaction rows
        for r in stmt["rows"]:
            self.assertNotEqual(r["narration"], "Brought forward from prior records")

        self.assertEqual(stmt["rows"][0]["balance"], Decimal("-300000.00"))
        self.assertEqual(stmt["rows"][1]["balance"], Decimal("372.00"))
        self.assertEqual(stmt["closing_balance"], Decimal("372.00"))
        self.assertEqual(stmt["total_debit"], Decimal("300372.00"))
        self.assertEqual(stmt["total_credit"], Decimal("300000.00"))

    # 3. Monthly cumulative balances (July into August)
    def test_monthly_cumulative_balances(self):
        # July: Net balance is +372.00
        PartnerTransaction.objects.create(
            group=self.group_a,
            partner=self.partner_a,
            date=date(2026, 7, 8),
            document_number="2000000268",
            document_type=PartnerTransaction.DocType.PAYMENT,
            debit=Decimal("0.00"),
            credit=Decimal("300000.00"),
        )
        PartnerTransaction.objects.create(
            group=self.group_a,
            partner=self.partner_a,
            date=date(2026, 7, 8),
            document_number="9400000328",
            document_type=PartnerTransaction.DocType.INVOICE,
            debit=Decimal("300372.00"),
            credit=Decimal("0.00"),
        )

        # In August: Payment of 100,000 -> Running balance = 372.00 - 100,000 = -99,628.00
        PartnerTransaction.objects.create(
            group=self.group_a,
            partner=self.partner_a,
            date=date(2026, 8, 10),
            document_number="2000000999",
            document_type=PartnerTransaction.DocType.PAYMENT,
            debit=Decimal("0.00"),
            credit=Decimal("100000.00"),
        )
        aug_stmt = get_partner_monthly_statement(self.partner_a, 2026, 8)
        self.assertEqual(aug_stmt["rows"][0]["balance"], Decimal("-99628.00"))
        self.assertEqual(aug_stmt["closing_balance"], Decimal("-99628.00"))

    # 4. Monthly ledger archive list
    def test_monthly_ledger_archive_list(self):
        PartnerTransaction.objects.create(
            group=self.group_a,
            partner=self.partner_a,
            date=date(2026, 7, 15),
            document_number="DOC-JUL",
            debit=Decimal("1000.00"),
        )
        PartnerTransaction.objects.create(
            group=self.group_a,
            partner=self.partner_a,
            date=date(2026, 8, 15),
            document_number="DOC-AUG",
            debit=Decimal("2000.00"),
        )

        m_list = get_monthly_ledger_list(self.partner_a)
        self.assertTrue(len(m_list) >= 2)
        months_found = [(m["year"], m["month"]) for m in m_list]
        self.assertIn((2026, 7), months_found)
        self.assertIn((2026, 8), months_found)

    # 5. Row insertion via POST view
    def test_direct_row_insert_view(self):
        self._set_active_group(self.group_a)
        post_data = {
            "target_year": "2026",
            "target_month": "10",
            "date": "2026-10-15",
            "document_number": "DOC-NEW-101",
            "document_type": "Invoice",
            "narration": "Direct shipment",
            "debit": "45000.00",
            "credit": "0.00",
            "bank_cash": "Pubali Bank Limited",
            "allocation_no": "",
            "unallocated_amount": "0.00",
        }
        resp = self.client.post(reverse("partner-transaction-insert"), post_data)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(PartnerTransaction.objects.filter(document_number="DOC-NEW-101").exists())

    # 6. Group isolation
    def test_group_isolation(self):
        partner_b = BusinessPartner.objects.create(
            group=self.group_b,
            name="Gold Mark Company",
            code="200500",
        )
        PartnerTransaction.objects.create(
            group=self.group_b,
            partner=partner_b,
            date=date(2026, 10, 1),
            document_number="GOL-999",
            debit=Decimal("5000.00"),
        )

        self._set_active_group(self.group_a)
        resp_a = self.client.get(reverse("partner-dashboard"))
        self.assertEqual(resp_a.status_code, 200)
        self.assertContains(resp_a, "100486 Company")
        self.assertNotContains(resp_a, "Gold Mark Company")
        self.assertNotContains(resp_a, "GOL-999")

        self._set_active_group(self.group_b)
        resp_b = self.client.get(reverse("partner-dashboard"))
        self.assertEqual(resp_b.status_code, 200)
        self.assertContains(resp_b, "Gold Mark Company")
        self.assertNotContains(resp_b, "100486 Company")

    # 7. PDF generation contains table and headers
    def test_pdf_generation(self):
        stmt = get_partner_monthly_statement(self.partner_a, 2026, 10)
        pdf_bytes = generate_partner_ledger_pdf(stmt)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        self.assertGreater(len(pdf_bytes), 1000)

        self._set_active_group(self.group_a)
        resp = self.client.get(reverse("partner-pdf") + "?month=2026-10")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertIn("Business_Partner_Ledger_100486", resp["Content-Disposition"])

    # 8. Regression: existing dealer models unaffected
    def test_dealers_unaffected(self):
        d = Dealer.objects.create(name="QA Shop", code="SHOP-QA", group=self.group_a, opening_due=Decimal("500.00"))
        self.assertEqual(Dealer.objects.filter(name="QA Shop").exists(), True)
