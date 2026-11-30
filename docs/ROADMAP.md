# Roadmap and status checklist

## Done and verified (2026-11-30)

- [x] Deterministic extraction with written selection policy (dates not `fy`, 52/53-week window, same-filing rule)
- [x] Conflict withholding, missing-value preservation, tag priority, non-USD rejection
- [x] Restatement, amendment, tag-change, period-mismatch, unverified-filing detection
- [x] Total liabilities via balance-sheet identity when untagged; cross-check when tagged
- [x] 7 metrics with unavailable / not-meaningful handling
- [x] 7 screening rules with editable thresholds and coverage accounting
- [x] Polite SEC client (declared UA, cache with hashes, pacing, bounded retries, 403/429 handling)
- [x] Synthetic fictional demo with hand-calculated expected results
- [x] Streamlit workstation: Overview, Trends, Review flags, Evidence, Memo, Methodology
- [x] Exports: zip bundle, JSON, CSV, memo
- [x] CLI and four project skills
- [x] 80 offline tests passing (incl. 8 headless UI); 7 live SEC tests passing; mutation check performed
- [x] UI redesign: design tokens, frosted navigation, evidence dialog, container-query responsive layout (checked at 1440/1024/768/375 px)
- [x] Manual validation: Apple FY2024-25, Walmart FY2025-26 (40/40 inputs match)

## Done, not fully verified

- [ ] **AI commentary against the live Claude API.** Built and unit-tested with a mocked client; needs an API key and
      your go-ahead to spend a few cents on one real call. Then check: structured output parses, fallbacks
      parameter accepted, citations pass validation.
- [ ] Manual validation for Microsoft, Coca-Cola, Nike (see `docs/VALIDATION.md`, Pending)
- [ ] GitHub Actions workflow (`.github/workflows/tests.yml`) runs only after the repo is pushed

## Blocked

- Nothing blocked. (Git identity was set and v1 committed on 2026-11-30.)

## Next (prioritized)

1. **Peer comparison view**: the same metrics for all five companies side by side, with the same evidence links.
2. **Debt measure done properly**: short-term borrowings + current portion of long-term debt + long-term debt, with
   finance vs operating lease treatment stated, component reconciliation tests, and coverage labels.
3. **Quick ratio and free cash flow** once inventory and capex tags are mapped and tested across the five companies.
4. **Amendment reconciliation**: show 10-K/A values next to originals when an amendment changes a selected fact.
5. **Point-in-time mode**: "as of date X" selection using filing dates, with tests, before any backtesting claim.
6. **Text signals (careful)**: going-concern language or auditor changes from the filing text, each with a quoted
   source passage.

## Deliberately out of scope

Authentication, billing, trading, portfolio optimization, autonomous agents, multi-agent systems, public deployment,
banks/insurers/foreign filers, composite risk scores.
