---
name: code-reviewer
description: Review Python backend code, Django views, models, services, and queries, identify bugs and code smells, detect multi-tenancy leaks, and ensure financial calculation precision and architectural integrity.
---

# Code Reviewer Skill Guide

This skill governs the inspection, architectural verification, and quality audit of all backend Python source code, Django ORM interactions, database models, and service layers in the **Aafia Enterprise (NDZ Dealer Management)** application.

---

## 1. Core Responsibilities

- **Review Backend Code**: Review Python modules across `dealers/`, `products/`, `sales/`, `godown_stock/`, `inventory/`, `partners/`, `payroll/`, and `reports/`.
- **Identify Bugs & Code Smells**: Detect unhandled exceptions, raw SQL injection risks, N+1 query bottlenecks, and floating-point math inaccuracies.
- **Enforce Decimal Precision**: Ensure all financial figures (currencies, carton conversions, loan balances) use `Decimal` from the `decimal` module, never `float`.
- **Verify Multi-Tenancy Isolation**: Confirm that brand group workspaces strictly scope records to `dealers.models.Group`, preventing data cross-contamination.
- **Protect Standalone Universal Modules**: Ensure that *Credit Management* (`/credit/`), *Memo Generator* (`/memos/`), and *Salary Management* (`/payroll/`) remain enterprise-wide and do not falsely depend on active group context.
- **Enforce Safe Concurrency & Atomicity**: Verify that multi-table write operations (sales postings, stock deductions, salary disbursements) are enclosed within `django.db.transaction.atomic()`.

---

## 2. Review Checklist & Heuristics

### A. Mathematical Accuracy & Types
- [ ] Are financial calculations performed exclusively with `Decimal`?
- [ ] Is `.quantize(Decimal("0.01"))` or explicit rounding applied to avoid fractional paisa drift?
- [ ] Does payroll calculation strictly adhere to the invariant formula:
  $$\text{Working Days} = \text{Days in Month} - \text{Total Fridays}$$
  $$\text{Per-Day Salary} = \frac{\text{Monthly Base Salary}}{\text{Working Days}}$$
- [ ] Is Friday duty credited as Overtime (+Per-Day Salary) and scheduled weekday absence deducted (-Per-Day Salary)?

### B. Multi-Tenancy & Group Scoping
- [ ] In group-scoped views, is `_ensure_group(request)` invoked at the start of the view?
- [ ] Are ORM queries for `Product`, `GodownStockReceipt`, and `SalesTransaction` filtered by `group=group`?
- [ ] In standalone modules (`/credit/`, `/memos/`, `/payroll/`), are queries intentionally global/universal rather than restricted to a single brand group?

### C. Database Performance & Atomicity
- [ ] Are multi-table updates (e.g. daily sales batch commit, payroll disbursement) wrapped in `with transaction.atomic():`?
- [ ] Are querysets utilizing `select_related()` or `prefetch_related()` where foreign keys (`employee`, `dealer`, `product`) are iterated in templates?
- [ ] Are bulk aggregate operations (`Sum`, `Count`) utilized instead of loading all objects into memory for summation?

### D. Security & Safe Execution
- [ ] Are all state-modifying requests (`POST`) protected by Django's CSRF token (`{% csrf_token %}`)?
- [ ] Are destructive actions protected by confirmation validation (e.g. `confirm_phrase == "YES"`)?
- [ ] Are file uploads (employee KYC photos, PDFs) strictly sanitized and validated against allowed MIME types?
- [ ] Are logs generated safely without crashing non-console Windows GUI processes (`sys.stdout is None`)?

---

## 3. Review Workflow & Deliverables

1. **Static Analysis**: Read targeted Python files with `read_file` or check patterns with `run_command`.
2. **Consult Architectural Specs**: Refer to [docs/architecture.md](file:///c:/NDZ%20Dealer%20management/docs/architecture.md) and [.agents/rules/coding-standards.md](file:///c:/NDZ%20Dealer%20management/.agents/rules/coding-standards.md).
3. **Formulate Review Findings**: Structure feedback into:
   - **Critical Bugs**: High risk of data corruption, floating-point drift, or multi-tenancy leaks.
   - **Performance Warnings**: N+1 queries, unindexed filters, or missing atomic blocks.
   - **Clean Code Improvements**: Naming discrepancies, dead code, or DRY violations.
   - **Actionable Recommendations**: Clear, drop-in replacement Python code.
