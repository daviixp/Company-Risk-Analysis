# Resume bullet drafts

Built only from implemented features. Bracketed items are placeholders: fill them only with numbers you actually
measured. Never add impact you didn't observe (time saved, users, accuracy beyond what was checked).

**Option A (finance / risk roles)**

> Built a financial-statement screening tool that extracts annual 10-K data from SEC XBRL APIs for 15 public
> companies, computes 9 liquidity, leverage, profitability and free-cash-flow metrics with documented period and
> tag-selection rules, and traces every figure to its XBRL tag and filing; hand-validated 10 company-years against
> filed statements with zero differences.

**Option B (fintech / data roles)**

> Developed a full-stack analytics app (Python engine, FastAPI, React + TypeScript) with a deterministic calculation
> layer, peer comparison, and an evidence panel that reproduces each ratio from source filings; covered XBRL edge cases
> (52/53-week years, conflicting facts, restatements, overlapping debt tags) with [N] automated tests and added
> optional LLM commentary whose citations are validated in code.

Notes:
- Option A's "10 company-years" is true as of 2026-11-30 (`docs/VALIDATION.md`). Update it if you validate more.
- Replace [N] with the current count from `pytest` (93 Python + 6 frontend tests offline, 17 live, on 2026-11-30).
- Don't claim the AI feature was used in production or evaluated for accuracy. It has not been.
