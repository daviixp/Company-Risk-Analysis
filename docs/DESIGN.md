# Design system

**Direction:** a calm financial research workspace. Near-white canvas with cool-grey depth, frosted navigation and
header, solid white surfaces for dense data, graphite type, and a single blue accent reserved for actions and
selection. Clarity before decoration.

| Before | After |
|---|---|
| ![before](design/before-overview.jpg) | ![after](design/after-overview.jpg) |

More: [evidence dialog](design/after-evidence-dialog.jpg) · [review, synthetic demo](design/after-review-demo.jpg) ·
[390px mobile](design/after-mobile.jpg). Screenshots come from the in-app browser at reduced resolution.

## Where styling lives

| Layer | File | Holds |
|---|---|---|
| Streamlit theme | `.streamlit/config.toml` | Canvas, text, accent, borders, radius, font stacks, heading scale |
| Scoped CSS | `ui/theme.css` | Tokens as CSS variables, frosted surfaces, navigation list, KPI strip, evidence panel, responsive rules |
| Chart style | `ui/theme.py` | Plotly layout: light grid, explicit units, zero baselines, graphite series with dash patterns |
| Components | `ui/components.py` | Header, findings, KPI strip, evidence panel and dialog, review list, coverage, charts |
| Views | `ui/views.py` | Overview, Trends, Review, Evidence, Memo, Methodology |

CSS hooks, in order of preference: our own `.cra-*` classes on HTML we render, Streamlit's documented per-key
classes (`.st-key-<key>`) on keyed containers and widgets, then `data-testid` attributes where nothing else exists.
Generated class names are never targeted.

## Tokens

| Token | Value | Use |
|---|---|---|
| Canvas | `#F5F5F7` | Page background |
| Surface | `#FFFFFF` | Data surfaces, memo paper |
| Text | `#1D1D1F` | Primary text, values |
| Secondary | `#5E5E66` | Labels, captions (6.2:1 on white) |
| Accent | `#0066CC` | Actions and selection only (5.6:1 on white) |
| Review | `#8A4A00` on `#FFF4E3` | Fired rules, derived-value and assumption callouts |
| Adverse | `#B3261E` on `#FDEDEC` | Failures, rejected citations |
| Glass | `rgba(250,250,252,.72)` + `blur(20px) saturate(180%)` | Sidebar, top bar, sticky header; solid fallback without backdrop-filter |
| Radius | 18 / 12 / 8 px | Surfaces / tiles / controls |
| Spacing | 4, 8, 12, 16, 24, 32 px | Everything |
| Motion | 160 ms, `cubic-bezier(.2,.8,.2,1)` | Hover and selection; off under `prefers-reduced-motion` |

## Rules

- Color always comes with text or a symbol (`▲ Review`, `? Not evaluable`). Green is not used: no change in this
  app is defined as "favourable", and no flag is not proof of safety.
- Changes are shown in **pp** for margins and shares, **x** for multiples, and **%** for growth. No arrow is shown
  when the prior-year comparison is invalid.
- Charts: dollars, percentages and multiples never share an axis; scales start at zero; gaps mean unavailable.
- Caveats (derived values, assumptions, conflicts) are visible callouts, never tooltips.
- Synthetic data is labelled in the sticky header and the sidebar on every view.
- Navigation is a real `st.radio` (keyboard and screen-reader semantics) styled as a list; `?view=` deep-links.
- The evidence dialog is Streamlit's `st.dialog`, which traps focus, closes on Esc, and returns focus to the trigger.

## Known limits

- Light theme only. Streamlit's settings menu can still switch to dark, which this stylesheet does not target.
- `st.html` in Streamlit 1.67 drops style-only content, so the stylesheet loads through
  `st.markdown(unsafe_allow_html=True)` from this repo's own file (never user or model input).
- Inline SVG is sanitized, so the brand mark is drawn with a CSS mask.
