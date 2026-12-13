# Backend & General Coding Standards

These coding standards apply to all Python, Django, database, and backend service implementations in the **Aafia Enterprise (NDZ Dealer Management)** application.

---

## 1. Clean Code & Architecture Principles

1. **Layered Separation of Concerns**:
   - **Views (`views.py`)**: Handle HTTP request validation, call domain services, manage flash messages, and return HTTP responses or template renders. Views must not contain dense business math or raw database reconciliation queries.
   - **Services (`services.py`)**: House complex calculations (e.g., working day formulas, salary calculations, stock balances, Challan validations).
   - **Models (`models.py`)**: Define relational schema, database constraints, audit timestamps, and model-level validation (`clean()`).
   - **Exporters (`pdf.py`, `excel.py`)**: Isolate ReportLab PDF formatting and OpenPyXL spreadsheet generation.
2. **PEP 8 Compliance & Code Formatting**:
   - Adhere strictly to PEP 8 standards (4-space indentation, max line length 120 characters, descriptive docstrings for public functions).
   - Explicitly import classes and functions; avoid wildcard imports (`from module import *`).
3. **Mathematical Precision with Decimals**:
   - Never use standard floating-point numbers (`float`) for currency or financial transactions.
   - Always import and use `Decimal` from the `decimal` module:
     ```python
     from decimal import Decimal
     ZERO = Decimal("0.00")
     amount = Decimal(str(raw_value)).quantize(Decimal("0.01"))
     ```

---

## 2. Maintainable Architecture & Hybrid Multi-Tenancy

1. **Multi-Tenancy Scoping**:
   - Brand group workspaces (catalog, godown stock, daily sales sheet, daily summary, partner accounts) must strictly scope records to `dealers.models.Group`.
   - Always resolve the group in group-scoped views via:
     ```python
     group = _ensure_group(request)
     if not group:
         return redirect("group-select")
     ```
2. **Universal Standalone Modules**:
   - **Credit Management** (`/credit/`), **Memo Generator** (`/memos/`), and **Salary Management** (`/payroll/`) are enterprise-wide universal modules.
   - Do not re-isolate these three standalone modules under individual business groups.
   - All sidebar routing flows through `dealers.context.group_context(request)`. Ensure new standalone endpoints are recognized in `_detect_standalone_module(path)`.

---

## 3. Meaningful Naming Conventions

1. **Models**:
   - Use singular PascalCase: `GodownStockReceipt`, `SalesTransaction`, `MonthlySalary`, `EmployeeDocument`.
2. **Views & Functions**:
   - Use descriptive snake_case verbs indicating action and resource:
     `employee_list`, `employee_create`, `salary_sheet`, `add_stock`, `reset_group_sales`.
3. **URL Route Names**:
   - Use kebab-case namespaced by app:
     `payroll:employee-detail`, `payroll:payment-create`, `godown_stock:godown-add-stock`, `sales:daily-summary`.
4. **HTML Template Names**:
   - Use snake_case reflecting the model and action:
     `employee_list.html`, `employee_detail.html`, `add_stock.html`, `daily_summary.html`.

---

## 4. Code Reusability & DRY Guidelines

1. **Shared Calculation Services**:
   - Reusable financial calculations (such as staff advance loan balance tallies or monthly net payable) must live in `payroll.services` (`get_employee_advance_summary`, `get_employee_month_salary`). Do not duplicate salary math across views.
2. **Context Processors**:
   - Global application data (active brand group, active module, total entity counts, standalone flags) must be injected exclusively through `dealers.context.group_context`.
3. **Base App Shell**:
   - All standard pages must extend `templates/base_app.html` using structured blocks: `{% block title %}`, `{% block content %}`, and `{% block extra_scripts %}`.

---

## 5. Proper Error Handling & Transaction Integrity

1. **Atomic Database Mutations**:
   - Any operation that updates multiple tables simultaneously (e.g., posting daily sales, deducting godown inventory, disbursing salary payments, or adjusting advance loans) must be wrapped in `django.db.transaction.atomic()`:
     ```python
     from django.db import transaction

     with transaction.atomic():
         # perform stock decrement
         # create ledger entry
         # update transaction status
     ```
2. **Model-Level Invariant Validation**:
   - Implement `clean()` on models to prevent invalid states before saving:
     - Check duplicate codes or names (`Group`, `Route`, `Employee`).
     - Disallow deletion of non-empty groups (`Group.is_empty`).
     - Block negative disbursements or zero-carton transactions where prohibited.
3. **Safe Desktop Output Streaming**:
   - The desktop executable runs without a visible console (`console=False`), which sets `sys.stdout` and `sys.stderr` to `None`.
   - Never write bare `print()` calls that can crash the GUI; always log via Python's `logging` module or `OutputLogger` in `launcher.py`.

---

## 6. Dependency & Package Management

1. **Avoid Unnecessary External Dependencies**:
   - Rely on the standard library and declared project dependencies (`Django`, `openpyxl`, `reportlab`, `pywebview`).
   - Do not add heavy or unapproved third-party packages, node/npm modules, or redundant utility libraries.
2. **Packaging Compatibility**:
   - Ensure any new Python module or dependency is compatible with PyInstaller packaging (`Dealer Management.spec`) and Windows 64-bit runtime.
