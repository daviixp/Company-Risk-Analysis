# Roadmap and status checklist

## Done and verified (2026-11-30)

- [x] Deterministic extraction with written selection policy (dates not `fy`, 52/53-week window, same-filing rule)
- [x] Conflict withholding, missing-value preservation, tag priority, non-USD rejection
- [x] Restatement, amendment, tag-change, period-mismatch, unverified-filing detection
- [x] Total liabilities via balance-sheet identity when untagged; cross-check when tagged
- [x] v1.1: free cash flow and total debt with an overlap-safe tag policy; debt-to-equity, FCF margin, negative-FCF rule
- [x] 15 companies, each passing an automated admission gate (live test)
- [x] Peer comparison: ranked plot, sortable table, sector filter, evidence click-through
- [x] React + TypeScript UI over a FastAPI layer; light and dark; mobile; evidence sheet; command palette
- [x] Exports: zip bundle, JSON, CSV, memo
- [x] 93 offline Python tests, 6 frontend tests, 17 live SEC tests; mutation check performed (v1.0)
- [x] Manual validation: 10 company-years (Apple, Walmart, Microsoft, Coca-Cola, Nike), zero differences

## Done, not fully verified

- [ ] **AI commentary against the live Claude API.** Built and unit-tested with a mocked client; needs an API key and
      your go-ahead to spend a few cents on one real call. Then check: structured output parses, fallbacks
      parameter accepted, citations pass validation.
- [ ] Manual validation for the ten other companies (see `docs/VALIDATION.md`, Pending)
- [ ] GitHub Actions workflow (`.github/workflows/tests.yml`) runs only after the repo is pushed

## Blocked

- Nothing blocked. (Git identity was set and v1 committed on 2026-11-30.)

## Next (prioritized)

1. **Interest coverage and net debt** now that debt is defined: needs interest-expense tags mapped and validated.
2. **Quick ratio** once inventory tags are mapped and tested across the fifteen companies.
3. **Amendment reconciliation**: show 10-K/A values next to originals when an amendment changes a selected fact.
4. **Point-in-time mode**: "as of date X" selection using filing dates, with tests, before any backtesting claim.
5. **Quarterly view** (10-Q) with the same evidence model, clearly separated from annual results.
6. **Text signals (careful)**: going-concern language or auditor changes, each with a quoted source passage.

## Deliberately out of scope

Authentication, billing, trading, portfolio optimization, autonomous agents, multi-agent systems, public deployment,
banks/insurers/foreign filers, composite risk scores.
