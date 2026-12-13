# Frontend Development Guidelines & UI/UX Standards

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Target Platform**: Desktop Web & Windows Embedded Webview  

---

## 1. UI/UX Standards & Core Principles

The user interface of Aafia Enterprise is designed for high-stress, repetitive transactional operations (e.g., daily route sales entry, warehouse inventory reconciliation, and monthly payroll processing). To ensure speed, accuracy, and operator comfort:

1. **Information Density without Clutter**:
   - Pack critical tabular data tightly (row heights between 38px and 44px) so operators can review dozens of records without excessive vertical scrolling.
   - Separate numbers and labels clearly using high typographic contrast (charcoal `#161616` vs subtle slate `#64748b`).
2. **Keyboard-First Navigation**:
   - In rapid data entry forms (such as the daily sales register in `static/js/sales.js`), operators must be able to Tab between carton and piece input fields seamlessly.
   - Enter-key submission is suppressed on tabular grids via `static/js/prevent_enter_submit.js` to prevent accidental premature form submission while navigating fields.
3. **Destructive Action Confirmation**:
   - Never perform destructive actions (deletion of staff records, resetting ledgers, or group removal) on a single accidental click.
   - Always invoke a native modal dialog (`<dialog class="stock-dialog">`) that requires typing `"YES"` to unlock the confirm button.

---

## 2. Responsive Design & Breakpoints

The layout uses a multi-tiered responsive grid defined in `static/css/site.css`:

```mermaid
graph LR
    Mobile["Mobile (<= 560px)<br/>1-Column Stacks<br/>Off-Canvas Sidebar"]
    Tablet["Tablet (561px - 960px)<br/>2-Column KPI Grids<br/>Scrollable Data Grids"]
    Desktop["Desktop (> 960px)<br/>Full 4-Column KPI Grids<br/>Persistent 240px Sidebar"]
```

### Breakpoint Specifications
1. **Desktop (> 960px)**:
   - Sidebar is persistent on the left (width: `240px`).
   - Tables display all columns with full text.
   - KPI metrics display in a 4-column grid (`grid-template-columns: repeat(4, minmax(0, 1fr))`).
2. **Tablet (561px – 960px)**:
   - Sidebar can collapse to compact view or slide out.
   - KPI metrics stack into a 2-column grid (`repeat(2, minmax(0, 1fr))`).
   - Large tables enable horizontal scroll wrappers (`overflow-x: auto`) to prevent layout clipping.
3. **Mobile (<= 560px)**:
   - Sidebar is hidden off-canvas, toggled via hamburger menu (`.sidebar-toggle`).
   - KPI metrics stack vertically into a single column (`grid-template-columns: 1fr`).
   - Action buttons group into vertical stacks or horizontally scrollable button rows.

---

## 3. Component Architecture

Frontend components are implemented as **Server-Rendered Django Template Snippets** styled with unified CSS classes:

```text
templates/
├── base_app.html              # Main layout shell (Sidebar + Header + Messages + Main Content)
├── payroll/
│   ├── employee_list.html     # Directory list + KPI strip + Search filter + Safe delete modal
│   └── employee_detail.html   # Profile header + Segmented navigation tabs + Content panes
└── dealers/
    ├── memo_list.html         # Delivery memo roster + Filter bar + Print triggers
    └── memo_form.html         # Interactive itemized billing sheet
```

### Client-Side JavaScript Architecture
JavaScript logic is decoupled into vanilla ES6 modules located in `static/js/`:
- `sidebar.js`: Handles sidebar collapse, mobile drawer animation, and desktop preference persistence via `localStorage`.
- `sales.js`: Real-time calculation of carton and loose piece sales values, total invoice sums, and balance updates.
- `godown_stock.js`: Inward stock calculation, batch reconciliation, and category filtering.
- `prevent_enter_submit.js`: Intercepts and disables Enter key form submission on data grids.
- `numeric_inputs.js`: Restricts input fields to valid numeric, decimal, and currency formats.

---

## 4. Accessibility (a11y) & Usability

1. **Native HTML5 Elements**:
   - Modals use the native HTML `<dialog>` element with appropriate `aria-labelledby` and `aria-describedby` attributes.
   - Action buttons use native `<button>` or `<a>` elements with explicit semantic roles and titles.
2. **Accessible Focus Glow**:
   - Focus states are strictly preserved:
     ```css
     :focus-visible {
         outline: 3px solid rgba(37, 99, 235, 0.25);
         outline-offset: 2px;
     }
     ```
3. **Contrast Compliance**:
   - All text colors conform to WCAG 2.1 AA standards:
     - Normal text (`#161616` and `#393939` on `#ffffff`): Contrast ratio > 11:1.
     - Muted labels (`#525252` on `#ffffff`): Contrast ratio > 7:1.
     - Brand button text (`#ffffff` on `#0f62fe`): Contrast ratio > 4.5:1.

---

## 5. Performance & Offline Execution

1. **Zero External CDN Dependencies**:
   - The application does not load external CDNs (no Google Fonts, FontAwesome, or CDN scripts).
   - System font stacks (`Inter`, `Segoe UI`, `Roboto`) are utilized to guarantee instant, sub-millisecond rendering during offline Windows desktop operation.
2. **Lightweight Vector Icons**:
   - All icons are rendered as inline SVG vectors (`stroke="currentColor"`, `stroke-width="2"`), eliminating external icon font payload overhead.
3. **GPU-Accelerated Transitions**:
   - Micro-interactions (button hover, modal fade-ins, sidebar slide) utilize CSS `transform` and `opacity` properties to prevent DOM layout reflows.

---

## 6. Reusable Component Catalog

### A. Segmented Profile Tabs
```html
<div class="profile-tabs-wrapper">
    <a href="?tab=overview" class="profile-tab-item active">Overview</a>
    <a href="?tab=attendance" class="profile-tab-item">Attendance Calendar</a>
    <a href="?tab=salaries" class="profile-tab-item">Salary History</a>
</div>
```
- Outer wrapper has `#cbd5e1` 1px border with `#f8fafc` background.
- Items feature active highlight (`#dbeafe` background, `#2563eb` border) and hover elevation (`transform: translateY(-1px)`).

### B. Directory Action Buttons Suite
```html
<div class="staff-dir-actions">
    <a href="..." class="staff-dir-btn staff-dir-btn-neutral">Profile</a>
    <a href="..." class="staff-dir-btn staff-dir-btn-neutral">Edit</a>
    <a href="..." class="staff-dir-btn staff-dir-btn-pay">+ Pay</a>
    <button type="button" class="staff-dir-btn staff-dir-btn-delete">Delete</button>
</div>
```
- Equalized height (`31px`), consistent padding (`0 10px`), and unified font size (`12px`).
