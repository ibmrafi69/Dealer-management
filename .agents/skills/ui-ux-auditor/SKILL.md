---
name: ui-ux-auditor
description: Audit existing UI/UX templates, detect visual discrepancies, evaluate typography scale and color contrast, verify accessibility compliance, and review responsive layouts across desktop and mobile.
---

# UI/UX Auditor Skill Guide

This skill governs the systematic inspection, evaluation, and quality assurance of user interface presentation, visual consistency, ergonomics, and accessibility across the **Aafia Enterprise (NDZ Dealer Management)** system.

---

## 1. Core Responsibilities

- **Audit Existing UI/UX**: Inspect HTML templates in `templates/**/*.html` to verify layout hierarchy and user interaction flows.
- **Identify Visual Inconsistencies**: Detect mismatched button heights, broken borders, inconsistent font sizes, and stray markup fragments.
- **Check Typography & Color Conformance**: Ensure all text, backgrounds, and borders adhere to CSS custom properties defined in `static/css/site.css` and `docs/design-system.md`.
- **Evaluate Accessibility (a11y)**: Verify semantic HTML5 elements, `:focus-visible` styling, ARIA labels, and WCAG 2.1 AA color contrast compliance.
- **Inspect Viewport Responsiveness**: Check layout behavior across Desktop (>960px), Tablet (561px–960px), and Mobile (<=560px).
- **Recommend Actionable Improvements**: Provide specific, prioritized remediation steps and code snippets with zero fluff.

---

## 2. Audit Checklist & Heuristics

### A. Typography & Alignment
- [ ] Are headings following the strict hierarchy (`.page-kicker` 11px uppercase -> `h1` 22px-26px -> `h2` 16px-18px)?
- [ ] Is `font-variant-numeric: tabular-nums` applied to all monetary figures, carton counts, and numeric values?
- [ ] Are text columns left-aligned and numeric/financial balance columns right-aligned?
- [ ] Are system monospace fonts (`--font-mono`) used for IDs (`EMP-001`, `MEMO-2026-001`)?

### B. Color & Contrast Verification
- [ ] Are text colors using high-contrast ink variables (`--ink-strong: #161616`, `--ink: #393939`) rather than washed-out grays?
- [ ] Does text on buttons meet the minimum 4.5:1 contrast ratio?
- [ ] Are semantic colors consistent (Success: Green `#198038`, Warning/Due: Amber `#b25900`, Danger: Red `#da1e28`)?
- [ ] Are status badges backed by soft backgrounds (`--success-soft`, `--warning-soft`, `--danger-soft`) and matching 6px dot indicators?

### C. Component Uniformity
- [ ] Do table action buttons have consistent heights (`31px`), padding (`0 10px`), and font size (`12px`)?
- [ ] Do danger/delete buttons use subtle outline styling by default and escalate to solid red on hover?
- [ ] Are profile tabs enclosed in a 1px bordered wrapper with active and hover highlights?
- [ ] Are destructive actions gated by `<dialog class="stock-dialog">` with `"YES"` input verification?

### D. Responsive & Mobile Ergonomics
- [ ] On mobile (<=560px), do 4-column metric grids collapse cleanly to a single column?
- [ ] On tablet (561px–960px), do metric grids collapse cleanly to 2 columns?
- [ ] Are wide tables wrapped in `overflow-x: auto` containers to prevent viewport horizontal overflow?
- [ ] Is touch target sizing at least 32px for mobile clickable elements?

---

## 3. Audit Execution Procedure

1. **Locate Target Views**: Identify the template file in `templates/` and relevant CSS rules in `static/css/site.css`.
2. **Review Design Documentation**: Cross-reference against [docs/design-system.md](file:///c:/NDZ%20Dealer%20management/docs/design-system.md) and [docs/frontend-guidelines.md](file:///c:/NDZ%20Dealer%20management/docs/frontend-guidelines.md).
3. **Execute Static Inspection**:
   - Check for hardcoded inline color values (e.g., `#000000`, `#ff0000`) that should be CSS custom properties.
   - Inspect table column definitions for missing `nowrap` or right-align classes on financial columns.
4. **Formulate Findings**: Structure the audit report into:
   - *Severity Level* (High: Broken layout/accessibility block; Medium: Visual inconsistency; Low: Cosmetic enhancement).
   - *Exact File & Line References*.
   - *Concrete Replacement Snippets*.
