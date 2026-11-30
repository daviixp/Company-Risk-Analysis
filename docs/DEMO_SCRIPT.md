# Two-minute demo script

Before the call: `python -m api` running, browser at http://localhost:8000, full screen. Open Coca-Cola and the
Compare page once beforehand so everything is cached. If the network is unreliable, demo the offline company and say so.

| Time | Do | Say |
|---|---|---|
| 0:00 | Coca-Cola overview | "This answers three questions about a public company: what changed, which numbers deserve a closer look, and where each number came from. Everything comes from Coca-Cola's original 10-K filings via the SEC's XBRL data." |
| 0:15 | Point at the lede and the six numbers | "These are fiscal-year figures dated by fiscal year end. Margins move in percentage points, ratios in multiples, so the units never get mixed up." |
| 0:30 | Flags | "There's no overall risk score on purpose. Eight transparent rules; for Coca-Cola, weak cash conversion fires in 2024: operating cash flow was only 0.64 times net income. That's a prompt to read the cash-flow statement, not a conclusion." |
| 0:45 | Click *Liabilities to assets* | "Every number opens its evidence. Coca-Cola doesn't tag a total-liabilities figure, so I derive it from the balance-sheet identity in the same filing, with every component cited. I checked it by hand against the 10-K: it matches to the million." |
| 1:05 | Scroll to *Reproduce it*, then the SEC link | "Exact tags, fiscal dates, accession numbers, and a calculation you can rerun yourself. I hand-checked ten company-years like this with zero differences." |
| 1:20 | Compare → rank by *Debt to equity* | "Fifteen companies, one methodology. Each is measured at its own fiscal year end, which the table shows. McDonald's has negative equity, so debt-to-equity is marked not meaningful instead of showing a misleading number." |
| 1:40 | Switch to the demo company (⌘K) | "This fictional company was built to break things: a 53-week year, a conflicting fact, a restatement, an amendment, missing tags. Each is surfaced, not silently fixed." |
| 1:55 | Export | "And everything exports with hashes of the exact SEC responses it used." |

Likely follow-ups are in [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md). Keep Walmart ready for "why is the current ratio
below 1 every year?" (fast inventory turnover and supplier financing; the rule's caveat says so).
