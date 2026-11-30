# Interview guide

Short answers you should be able to give from memory, followed by the evidence in this repo. Practise saying them
out loud; if you cannot explain a line, read the code it points to.

## 1. Financial reasoning

**Why these seven metrics?** They cover the four questions a credit or equity analyst asks first: can it pay its
short-term bills (current, cash ratio), how much of the balance sheet is owed to others (liabilities/assets,
liabilities/equity), is it profitable (net margin), does profit turn into cash (OCF margin), and is the business
growing (revenue growth). Each needs only inputs that XBRL reports reliably.

**Why is liabilities/equity "not meaningful" with negative equity?** With a shareholders' deficit the ratio turns
negative, and a bigger deficit makes it *more* negative, which reads as *less* leverage. That is backwards, so the app
refuses to compute it and points to liabilities/assets instead. Negative equity can come from losses or from years of
buybacks at a profitable company, so it is a prompt to read the equity statement, not a verdict.

**Why not call total liabilities "debt"?** Total liabilities include accounts payable, deferred revenue, lease
obligations, and tax liabilities. Apple's total liabilities are around $285B but its term debt is about $91B. A debt
measure needs its components reconciled (short-term borrowings, current portion, long-term debt, finance vs operating
leases) without double counting. That is on the roadmap, not faked.

**Walmart's current ratio is below 1.0 every year. Is Walmart in trouble?** No conclusion from one ratio. Retailers
sell inventory before they pay suppliers, so they run negative working capital by design. That's why thresholds are
editable, the rule carries a caveat, and the app says "worth investigating", never "risky".

**What's the most interesting real signal?** Coca-Cola 2024: operating cash flow fell to $6.8B, 0.64x net income
(from $11.6B in 2023). The filed cash-flow statement shows why at the first level: a $6.2B outflow from "net change in
operating assets and liabilities" (versus $0.8B the year before). The app can't explain the *cause*, because it
doesn't read the 10-K text; the next step is the footnotes behind that line. (Checked on the 2024 10-K,
accession 0000021344-25-000011, cash-flow statement.)

## 2. XBRL and data challenges

**How do you pick "fiscal year 2025"?** By dates, not labels. Each 10-K's period end is the latest balance-sheet
date among its own facts, cross-checked against the SEC's `reportDate`. Income facts must end on that date and span
350-380 days. The API's `fy` field is unreliable for this: a FY2026 10-K labels its FY2025 comparative numbers
`fy=2026` too. *(Code: `cra/extraction.py`, `period_matches`; test: `test_api_fy_field_is_ignored_dates_decide`.)*

**52/53-week years?** Apple ends on the last Saturday of September, so some years are 371 days. A 365-day rule would
drop them. The 350-380 window keeps 52- and 53-week years and still rejects quarters (about 91 days), year-to-date
figures, and transition periods. *(Test: `test_53_week_year_and_noncalendar_year_end_are_annual`.)*

**Tag aliases?** Revenue has several tags. Walmart reports both `Revenues` (total, including membership income) and
`RevenueFromContractWithCustomerExcludingAssessedTax` (net sales). They overlap, so summing them would double count.
The app uses a priority list, records the other as a note, and flags a tag change across years.

**Conflicts?** If one filing reports two different values for the same tag and period, the value is withheld and
flagged. Picking one would be a guess dressed up as data.

**Restatements and amendments?** Each year uses its own original 10-K ("as originally reported"). If a later 10-K
shows a different number for that year, the app discloses it with the percentage difference. 10-K/A amendments are
detected and disclosed, not merged. Reconciling them is out of scope, and the product says so.

**Total liabilities missing for three of five companies?** Walmart, Coca-Cola, and Nike don't tag it. The app derives
it from the balance-sheet identity in the same filing (total liabilities and equity minus total equity incl.
noncontrolling interests minus temporary equity). I validated Walmart by adding up the balance-sheet lines by hand,
which matched to the million. For Apple and Microsoft, the identity reproduces their reported total exactly.

**How do you calculate debt when companies tag it differently?** Borrowings only: current debt plus long-term debt,
excluding leases. I prefer the company's own "total current debt" tag when it exists, because summing components can
double count: Johnson & Johnson's short-term borrowings already include current maturities. Coca-Cola reports a broad
"loans and notes payable" line and commercial paper inside it, so I take the broad tag and never add both. When a
component is missing I say "assumed none" in the evidence, and when the company's current + noncurrent split
disagrees with its own long-term-debt total (Alphabet, McDonald's), the app shows a warning instead of hiding it.

**Free cash flow?** Operating cash flow minus capital expenditures from the same filing. Some companies (Amazon,
NVIDIA, PepsiCo) tag capex as "productive assets", which can include intangibles; the evidence says so. NVIDIA used a
company-specific tag in two years, so free cash flow is shown as unavailable there rather than guessed.

**How did you choose the fifteen companies?** Large US non-financial filers across five sectors. Each had to pass an
automated admission gate (five verified 10-Ks, no conflicting facts, liabilities reconcile, core inputs present),
which runs as a test. I excluded Caterpillar: its captive finance arm makes the balance sheet partly a lender's, which
needs a different framework, like banks.

**Comparing companies with different fiscal years?** Each is measured at its own latest fiscal year end, and the
table shows it. Walmart's year ends in January, Microsoft's in June, Apple's in September. That's up to eleven months
apart, which matters in a fast-moving year, so I make it visible rather than pretend the columns line up.

## 3. Deterministic calculations vs LLM interpretation

**Why doesn't the AI calculate anything?** LLMs can produce plausible but wrong arithmetic, and there's no audit
trail. Here the code calculates. Claude only receives finished numbers with evidence ids, and it must separate
observations, interpretations, and open questions.

**How do you stop it from inventing citations?** Every evidence id it returns is checked against the analysis in
code. Unknown ids are flagged, URLs it writes are stripped, and links are built by the app from verified accessions.
Valid citations don't prove a statement is *true*, so each statement also gets a manual review control.

**Cost control?** Generation runs only on a button click. Results are cached by a hash of the payload and model, so
Streamlit reruns don't re-bill. Changing company, period, or thresholds changes the hash, so a previous company's
commentary can't be shown for a new one.

## 4. Testing

- The offline suite uses tiny fixtures that state exactly which XBRL rows exist, plus mocked HTTP and a mocked
  Claude client. Live SEC checks run separately (`pytest -m live`).
- **Hand-calculated fixture**: the synthetic company's expected ratios and triggered rules are worked out by hand
  in `tests/test_demo_fixture.py`.
- **Mutation check**: I deliberately broke three rules (rejecting 53-week years, resolving conflicts by taking the
  first value, treating missing as computable) and the suite caught each one.
- **Manual validation**: four company-years checked against the filed statements (`docs/VALIDATION.md`).
- What tests don't prove: that XBRL matches the PDF text, or that the interpretation is right.

**Why React and an API instead of Streamlit?** I started in Streamlit because it was fast to prototype. It limited
the interface (widget styling, full-page reruns), so I moved the presentation to React + TypeScript behind a small
FastAPI layer. The financial engine didn't change at all, which is the point of keeping calculations separate:
the same tests cover it either way, and the API has its own contract tests.

## 5. Limitations and trade-offs

| Choice | Benefit | Cost |
|---|---|---|
| As-originally-reported values | Each ratio is internally consistent and traceable to one filing | Ignores later restatements (disclosed instead) |
| Same-filing growth comparative | One presentation basis for both years | Growth may not match the prior year's originally reported revenue |
| No composite score | Every signal stays explainable | Less "headline" output for a dashboard |
| Annual XBRL only | Reliable, free, structured | Misses quarterly deterioration and everything in the text |
| Streamlit | Fast to build, easy to demo | Not a multi-user production app |

## Practice questions

1. Why can a negative liabilities-to-equity ratio mislead?
2. Why does the app select periods by dates instead of the `fy` field?
3. How is total liabilities derived for Walmart, and how did you check it?
4. What does "not evaluable" mean, and why isn't it a pass?
5. How do you know the AI's citations are real, and why isn't that enough?
6. Why can adding short-term borrowings and the current portion of long-term debt double count?
7. Why does the Compare page show each company's fiscal year end?
8. What would you build next, and what data would you need to trust it?
