---
name: validate-financial-data
description: Inspect period, XBRL tag, unit, and provenance consistency of the facts selected for a company in Company Risk Analyst - annual durations, fiscal year ends, same-filing rule, tag aliases, derived values, conflicts, restatements, and filing verification. Use when a number looks wrong, after changing extraction code, or before trusting a new company's data.
argument-hint: "[TICKER or DEMO]"
---

Validate the selected inputs for `$ARGUMENTS` (default `DEMO`). Read `cra/extraction.py` (`SELECTION_POLICY`,
`LINE_ITEMS`) first so every check below is judged against the written policy, not against intuition.

1. Produce the facts table and issues (live tickers need SEC_USER_AGENT in `.env`):
   - Demo: `.\.venv\Scripts\python.exe -m cra demo --facts`
   - Live: `.\.venv\Scripts\python.exe -m cra analyze <TICKER> --facts`
2. Check and report each item as PASS / ISSUE with the evidence id:
   - **Periods**: every duration fact spans 350-380 days and ends on the filing's fiscal year end; instants sit on it.
     53-week years (370-371 days) are expected for 52/53-week filers.
   - **Same filing**: each fact's `accession` equals the filing for its fiscal period (except `revenue_prior`, which
     is the comparative column of the same filing).
   - **Tags and units**: unit is USD; the chosen tag is the highest-priority one present; a tag change across years
     appears as a `tag_change` issue.
   - **Derived values**: `total_liabilities` rows with taxonomy `derived` list components in `derived_from`; recompute
     the formula by hand from those component rows and confirm it matches to the dollar.
   - **Missing / conflict**: status `missing` or `conflict` has value None (never 0) and the related metric is
     unavailable.
   - **Filings**: each filing is verified in the SEC index; any `period_mismatch`, `unverified_filing`,
     `duplicate_period`, `amendment`, or `restatement` issue is explained.
3. If the company is live, spot-check at least one fact against the filed statement: open the filing index link,
   then the R pages (e.g. `R3.htm` income statement, `R5.htm` balance sheet; numbering varies), and compare.
4. Summarize: what is verified, what is flagged, what you could not check. Do not edit code unless asked; if you
   find a real bug, propose a failing test in `tests/` first.
