"""Generate the SYNTHETIC offline demo dataset for a fictional company.

Run:  python scripts/build_demo_data.py

The output mimics the *shape* of SEC companyfacts / submissions JSON so the demo exercises the exact same
code path as live data. Every number is invented. Accession numbers start with "SYN-" so they can never be
mistaken for (or turned into) real SEC links.

The dataset deliberately contains the messy cases the selection policy must handle:
  * a 53-week fiscal year (FYE 2024-02-03, 370-day duration) and Saturday-nearest-Jan-31 year ends
  * a quarterly (14-week) revenue fact inside a 10-K, and 10-Q facts, which must be ignored
  * a revenue tag change (SalesRevenueNet -> RevenueFromContractWithCustomerExcludingAssessedTax)
  * a duplicate (identical) Assets entry, collapsed
  * a CONFLICT: two different operating-cash-flow values in the FY2021 10-K -> withheld
  * a 10-K/A amendment for FY2023 -> disclosed, not merged
  * a restated comparative: FY2024 revenue 4,600 originally, 4,550 in the FY2025 10-K
  * a missing tag: no cash fact in FY2025 -> cash ratio unavailable
  * no total-liabilities tag in FY2025 -> derived from the balance-sheet identity
  * debt: no short-term borrowings tag in FY2022 (assumed none, disclosed); FY2025 tags DebtCurrent only
  * negative free cash flow in FY2024 and FY2025
Hand-calculated expected results live in tests/test_demo_fixture.py.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "demo"
M = 1_000_000
GENERATED_ON = "2026-11-30"  # fixed so the file is byte-for-byte reproducible

# Fiscal year ends: Saturday nearest January 31.
FYE = {2019: date(2020, 2, 1), 2020: date(2021, 1, 30), 2021: date(2022, 1, 29), 2022: date(2023, 1, 28),
       2023: date(2024, 2, 3), 2024: date(2025, 2, 1), 2025: date(2026, 1, 31)}
assert all(d.weekday() == 5 for d in FYE.values()), "fiscal year ends must be Saturdays"


def start(fy: int) -> date:
    return FYE[fy - 1] + timedelta(days=1)


FILINGS = [  # accession, form, filed, fiscal year reported
    ("SYN-0000001-22", "10-K", "2022-03-25", 2021),
    ("SYN-0000001-23", "10-K", "2023-03-24", 2022),
    ("SYN-0000001-24", "10-K", "2024-03-29", 2023),
    ("SYN-0000002-24", "10-K/A", "2024-06-14", 2023),
    ("SYN-0000001-25", "10-K", "2025-03-28", 2024),
    ("SYN-0000001-26", "10-K", "2026-03-27", 2025),
]
QUARTERLY = [("SYN-0000003-25", "10-Q", "2025-06-06", 2025, date(2025, 5, 3))]

# As-originally-reported values, USD millions. None = not tagged in that year's filing.
IS = {  # income statement / cash flow (durations)
    #       revenue  net_income  ocf
    2020: (3800, 228, 300),
    2021: (4000, 240, (360, 365)),  # conflicting OCF values in the same filing
    2022: (4400, 286, 429),
    2023: (4840, 290.4, 435.6),
    2024: (4600, 179.4, 138),
    2025: (4140, -41.4, -82.8),
}
BS = {  # balance sheet (instants)
    #     assets  current_assets  current_liab  cash  liabilities  equity
    2020: (2800, 1400, 950, 380, 1700, 1100),
    2021: (3000, 1500, 1000, 400, 1800, 1200),
    2022: (3300, 1650, 1100, 440, 2000, 1300),
    2023: (3600, 1760, 1320, 330, 2300, 1300),
    2024: (3700, 1700, 1600, 200, 2600, 1100),
    2025: (3750, 1500, 1875, None, None, 850),
}
RESTATED_COMPARATIVE = {(2025, 2024, "revenue"): 4550}  # FY2025 10-K restates FY2024 revenue
CAPEX = {2020: 180, 2021: 200, 2022: 250, 2023: 300, 2024: 260, 2025: 150}
DEBT = {  # short-term borrowings, current portion of LTD, noncurrent LTD (USD millions)
    2020: (40, 100, 550), 2021: (50, 100, 600), 2022: (None, 100, 700), 2023: (120, 150, 800),
    2024: (300, 150, 900), 2025: (350, 150, 1000),
}

facts: dict[str, dict] = {}


def add(tag: str, val_m: float, accn: str, form: str, filed: str, fy: int, end: date, begin: date | None = None,
        fp: str = "FY") -> None:
    row = {"end": end.isoformat(), "val": int(round(val_m * M)), "accn": accn, "fy": fy, "fp": fp, "form": form,
           "filed": filed}
    if begin:
        row = {"start": begin.isoformat(), **row}
    facts.setdefault(tag, {"label": tag, "description": "Synthetic.", "units": {"USD": []}})["units"]["USD"].append(row)


def revenue_tag(fy_of_filing: int) -> str:
    return "SalesRevenueNet" if fy_of_filing <= 2021 else "RevenueFromContractWithCustomerExcludingAssessedTax"


for accn, form, filed, fy in FILINGS:
    for year in (fy - 1, fy):  # current year plus prior-year comparative
        rev, ni, ocf = IS[year]
        rev = RESTATED_COMPARATIVE.get((fy, year, "revenue"), rev)
        if form == "10-K/A":
            if year == fy:
                add("NetIncomeLoss", 284, accn, form, filed, fy, FYE[year], start(year))  # amended figure
                add("Assets", BS[year][0], accn, form, filed, fy, FYE[year])
            continue
        add(revenue_tag(fy), rev, accn, form, filed, fy, FYE[year], start(year))
        add("NetIncomeLoss", ni, accn, form, filed, fy, FYE[year], start(year))
        if isinstance(ocf, tuple):  # conflict appears only in its own filing; later comparative uses the first
            ocf_values = ocf if year == fy else ocf[:1]
        else:
            ocf_values = (ocf,)
        for v in ocf_values:
            add("NetCashProvidedByUsedInOperatingActivities", v, accn, form, filed, fy, FYE[year], start(year))
        add("PaymentsToAcquirePropertyPlantAndEquipment", CAPEX[year], accn, form, filed, fy, FYE[year], start(year))
        stb, ltdc, ltdn = DEBT[year]
        if fy == 2025:  # FY2025 10-K tags only its own total of current debt (DebtCurrent) - preferred route
            add("DebtCurrent", stb + ltdc, accn, form, filed, fy, FYE[year])
        else:
            if stb is not None and fy != 2022:  # FY2022 10-K tags no short-term borrowings (assumed-none case)
                add("ShortTermBorrowings", stb, accn, form, filed, fy, FYE[year])
            add("LongTermDebtCurrent", ltdc, accn, form, filed, fy, FYE[year])
        add("LongTermDebtNoncurrent", ltdn, accn, form, filed, fy, FYE[year])
        assets, ca, cl, cash, liab, eq = BS[year]
        add("Assets", assets, accn, form, filed, fy, FYE[year])
        add("LiabilitiesAndStockholdersEquity", assets, accn, form, filed, fy, FYE[year])
        add("AssetsCurrent", ca, accn, form, filed, fy, FYE[year])
        add("LiabilitiesCurrent", cl, accn, form, filed, fy, FYE[year])
        add("StockholdersEquity", eq, accn, form, filed, fy, FYE[year])
        if cash is not None and fy != 2025:  # FY2025 10-K tags no cash fact at all (missing-tag case)
            add("CashAndCashEquivalentsAtCarryingValue", cash, accn, form, filed, fy, FYE[year])
        if liab is not None and fy != 2025:  # FY2025 10-K stops tagging total liabilities (derivation case)
            add("Liabilities", liab, accn, form, filed, fy, FYE[year])

# Duplicate identical Assets entry in the FY2022 10-K (collapsed by the selection policy).
add("Assets", BS[2022][0], "SYN-0000001-23", "10-K", "2023-03-24", 2022, FYE[2022])
# A 14-week fourth-quarter revenue fact inside the FY2023 10-K (must be rejected as non-annual).
add(revenue_tag(2023), 1452, "SYN-0000001-24", "10-K", "2024-03-29", 2023, FYE[2023], date(2023, 10, 29), fp="Q4")
# 10-Q facts (wrong form; must be ignored).
for accn, form, filed, fy, end in QUARTERLY:
    add(revenue_tag(fy), 980, accn, form, filed, fy, end, start(fy), fp="Q1")
    add("Assets", 3720, accn, form, filed, fy, end, fp="Q1")

NOTICE = {"notice": "SYNTHETIC DATA for a fictional company. Not SEC data. Do not cite.",
          "generated_on": GENERATED_ON, "generator": "scripts/build_demo_data.py"}
companyfacts = {"_synthetic": NOTICE, "cik": 0,
                "entityName": "Fernwood Provisions Co. (FICTIONAL - synthetic demo data)",
                "facts": {"us-gaap": facts}}
all_filings = [(a, f, d, FYE[fy].isoformat()) for a, f, d, fy in FILINGS] + \
              [(a, f, d, e.isoformat()) for a, f, d, _, e in QUARTERLY]
all_filings.sort(key=lambda r: r[2], reverse=True)
submissions = {"_synthetic": NOTICE, "cik": "0", "name": companyfacts["entityName"], "fiscalYearEnd": "0131",
               "filings": {"recent": {"accessionNumber": [r[0] for r in all_filings],
                                      "form": [r[1] for r in all_filings],
                                      "filingDate": [r[2] for r in all_filings],
                                      "reportDate": [r[3] for r in all_filings],
                                      "primaryDocument": [None for _ in all_filings]},
                           "files": []}}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "synthetic_companyfacts.json").write_text(json.dumps(companyfacts, indent=1) + "\n")
    (OUT / "synthetic_submissions.json").write_text(json.dumps(submissions, indent=1) + "\n")
    print(f"Wrote {sum(len(v['units']['USD']) for v in facts.values())} synthetic facts to {OUT}")
