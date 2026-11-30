"""Annual fact selection from SEC XBRL `companyfacts` JSON. The rules are in SELECTION_POLICY below; the
app's Methodology tab renders that same list, so code and documentation cannot drift apart."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta

from . import fmt
from .companies import Company, concept_api_url, filing_index_url, inline_viewer_url, primary_document_url
from .models import DataIssue, Fact, Filing

ANNUAL_MIN_DAYS = 350
ANNUAL_MAX_DAYS = 380
TAXONOMY = "us-gaap"
UNIT = "USD"
ORIGINAL_FORM = "10-K"
AMENDMENT_FORM = "10-K/A"
RECONCILIATION_TOLERANCE = 0.005  # derived vs reported liabilities may differ by rounding only
RESTATEMENT_WARNING_PCT = 1.0
ANCHOR_TAGS = ("Assets", "LiabilitiesAndStockholdersEquity")

SELECTION_POLICY: list[tuple[str, str]] = [
    ("Filing universe", "Original 10-K filings only. 10-K/A amendments are detected and disclosed, not merged."),
    ("Fiscal period", "Each 10-K's period end is the latest balance-sheet date among its own Assets facts, "
     "cross-checked against the SEC submissions reportDate. The API's fy/fp fields are never used to pick periods "
     "(a FY2026 10-K labels its FY2025 comparatives fy=2026)."),
    ("Annual durations", f"Income and cash-flow facts must end on the period end and span {ANNUAL_MIN_DAYS}-"
     f"{ANNUAL_MAX_DAYS} days. That admits 52-week (363-364 day) and 53-week (370-371 day) years and rejects "
     "quarters, year-to-date values, and fiscal-year transition periods."),
    ("Balance-sheet instants", "Balance-sheet facts must be instants dated exactly on the period end."),
    ("Same-filing rule", "Every input for fiscal period P comes from P's own 10-K, so ratios never mix filings. "
     "Values are as originally reported; later restatements are detected and disclosed, not silently applied."),
    ("Revenue growth basis", "Growth compares current revenue with the prior-year comparative column of the SAME "
     "10-K (same tag, period ending the day before the current one starts). Fallback: the prior year's own 10-K, "
     "labelled in the evidence."),
    ("Units", "USD only. Facts reported in other units are ignored and noted."),
    ("Tag aliases", "Each line item has an ordered tag list. The first tag with a matching fact wins; other tags "
     "found in the same filing are shown as notes and never summed, because they can overlap."),
    ("Duplicates and conflicts", "Identical duplicates are collapsed. Different values for the same tag, period, "
     "and filing are a CONFLICT: the value is withheld and the issue surfaced. Nothing is picked arbitrarily."),
    ("Missing data", "Missing stays missing. Nothing is ever replaced with zero; unavailable inputs make metrics "
     "unavailable and rule checks not evaluable, which reduces coverage."),
    ("Derived total liabilities", "When a company does not tag Liabilities (Walmart, Coca-Cola and Nike do not), "
     "it is derived from the same filing: total liabilities and equity minus total equity (incl. noncontrolling "
     "interests) minus temporary equity. Labelled as derived, with every component cited and assumptions stated. "
     "When a company does tag it, the identity is used as a cross-check."),
    ("Scope", "SEC company facts aggregate facts that apply to the entire filing entity, so segment values are "
     "out of scope (implied by SEC documentation wording). Banks, insurers, and foreign filers are not supported."),
    ("Point in time", "Not claimed. Filing dates are recorded, but availability-as-of-date is not enforced or tested."),
    ("Free cash flow (v1.1)", "Operating cash flow minus capital expenditures from the same 10-K. Capex is "
     "PaymentsToAcquirePropertyPlantAndEquipment, else PaymentsToAcquireProductiveAssets (which can include "
     "intangibles; noted when used). Unavailable if either input is missing."),
    ("Total debt (v1.1)", "Borrowings only: current debt plus long-term debt, excluding operating and finance lease "
     "liabilities. Current debt uses the company's own DebtCurrent total when tagged; otherwise short-term borrowings "
     "plus the current portion of long-term debt, with an absent component stated as assumed zero. Tags are never "
     "summed across overlapping concepts. Where a company's own debt tag includes finance leases, that is noted. When "
     "LongTermDebt (total) is tagged, current + noncurrent is cross-checked against it. Total liabilities remain a "
     "separate, broader measure."),
]


@dataclass(frozen=True)
class LineItem:
    key: str
    label: str
    kind: str  # instant | duration
    tags: tuple[str, ...]  # priority order
    definition: str
    core: bool = True  # False = supporting input used only for derivations


LINE_ITEMS: dict[str, LineItem] = {
    li.key: li
    for li in [
        LineItem("revenue", "Revenue", "duration",
                 ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                  "RevenueFromContractWithCustomerIncludingAssessedTax"),
                 "Total revenue for the fiscal year. 'Revenues' (which can include other income such as "
                 "membership fees) is preferred; contract-revenue tags are used when that is all a company reports."),
        LineItem("net_income", "Net income", "duration", ("NetIncomeLoss",),
                 "Net income (loss) attributable to the parent company."),
        LineItem("operating_cash_flow", "Operating cash flow", "duration",
                 ("NetCashProvidedByUsedInOperatingActivities",),
                 "Net cash provided by (used in) operating activities."),
        LineItem("current_assets", "Current assets", "instant", ("AssetsCurrent",),
                 "Assets expected to be converted to cash or used within one year or operating cycle."),
        LineItem("current_liabilities", "Current liabilities", "instant", ("LiabilitiesCurrent",),
                 "Obligations due within one year or operating cycle."),
        LineItem("cash", "Cash and cash equivalents", "instant", ("CashAndCashEquivalentsAtCarryingValue",),
                 "Cash and cash equivalents only. Excludes restricted cash and marketable securities."),
        LineItem("total_assets", "Total assets", "instant", ("Assets",), "Total assets."),
        LineItem("total_liabilities", "Total liabilities", "instant", ("Liabilities",),
                 "All liabilities (operating and financing). NOT interest-bearing debt. Derived from the "
                 "balance-sheet identity when the company does not tag a total."),
        LineItem("shareholders_equity", "Shareholders' equity", "instant",
                 ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
                 "Equity attributable to the parent. Some companies (e.g. P&G, J&J) tag only total equity including "
                 "noncontrolling interests; that fallback is used and noted when the parent-only tag is absent."),
        LineItem("liabilities_and_equity", "Total liabilities and equity", "instant",
                 ("LiabilitiesAndStockholdersEquity",), "Balance-sheet total (equals total assets).", core=False),
        LineItem("total_equity_incl_nci", "Total equity incl. noncontrolling interests", "instant",
                 ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",),
                 "Parent equity plus noncontrolling interests.", core=False),
        LineItem("noncontrolling_interest", "Noncontrolling interests", "instant", ("MinorityInterest",),
                 "Equity of subsidiaries not owned by the parent.", core=False),
        LineItem("temporary_equity", "Temporary (mezzanine) equity", "instant",
                 ("TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterest",
                  "RedeemableNoncontrollingInterestEquityCarryingAmount",
                  "TemporaryEquityCarryingAmountAttributableToParent"),
                 "Redeemable interests reported between liabilities and equity. One tag used (they overlap).",
                 core=False),
        # --- methodology v1.1: free cash flow and debt inputs ---
        LineItem("capex", "Capital expenditures", "duration",
                 ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"),
                 "Cash paid for property, plant and equipment, as reported in investing activities (a positive number)."),
        LineItem("debt_current_total", "Total current debt (as tagged)", "instant", ("DebtCurrent",),
                 "The company's own total of debt due within a year. Preferred over summing components, which can overlap.",
                 core=False),
        LineItem("short_term_borrowings", "Short-term borrowings", "instant",
                 ("ShortTermBorrowings", "NotesAndLoansPayable", "LoansAndNotesPayable", "NotesPayableCurrent",
                  "CommercialPaper", "OtherShortTermBorrowings"),
                 "Short-term borrowings and commercial paper. Broad tags first; components such as commercial paper "
                 "only when no broader tag is reported. Never summed across tags.", core=False),
        LineItem("long_term_debt_current", "Current portion of long-term debt", "instant",
                 ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"),
                 "Long-term debt due within a year.", core=False),
        LineItem("long_term_debt_noncurrent", "Long-term debt (noncurrent)", "instant",
                 ("LongTermDebtNoncurrent", "LongTermNotesPayable", "LongTermDebtAndCapitalLeaseObligations"),
                 "Long-term debt due after one year.", core=False),
        LineItem("long_term_debt_total", "Long-term debt incl. current portion (cross-check)", "instant",
                 ("LongTermDebt",), "Used only to cross-check the current + noncurrent split.", core=False),
    ]
}
LEASE_INCLUSIVE_TAGS = ("LongTermDebtAndCapitalLeaseObligationsCurrent", "LongTermDebtAndCapitalLeaseObligations")
DEBT_CROSSCHECK_TOLERANCE = 0.01
CORE_ITEMS = [k for k, v in LINE_ITEMS.items() if v.core]


def fact_id(line_item: str, period_end: date) -> str:
    return f"F:{line_item}:{period_end.isoformat()}"


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def _gaap(companyfacts: dict) -> dict:
    return companyfacts.get("facts", {}).get(TAXONOMY, {})


def _rows(gaap: dict, tag: str, unit: str = UNIT) -> list[dict]:
    return gaap.get(tag, {}).get("units", {}).get(unit, [])


def period_matches(row: dict, kind: str, period_end: date) -> bool:
    """True if an XBRL row represents the annual duration / instant ending on period_end."""
    if row.get("end") != period_end.isoformat():
        return False
    start = row.get("start")
    if kind == "instant":
        return not start
    if not start:
        return False
    return ANNUAL_MIN_DAYS <= (period_end - date.fromisoformat(start)).days <= ANNUAL_MAX_DAYS


# --------------------------------------------------------------------------------------------------
# Filings
# --------------------------------------------------------------------------------------------------

def submission_rows(submissions_page: dict) -> list[dict]:
    """Flatten a submissions JSON (or one of its extra 'files' pages) into row dicts."""
    cols = submissions_page.get("filings", {}).get("recent", submissions_page)
    keys = ("accessionNumber", "form", "filingDate", "reportDate", "primaryDocument")
    n = len(cols.get("accessionNumber", []))
    return [{k: (cols.get(k) or [None] * n)[i] for k in keys} for i in range(n)]


def annual_filings(companyfacts: dict, rows: list[dict], company: Company) -> tuple[list[Filing], list[DataIssue]]:
    """All original 10-K filings that carry balance-sheet XBRL facts, one per fiscal period, ascending."""
    gaap = _gaap(companyfacts)
    issues: list[DataIssue] = []
    found: dict[str, dict] = {}
    for tag in ANCHOR_TAGS:
        for r in _rows(gaap, tag):
            if r.get("form") != ORIGINAL_FORM or r.get("start"):
                continue
            info = found.setdefault(r["accn"], {"filed": _d(r.get("filed")), "end": _d(r["end"])})
            info["end"] = max(info["end"], _d(r["end"]))

    subs = {r["accessionNumber"]: r for r in rows}
    filings: list[Filing] = []
    for accn, info in found.items():
        sub = subs.get(accn)
        verified = bool(sub) and sub.get("form") == ORIGINAL_FORM
        period_end = info["end"]
        source = "Latest balance-sheet date among this filing's own Assets facts"
        report_date = _d(sub.get("reportDate")) if sub else None
        if report_date and report_date != period_end:
            issues.append(DataIssue(
                "warning", "period_mismatch",
                f"Filing {accn}: SEC index reportDate is {report_date} but its balance-sheet facts end "
                f"{period_end}. Facts are selected on the balance-sheet date.", period_end))
        elif report_date:
            source += " (matches SEC submissions reportDate)"
        if not verified:
            issues.append(DataIssue(
                "warning", "unverified_filing",
                f"Accession {accn} is in XBRL company facts but was not found as a 10-K in the SEC submissions "
                f"index, so its filing link is not verified.", period_end))
        primary = sub.get("primaryDocument") if sub else None
        links = {}
        if verified and not company.synthetic and company.cik:
            links["index_url"] = filing_index_url(company.cik, accn)
            if primary:
                links["document_url"] = primary_document_url(company.cik, accn, primary)
                links["viewer_url"] = inline_viewer_url(company.cik, accn, primary)
        filings.append(Filing(
            accession=accn, form=ORIGINAL_FORM,
            filed=_d(sub["filingDate"]) if sub and sub.get("filingDate") else info["filed"],
            period_end=period_end, period_end_source=source, primary_document=primary, verified=verified, **links))

    by_period: dict[date, list[Filing]] = defaultdict(list)
    for f in filings:
        by_period[f.period_end].append(f)
    chosen = []
    for p, fs in by_period.items():
        fs.sort(key=lambda f: (f.filed, f.accession))
        chosen.append(fs[0])
        if len(fs) > 1:
            issues.append(DataIssue(
                "warning", "duplicate_period",
                f"{len(fs)} original 10-K filings report FYE {p}: {', '.join(f.accession for f in fs)}. "
                f"Using the earliest filed ({fs[0].accession}).", p))
    chosen.sort(key=lambda f: f.period_end)
    return chosen, issues


# --------------------------------------------------------------------------------------------------
# Facts
# --------------------------------------------------------------------------------------------------

def _base(item_key: str, label: str, filing: Filing, period_key: date) -> dict:
    return dict(fact_id=fact_id(item_key, period_key), line_item=item_key, label=label, taxonomy=TAXONOMY,
                unit=UNIT, form=filing.form, filed=filing.filed, accession=filing.accession,
                filing_url=filing.index_url)


def select_fact(gaap: dict, item: LineItem, filing: Filing, company: Company) -> Fact:
    """Pick the value of one line item for the fiscal period of `filing`, from that filing only."""
    p = filing.period_end
    chosen_tag, chosen_rows, alternates, other_units = None, [], [], []
    for tag in item.tags:
        rows = [r for r in _rows(gaap, tag) if r.get("accn") == filing.accession and period_matches(r, item.kind, p)]
        if rows and chosen_tag is None:
            chosen_tag, chosen_rows = tag, rows
        elif rows:
            alternates.append(f"{tag} = {fmt.usd(rows[0]['val'])}")
        for unit, urows in gaap.get(tag, {}).get("units", {}).items():
            if unit != UNIT and any(r.get("accn") == filing.accession and period_matches(r, item.kind, p) for r in urows):
                other_units.append(f"{tag} [{unit}]")

    base = _base(item.key, item.label, filing, p)
    notes: list[str] = []
    if other_units:
        notes.append("Ignored non-USD facts: " + ", ".join(other_units) + ".")
    if chosen_tag is None:
        notes.insert(0, f"No {'annual' if item.kind == 'duration' else 'year-end'} fact for "
                        f"{' / '.join(item.tags)} ending {p} in filing {filing.accession}.")
        return Fact(**base, tag="", value=None, period_start=None, period_end=p, status="missing", notes=tuple(notes))

    values = sorted({float(r["val"]) for r in chosen_rows})
    r0 = chosen_rows[0]
    extra = dict(tag=chosen_tag, period_start=_d(r0.get("start")), period_end=p, api_fy=r0.get("fy"),
                 api_fp=r0.get("fp"),
                 concept_url=None if company.synthetic or not company.cik else concept_api_url(company.cik, TAXONOMY, chosen_tag))
    if chosen_tag != item.tags[0]:
        notes.append(f"Preferred tag {item.tags[0]} not reported in this filing; used {chosen_tag}.")
    if alternates:
        notes.append("Also reported in this filing, not used (lower tag priority; never summed): " + "; ".join(alternates) + ".")
    if len(chosen_rows) > len(values):
        notes.append(f"{len(chosen_rows)} entries for this tag and period; identical values collapsed.")
    if len(values) > 1:
        notes.insert(0, f"CONFLICT: {len(values)} different values for {chosen_tag} in the same filing and period "
                        f"({', '.join(fmt.usd_full(v) for v in values)}). Value withheld rather than guessed.")
        return Fact(**base, **extra, value=None, status="conflict", notes=tuple(notes))
    return Fact(**base, **extra, value=values[0], notes=tuple(notes))


def select_prior_comparative(gaap: dict, filing: Filing, current: Fact) -> Fact:
    """Prior-year revenue as restated in the CURRENT filing (same tag, adjacent annual period)."""
    key = "revenue_prior"
    base = _base(key, "Revenue (prior-year comparative in this filing)", filing, filing.period_end)
    if not current.ok or current.period_start is None:
        return Fact(**base, tag="", value=None, period_start=None, period_end=filing.period_end, status="missing",
                    notes=("Current-year revenue unavailable, so no adjacent comparative can be identified.",))
    prior_end = current.period_start - timedelta(days=1)
    rows = [r for r in _rows(gaap, current.tag) if r.get("accn") == filing.accession
            and period_matches(r, "duration", prior_end)]
    concept = current.concept_url
    if not rows:
        return Fact(**base, tag=current.tag, value=None, period_start=None, period_end=prior_end, status="missing",
                    concept_url=concept,
                    notes=(f"Filing {filing.accession} has no annual {current.tag} fact ending {prior_end} "
                           f"(the day before the current period starts).",))
    values = sorted({float(r["val"]) for r in rows})
    extra = dict(tag=current.tag, period_start=_d(rows[0].get("start")), period_end=prior_end,
                 api_fy=rows[0].get("fy"), api_fp=rows[0].get("fp"), concept_url=concept)
    if len(values) > 1:
        return Fact(**base, **extra, value=None, status="conflict",
                    notes=(f"CONFLICT: {len(values)} different comparative values. Value withheld.",))
    return Fact(**base, **extra, value=values[0],
                notes=("Comparative column of the current 10-K: same tag and presentation basis as current revenue.",))


def derive_total_liabilities(per: dict[str, Fact], filing: Filing) -> Fact | None:
    """Total liabilities = total liabilities & equity - total equity (incl. NCI) - temporary equity."""
    le, te, se = per["liabilities_and_equity"], per["total_equity_incl_nci"], per["shareholders_equity"]
    nci, tmp = per["noncontrolling_interest"], per["temporary_equity"]
    if not le.ok:
        return None
    comps, notes = [le], []
    if te.ok:
        equity, eq_label = te.value, te.tag
        comps.append(te)
    elif se.ok and nci.ok:
        equity, eq_label = se.value + nci.value, f"({se.tag} + {nci.tag})"
        comps += [se, nci]
    elif se.ok:
        equity, eq_label = se.value, se.tag
        comps.append(se)
        notes.append("No noncontrolling-interest tag in this filing; total equity assumed equal to parent equity.")
    else:
        return None
    if tmp.ok:
        temp, temp_label = tmp.value, tmp.tag
        comps.append(tmp)
    else:
        temp, temp_label = 0.0, "temporary equity (none tagged)"
        notes.append("No temporary (mezzanine) equity tag in this filing; assumed none. If the balance sheet shows "
                     "redeemable interests outside equity, this derived value would overstate liabilities.")
    value = le.value - equity - temp
    formula = (f"{le.tag} {fmt.usd_full(le.value)} - {eq_label} {fmt.usd_full(equity)} - {temp_label} "
               f"{fmt.usd_full(temp)} = {fmt.usd_full(value)}")
    base = _base("total_liabilities", "Total liabilities (derived)", filing, filing.period_end)
    base["taxonomy"] = "derived"
    return Fact(**base, tag="Derived: balance-sheet identity", value=value, period_start=None,
                period_end=filing.period_end,
                notes=("Company did not tag a total-liabilities fact for this period; derived from the "
                       "balance-sheet identity using facts from the same filing.", *notes),
                derived_from=tuple(c.fact_id for c in comps), formula=formula)


def _derived(key: str, label: str, filing: Filing, value: float | None, comps: list[Fact], formula: str | None,
             notes: list[str], period_start=None) -> Fact:
    base = _base(key, label, filing, filing.period_end)
    base["taxonomy"] = "derived"
    if value is None:
        return Fact(**base, tag="Derived", value=None, period_start=period_start, period_end=filing.period_end,
                    status="missing", notes=tuple(notes))
    return Fact(**base, tag="Derived", value=value, period_start=period_start, period_end=filing.period_end,
                notes=tuple(notes), derived_from=tuple(c.fact_id for c in comps), formula=formula)


def derive_free_cash_flow(per: dict[str, Fact], filing: Filing) -> Fact:
    """Free cash flow = operating cash flow - capital expenditures, both from the same 10-K."""
    ocf, capex = per["operating_cash_flow"], per["capex"]
    label = "Free cash flow (derived)"
    if not (ocf.ok and capex.ok):
        missing = " and ".join(f.label.lower() for f in (ocf, capex) if not f.ok)
        return _derived("free_cash_flow", label, filing, None, [], None,
                        [f"Not computed: {missing} unavailable for this filing ({', '.join(f.status for f in (ocf, capex) if not f.ok)})."])
    notes = ["Operating cash flow minus capital expenditures, both from this filing's cash-flow statement."]
    if capex.tag == "PaymentsToAcquireProductiveAssets":
        notes.append("Capex uses PaymentsToAcquireProductiveAssets, which can include purchases of intangible assets.")
    value = ocf.value - capex.value
    formula = (f"{ocf.tag} {fmt.usd_full(ocf.value)} - {capex.tag} {fmt.usd_full(capex.value)} = {fmt.usd_full(value)}")
    return _derived("free_cash_flow", label, filing, value, [ocf, capex], formula, notes, ocf.period_start)


def derive_total_debt(per: dict[str, Fact], filing: Filing) -> tuple[Fact, list[DataIssue]]:
    """Total debt = current debt + noncurrent long-term debt. Leases excluded unless inside the company's own tag."""
    label = "Total debt (derived)"
    dct, stb, ltdc, ltdn, ltd_total = (per[k] for k in ("debt_current_total", "short_term_borrowings",
                                                         "long_term_debt_current", "long_term_debt_noncurrent",
                                                         "long_term_debt_total"))
    if not ltdn.ok:
        return _derived("total_debt", label, filing, None, [], None,
                        ["Not computed: no long-term debt (noncurrent) fact in this filing."]), []
    notes, comps, parts, issues = [], [], [], []
    if dct.ok:
        comps.append(dct)
        parts.append((dct.tag, dct.value))
        notes.append("Current debt uses the company's own DebtCurrent total (short-term borrowings and current "
                     "maturities together), so components are not added separately.")
    else:
        for f, what in ((stb, "short-term borrowings"), (ltdc, "current portion of long-term debt")):
            if f.ok:
                comps.append(f)
                parts.append((f.tag, f.value))
            else:
                notes.append(f"No {what} tag in this filing; assumed none. If the balance sheet shows {what}, total "
                             f"debt is understated by that amount.")
    comps.append(ltdn)
    parts.append((ltdn.tag, ltdn.value))
    if any(c.tag in LEASE_INCLUSIVE_TAGS for c in comps):
        notes.append("The company's own long-term-debt tag includes finance lease obligations, so they are included here.")
    else:
        notes.append("Excludes operating and finance lease liabilities.")
    value = sum(v for _, v in parts)
    formula = " + ".join(f"{t} {fmt.usd_full(v)}" for t, v in parts) + f" = {fmt.usd_full(value)}"
    lease_inclusive = any(c.tag in LEASE_INCLUSIVE_TAGS for c in comps)
    if ltd_total.ok and ltdc.ok and not dct.ok and not lease_inclusive:  # LongTermDebt excludes leases: not comparable
        split = ltdc.value + ltdn.value
        if abs(split - ltd_total.value) > DEBT_CROSSCHECK_TOLERANCE * abs(ltd_total.value):
            issues.append(DataIssue(
                "warning", "reconciliation",
                f"Long-term debt split for {fmt.fye(filing.period_end)}: current {fmt.usd_full(ltdc.value)} + noncurrent "
                f"{fmt.usd_full(ltdn.value)} = {fmt.usd_full(split)}, but LongTermDebt is tagged as "
                f"{fmt.usd_full(ltd_total.value)}. Total debt may double count or miss an item; check the debt footnote.",
                filing.period_end, "total_debt"))
        else:
            notes.append(f"Cross-check: current + noncurrent long-term debt agrees with LongTermDebt "
                         f"{fmt.usd_full(ltd_total.value)} within 1%.")
    return _derived("total_debt", label, filing, value, comps, formula, notes), issues


# --------------------------------------------------------------------------------------------------
# Data-quality checks
# --------------------------------------------------------------------------------------------------

def detect_restatements(gaap: dict, per: dict[str, Fact], filing: Filing, all_filings: list[Filing]) -> list[DataIssue]:
    later = {f.accession: f for f in all_filings if f.filed > filing.filed}
    issues = []
    for key, f in per.items():
        if not f.ok or f.derived or key == "revenue_prior":
            continue
        start = f.period_start.isoformat() if f.period_start else None
        seen = set()
        for r in _rows(gaap, f.tag):
            accn = r.get("accn")
            if accn not in later or r.get("end") != f.period_end.isoformat() or r.get("start") != start:
                continue
            if float(r["val"]) == f.value or (accn, r["val"]) in seen:
                continue
            seen.add((accn, r["val"]))
            change = (float(r["val"]) - f.value) / abs(f.value) * 100 if f.value else float("inf")
            issues.append(DataIssue(
                "warning" if abs(change) >= RESTATEMENT_WARNING_PCT else "info", "restatement",
                f"{f.label} for {fmt.fye(f.period_end)}: originally {fmt.usd_full(f.value)} in {filing.accession} "
                f"(filed {filing.filed}); later 10-K {accn} (filed {later[accn].filed}) reports "
                f"{fmt.usd_full(float(r['val']))} ({change:+.2f}%). Shown as originally reported; the later figure "
                f"may reflect a restatement, reclassification, or discontinued operation.", f.period_end, key))
    return issues


def detect_amendments(gaap: dict, rows: list[dict], filing: Filing) -> list[DataIssue]:
    p = filing.period_end.isoformat()
    amendments = {r["accessionNumber"]: r.get("filingDate") for r in rows
                  if r.get("form") == AMENDMENT_FORM and r.get("reportDate") == p}
    latest_end: dict[str, tuple[str, str]] = {}
    for item in LINE_ITEMS.values():
        for tag in item.tags:
            for r in _rows(gaap, tag):
                if r.get("form") == AMENDMENT_FORM:
                    prev = latest_end.get(r["accn"], ("", ""))
                    latest_end[r["accn"]] = (max(prev[0], r["end"]), r.get("filed", ""))
    for accn, (end, filed) in latest_end.items():
        if end == p:
            amendments.setdefault(accn, filed)
    return [DataIssue(
        "warning", "amendment",
        f"Amendment 10-K/A {accn} (filed {filed}) relates to {fmt.fye(filing.period_end)}. Values shown come from "
        f"the original 10-K ({filing.accession}); amendment reconciliation is out of scope in this version.",
        filing.period_end) for accn, filed in sorted(amendments.items())]


def detect_tag_changes(facts: dict[tuple[str, date], Fact], periods: list[date]) -> list[DataIssue]:
    issues = []
    for key in CORE_ITEMS:
        if len(LINE_ITEMS[key].tags) < 2:
            continue
        for prev, cur in zip(periods, periods[1:]):
            a, b = facts.get((key, prev)), facts.get((key, cur))
            if a and b and a.ok and b.ok and a.tag != b.tag:
                issues.append(DataIssue(
                    "info", "tag_change",
                    f"{LINE_ITEMS[key].label} tag changed from {a.tag} ({fmt.fye(prev)}) to {b.tag} ({fmt.fye(cur)}). "
                    f"Growth uses each filing's own comparative, so each growth rate is computed on a single tag.",
                    cur, key))
    return issues


# --------------------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------------------

def extract(companyfacts: dict, rows: list[dict], company: Company, years: int = 5):
    """Select every input for the latest `years` fiscal periods.

    Returns (periods ascending, {period: Filing}, {(line_item, period): Fact}, [DataIssue]).
    """
    gaap = _gaap(companyfacts)
    all_filings, issues = annual_filings(companyfacts, rows, company)
    window = all_filings[-years:] if years > 0 else []
    in_window = {f.period_end for f in window}
    issues = [i for i in issues if i.period_end in in_window]  # old filings outside the window are irrelevant
    facts: dict[tuple[str, date], Fact] = {}
    for filing in window:
        p = filing.period_end
        per = {key: select_fact(gaap, item, filing, company) for key, item in LINE_ITEMS.items()}
        per["revenue_prior"] = select_prior_comparative(gaap, filing, per["revenue"])

        reported, derived = per["total_liabilities"], derive_total_liabilities(per, filing)
        if not reported.ok and reported.status != "conflict" and derived is not None:
            per["total_liabilities"] = derived
        elif reported.ok and derived is not None:
            gap = abs(reported.value - derived.value)
            if gap > RECONCILIATION_TOLERANCE * abs(reported.value):
                issues.append(DataIssue(
                    "warning", "reconciliation",
                    f"Reported total liabilities {fmt.usd_full(reported.value)} differ from the balance-sheet identity "
                    f"{fmt.usd_full(derived.value)} by {fmt.usd_full(gap)} for {fmt.fye(p)}. Reported value used.",
                    p, "total_liabilities"))
            else:
                per["total_liabilities"] = replace(reported, notes=reported.notes + (
                    f"Cross-check: balance-sheet identity gives {fmt.usd_full(derived.value)} (agrees within 0.5%).",))

        per["free_cash_flow"] = derive_free_cash_flow(per, filing)
        per["total_debt"], debt_issues = derive_total_debt(per, filing)
        issues += debt_issues

        for key, f in per.items():
            facts[(key, p)] = f
            if f.status == "conflict":
                issues.append(DataIssue("warning", "conflict", f"{f.label} for {fmt.fye(p)}: {f.notes[0]}", p, key))
        issues += detect_restatements(gaap, per, filing, all_filings)
        issues += detect_amendments(gaap, rows, filing)

    periods = [f.period_end for f in window]
    issues += detect_tag_changes(facts, periods)
    return periods, {f.period_end: f for f in window}, facts, issues
