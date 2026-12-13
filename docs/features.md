# System Features & Functional Specification

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Scope**: Complete inventory of implemented features, user interactions, identified gaps, and enhancement roadmap.

---

## 1. Existing Features & Detailed Functionality

### A. Business Group Portal (`/groups/`)
- **Brand Workspace Partitioning**: Supports independent brand agencies (*New Zealand Dairy*, *BD Foods*, *Gold Mark*).
- **Universal Enterprise Cards**: Displays global real-time counts for Total Retail Shops, Delivery Memos, and Active Employees.
- **Group Creation**: Create new business distribution groups with uniqueness validation.
- **Safe Group Deletion**: Deletion is strictly blocked if the group contains business transactions or product catalogs (`Group.is_empty` check).

---

### B. Standalone Universal Modules (Enterprise-Wide)

#### 1. Shop Credit Management (`/credit/`)
- **Dealer / Retailer Directory**: Searchable list of all customer shops across all routes.
- **Account Ledger & Balance**: Displays running balance, total sales on credit, and total repayments collected.
- **Credit Vouchers & Repayments**:
  - Issue new credit entries (`/credit/entry/`).
  - Log partial or full cash repayments (`/credit/dealers/<id>/payment/`).
- **Account Statement & PDF**: Instant generation of customer transaction ledgers with running balance and ReportLab PDF export.
- **Reset Ledger Guard**: Group-level credit ledger wipe protected by a `"YES"` modal confirmation.

#### 2. Dedicated Delivery Memo Generator (`/memos/`)
- **Multi-Item Billing Sheet**: Add products with quantity in cartons and loose pieces, carton rates, and unit rates.
- **Financial Calculations**: Real-time computation of gross total, trade discount, VAT, previous balance carryover, and net payable.
- **Print & PDF Engine**:
  - Dedicated thermal / 80-column printable memo view (`/memos/<id>/print/`).
  - ReportLab vector PDF generation (`/memos/<id>/pdf/`).
- **Memo Status Tracking**: Track invoices as `Paid`, `Partial`, or `Unpaid`.

#### 3. Universal Payroll & Human Capital (`/payroll/`)
- **Staff Directory (`/payroll/employees/`)**:
  - Top KPI cards: Filtered Staff count (Active/Inactive), Monthly Base Payroll, Remaining Due, and Outstanding Advances.
  - Search filter by staff name, employee ID (`EMP-001`), and phone number.
  - Action buttons: `Profile`, `Edit`, `+ Pay`, and `Delete`.
  - Deletion modal requiring the user to type `"YES"`.
- **Employee Profile & Navigation Tabs (`/payroll/employees/<id>/`)**:
  - *Overview*: Personal details, address, designation, join date, basic salary.
  - *Attendance Calendar*: Interactive monthly grid indicating working days, Friday holidays, Friday overtime duty, and weekday absences.
  - *Salary History*: Monthly summary cards showing base pay, deductions, overtime, and disbursement status.
  - *Payments*: Detailed ledger of paid salary installments with receipt vouchers.
  - *Advances & Deductions*: Loan balance, repayment schedules, and incident deduction summaries.
  - *Shortages & Incidents*: Transit damages, cash shortages, and disciplinary audit logs.
  - *Personal Documents (KYC)*: Document upload for Employee NID, Passport, Father's NID, Mother's NID, and Contracts.
- **Working-Day Mathematical Calculation**:
  - $\text{Working Days} = \text{Days in Month} - \text{Total Fridays}$
  - $\text{Per-Day Salary} = \frac{\text{Base Salary}}{\text{Working Days}}$
  - Friday duty credited as Overtime ($\text{Overtime Days} \times \text{Per-Day Salary}$).
  - Scheduled working-day absence deducted ($\text{Absent Days} \times \text{Per-Day Salary}$).
- **Monthly Salary Sheet (`/payroll/salary-sheet/`)**:
  - Comprehensive spreadsheet-style payroll summary.
  - Export to OpenPyXL Excel (`.xlsx`) and ReportLab PDF (`.pdf`).
- **Payment Disbursements & Reversals**:
  - Partial or full payment disbursements with printable receipts.
  - Payment reversal capability (`/payroll/payments/<id>/reverse/`) with audit trail.

---

### C. Brand Group Workspace Modules

#### 1. Godown Stock Management (`/godown-stock/`)
- **Warehouse Inventory**: Real-time physical inventory monitoring in cartons and pieces.
- **Inward Stock Receipts (`/godown-stock/add/`)**: Record incoming shipments from company factories with challan numbers, invoice dates, and batch notes.
- **Stock Movement History (`/godown-stock/history/`)**: Filter stock ins and outs by date and product line.
- **Challan Detail & Safe Deletion**: View exact items per challan, with deletion safeguard.

#### 2. Product Setup & Pricing (`/product-setup/`)
- **Catalog Management**: Add and configure products with brand codes, category classifications, and active status.
- **Dual-Unit Packaging Specs**: Set piece-per-carton counts and calculate loose piece rates automatically.
- **Price History Tracking**: Track historical changes in dealer buy rates and MRP.

#### 3. Daily Sales Register & Route Billing (`/daily-sales/`)
- **Route Dispatch Grid**: Select scheduled weekly routes (e.g., *Saturday - Doulkhar*, *Sunday - Dhalua*).
- **Dual-Unit Speed Entry**: Fast input for cartons and pieces simultaneously.
- **Staging / Pending Queue (`/daily-sales/pending/`)**: Review route sales before final ledger posting.
- **Invoice Generation & PDF**: View completed invoice details and export vector PDF invoices.

#### 4. Daily Sales Summary & Cash Reconciliation (`/daily-summary/`)
- **End-of-Day Balancing**: Reconcile gross sales against cash collected, credit issued, and market returns.
- **Physical Currency Counter (`CurrencyCount`)**: Count physical bank notes by denomination (৳ 1000, ৳ 500, ৳ 200, ৳ 100, ৳ 50, ৳ 20, ৳ 10) to verify physical cash against theoretical cash drawer total.

#### 5. Partner Capital & Profit Sharing (`/partners/`)
- **Partner Accounts**: Track capital contributions from business partners.
- **Profit Allocation**: Configure percentage share of operational net earnings.
- **Drawings & Statements**: Record partner cash drawings, generate printable statements, and download vector PDF statements.

#### 6. Reports & Analytics (`/reports/`)
- **Sales Analytics**: Daily and monthly sales totals by brand group.
- **Product Sales Performance**: Best-selling items and inventory turnover rates.
- **Credit Aging Schedules**: Track retailer credit exposure over 30, 60, and 90+ day intervals.

---

## 2. Identified Missing Features & Gaps

Based on comprehensive static analysis of the codebase, the following gaps are present:

1. **Role-Based Access Control (RBAC)**:
   - The application currently operates with a single unified desktop session. There is no fine-grained role segregation (e.g., Sales Operator vs. Accountant vs. Managing Partner). Any user with physical access can navigate between sales, godown stock, and partner profit statements.
2. **Missing Reference Excel Import Workbook**:
   - `reference/Daily Sale Calculate All GR.xlsm` is referenced by `products/management/commands/import_excel_products.py` and `import_gold_mark_products.py`, but the physical file is absent from the repository. This causes 3 unit test errors in `products.tests.ExcelProductImportTests`.
3. **Automated Database Backup Scheduler**:
   - Manual snapshot backups exist (`db_backup_before_exe_build.sqlite3`), but there is no integrated background cron or automated daily backup mechanism to export SQLite snapshots to external drives or cloud storage.
4. **Cloud / Central Headquarters Sync**:
   - The desktop application operates entirely on a local SQLite database with no network synchronization adapter to upload daily closing summaries to a centralized headquarters database.

---

## 3. Potential Improvement Opportunities

| Area | Current Implementation | Recommended Improvement |
| :--- | :--- | :--- |
| **Authentication & RBAC** | Single open session without user logins | Implement Django Auth with distinct groups: `Salesman`, `Godown Manager`, `Accountant`, `Admin`. |
| **Data Synchronization** | Isolated local SQLite database | Add a lightweight JSON REST sync worker to sync daily summaries to a secure remote cloud endpoint. |
| **Automated Backups** | Manual file copying | Implement an automatic backup routine in `launcher.py` that zips `%LOCALAPPDATA%\Dealer Management\db.sqlite3` on every startup/shutdown. |
| **Excel Reference Fixture** | Missing `.xlsm` file causing 3 test errors | Provide a mock Excel fixture in `products/tests/fixtures/` to restore 100% test passing in `products.tests`. |
| **Barcode / Scanner Input** | Keyboard-only input | Add USB barcode scanner support to the Daily Sales grid for instantaneous carton picking. |
