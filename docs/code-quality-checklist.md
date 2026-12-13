# Code Quality & Architectural Review Checklist

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Applicability**: Pre-merge and pre-completion audit for all code, templates, and database interactions.

---

## 1. Architecture & Multi-Tenancy Boundary

- [ ] **Multi-Tenancy Scoping**: Are brand group views (`godown_stock`, `sales`, `products`, `partners`, `reports`) strictly scoped to `dealers.models.Group`?
- [ ] **Group Resolution**: Is `_ensure_group(request)` invoked at the beginning of all brand-scoped view functions?
- [ ] **Universal Decoupling**: Do standalone universal modules (`/credit/`, `/memos/`, `/payroll/`) operate globally without requiring an active brand group context?
- [ ] **Sidebar Routing**: Does `dealers.context.group_context(request)` correctly detect the path in `_detect_standalone_module(path)` and render the appropriate sidebar (`Credit Menu`, `Memo Menu`, `Salary Menu`)?
- [ ] **Data Isolation**: Are production database and media paths correctly resolved via `config/runtime.py` to `%LOCALAPPDATA%\Dealer Management\`?

---

## 2. Mathematical Precision & Financial Calculations

- [ ] **Strict Decimal Usage**: Are all currency figures (৳ BDT), loan balances, product rates, and salary computations using Python's `Decimal`, never `float`?
- [ ] **Explicit Quantization**: Is `.quantize(Decimal("0.01"))` or explicit rounding applied to monetary values to prevent fractional paisa drift?
- [ ] **Payroll Mathematical Invariant**:
  $$\text{Working Days} = \text{Total Days in Month} - \text{Total Fridays in Month}$$
  $$\text{Per-Day Salary} = \frac{\text{Monthly Base Salary}}{\text{Working Days}}$$
  Does the payroll service enforce this exact formula?
- [ ] **Overtime & Absence Credits**:
  - Friday duty credited as Overtime: $\text{Overtime Days} \times \text{Per-Day Salary}$ added to gross salary?
  - Weekday absence (non-Fridays) deducted: $\text{Absent Days} \times \text{Per-Day Salary}$ subtracted from gross salary?
- [ ] **Advance Loan Adjustments**: Are advance loans tracked atomically via `adjusted_amount` and capped so that total adjustments never exceed the disbursed loan amount?

---

## 3. Database Transactions & Query Optimization

- [ ] **Atomic Multi-Table Writes**: Are all multi-step database mutations (sales posting, inventory deduction, challan receipts, salary disbursements) enclosed in `with transaction.atomic():`?
- [ ] **N+1 Query Elimination**: Are queries iterating related foreign keys in templates utilizing `select_related()` (for `ForeignKey`) or `prefetch_related()` (for `ManyToMany` or reverse relations)?
- [ ] **Database Aggregation**: Are totals computed via ORM aggregation functions (`Sum`, `Count`) rather than iterating full Python lists?
- [ ] **Model Invariant Validation**: Does the model implement `clean()` to enforce business validation (e.g., uniqueness of codes, non-negative amounts, blocking deletion of non-empty groups)?

---

## 4. Frontend UI/UX & Design System Conformance

- [ ] **CSS Token Usage**: Are styles referencing CSS Custom Properties in `static/css/site.css` (`--primary: #0f62fe`, `--ink-strong: #161616`, `--surface: #ffffff`, `--line: #e0e0e0`) rather than arbitrary hardcoded hex codes?
- [ ] **Tabular Numerics**: Do all numeric, currency, carton, and balance table columns enforce `font-variant-numeric: tabular-nums` and right alignment (`text-align: right`)?
- [ ] **Action Button Uniformity**: Do table action button suites (`Profile`, `Edit`, `+ Pay`, `Delete`) share identical height (`31px`), padding (`0 10px`), and font size (`12px`)?
- [ ] **Status Badges**: Are status pills using `.status-pill` with the 6px dot indicator and matching semantic background/border tokens?
- [ ] **Segmented Tabs**: Do tab navigation bars have crisp 1px borders, active tab states, and hover elevation highlights?

---

## 5. Accessibility (a11y) & Interaction Quality

- [ ] **Semantic Markup**: Are buttons built with native `<button>` or `<a>` tags and modals with native HTML5 `<dialog>` elements?
- [ ] **Focus Visible Rings**: Is `:focus-visible` outline preserved (`outline: 3px solid rgba(37, 99, 235, 0.25)`) for keyboard navigators?
- [ ] **Keyboard Data Entry**: Does `static/js/prevent_enter_submit.js` suppress premature form submission on rapid tabular data entry grids?
- [ ] **Color Contrast**: Does normal body text achieve a contrast ratio $\ge 4.5:1$ against the white surface background?

---

## 6. Security & Safe Execution

- [ ] **CSRF Protection**: Do all state-modifying POST forms include `{% csrf_token %}`?
- [ ] **Safe Deletion Modals**: Are destructive deletions (employees, groups, ledger wipes) gated behind a modal dialog requiring the operator to type `"YES"`?
- [ ] **Desktop Safe Logging**: Are logging calls directed safely to `OutputLogger` in `launcher.py` without unhandled `print()` calls that can crash non-console Windows GUI processes?
- [ ] **Upload File Sanitization**: Are uploaded employee KYC files (NIDs, passports, photos) restricted to allowed document types and stored in dedicated subdirectories?
