---
name: analyze-company-risk
description: Run the established Company Risk Analyst workflow for one supported company (any of the 15 tickers in cra/companies.py) or the synthetic DEMO company, then summarize what changed, which rules fired, coverage gaps, and data-quality issues with evidence ids. Use when asked to analyze, screen, or review a company in this repo.
argument-hint: "[TICKER or DEMO] [years 3-5]"
---

Analyze `$ARGUMENTS` with the project's deterministic pipeline. Never compute ratios yourself; the code does that.

1. Parse the arguments: ticker (default `DEMO`), years (default 5). Supported: AAPL, MSFT, GOOGL, META, NVDA, AMZN, WMT,
   COST, HD, KO, PEP, PG, NKE, MCD, JNJ, and DEMO.
   Anything else (banks, insurers, foreign filers) is out of scope: say so and stop.
2. Run from the repo root (Windows PowerShell shown; use `.venv/bin/python` on macOS/Linux):
   - Demo: `.\.venv\Scripts\python.exe -m cra demo --memo --out exports/DEMO_bundle.zip`
   - Live: `.\.venv\Scripts\python.exe -m cra analyze <TICKER> --years <N> --memo --out exports/<TICKER>_bundle.zip`
   If it prints `SEC error`, report the message as-is (usually SEC_USER_AGENT missing in `.env`). Do not retry in a loop
   and never write the user's email into any file yourself.
3. Report, in this order, citing evidence ids exactly as printed (e.g. `M:current_ratio:2026-09-26`):
   - Fiscal period covered (fiscal year END dates, not "current" health) and the source (live SEC vs synthetic).
   - What changed in the latest year versus the prior year.
   - Triggered flags with their detail strings. If none: say no rule triggered and that this is not a finding of low risk.
   - Coverage: metrics computed, rule checks not evaluable (gaps, not passes), any derived total liabilities.
   - Data-quality issues (conflicts, restatements, amendments, tag changes).
4. End with 2-3 questions an analyst should research in the 10-K text, which this app does not read.

Rules: describe flags as "worth investigating", never as a credit rating, bankruptcy prediction, or investment advice.
Total liabilities are not debt. If the synthetic company is analyzed, say clearly that its numbers are invented.
