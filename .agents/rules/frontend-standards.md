# Frontend Standards & UI/UX Guidelines

These frontend standards govern all HTML templates, stylesheets, and client-side JavaScript within the **Aafia Enterprise (NDZ Dealer Management)** application.

---

## 1. Professional UI/UX Standards

The application is engineered for high-volume, fast-paced FMCG distribution operations. All interface developments must prioritize transactional speed, high information density, and operator ergonomics:

1. **Information Density without Visual Clutter**:
   - Maintain compact table row heights (between `38px` and `44px`) so operators can scan large product rosters and ledgers without excessive scrolling.
   - Use high typographic contrast: primary text in charcoal (`--ink-strong: #161616`), body data in dark neutral (`--ink: #393939`), and metadata/labels in muted slate (`--ink-muted: #525252`).
2. **Keyboard-First Navigation**:
   - In rapid data entry forms (e.g., Daily Sales in `static/js/sales.js`), input fields must support uninterrupted `Tab` progression between carton and loose piece inputs.
   - Suppress premature form submission on `Enter` key presses across data entry grids using `static/js/prevent_enter_submit.js`.
3. **Tabular Numerics Alignment**:
   - All monetary figures (৳ BDT), carton counts, piece quantities, and balance amounts must enforce:
     ```css
     font-variant-numeric: tabular-nums;
     ```
   - Align text columns to the left; align all numeric, rate, and financial balance columns strictly to the right.
4. **Destructive Action Confirmation**:
   - Never trigger destructive actions (e.g., deleting staff, resetting ledgers, or deleting challans) on a single click.
   - Always open a native `<dialog class="stock-dialog">` requiring the operator to type `"YES"` in uppercase to activate the submission button.

---

## 2. Design System Tokens & Consistency

All styling must adhere to the design system tokens declared in `static/css/site.css`:

### Color Tokens
```css
/* Primary IBM Carbon Blue Palette */
--primary: #0f62fe;
--primary-hover: #0043ce;
--primary-active: #002d9c;
--primary-soft: #edf5ff;

/* Charcoal Typography Hierarchy */
--ink-strong: #161616;
--ink: #393939;
--ink-muted: #525252;
--ink-subtle: #8d8d8d;

/* Canvas & Surfaces */
--canvas: #f4f6f8;
--surface: #ffffff;
--surface-subtle: #f8fafc;
--surface-muted: #f1f3f5;
--surface-dark: #12161f;

/* Borders & Dividers */
--line: #e0e0e0;
--line-strong: #c6c6c6;
--line-subtle: #ebebeb;

/* Semantic Status */
--success: #198038;  --success-soft: #defbe6;  --success-border: #a7f0ba;
--warning: #b25900;  --warning-soft: #fef3d6;  --warning-border: #fed27a;
--danger: #da1e28;   --danger-soft: #fff0f1;   --danger-border: #ffd7d9;
--info: #0043ce;     --info-soft: #edf5ff;     --info-border: #b3d4ff;
```

### Typography Stacks
- **Sans-Serif (`--font-sans`)**: `"Inter", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`
- **Monospace (`--font-mono`)**: `"IBM Plex Mono", "SF Mono", Consolas, Menlo, Courier, monospace` (strictly for IDs like `EMP-001`, `MEMO-2026-001`, and batch codes).

### Flat-Square Radii Standards
- `--radius-xs`: `2px` (micro tags)
- `--radius-sm`: `4px` (buttons, form inputs)
- `--radius`: `6px` (cards, dialogs, action pills)
- `--radius-lg`: `8px`–`10px` (main table containers, profile card panels)
- `--radius-pill`: `9999px` (status badges)

---

## 3. Responsive Breakpoints & Layout Conventions

The application layout responds across three distinct tiers:

1. **Desktop (> 960px)**:
   - Persistent `240px` dark navy sidebar on the left (`.app-sidebar`).
   - Summary metric cards arranged in a 4-column grid:
     ```css
     display: grid;
     grid-template-columns: repeat(4, minmax(0, 1fr));
     gap: 12px;
     ```
   - Full data table views without truncated columns.
2. **Tablet (561px – 960px)**:
   - Summary metric cards collapse to 2 columns (`repeat(2, minmax(0, 1fr))`).
   - Tables wrapped in `.table-responsive` or `overflow-x: auto` containers.
3. **Mobile (<= 560px)**:
   - Sidebar becomes an off-canvas drawer toggled via `.sidebar-toggle`.
   - Metric cards stack in a single column (`grid-template-columns: 1fr`).
   - Action button groups switch to vertical or horizontally scrollable rows.

---

## 4. Accessibility (a11y) Standards

1. **Semantic HTML5 Elements**:
   - Use native `<button>`, `<a>`, `<dialog>`, `<table>`, `<thead>`, `<tbody>`, `<th>`, and `<td>` tags instead of click-listener `<div>` tags.
   - Modals must use `<dialog>` with `aria-labelledby` and `aria-describedby`.
2. **Keyboard Focus Rings**:
   - Never suppress focus outlines globally. Enforce:
     ```css
     :focus-visible {
         outline: 3px solid rgba(37, 99, 235, 0.25);
         outline-offset: 2px;
     }
     ```
3. **Color Contrast Standards**:
   - Ensure all text-to-background combinations meet or exceed WCAG 2.1 AA (4.5:1 for normal text, 3:1 for large text).
   - Never communicate critical status through color alone; always pair colors with text labels and indicator dots.

---

## 5. Reusable Component Patterns

1. **Action Button Suites**:
   - Maintain uniform height (`31px`), padding (`0 10px`), font size (`12px`), and border-radius (`6px`) across table row buttons (`Profile`, `Edit`, `+ Pay`, `Delete`).
   - Delete buttons must use subtle outline red states (`#fff5f5`, border `#fca5a5`, text `#b91c1c`) that escalate to solid red on hover (`#dc2626`, text `#ffffff`).
2. **Status Pills (`.status-pill`)**:
   - Display a 6px circular dot indicator followed by title-case state text.
   - Use `.status-pill.active` (green), `.status-pill.pending` (amber), and `.status-pill.inactive` (slate/red).
3. **Segmented Profile Tabs (`.profile-tabs-wrapper`, `.profile-tab-item`)**:
   - Enforce explicit 1px borders (`#cbd5e1`) on the container and individual tabs.
   - Active tab: `#dbeafe` background, `#2563eb` border, `#1e40af` text.
   - Hover tab: `#eff6ff` background, `#3b82f6` border, `#1d4ed8` text, and subtle elevation (`transform: translateY(-1px)`).

---

## 6. Performance & Offline Execution

1. **Zero External CDN Dependencies**:
   - Never import scripts, stylesheets, or webfonts from external CDNs (Google Fonts, unpkg, cdnjs).
   - Use local system fonts and inline SVG icons to ensure instantaneous offline rendering inside the desktop executable.
2. **Inline SVG Icons**:
   - Render vector icons as clean inline SVG markup with `stroke="currentColor"`, `stroke-width="2"`, and explicit `width`/`height` attributes.
3. **Lightweight Scripting**:
   - Write clean, modular Vanilla JavaScript (ES6+). Do not introduce external JavaScript UI frameworks or libraries.
