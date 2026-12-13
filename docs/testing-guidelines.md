# Quality Assurance & Testing Guidelines

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Test Framework**: Django Test Runner (`django.test.TestCase`)  
**Database**: Isolated in-memory/temp SQLite test database (`django.db.backends.sqlite3`)  

---

## 1. Testing Strategy & Philosophy

Aafia Enterprise enforces an automated verification-first development approach. Because the application processes daily financial ledgers, godown physical inventory, and employee monthly payroll, test suites prioritize:
1. **Mathematical Accuracy**: Ensuring carton-to-piece conversions, per-day salary rates, overtime pay, and running debit/credit balances are mathematically exact without floating-point drift.
2. **Multi-Tenancy Isolation**: Verifying that transactions or products created in one business group (*New Zealand Dairy*) never leak into another group (*BD Foods*).
3. **Decoupled Universal Modules**: Confirming that *Credit Management*, *Memo Generator*, and *Universal Payroll* operate cleanly across all groups without requiring an active brand group context.
4. **Destructive Action Safety**: Validating that non-empty groups cannot be deleted and that bulk resets perform atomic wipes only when explicitly authorized.

---

## 2. Test Suites & Coverage Breakdown

### Primary Test Suites Across Core Modules
The core test suite comprises **160 automated tests**, all passing with zero errors:

| Test Module | Test Classes | Test Focus | Status |
| :--- | :--- | :--- | :---: |
| `dealers.tests` | `DealerTests`, `GroupIsolationTests`, `ShopCreditManagementTests`, `DedicatedMemoGeneratorTests`, `UniversalModuleSeparationTests` | Group partitioning, credit ledgers, delivery memos, standalone sidebars | **PASSED** |
| `dealers.test_bulk_resets` | `BulkResetTests` | Group credit resets, atomic wipe safeguards | **PASSED** |
| `godown_stock.tests` | `GodownStockTests`, `BulkStockEntryTests`, `ResetAllGodownStockTests`, `DeleteStockChallanAndValueTests` | Inward receipts, challan deletions, warehouse stock reconciliation | **PASSED** |
| `inventory.tests` | `DamageTests` | Product breakage and damage deductions | **PASSED** |
| `partners.tests` | `SimplifiedPartnerLedgerTests` | Capital investments, profit ratios, partner statements | **PASSED** |
| `payroll.tests` | `EmployeeAttendanceTests` | Working day formulas, Friday overtime, absence deductions, KYC | **PASSED** |
| `reports.tests` | `ReportTests` | Daily summary, monthly reporting, credit aging | **PASSED** |
| `sales.tests` | `SalesCalculationTests`, `CurrencyCountIntegrationTests`, `PendingSalesWorkflowTests` | Dual-unit sales math, currency denomination counter, pending queue | **PASSED** |

---

## 3. Execution Commands

### Running the Full Verified Suite (160 Tests)
```powershell
.\venv\Scripts\python.exe manage.py test dealers godown_stock inventory sales payroll reports partners
```
*Expected Output: `Ran 160 tests ... OK`*

### Running Specific Module Tests
```powershell
# Run Universal Payroll tests
.\venv\Scripts\python.exe manage.py test payroll

# Run Shop Credit & Group Isolation tests
.\venv\Scripts\python.exe manage.py test dealers

# Run Daily Sales & Currency Counter tests
.\venv\Scripts\python.exe manage.py test sales

# Run Godown Warehouse Inventory tests
.\venv\Scripts\python.exe manage.py test godown_stock
```

---

## 4. Known Test Suite Discrepancy & Resolution

### `products.tests.ExcelProductImportTests`
Running `python manage.py test products` executes 27 tests:
- **24 tests pass cleanly** (including `BDFoodsProductTests`, `DashboardTests`, `ProductCodeTests`, `ProductNaturalSortingTests`, `ProductDeletionTests`).
- **3 tests fail with `CommandError: Workbook not found`**:
  - `test_imports_gold_mark_products`
  - `test_imports_new_zealand_dairy_product_master`
  - `test_search_category_status_and_pagination_filters`
- **Root Cause**: The test cases invoke management commands that expect an external reference file (`reference\Daily Sale Calculate All GR.xlsm`), which is not checked into the Git repository.
- **Recommended Fix**: Add a lightweight mock Excel workbook fixture inside `products/tests/` to satisfy the import command during automated testing.

---

## 5. Error Handling & Transaction Integrity

1. **Atomic Database Transactions**:
   - High-volume sales posting, challan receipts, and payroll disbursements wrap database modifications in `django.db.transaction.atomic()`. If any line item or stock balance check fails, the entire transaction rolls back cleanly.
2. **Safe Output Logging in Desktop Runtime**:
   - In `launcher.py`, `OutputLogger` intercepts `sys.stdout` and `sys.stderr` and routes them to `%LOCALAPPDATA%\Dealer Management\logs\launcher.log`. This prevents runtime crashes in Windows non-console GUI mode (`console=False`).
3. **Model Validation Layer**:
   - Critical models (`Group`, `Route`, `Dealer`, `Employee`) override `clean()` to enforce business invariants before saving (e.g. duplicate name checks, positive currency amounts).

---

## 6. Desktop & Browser Testing

### Target Environments
- **Primary Desktop Runtime**: Windows 10 & 11 64-bit via Microsoft Edge WebView2 (`pywebview` runtime).
- **Secondary Web Browsers**: Google Chrome (Latest), Mozilla Firefox (Latest), Microsoft Edge (Latest).

### Manual Verification Checklist
1. **Responsive Viewport Checks**:
   - Verify that the layout remains usable on 1366x768 (standard POS monitor) and 1920x1080 (FHD desktop).
   - Verify that table columns scroll horizontally without breaking container boundaries.
2. **Keyboard Navigation**:
   - Confirm that Tab moves focus sequentially across carton and piece input fields.
   - Confirm that hitting Enter in a daily sales input field does not prematurely submit the form.
3. **Modal Dialog Verification**:
   - Verify that clicking "Delete Staff" or "Delete Group" opens the native `<dialog>` modal.
   - Verify that typing anything other than `"YES"` keeps the confirm button disabled.
