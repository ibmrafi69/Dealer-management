# Desktop Release & Deployment Checklist

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Target Output**: Windows Desktop Executable (`dist\Dealer Management\Dealer Management.exe`) & Inno Setup Installer  
**Applicability**: Pre-deployment sign-off procedure before releasing updates to end-users.

---

## 1. Automated Test & Code Quality Sign-Off

- [ ] **Core Test Suite (160 Tests)**:
  Execute the full test suite across all verified business modules:
  ```powershell
  .\venv\Scripts\python.exe manage.py test dealers godown_stock inventory sales payroll reports partners
  ```
  *Requirement: Zero failures, zero errors, exit code `0` (`OK`).*
- [ ] **System Integrity Check**:
  ```powershell
  .\venv\Scripts\python.exe manage.py check
  ```
  *Requirement: `System check identified no issues (0 silenced)`.*
- [ ] **Migration Status**:
  ```powershell
  .\venv\Scripts\python.exe manage.py showmigrations
  ```
  *Requirement: All migrations applied; no unapplied migration files.*

---

## 2. Desktop Packaging & Executable Protocols

- [ ] **User Explicit Authorization**:
  - **CRITICAL RESTRICTION**: Have you received explicit user confirmation to compile the executable (e.g., *"EXE FILE KOR"*)?
  - If the user has NOT commanded an executable rebuild, do **NOT** run PyInstaller. Sync updated files directly to:
    `dist\Dealer Management\_internal\`
- [ ] **PyInstaller Build Verification** (When Explicitly Authorized):
  ```powershell
  pyinstaller --clean --noconfirm "Dealer Management.spec"
  ```
  - Verify that the executable is generated at `dist\Dealer Management\Dealer Management.exe`.
  - Check that static assets (`templates/`, `static/`, ReportLab fonts) are correctly bundled into `_internal\`.
- [ ] **Inno Setup Installer Compilation** (Optional Distribution):
  - Compile `Dealer Management.iss` via Inno Setup Compiler.
  - Verify output installer in `release\Dealer Management Setup.exe`.

---

## 3. Persistent Data Isolation & Zero-Loss Verification

- [ ] **External Data Directory Protection**:
  Confirm that `config/runtime.py` resolves production data outside the application install folder:
  - Database: `%LOCALAPPDATA%\Dealer Management\db.sqlite3`
  - Uploaded Media: `%LOCALAPPDATA%\Dealer Management\media\`
  - Logs: `%LOCALAPPDATA%\Dealer Management\logs\launcher.log`
- [ ] **Upgrade Safety**:
  Verify that overwriting or reinstalling `dist\Dealer Management\` does **not** erase, replace, or overwrite existing user transactional databases or uploaded KYC documents.
- [ ] **Permission & Access Checks**:
  Confirm that `launcher.py` verifies write permissions on `%LOCALAPPDATA%\Dealer Management\` prior to launching the local Waitress/Django server.

---

## 4. UI & Interactive Verification

- [ ] **Single-Instance Mutex**:
  Launch the executable while an existing instance is active. Verify that the launcher brings the existing window to the foreground without spawning duplicate server processes.
- [ ] **Universal Modules Navigation**:
  - Navigate to `/groups/`.
  - Verify that *Shop Credit Management*, *Memo Generator*, and *Universal Payroll* open with dedicated sidebars (`Credit Menu`, `Memo Menu`, `Salary Menu`) and functional `← Back to Groups` links.
- [ ] **Print & Vector PDF Generation**:
  - Open a delivery memo and trigger `/memos/<id>/pdf/`. Verify clean ReportLab PDF generation.
  - Open an employee profile and trigger `/payroll/salary-sheet/pdf/`. Verify layout integrity.
- [ ] **Safe Deletion Modals**:
  - Test employee deletion trigger in `/payroll/employees/`.
  - Confirm that the modal dialog requires typing `"YES"` before the delete button activates.

---

## 5. Documentation & Release Log Sign-Off

- [ ] **Changelog Entry**:
  Ensure all released features, bug fixes, and UI improvements are documented in [docs/features.md](file:///c:/NDZ%20Dealer%20management/docs/features.md).
- [ ] **Source Code Cleanliness**:
  Confirm that no debug breakpoints (`breakpoint()`, `import pdb; pdb.set_trace()`) or temporary scratch files are left in the codebase.
- [ ] **Final Operational Report**:
  Deliver a final verification summary stating exact test counts, pass status, and release artifacts generated.
