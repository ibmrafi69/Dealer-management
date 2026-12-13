# Design System & UI Specification

**Project**: Aafia Enterprise — NDZ Dealer Management  
**Stylesheet Source**: `static/css/site.css` (4,681 lines)  
**Foundational Influences**: IBM Carbon Enterprise Hierarchy, Stripe Financial Tables & Numerics, Airtable Data Grids, and Vercel Minimalist Chrome.

---

## 1. Color Palette

The color system is declared via CSS Custom Properties in `:root` inside `static/css/site.css`:

### A. Primary Brand Accents (IBM Carbon Blue)
| Variable | Hex Value | Role & Usage |
| :--- | :--- | :--- |
| `--primary` | `#0f62fe` | Main brand color, primary action buttons, links, active tab accents |
| `--primary-hover` | `#0043ce` | Primary button hover state, elevated focus |
| `--primary-active` | `#002d9c` | Pressed/active button state |
| `--primary-soft` | `#edf5ff` | Selected rows, soft card backgrounds, active menu item backgrounds |

### B. Charcoal Typography Scale (IBM Carbon Neutral Ink)
| Variable | Hex Value | Role & Usage |
| :--- | :--- | :--- |
| `--ink-strong` | `#161616` | Main headings (`h1`, `h2`), modal titles, bold summary values |
| `--ink` | `#393939` | Standard body copy, table cell content |
| `--ink-muted` | `#525252` | Form labels, table column headers (`th`), secondary descriptions |
| `--ink-subtle` | `#8d8d8d` | Timestamps, placeholder text, breadcrumbs |

### C. Canvas, Surfaces & App Shell
| Variable | Hex Value | Role & Usage |
| :--- | :--- | :--- |
| `--canvas` | `#f4f6f8` | Global application background canvas behind main containers |
| `--surface` | `#ffffff` | Elevated cards, tables, modal dialogs, input fields |
| `--surface-subtle` | `#f8fafc` | Table row hover, tab bar backdrops |
| `--surface-muted` | `#f1f3f5` | Table thead background, inactive buttons |
| `--surface-dark` | `#12161f` | Sidebar shell, dark headers, enterprise portal topbar |
| `--navy-deep` | `#090d16` | Sidebar active item indicator, high-contrast dark accents |

### D. Semantic Status Colors (Stripe + Carbon System)
| Semantic State | Base (`color`) | Soft Background | Border | Typical Usage |
| :--- | :--- | :--- | :--- | :--- |
| **Success** | `--success: #198038` | `--success-soft: #defbe6` | `--success-border: #a7f0ba` | Active staff, in-stock items, paid bills |
| **Warning** | `--warning: #b25900` | `--warning-soft: #fef3d6` | `--warning-border: #fed27a` | Due balances, partial payments, advance loans |
| **Danger** | `--danger: #da1e28` | `--danger-soft: #fff0f1` | `--danger-border: #ffd7d9` | Deletions, unpaid debts, staff absences |
| **Info** | `--info: #0043ce` | `--info-soft: #edf5ff` | `--info-border: #b3d4ff` | Informational callouts, active filters |

### E. Hairline Dividers & Borders
- `--line`: `#e0e0e0` (Standard container borders, card frames)
- `--line-strong`: `#c6c6c6` (Emphasized separators)
- `--line-subtle`: `#ebebeb` (Table row separators)

---

## 2. Typography

### A. Font Families
- **Sans-Serif Font Stack** (`--font-sans`):
  `"Inter", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`
  *Provides crisp readability offline across Windows, macOS, and Linux without mandatory webfont downloads.*
- **Monospace Font Stack** (`--font-mono`):
  `"IBM Plex Mono", "SF Mono", Consolas, "Liberation Mono", Menlo, Courier, monospace`
  *Used for employee codes (`EMP-001`), invoice memo IDs (`MEMO-2026-104`), currency codes, and numeric tabular alignment.*

### B. Typographic Scale & Hierarchy
| Level | Font Size | Weight | Line Height | Usage |
| :--- | :--- | :--- | :--- | :--- |
| Page Kicker | 11px | 700 | 1.1 | Uppercase subtitle above page titles (`.page-kicker`) |
| Page Title (`h1`) | 22px – 26px | 800 | 1.2 | Main view header (`.app-header h1`) |
| Section Title (`h2`) | 16px – 18px | 700 | 1.3 | Card titles, modal headers (`.stock-dialog-title`) |
| Table Header (`th`) | 11px – 12px | 700 | 1.2 | Uppercase table headings (`letter-spacing: .04em`) |
| Body Text | 13px – 14px | 400 / 500 | 1.5 | Standard copy, data cells, paragraphs |
| Micro / Subtitle | 11px – 12px | 500 / 600 | 1.3 | Footnotes, address snippets, timestamp tags |

### C. Financial Tabular Numerics
All monetary amounts, stock carton counts, and numeric values enforce:
```css
font-variant-numeric: tabular-nums;
```
This guarantees identical character widths for numbers, ensuring that monetary columns align vertically without shifting.

---

## 3. Spacing System & Radii

### A. Spacing Scale
The layout follows a 4px / 8px incremental grid:
- `4px`: Micro gap (icons to text, inline badges).
- `8px`: Control padding, small element gaps.
- `12px` – `16px`: Standard card padding, form field gap, table cell vertical padding.
- `20px` – `24px`: Section margins, grid gaps.
- `32px`+: Major page division spacing.

### B. Border Radii Standards
The design adheres to flat-square enterprise geometry:
- `--radius-xs`: `2px` (Micro tags, tiny indicator badges)
- `--radius-sm`: `4px` (Form controls, action buttons, table rows)
- `--radius`: `6px` (Cards, subnav bars, dropdown containers)
- `--radius-lg`: `8px` – `10px` (Main data containers, employee profile cards)
- `--radius-pill`: `9999px` (Status badges: `.status-pill`)

---

## 4. UI Components

### A. Buttons (`static/css/site.css`)
1. **Primary Dark Button (`.dark-button`)**:
   - Background: `#0f62fe` (Hover: `#0043ce`)
   - Text: `#ffffff`
   - Border radius: `4px` (or `6px` in directory actions)
   - Used for main actions: *+ Add Employee*, *+ Pay*, *Save*, *Submit*.
2. **Neutral Outline Button (`.outline-button`)**:
   - Background: `#ffffff` (Hover: `#f4f6f8` / `#eff6ff`)
   - Border: `1px solid #cbd5e1`
   - Text: `#161616` (Hover: `#1d4ed8`)
   - Used for secondary actions: *Filter Reset*, *Cancel*, *Profile View*.
3. **Danger Button (`.danger-button`, `.danger-solid-button`)**:
   - Outline variant: `#fff5f5`, border `#fca5a5`, text `#b91c1c` (Hover: `#dc2626`, text `#ffffff`).
   - Solid variant: `#da1e28` (Hover: `#ba1b23`).
   - Used for irreversible actions: *Delete Staff*, *Delete Group*, *Reset Stock*.
4. **Button Sizing Modifiers**:
   - Standard: `height: 38px`, `padding: 8px 16px`
   - Small (`.sm`, `.btn-sm`, `.staff-dir-btn`): `height: 30px – 31px`, `padding: 0 10px`, `font-size: 12px`.

### B. Status Pills (`.status-pill`)
Pills display state with a 6px circular dot indicator:
```html
<span class="status-pill active">
    Active
</span>
```
- **Active / Paid / In-Stock**: Green background (`#defbe6`), green dot (`#198038`), green border (`#a7f0ba`).
- **Pending / Warning / Partial**: Amber background (`#fef3d6`), amber dot (`#b25900`), amber border (`#fed27a`).
- **Inactive / Unpaid / Out-of-Stock**: Slate/Red background (`#f1f5f9` / `#fff0f1`), border (`#cbd5e1` / `#ffd7d9`).

### C. Enterprise Data Tables (`.data-table`, `.staff-dir-table`)
- **Structure**: High-contrast `<thead>` in `#f8fafc` or `#f1f3f5`, uppercase headers with `letter-spacing: .04em`.
- **Row Interaction**: Hover state transitions to `#f8fafc` with subtle left border accent.
- **Numeric Alignment**: Text columns left-aligned; price, carton quantity, and balance columns right-aligned.

### D. Safe Deletion Dialog (`dialog.stock-dialog`)
Native HTML `<dialog>` with frosted backdrop overlay (`rgba(15, 23, 42, 0.45)`):
- Red warning shield icon.
- Explicit requirement to type `"YES"` in an input box before the deletion submit button activates (`disabled` removed via JS on exact string match).

---

## 5. Layout Conventions

1. **Top Application Header (`.app-header`)**:
   Contains `.page-kicker` (uppercase small tag), page `<h1>`, and `.dashboard-group-name` on the left, with action buttons aligned on the right.
2. **Left Navigation Sidebar (`.app-sidebar`)**:
   Dark navy background (`#12161f`), width `240px` (collapsible to icons or off-canvas on mobile). Houses the brand mark, navigation sections, active group switch indicator, and logout link.
3. **Card Grid Systems**:
   - KPI metrics: Responsive 4-column grid (`repeat(4, minmax(0, 1fr))`) collapsing to 2 columns on tablet and 1 column on mobile.
   - Filter bar: Flex wrap container with aligned inputs and submit buttons.
