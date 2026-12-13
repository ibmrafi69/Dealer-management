from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from dealers.models import Group
from products.models import Category, Product


class Command(BaseCommand):
    help = "Import Gold Mark products (rows 63-123) from BD GOLD MARK ZAFRAN sheet into Gold Mark Product Setup."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default=str(settings.BASE_DIR / "reference" / "Daily Sale Calculate All GR.xlsm"),
            help="Path to the Excel workbook.",
        )
        parser.add_argument(
            "--sheet",
            default="BD GOLD MARK ZAFRAN",
            help="Worksheet name containing Gold Mark products.",
        )
        parser.add_argument(
            "--start-row",
            type=int,
            default=63,
            help="Starting row index for Gold Mark products (default: 63).",
        )
        parser.add_argument(
            "--end-row",
            type=int,
            default=123,
            help="Ending row index for Gold Mark products (default: 123).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate the import without saving changes to the database.",
        )

    @staticmethod
    def clean_text(value):
        return str(value).strip() if value not in (None, "") else ""

    @staticmethod
    def to_decimal(value, default="0.00"):
        if value in (None, "", " "):
            return Decimal(default)
        try:
            return Decimal(str(value).strip())
        except (InvalidOperation, ValueError) as exc:
            raise CommandError(f"Invalid decimal value: {value!r}") from exc

    def handle(self, *args, **options):
        from openpyxl import load_workbook

        workbook_path = Path(options["file"])
        if not workbook_path.exists():
            raise CommandError(f"Workbook not found: {workbook_path}")

        workbook = load_workbook(workbook_path, data_only=True)
        sheet_name = options["sheet"]
        if sheet_name not in workbook.sheetnames:
            raise CommandError(f"Sheet '{sheet_name}' not found in workbook.")

        ws = workbook[sheet_name]

        # Verify Gold Mark group
        group = Group.objects.filter(name__iexact="Gold mark").first()
        if not group:
            raise CommandError("Target group 'Gold mark' does not exist in the database.")

        start_row = options["start_row"]
        end_row = options["end_row"]
        is_dry_run = options["dry_run"]

        self.stdout.write(f"Preparing to import Gold Mark products from rows {start_row} to {end_row}...")
        self.stdout.write(f"Target Group: {group.name} (ID: {group.id})")

        # Snapshot baseline product counts for all groups to verify group isolation
        baseline_counts = {g.name: Product.objects.filter(group=g).count() for g in Group.objects.all()}

        added_products = []
        existing_products = []
        conflicts = []
        skipped_rows = []

        with transaction.atomic():
            current_category_name = None

            for row_idx in range(start_row, end_row + 1):
                raw_cat = ws.cell(row=row_idx, column=2).value
                raw_name = ws.cell(row=row_idx, column=3).value
                raw_ctn = ws.cell(row=row_idx, column=4).value
                raw_sale_price = ws.cell(row=row_idx, column=6).value
                raw_unit_price = ws.cell(row=row_idx, column=7).value
                raw_unit = ws.cell(row=row_idx, column=8).value
                raw_dealer_price = ws.cell(row=row_idx, column=24).value
                raw_trade_price = ws.cell(row=row_idx, column=25).value

                if raw_cat is not None and str(raw_cat).strip():
                    current_category_name = str(raw_cat).strip()

                name = self.clean_text(raw_name)
                if not name:
                    skipped_rows.append((row_idx, "Empty product name"))
                    continue

                if not current_category_name:
                    skipped_rows.append((row_idx, f"No category for product '{name}'"))
                    continue

                try:
                    ctn_size = int(self.to_decimal(raw_ctn, default="1"))
                except Exception:
                    ctn_size = 1

                unit = "CTN"
                sale_price = self.to_decimal(raw_sale_price)
                unit_price = self.to_decimal(raw_unit_price)
                dealer_price = self.to_decimal(raw_dealer_price)
                trade_price = Decimal(str(round(self.to_decimal(raw_trade_price), 2)))

                # Check if product already exists under Gold Mark
                existing = Product.objects.filter(group=group, name__iexact=name).first()
                if existing:
                    # Check if fields conflict
                    has_conflict = (
                        existing.ctn_size != ctn_size
                        or existing.selling_price != sale_price
                        or existing.reference_dealer_price != unit_price
                        or existing.unit.lower() != unit.lower()
                    )
                    if has_conflict:
                        conflicts.append({
                            "row": row_idx,
                            "product": existing,
                            "new_values": {
                                "ctn_size": ctn_size,
                                "selling_price": sale_price,
                                "unit_price": unit_price,
                                "unit": unit,
                            },
                        })
                    else:
                        existing_products.append(name)
                    continue

                # Category scoped to Gold Mark
                category, _ = Category.objects.get_or_create(group=group, name=current_category_name)

                product = Product(
                    group=group,
                    category=category,
                    name=name,
                    ctn_size=ctn_size,
                    unit=unit,
                    selling_price=sale_price,
                    reference_dealer_price=unit_price,
                    dealer_price=dealer_price,
                    trade_price=trade_price,
                    markup_price=trade_price,
                    foc=Decimal("0.00"),
                    active=True,
                )
                product.full_clean()
                if not is_dry_run:
                    product.save()

                added_products.append({
                    "row": row_idx,
                    "category": current_category_name,
                    "name": name,
                    "ctn_size": ctn_size,
                    "unit": unit,
                    "sale_price": sale_price,
                    "unit_price": unit_price,
                    "dealer_price": dealer_price,
                    "trade_price": trade_price,
                })

            if is_dry_run:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING("DRY RUN completed. Database changes were rolled back."))

        # Post-verification of other groups
        final_counts = {g.name: Product.objects.filter(group=g).count() for g in Group.objects.all()}

        self.stdout.write(self.style.SUCCESS(f"\n--- IMPORT SUMMARY ({'DRY RUN' if is_dry_run else 'EXECUTED'}) ---"))
        self.stdout.write(f"Newly added products: {len(added_products)}")
        self.stdout.write(f"Already existing products: {len(existing_products)}")
        self.stdout.write(f"Conflicts encountered: {len(conflicts)}")
        self.stdout.write(f"Skipped rows: {len(skipped_rows)}")

        self.stdout.write("\n--- GROUP ISOLATION CHECK ---")
        for g_name, b_count in baseline_counts.items():
            f_count = final_counts.get(g_name, 0)
            if g_name.lower() == "gold mark":
                self.stdout.write(f"{g_name}: {b_count} -> {f_count} (Gold Mark products)")
            else:
                match_status = "UNCHANGED [OK]" if b_count == f_count else "MODIFIED [ERROR]"
                self.stdout.write(f"{g_name}: {b_count} -> {f_count} ({match_status})")

