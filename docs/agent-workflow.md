# Autonomous Development Workflow Manual

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Author**: Senior Autonomous Software Engineer  
**Applicability**: Mandatory for all AI agents, automated development systems, and human developers.

---

## 1. Overview & Workflow Philosophy

This workflow establishes an eight-phase operational framework ensuring that all modifications to **Aafia Enterprise** are methodically researched, audited, implemented, tested, and verified before being reported as complete.

```mermaid
flowchart TD
    P1[Phase 1: INSPECT<br/>Understand architecture & files] --> P2[Phase 2: AUDIT<br/>Identify bugs, UI & performance issues]
    P2 --> P3[Phase 3: PLAN<br/>Prioritize tasks, map files & assess risks]
    P3 --> P4[Phase 4: IMPLEMENT<br/>Apply Agent Skills & Project Rules]
    P4 --> P5[Phase 5: EXECUTE<br/>Run test suites & build sanity checks]
    P5 --> P6[Phase 6: VERIFY<br/>Validate UX, keyboard flows & errors]
    P6 --> P7[Phase 7: IMPROVE<br/>Refactor findings & re-run tests]
    P7 --> P8[Phase 8: REPORT<br/>Deliver change log & verified metrics]
```

---

## 2. The 8 Operational Phases

### Phase 1: INSPECT
*Objective: Build an accurate, evidence-based mental model of the codebase before touching any file.*

1. **Architecture Discovery**:
   - Consult [docs/architecture.md](file:///c:/NDZ%20Dealer%20management/docs/architecture.md) and [.agents/rules/project-rules.md](file:///c:/NDZ%20Dealer%20management/.agents/rules/project-rules.md).
   - Identify whether the task touches an **Isolated Brand Group Workspace** (`Group`) or an **Enterprise-Wide Universal Module** (`/credit/`, `/memos/`, `/payroll/`).
2. **Component Mapping**:
   - Locate the exact models (`models.py`), views (`views.py`), services (`services.py`), and templates (`templates/**/*.html`) governing the feature.
3. **Dependency Check**:
   - Check `requirements.txt` and installed virtual environment packages (`Django 6.1`, `openpyxl`, `reportlab`, `pywebview`). Never assume third-party packages exist without checking.

---

### Phase 2: AUDIT
*Objective: Uncover hidden bugs, architectural violations, visual flaws, and edge cases.*

1. **Backend & Data Audit**:
   - Check financial calculations: Verify that all monetary amounts, carton rates, and loan balances use `Decimal`, never `float`.
   - Audit database queries: Ensure multi-table updates are wrapped in `django.db.transaction.atomic()`.
   - Inspect multi-tenancy: Verify that brand-scoped queries include `group=group`.
2. **Frontend UI/UX Audit**:
   - Check alignment and typography: Ensure `font-variant-numeric: tabular-nums` is applied to all numeric columns.
   - Inspect design consistency: Verify button heights (`31px` for directory actions), status pills, and borders against `static/css/site.css`.
3. **Accessibility & Security Audit**:
   - Check that state-modifying requests (`POST`) include `{% csrf_token %}`.
   - Ensure destructive actions require typing `"YES"` in a native `<dialog class="stock-dialog">`.

---

### Phase 3: PLAN
*Objective: Define a surgical, low-risk implementation plan before making edits.*

1. **Prioritize Issues**:
   - Rank tasks by severity: Critical (data loss/financial drift) $\rightarrow$ High (broken interaction/layout) $\rightarrow$ Medium (visual polish).
2. **File Blast Radius**:
   - Explicitly list all files to be created or edited.
   - Identify dependent views, forms, or test suites that might be affected.
3. **Risk Mitigation**:
   - Ensure backward compatibility: Never break legacy routes (`/memo-generator/`, `/credit/memos/`).
   - Guard payroll invariants: Never modify the working days formula or Friday overtime/absence rates without explicit user instruction.

---

### Phase 4: IMPLEMENT
*Objective: Execute clean, maintainable modifications following established Agent Rules.*

1. **Leverage Specialized Skills**:
   - Deploy `frontend-engineer` for template architecture, responsive layouts, and CSS token usage.
   - Deploy `code-reviewer` to audit Python services, query efficiency, and mathematical precision.
2. **Adhere to Code Quality Standards**:
   - Strictly follow [.agents/rules/coding-standards.md](file:///c:/NDZ%20Dealer%20management/.agents/rules/coding-standards.md).
   - Maintain PEP 8 conventions, descriptive docstrings, and atomic service functions.
3. **Preserve Existing Functionality**:
   - Avoid wholesale file rewrites. Make minimal, surgical edits preserving unaffected methods and blocks.

---

### Phase 5: EXECUTE
*Objective: Compile, run, and execute automated quality assurance suites.*

1. **Execute Diagnostic Checks**:
   ```powershell
   .\venv\Scripts\python.exe manage.py check
   .\venv\Scripts\python.exe manage.py showmigrations
   ```
2. **Run Targeted Unit Tests**:
   - Run tests for the touched module first:
     ```powershell
     .\venv\Scripts\python.exe manage.py test <app_name>
     ```
3. **Run Comprehensive Core Test Suite (160 Tests)**:
   ```powershell
   .\venv\Scripts\python.exe manage.py test dealers godown_stock inventory sales payroll reports partners
   ```
   *Rule: Every single test must pass with exit code `0` (`OK`).*

---

### Phase 6: VERIFY
*Objective: Empirically validate user interactions, responsive viewports, and runtime stability.*

1. **Interactive Flow Testing**:
   - Verify keyboard navigation: `Tab` moves smoothly between carton and piece input fields.
   - Confirm Enter-key suppression: Pressing `Enter` does not prematurely submit the daily sales grid.
   - Verify modal confirmation: Typing anything other than `"YES"` keeps deletion buttons disabled.
2. **Responsive Layout Verification**:
   - Desktop (>960px): Persistent sidebar and 4-column metric grids.
   - Tablet (561px–960px): 2-column metric grids and horizontal table scroll wrappers.
   - Mobile (<=560px): Off-canvas sidebar drawer and single-column metric stacks.
3. **Runtime Log Inspection**:
   - Check `%LOCALAPPDATA%\Dealer Management\logs\launcher.log` for any unhandled exceptions or traceback entries.

---

### Phase 7: IMPROVE
*Objective: Fix any discovered discrepancies and finalize implementation quality.*

1. **Address Edge Cases**:
   - Resolve any assertion errors, formatting oddities, or missing empty states.
2. **Re-Execute Tests**:
   - Re-run `manage.py test` to verify that fixes did not introduce new regressions.
3. **Documentation Update**:
   - Update [docs/features.md](file:///c:/NDZ%20Dealer%20management/docs/features.md) or relevant architectural docs to reflect new or modified features.

---

### Phase 8: REPORT
*Objective: Provide a clear, transparent, and verifiable report of all completed work.*

1. **List of Modified Files**:
   - Provide clickable `file://` links to every created or modified file with line numbers.
2. **Exact Test Metrics**:
   - State the exact command executed, test count, runtime duration, and pass status (e.g., `Ran 86 tests in 5.291s ... OK`).
3. **Desktop Runtime Sync Status**:
   - Confirm that modified templates or code were synchronized to `dist\Dealer Management\_internal\`.
   - Confirm that the `.exe` was **NOT** rebuilt without explicit user instruction.

---

## 3. Strict Safety Directives

| Rule | Enforcement Policy |
| :--- | :--- |
| **No False Test Claims** | Never state or imply that tests passed without executing them and obtaining an exit code `0` (`OK`). |
| **No Unauthorized Deletions** | Never delete source code, test files, or database snapshots without explicit user confirmation. |
| **No Secret Exposure** | Never commit API keys, credentials, or live customer financial databases to public repositories. |
| **Packaging Restraint** | Never invoke PyInstaller to rebuild `Dealer Management.exe` unless the user explicitly commands: *"EXE FILE KOR"*. |
| **Database Safety** | Ask before executing destructive database schema migrations or data flushes. |
