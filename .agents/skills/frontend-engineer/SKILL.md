---
name: frontend-engineer
description: Build professional frontend interfaces, implement responsive layouts, create reusable template components, and optimize performance following the Aafia Enterprise design system in static/css/site.css.
---

# Frontend Engineer Skill Guide

This skill governs the construction, refinement, and maintenance of all user interface components within the **Aafia Enterprise (NDZ Dealer Management)** application.

---

## 1. Core Responsibilities

- **Build Professional Interfaces**: Craft clean, high-density, transactional enterprise UI using Django Server-Side Rendering (SSR) templates.
- **Follow the Design System**: Strictly adhere to design tokens, typography, and color palettes defined in `static/css/site.css` and documented in `docs/design-system.md`.
- **Create Reusable Components**: Standardize buttons, status badges, tabular grids, profile tabs, and safe modal dialogs.
- **Implement Responsive Layouts**: Ensure fluid responsiveness across Desktop (>960px), Tablet (561px–960px), and Mobile (<=560px).
- **Optimize Performance**: Guarantee zero external CDN dependencies, instant offline rendering, lightweight inline SVGs, and GPU-accelerated CSS transitions.
- **Maintain Clean Architecture**: Structure templates to cleanly extend `templates/base_app.html` and keep JavaScript modular within `static/js/`.

---

## 2. Technical Stack & Assets

- **Templating**: Django Template Engine (`templates/**/*.html`).
- **Stylesheets**: Single self-contained enterprise stylesheet `static/css/site.css` (IBM Carbon, Stripe financial, and Airtable grid influences).
- **Client Scripting**: Vanilla JavaScript (ES6+) in `static/js/`:
  - `static/js/sidebar.js` — Navigation sidebar drawer and state persistence.
  - `static/js/sales.js` — High-speed sales math and live invoice totals.
  - `static/js/godown_stock.js` — Warehouse stock receipt calculations.
  - `static/js/prevent_enter_submit.js` — Enter-key suppression on data grids.
  - `static/js/numeric_inputs.js` — Decimal and numeric input masking.
- **Icons**: Inline SVG vectors (`stroke="currentColor"`, `stroke-width="2"`).

---

## 3. Design Tokens & Styling Conventions

When styling or building views, always use existing CSS Custom Properties:

```css
/* Palette */
--primary: #0f62fe;          /* IBM Blue brand accent */
--primary-hover: #0043ce;    /* Elevated hover */
--ink-strong: #161616;       /* Headings, high contrast */
--ink: #393939;              /* Standard body text */
--ink-muted: #525252;        /* Labels, table th */
--canvas: #f4f6f8;           /* Global page background */
--surface: #ffffff;          /* White cards, tables, inputs */
--line: #e0e0e0;             /* Standard border line */

/* Semantic States */
--success: #198038;  --success-soft: #defbe6;  --success-border: #a7f0ba;
--warning: #b25900;  --warning-soft: #fef3d6;  --warning-border: #fed27a;
--danger: #da1e28;   --danger-soft: #fff0f1;   --danger-border: #ffd7d9;
```

### Essential Typography & Tabular Numerics
- Body Font: `--font-sans` (`"Inter", system-ui, sans-serif`).
- Identifier Font: `--font-mono` (`"IBM Plex Mono", Consolas, monospace`) for `EMP-001`, `MEMO-2026-001`.
- Numeric Alignment: Every currency (`৳`), carton, piece, and balance column **must** include:
  ```css
  font-variant-numeric: tabular-nums;
  text-align: right;
  ```

---

## 4. Reusable Component Recipes

### A. Action Button Suite (`.staff-dir-btn`)
Maintain uniform `31px` height and `12px` font size:
```html
<div class="staff-dir-actions">
    <a href="{% url 'payroll:employee-detail' emp.id %}" class="staff-dir-btn staff-dir-btn-neutral">Profile</a>
    <a href="{% url 'payroll:employee-edit' emp.id %}" class="staff-dir-btn staff-dir-btn-neutral">Edit</a>
    <a href="{% url 'payroll:payment-create' %}?employee_id={{ emp.id }}" class="staff-dir-btn staff-dir-btn-pay">+ Pay</a>
    <button type="button" class="staff-dir-btn staff-dir-btn-delete delete-trigger">Delete</button>
</div>
```

### B. Segmented Navigation Tabs
Wrap tabs in a cleanly bordered `#cbd5e1` container:
```html
<div class="profile-tabs-wrapper">
    <a href="?tab=overview" class="profile-tab-item active">Overview</a>
    <a href="?tab=attendance" class="profile-tab-item">Attendance Calendar</a>
    <a href="?tab=salaries" class="profile-tab-item">Salary History</a>
</div>
```

### C. Safe Deletion Dialog (`dialog.stock-dialog`)
Always enforce native modal dialogs requiring `"YES"` typing verification:
```html
<dialog id="delete-dialog" class="stock-dialog">
    <div class="stock-dialog-content">
        <h2 class="stock-dialog-title">Delete Staff Profile?</h2>
        <p class="stock-dialog-message">To confirm, type <strong>YES</strong> below:</p>
        <input type="text" id="confirm-input" class="stock-dialog-input" required>
        <button type="submit" id="confirm-btn" class="danger-solid-button" disabled>Delete</button>
    </div>
</dialog>
```

---

## 5. Execution Workflow

1. Consult [docs/design-system.md](file:///c:/NDZ%20Dealer%20management/docs/design-system.md) and [docs/frontend-guidelines.md](file:///c:/NDZ%20Dealer%20management/docs/frontend-guidelines.md).
2. Modify or author template files in `templates/`.
3. If new classes are necessary, add clean scoped rules to `static/css/site.css` using established variables.
4. If testing against the desktop runtime, copy modified templates directly to:
   `dist\Dealer Management\_internal\templates\`
5. Never rebuild the executable (`.exe`) without explicit user instruction.
