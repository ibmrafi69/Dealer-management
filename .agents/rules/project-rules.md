# Mandatory Project Rules & Agent Directives

These project rules are binding on all developers, automated systems, and AI agents operating within the **Aafia Enterprise (NDZ Dealer Management)** repository.

---

## 1. Follow Existing Project Architecture

1. **Preserve Hybrid Multi-Tenancy**:
   - The separation between **Isolated Brand Groups** (*New Zealand Dairy*, *BD Foods*, *Gold Mark*) and **Universal Standalone Modules** (*Credit Management*, *Memo Generator*, *Salary Management*) is fundamental to the system.
   - Never force a standalone module to require an active brand group, and never leak brand-isolated catalog or stock records across different groups.
2. **Adhere to Context & Routing Systems**:
   - Respect `dealers.context.group_context` for dynamic sidebar switching in `templates/base_app.html`.
   - Keep standalone sidebar menus (`Credit Menu`, `Memo Menu`, `Salary Menu`) synchronized with their respective `← Back to Groups` navigation.

---

## 2. Preserve Existing Functionality & Legacy Routes

1. **Zero Regression Guarantee**:
   - Never break, alter, or silently remove existing operational views, forms, or mathematical calculations.
2. **Attendance & Payroll Mathematical Invariants**:
   - Working Days Formula:
     $$\text{Working Days} = \text{Total Days in Month} - \text{Total Fridays}$$
   - Per-Day Salary Formula:
     $$\text{Per-Day Salary} = \frac{\text{Monthly Base Salary}}{\text{Working Days}}$$
   - Friday is an automatic enterprise holiday; working on Friday is counted as **Overtime** and credited to salary ($\text{Overtime Days} \times \text{Per-Day Salary}$).
   - Weekday absence (Saturday through Thursday) incurs a daily deduction ($\text{Absent Days} \times \text{Per-Day Salary}$).
   - These formulas are core business requirements and must not be altered.
3. **Backward Compatibility**:
   - Preserve legacy URL aliases (e.g., `/memo-generator/` redirecting to `/memos/`, `/credit/memos/` legacy routes).

---

## 3. Read Documentation Before Making Changes

1. **Mandatory Documentation Consultation**:
   - Before implementing any change, feature, or refactoring, consult the relevant technical manual in `docs/`:
     - [docs/architecture.md](file:///c:/NDZ%20Dealer%20management/docs/architecture.md) — System boundaries, routing, and data flow.
     - [docs/design-system.md](file:///c:/NDZ%20Dealer%20management/docs/design-system.md) — Colors, typography, tables, and UI tokens.
     - [docs/frontend-guidelines.md](file:///c:/NDZ%20Dealer%20management/docs/frontend-guidelines.md) — UI/UX and accessibility rules.
     - [docs/features.md](file:///c:/NDZ%20Dealer%20management/docs/features.md) — Existing feature specifications and known gaps.
     - [docs/testing-guidelines.md](file:///c:/NDZ%20Dealer%20management/docs/testing-guidelines.md) — Test suite breakdown and commands.
2. **Keep Documentation Synchronized**:
   - Whenever any code, UI, or configuration change is made, update the corresponding documentation files in `docs/` and log the modification in `docs/features.md`.

---

## 4. Never Expose Secrets & Protect Data Isolation

1. **Data Isolation in Desktop Runtime**:
   - In production desktop execution, transactional data and employee media are stored in `%LOCALAPPDATA%\Dealer Management\` (`db.sqlite3` and `media/`).
   - Never package or hardcode sensitive customer financial records, employee NID/passport scans, or live databases into public distributions.
2. **No Secret Commitments**:
   - Keep secret keys, encryption tokens, and local configuration outside version-controlled source files.

---

## 5. Test Changes Before Reporting Completion

1. **Mandatory Test Verification**:
   - Before reporting any task complete, execute the automated test suites using the virtual environment runner:
     ```powershell
     # Run tests for touched modules (e.g., dealers and payroll)
     .\venv\Scripts\python.exe manage.py test dealers payroll

     # Run comprehensive core test suite (160 tests)
     .\venv\Scripts\python.exe manage.py test dealers godown_stock inventory sales payroll reports partners
     ```
2. **Zero Failures Requirement**:
   - Ensure that all 160 core automated tests pass with exit code `0` (`OK`). Do not declare a task finished if regressions or broken assertions are introduced.

---

## 6. Ask Before Destructive Operations & Packaging Rules

1. **Strict Packaging Constraint (Do NOT Build EXE Unprompted)**:
   - **CRITICAL**: Never invoke PyInstaller or rebuild `dist\Dealer Management\Dealer Management.exe` unless the user explicitly gives the command (e.g., *"EXE FILE KOR"*).
   - For UI, template, or code updates, sync the modified files directly into:
     `dist\Dealer Management\_internal\`
2. **Destructive UI Guards**:
   - Any UI feature that deletes an employee profile, deletes a business group, or wipes transactional ledgers must require the operator to type `"YES"` in a modal dialog before proceeding.
3. **Database Migrations & Resets**:
   - Always prompt and obtain user authorization before applying irreversible database schema migrations, dropping tables, or executing data flush commands.
