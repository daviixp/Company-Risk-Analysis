# Company Risk Analyst: working notes for Claude Code

Evidence-backed screening of annual SEC 10-K XBRL data for AAPL, MSFT, WMT, KO, NKE plus a synthetic fictional demo.
Streamlit UI over a deterministic Python package. Optional Claude commentary explains results; it never calculates.

## Commands (Windows; use `.venv/bin/python` elsewhere)

- Run app: `.\.venv\Scripts\python.exe -m streamlit run app.py`
- Offline tests: `.\.venv\Scripts\python.exe -m pytest` (must stay green; no network)
- Live SEC tests: `.\.venv\Scripts\python.exe -m pytest -m live` (needs `SEC_USER_AGENT` in `.env`)
- CLI: `python -m cra demo --memo`, `python -m cra analyze KO --facts --out exports/KO.zip`
- Rebuild demo data: `python scripts/build_demo_data.py` (then update `tests/test_demo_fixture.py` by hand)

## Architecture

`sec_client` -> `pipeline` -> `extraction` (facts with provenance) -> `metrics` -> `rules` -> `memo` / `export`;
`ai` reads finished results only. `app.py` wires loading, sidebar, header and routing; `ui/` renders (components,
views, theme). Neither holds financial logic. `cra/` must never import Streamlit.

UI rules (see `docs/DESIGN.md`): style via `ui/theme.css` tokens; hook CSS on `.cra-*`, `.st-key-<key>`, then
`data-testid`, never generated classes. Blue = actions/selection only; status color always paired with text.
Restart the server after editing `ui/*.py` or `config.toml` (CSS edits apply on rerun).

## Calculation rules (do not weaken without updating tests and METHODOLOGY_VERSION in `cra/__init__.py`)

- Periods come from dates: durations 350-380 days ending on the 10-K's balance-sheet date. Never use API `fy`/`fp`.
- Same-filing rule: inputs for period P come from P's own original 10-K. Growth uses that filing's comparative.
- Missing stays `None` with status `missing`; conflicts are withheld (`conflict`). Never substitute zero.
- Ratios with a zero/negative denominator are `not_meaningful` (liabilities/equity with equity <= 0).
- Total liabilities are not debt. Derivation via the balance-sheet identity must cite components and assumptions.
- Unevaluable rule checks reduce coverage. "No flags" must never be phrased as "low risk". No composite score.
- Synthetic data never gets SEC links; accessions start with `SYN-`.

## Verification requirements

- New extraction or metric logic needs a fixture test in `tests/` (builders in `tests/conftest.py`).
- Report actual test counts. Do not claim live behaviour without running `pytest -m live`.
- `docs/VALIDATION.md` lists only checks actually performed. Mark anything else pending.
- AI: every cited evidence id is validated in code; links are built by the app; the API key never enters payloads,
  logs, or exports. Do not make paid API calls without the user's explicit go-ahead.

## Secrets and privacy

`.env` holds `SEC_USER_AGENT` and `ANTHROPIC_API_KEY`; it is gitignored. Never write the user's email or keys into
tracked files, and never ask the user to paste secrets into chat.

## Project skills

`analyze-company-risk`, `validate-financial-data`, `write-risk-memo`, `evaluate-analysis` in `.claude/skills/`.
