---
name: write-risk-memo
description: Write a concise, source-grounded risk memo for a supported company from Company Risk Analyst's verified structured results, citing evidence ids for every number and separating observations, interpretations, and open questions. Use when asked for a memo, write-up, or summary of a company's financial condition from this app.
argument-hint: "[TICKER or DEMO]"
---

Write a memo for `$ARGUMENTS` (default `DEMO`) using ONLY the app's computed output. You explain; the code calculates.

1. Generate the verified inputs:
   - Demo: `.\.venv\Scripts\python.exe -m cra demo --memo`
   - Live: `.\.venv\Scripts\python.exe -m cra analyze <TICKER> --memo`
   The printed deterministic memo is the factual base. Every number you use must appear there with an evidence id.
2. Write the memo (about 300-450 words) with these sections:
   - **Scope**: company, fiscal year-end dates covered, source (live SEC 10-K XBRL or synthetic), retrieval time.
   - **Direct observations**: 4-6 bullets. Each states one fact, its fiscal period end, and its evidence id(s) in
     backticks, quoting numbers exactly as printed.
   - **Possible interpretations**: 2-4 bullets phrased as hypotheses ("may", "could"), each citing what motivated it.
     Use business-model context carefully (e.g. retailers often run current ratios below 1.0x).
   - **Gaps and questions to research**: coverage gaps, derived values, data-quality issues, and specific places in
     the 10-K to read (MD&A, debt and lease footnotes, segment notes, tax footnote).
   - **Limitations**: one short paragraph: annual XBRL only, 10-K text not read, as-originally-reported values,
     total liabilities are not debt, not a rating or recommendation.
3. Before finishing, check every evidence id you cited exists in the printed output, and that you introduced no
   number that is not printed there. Mark the memo "Draft - requires analyst review".

Never write URLs from memory; the app builds filing links. Never call the company "safe", "low risk", or "distressed".
