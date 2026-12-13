---
name: qa-tester
description: Execute automated test suites, verify Django system and migration checks, test critical transactional interactions, inspect desktop runtime logs, and report test outcomes with precision.
---

# QA Tester Skill Guide

This skill governs automated testing, quality assurance, test execution, regression verification, and runtime diagnostics for the **Aafia Enterprise (NDZ Dealer Management)** application.

---

## 1. Core Responsibilities

- **Run Automated Test Suites**: Execute the Django test runner across all application test modules using PowerShell in the local virtual environment.
- **Execute System & Migration Checks**: Run Django diagnostic commands (`manage.py check`, `manage.py showmigrations`) to verify project health.
- **Validate Critical User Interactions**: Test multi-step business transactions (daily route sales posting, stock challan entry, payroll attendance marking, salary disbursement).
- **Inspect Error Logs**: Check desktop launcher logs (`%LOCALAPPDATA%\Dealer Management\logs\launcher.log` or fallback `%TEMP%`) to diagnose runtime exceptions.
- **Accurately Report Test Outcomes**: Report exact test counts, execution time, pass/fail status, and pinpoint root causes for any failed assertions.

---

## 2. Test Execution Commands & Environment

The test environment runs on Windows PowerShell using the dedicated virtual environment runner:
`.\venv\Scripts\python.exe manage.py test`

### A. Full Verified Core Test Suite (160 Tests)
Always run the 160 core tests covering all primary business apps:
```powershell
.\venv\Scripts\python.exe manage.py test dealers godown_stock inventory sales payroll reports partners
```
*Expected Result: `Ran 160 tests in ~10s ... OK`*

### B. Module-Specific Test Commands
```powershell
# Payroll & Attendance calculations (working days, overtime, loans, KYC)
.\venv\Scripts\python.exe manage.py test payroll

# Group isolation, credit management, delivery memos, and bulk resets
.\venv\Scripts\python.exe manage.py test dealers

# Daily sales register, route entry, currency denomination counter
.\venv\Scripts\python.exe manage.py test sales

# Godown warehouse inventory, stock in, challan deletion, valuation
.\venv\Scripts\python.exe manage.py test godown_stock

# Partner capital accounts, investments, drawings, profit sharing
.\venv\Scripts\python.exe manage.py test partners

# Warehouse damage tracking & product breakage
.\venv\Scripts\python.exe manage.py test inventory

# Analytical reports & monthly sales metrics
.\venv\Scripts\python.exe manage.py test reports
```

### C. System Sanity & Migration Verification
```powershell
# Verify system integrity and silence count
.\venv\Scripts\python.exe manage.py check

# Check migration status across all apps
.\venv\Scripts\python.exe manage.py showmigrations
```

---

## 3. Known Discrepancies & Test Handling Rules

### `products.tests.ExcelProductImportTests`
When running `python manage.py test products`:
- 24 tests pass.
- 3 tests fail with `CommandError: Workbook not found: reference\Daily Sale Calculate All GR.xlsm`.
- **Diagnosis**: These 3 tests depend on a legacy external Excel workbook that is not included in the repository. This is an expected external dependency issue, not a code defect in the core application.
- **Rule**: When evaluating overall system health, run the verified 160-test suite across the remaining 7 business apps.

---

## 4. Quality Verification Procedure

1. **Pre-Execution Check**: Ensure the virtual environment Python interpreter (`.\venv\Scripts\python.exe`) is accessible.
2. **Execute Targeted Test**: Run tests specifically for the modified app first.
3. **Execute Regression Suite**: Run the 160-test suite to ensure zero regressions across other apps.
4. **Log Inspection**: If investigating a runtime or desktop failure, read the latest log entries:
   ```powershell
   Get-Content "$env:LOCALAPPDATA\Dealer Management\logs\launcher.log" -Tail 50
   ```
5. **Report Deliverable**:
   - Total tests executed.
   - Total tests passed.
   - Total errors/failures (if any) with exact traceback and file/line references.
   - Clear confirmation of system stability.
