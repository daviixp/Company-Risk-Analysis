# Company Risk Analyst: working notes for Claude Code

Evidence-backed screening of annual SEC 10-K XBRL data for 15 large US non-financial companies plus a synthetic
fictional demo. Python engine (`cra/`) → FastAPI (`api/`) → React + TypeScript UI (`web/`). Optional Claude
commentary explains results; it never calculates.

## Commands (Windows; use `.venv/bin/python` elsewhere)

- Run app: `.\.venv\Scripts\python.exe -m api` → http://localhost:8000 (serves the committed `web/dist`)
- UI dev: `cd web; npm run dev` (Vite on :5173, proxies `/api` to :8000); `npm run build` type-checks and rebuilds dist
- Offline tests: `.\.venv\Scripts\python.exe -m pytest` (must stay green; no network)
- Live SEC tests: `.\.venv\Scripts\python.exe -m pytest -m live` (needs `SEC_USER_AGENT` in `.env`)
- Frontend tests: `cd web; npm test`
- CLI: `python -m cra demo --memo`, `python -m cra analyze KO --facts --out exports/KO.zip`
- Rebuild demo data: `python scripts/build_demo_data.py` (then update `tests/test_demo_fixture.py` by hand)

## Architecture

`sec_client` → `pipeline` → `extraction` (facts with provenance, derivations) → `metrics` → `rules` → `memo` / `export`;
`ai` reads finished results only. `api/main.py` serializes; `web/src` renders. Neither holds financial logic.
`web/src/types.ts` mirrors `serialize()` in `api/main.py`; change both together. Rebuild `web/dist` after UI edits.

## Calculation rules (do not weaken without tests and a METHODOLOGY_VERSION bump in `cra/__init__.py`)

- Periods come from dates: durations 350-380 days ending on the 10-K's balance-sheet date. Never use API `fy`/`fp`.
- Same-filing rule: inputs for period P come from P's own original 10-K. Growth uses that filing's comparative.
- Missing stays `None` (`missing`); conflicts are withheld (`conflict`). Never substitute zero, except a debt
  component explicitly disclosed as "assumed none".
- Zero/negative denominators are `not_meaningful` (e.g. liabilities/equity and debt/equity with equity <= 0).
- Total liabilities are not debt. Derivations (liabilities, free cash flow, debt) cite components and assumptions.
- Debt: prefer the company's own `DebtCurrent`; never sum overlapping tags; exclude leases unless inside the
  company's own debt tag (disclose); cross-check against `LongTermDebt` when comparable.
- Unevaluable rule checks reduce coverage. "No flags" is never "low risk". No composite score.
- New companies must pass `tests/live` (admission gate) before being added to `SUPPORTED`.
- Synthetic data never gets SEC links; accessions start with `SYN-`.

## UI rules (docs/DESIGN.md)

Tokens live in `web/src/styles.css`. Blue = actions/selection only; status color always with text or a symbol;
charts start at zero and never mix units; caveats are visible, not tooltips; every control is a real button/link/input.

## Verification requirements

- Report actual test counts; don't claim live behaviour without running `pytest -m live`.
- `docs/VALIDATION.md` lists only checks actually performed.
- AI: cited ids validated in code; links built by the app; the key never enters payloads, responses, logs or exports.
  No paid API calls without the user's explicit go-ahead.

## Secrets

`.env` holds `SEC_USER_AGENT` and `ANTHROPIC_API_KEY` and is gitignored. Never write the user's email or keys into
tracked files.

## Project skills

`analyze-company-risk`, `validate-financial-data`, `write-risk-memo`, `evaluate-analysis` in `.claude/skills/`.
