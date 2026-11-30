# Design system

**Direction:** calm, precise, quietly confident. Apple-style restraint applied to financial research: large display
type, generous whitespace, hairlines instead of boxes, one accent color, numbers set in tabular figures, and frosted
navigation over solid data surfaces. Light and dark follow the operating system.

| Light | Dark |
|---|---|
| ![light](design/overview-light.jpg) | ![dark](design/overview-dark.jpg) |

| Evidence sheet | Compare | Mobile |
|---|---|---|
| ![evidence](design/evidence-sheet.jpg) | ![compare](design/compare.jpg) | ![mobile](design/mobile.jpg) |

History: [v1 Streamlit interface](design/v1-streamlit.jpg). Screenshots come from the in-app browser at reduced
resolution.

## Structure

- **Top bar (frosted, global):** brand, company switcher (⌘K / Ctrl+K command palette), Compare, Methodology,
  settings.
- **Company hero:** sector and CIK, a large display name, data-mode pill (live SEC or synthetic), fiscal years, latest
  10-K filing date and retrieval time as separate facts.
- **Section bar (frosted, sticky, full-bleed):** Overview · Trends · Flags · Evidence · Memo, with one blue primary
  action, Export.
- **Evidence sheet:** opens from any number, anywhere. Solid surface (dense data reads best on solid), focus
  trapped, Esc closes, focus returns to the trigger.

## Tokens (web/src/styles.css)

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#fbfbfd` | `#000000` | Canvas |
| `--surface` | `#ffffff` | `#161617` | Panels, sheet, KPI grid |
| `--text` | `#1d1d1f` | `#f5f5f7` | Primary text and values |
| `--text-2` | `#6e6e73` (5.0:1) | `#a1a1a6` (7.4:1) | Labels and captions |
| `--accent` | `#0071e3` (4.6:1) | `#2997ff` | Actions and selection only |
| `--review` | `#a14f00` on `#fff5e6` | `#ffb340` | Fired rules, derived values, assumptions |
| `--adverse` | `#c4161c` | `#ff6961` | Failures, rejected citations |
| `--series-1..3` | graphite → light grey | light → dark grey | Chart series (blue stays reserved) |
| Radius | 20 / 14 / 10 px | | Panels / tiles / controls |
| Motion | 200–340 ms, ease and spring curves | | Off under `prefers-reduced-motion` |

Type: the system stack (`-apple-system`, SF Pro on Apple devices, Segoe UI Variable on Windows). No fonts are
downloaded or bundled. Display sizes use tight negative tracking; body is 17 px.

## Rules

- Color always comes with text or a symbol (▲ fired, – did not fire, ? not evaluable). Green is never used: no
  metric change is defined as "good", and no flag is not proof of safety.
- Changes are shown in **pp** for margins and shares, **×** for multiples, and **%** for growth. No arrow appears
  when the prior-year comparison is invalid.
- Charts are hand-drawn SVG: zero baselines, hairline grids, units on every axis, gaps for missing years, dash
  patterns so series don't rely on color, and a hidden data table for screen readers.
- Caveats (derived values, assumptions, conflicts) are visible callouts, never tooltips.
- The synthetic company is labelled in the hero on every view and never links to the SEC.
- Every interactive element is a real `button`, `a`, `input` or `select`, with a visible focus ring.

## Verified in a browser

1440 px light and dark, 375 px mobile (no horizontal overflow), evidence sheet focus and Esc behavior, Compare with
all fifteen companies. A real bug was found and fixed this way: the API served `index.html` with default caching, so
browsers kept loading old builds. It now sends `Cache-Control: no-cache` for the shell and `immutable` for
fingerprinted assets.
