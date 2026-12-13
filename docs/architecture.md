# System Architecture & Technical Design

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Runtime**: Python 3.12 (64-bit) / Django 6.1 / Windows Desktop (PyInstaller / pywebview)  
**Author**: Senior Software Architect & Technical Documentation Engineer  

---

## 1. Project Overview & Business Purpose

**Aafia Enterprise (NDZ Dealer Management)** is an on-premise transactional distribution enterprise system designed for high-volume Fast-Moving Consumer Goods (FMCG) distribution agencies in Bangladesh. It manages FMCG brand portfolios (such as *New Zealand Dairy*, *BD Foods*, and *Gold Mark*), providing:
- High-speed daily sales recording across delivery routes.
- Dual-unit packaging calculations (cartons, cases, and loose pieces).
- Godown warehouse stock balancing and physical reconciliation.
- Multi-brand customer/dealer credit accounting.
- Standalone retail delivery memo printing and ReportLab vector PDF export.
- Human capital management, working-day attendance, Friday holiday/overtime pay, loans, deductions, and KYC records.
- Partner capital contribution and profit-sharing accounting.

---

## 2. High-Level Architecture

The system implements a **Hybrid Multi-Tenancy Architecture**:
1. **Isolated Business Group Workspaces**: Brand operations (catalogs, warehouse godown stock, daily sales sheet, cash reconciliation, and partner accounts) are partitioned by `Group` (`dealers.models.Group`).
2. **Universal Standalone Enterprise Modules**: High-level cross-cutting operations that encompass all customers and company staff are decoupled into standalone modules accessible directly from the Group Select portal (`/groups/`):
   - **Shop Credit Management** (`/credit/`)
   - **Dedicated Memo Generator** (`/memos/`)
   - **Universal Payroll & Human Capital** (`/payroll/`)

```mermaid
graph TD
    Client[Desktop Browser / pywebview] --> HTTP[HTTP Localhost:8000]
    HTTP --> Middleware[Django Middleware Stack]
    Middleware --> URLs[config.urls Root Router]

    subgraph "Application Routing"
        URLs --> Landing[Home & Landing / /landing/]
        URLs --> GroupSelect[Group Selection /groups/]

        subgraph "Universal Standalone Modules"
            GroupSelect --> CreditMgt[Credit Management /credit/]
            GroupSelect --> MemoGen[Memo Generator /memos/]
            GroupSelect --> PayrollSys[Universal Payroll /payroll/]
        end

        subgraph "Brand Group Workspace Isolation"
            GroupSelect --> OpenGroup[Open Brand Workspace /groups/:id/open/]
            OpenGroup --> Godown[Godown Stock /godown-stock/]
            OpenGroup --> Products[Product Setup /product-setup/]
            OpenGroup --> DailySales[Daily Sales Register /daily-sales/]
            OpenGroup --> Summary[Daily Summary /daily-summary/]
            OpenGroup --> Partners[Partner Accounts /partners/]
            OpenGroup --> Reports[Business Analytics /reports/]
        end
    end

    subgraph "Persistence Layer"
        CreditMgt & MemoGen & PayrollSys & Godown & DailySales & Partners --> ORM[Django ORM]
        ORM --> SQLite[(SQLite3 Database)]
        SQLite -.-> DesktopData[%LOCALAPPDATA%/Dealer Management/db.sqlite3]
    end
```

---

## 3. Directory Layout & Folder Structure

```text
c:\NDZ Dealer management\
├── config/                      # Django project-level settings, URLs, WSGI, ASGI, runtime
│   ├── runtime.py               # Desktop environment detection & storage path resolution
│   ├── settings.py              # Core Django settings (INSTALLED_APPS, MIDDLEWARE, DB)
│   ├── urls.py                  # Root URL configuration and routing
│   └── wsgi.py / asgi.py        # Gateway interfaces
├── dealers/                     # Business groups, universal credit & delivery memo management
│   ├── models.py                # Group, Route, Dealer, DealerPayment, DealerCredit, CreditMemo
│   ├── views.py                 # Group selection, credit accounts, and memo views
│   ├── context.py               # group_context processor for sidebar & standalone detection
│   └── pdf.py                   # ReportLab PDF invoice generation for memos
├── godown_stock/                # Central godown inventory tracking
│   ├── models.py                # GodownStockReceipt
│   ├── views.py                 # Stock view, addition, history, and challan tracking
│   └── services.py              # Daily inventory reconciliation routines
├── inventory/                   # Product inventory & stock transaction management
│   └── models.py                # Damage, StockTransaction
├── partners/                    # Partner capital investments, drawings & profit-share ledgers
│   ├── models.py                # BusinessPartner, PartnerTransaction
│   └── views.py                 # Capital dashboards, transaction insert, and PDF statements
├── payroll/                     # Universal staff payroll, attendance calendar & KYC
│   ├── models.py                # Employee, MonthlySalary, SalaryPayment, Advance, Incident
│   ├── views.py                 # Roster, profile, attendance, payments, advances, slips
│   ├── services.py              # Working days, Friday overtime & deduction algorithms
│   ├── pdf.py                   # ReportLab payslips and monthly salary sheet PDFs
│   └── excel.py                 # OpenPyXL monthly payroll spreadsheet exporter
├── products/                    # Brand product catalog, unit pricing & packaging specs
│   ├── models.py                # Product, Category, ProductPriceHistory
│   └── views.py                 # Setup catalog, pricing updates, and category management
├── reports/                     # Business analytics, sales reports, godown reports & ledgers
│   └── views.py                 # Monthly/daily performance reports and summaries
├── sales/                       # Daily sales entry sheets, memo billing, transaction ledgers
│   ├── models.py                # SalesTransaction, SalesItem, CurrencyCount
│   └── views.py                 # High-speed sales sheet, pending queue, and daily summary
├── static/                      # Static assets
│   ├── css/site.css             # Unified enterprise design system (4,600+ lines)
│   ├── js/                      # Modular vanilla JS (sales.js, godown_stock.js, sidebar.js)
│   └── images/                  # Brand logos, icons, and graphic assets
├── templates/                   # Clean HTML5 UI templates rendered with Django templating
│   ├── base_app.html            # Main application shell with dynamic context-aware sidebars
│   ├── dashboard.html           # Group dashboard
│   ├── home.html                # Public landing page
│   ├── dealers/                 # Credit management & memo templates
│   ├── godown_stock/            # Warehouse inventory templates
│   ├── groups/                  # Group selection and creation templates
│   ├── partners/                # Partner ledger and statement templates
│   ├── payroll/                 # Staff directory, attendance calendar, salary sheets
│   ├── products/                # Product catalog & pricing templates
│   ├── reports/                 # Analytical report templates
│   └── sales/                   # Daily sales sheet and summary templates
├── dist/                        # Packaged Windows desktop application binaries
│   └── Dealer Management/       # PyInstaller output with isolated _internal directory
├── docs/                        # Complete technical & architectural documentation
├── launcher.py                  # Windows desktop executable entry point & lifecycle manager
├── manage.py                    # Django management runner
├── requirements.txt             # Declared Python dependencies
├── Dealer Management.spec       # PyInstaller build specification
└── Dealer Management.iss        # Inno Setup Windows installer compiler script
```

---

## 4. Frontend & Backend Architecture

### Backend Architecture
- **Framework**: Django 6.1 (MTV: Model-Template-View pattern).
- **Execution Mode**:
  - *Development*: Standard `python manage.py runserver` using local workspace `db.sqlite3` and `media/`.
  - *Production Desktop*: Packaged with PyInstaller via `launcher.py`. Runtime storage is redirected by `config/runtime.py` to `%LOCALAPPDATA%\Dealer Management\`:
    - Database: `%LOCALAPPDATA%\Dealer Management\db.sqlite3`
    - Media: `%LOCALAPPDATA%\Dealer Management\media\`
    - Logs: `%LOCALAPPDATA%\Dealer Management\logs\launcher.log`
- **Session & Group State**:
  - The currently active group is stored in the Django session (`request.session["active_group_id"]`).
  - Active group is resolved automatically by `dealers.views._ensure_group(request)`.
  - Global context processor `dealers.context.group_context(request)` exposes `active_group`, `standalone_module`, `is_universal_module`, and universal entity counts to all templates.

### Frontend Architecture
- **Rendering Pattern**: Server-Side Rendering (SSR) via Django's Template Engine (`django.template.backends.django.DjangoTemplates`).
- **Styling Architecture**: Self-contained CSS3 design system in `static/css/site.css`. Built upon:
  - IBM Carbon design hierarchy (flat borders, charcoal typography, high contrast).
  - Stripe financial tables and tabular numerics (`font-variant-numeric: tabular-nums`).
  - Airtable structured data grids.
  - Vercel minimalist elevation and monochrome controls.
- **Client Scripting**: Vanilla JavaScript (ES6+) structured into modular, event-driven components with no heavy frontend frameworks (no React, Vue, or Angular dependencies).

---

## 5. Data Flow & Transaction Lifecycle

### A. Daily Route Sales Flow
1. **Entry**: Salesperson/operator selects the delivery route and enters carton and piece quantities in `/daily-sales/`.
2. **Staging / Queue**: Sales items are staged in `SalesTransaction(status='Pending')`.
3. **Audit**: Operator reviews the staged transactions in `/daily-sales/pending/`.
4. **Posting**: When confirmed, `sales.services` atomically:
   - Updates `Dealer.current_balance` for credit transactions.
   - Creates `DealerTransaction` ledger entries.
   - Decrements stock from `godown_stock.models.GodownStockReceipt`.
   - Transitions `SalesTransaction.status` to `'Completed'`.

### B. Universal Payroll & Attendance Flow
1. **Attendance Marking**: Attendance is logged per employee per day (`AttendanceRecord`).
2. **Formula Engine**: `payroll.services.get_employee_month_salary()` calculates:
   - Total Days in Month − Total Fridays = Working Days.
   - Base Salary ÷ Working Days = Per-Day Salary.
   - Friday work recorded as Overtime (+Per-Day Salary).
   - Weekday absence deducted (-Per-Day Salary).
3. **Disbursement**: When payments are issued via `/payroll/payments/new/`, `SalaryPayment` records are created, reducing `remaining_salary`.

---

## 6. API & URL Structure

The application operates predominantly via standard HTTP form submissions and server-rendered views. In addition, internal JSON endpoints provide dynamic UI data:

| Endpoint Path | HTTP Method | Handler | Purpose |
| :--- | :---: | :--- | :--- |
| `/` | `GET` | `products.views.home` | Public landing page |
| `/groups/` | `GET` | `dealers.views.group_select` | Group selection portal & universal module hub |
| `/groups/<id>/open/` | `GET` | `dealers.views.open_group` | Switch active brand group workspace |
| `/credit/` | `GET` | `dealers.views.dealer_list` | Master dealer/shop credit directory |
| `/credit/dealers/<id>/payment/` | `GET`, `POST` | `dealers.views.dealer_payment` | Log credit repayment |
| `/credit/dealers/<id>/statement/` | `GET` | `dealers.views.dealer_statement` | View customer account ledger & statement |
| `/memos/` | `GET` | `dealers.views.memo_list` | Universal memo list |
| `/memos/new/` | `GET`, `POST` | `dealers.views.memo_create` | Create new delivery memo |
| `/memos/<id>/pdf/` | `GET` | `dealers.views.memo_pdf` | Generate ReportLab vector PDF invoice |
| `/godown-stock/` | `GET` | `godown_stock.views.godown_stock` | Warehouse inventory table |
| `/godown-stock/add/` | `GET`, `POST` | `godown_stock.views.add_stock` | Inward stock receipt entry |
| `/product-setup/` | `GET`, `POST` | `products.views.product_setup` | Product catalog and pricing setup |
| `/daily-sales/` | `GET`, `POST` | `sales.views.sales_entry` | Daily sales grid |
| `/daily-sales/pending/` | `GET`, `POST` | `sales.views.pending_sales` | Staged sales queue |
| `/daily-summary/` | `GET` | `sales.views.daily_summary` | End-of-day sales reconciliation |
| `/partners/` | `GET` | `partners.views.ledger_view` | Partner capital investment ledger |
| `/payroll/` | `GET` | `payroll.views.dashboard` | Universal payroll dashboard |
| `/payroll/employees/` | `GET` | `payroll.views.employee_list` | Employee directory with KPI cards |
| `/payroll/employees/<id>/` | `GET` | `payroll.views.employee_detail` | Employee detail tabs & KYC documents |
| `/payroll/salary-sheet/` | `GET` | `payroll.views.salary_sheet` | Monthly enterprise salary sheet |
| `/payroll/payments/new/` | `GET`, `POST` | `payroll.views.payment_create` | Issue salary payment installment |
| `/payroll/advances/` | `GET`, `POST` | `payroll.views.advance_list` | Staff loan and advance management |
