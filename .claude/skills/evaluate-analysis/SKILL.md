---
name: evaluate-analysis
description: Evaluate Company Risk Analyst end to end - run the offline test suite, optionally the live SEC checks, confirm the hand-calculated demo fixture, and review the manual validation worksheet for completeness and honesty. Use before a demo, after code changes, or when asked whether the analysis is trustworthy.
argument-hint: "[--live]"
---

Evaluate the project and report actual results only. A passing suite is not validation against audited statements.

1. Offline suite (always): `.\.venv\Scripts\python.exe -m pytest`
   Report the exact pass/fail counts printed. For any failure, show the assertion and name the policy it protects.
2. If `$ARGUMENTS` contains `--live`: `.\.venv\Scripts\python.exe -m pytest -m live`
   These hit the real SEC API. If they fail with network, 403, or 429 errors, report that as an environment blocker,
   not a code defect.
3. Hand-calculated fixture: open `tests/test_demo_fixture.py` and confirm the docstring's input table matches
   `scripts/build_demo_data.py`. If you regenerate demo data, the tests must still pass unchanged.
4. Review `docs/VALIDATION.md`:
   - Every row marked checked must name the filing accession, the statement page, the filed value, the app value,
     and the difference. Rows without those are incomplete; say so.
   - Confirm the worksheet does not claim checks for companies/years that were never performed.
   - Recompute two of its manual ratios yourself from the filed values it lists.
5. Summarize in a short checklist: tests (counts), live checks (ran / skipped / blocked), validation worksheet
   (complete rows vs pending), and the top remaining risk. Do not inflate any number.
