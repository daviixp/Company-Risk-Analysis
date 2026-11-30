"""Period selection, tag policy, duplicates/conflicts, amendments, restatements, derivation."""

from datetime import date

from conftest import CF, FIXTURE_CO, REAL_CIK_CO

from cra.extraction import extract


def run(cf: CF, years=5, company=FIXTURE_CO):
    return extract(cf.facts, cf.rows, company, years)


def test_annual_duration_wins_over_quarter_and_ytd_ending_same_day(cf):
    cf.annual("A1", "2023-10-01", "2024-09-28", "2024-11-01", revenue=391)
    cf.add("Revenues", 95, "A1", "2024-09-28", "2024-06-30")  # quarter, 90 days
    cf.add("Revenues", 296, "A1", "2024-09-28", "2023-12-31")  # 9-month YTD-shaped, 272 days
    periods, _, facts, _ = run(cf)
    f = facts[("revenue", date(2024, 9, 28))]
    assert f.status == "ok" and f.value == 391 and f.period_start == date(2023, 10, 1)


def test_53_week_year_and_noncalendar_year_end_are_annual(cf):
    cf.annual("A1", "2022-09-25", "2023-09-30", "2023-11-03", revenue=383)  # 370-day, 53-week year
    periods, _, facts, _ = run(cf)
    assert periods == [date(2023, 9, 30)]
    assert facts[("revenue", date(2023, 9, 30))].value == 383


def test_transition_period_is_not_annual(cf):
    cf.annual("A1", "2024-03-01", "2024-09-28", "2024-11-01", revenue=200)  # 211-day transition period
    _, _, facts, _ = run(cf)
    rev = facts[("revenue", date(2024, 9, 28))]
    assert rev.status == "missing" and rev.value is None


def test_api_fy_field_is_ignored_dates_decide(cf):
    # The FY2026 10-K tags its FY2025 comparative with fy=2026. Selection must follow dates, not fy.
    cf.annual("A25", "2024-09-29", "2025-09-27", "2025-10-31", revenue=416)
    cf.annual("A26", "2025-09-28", "2026-09-26", "2026-11-03", revenue=478)
    cf.add("Revenues", 999, "A26", "2025-09-27", "2024-09-29", filed="2026-11-03", fy=2026)
    for rows in cf.gaap["Revenues"]["units"]["USD"]:
        rows["fy"] = 2026  # make fy actively misleading everywhere
    periods, _, facts, _ = run(cf)
    assert periods == [date(2025, 9, 27), date(2026, 9, 26)]
    assert facts[("revenue", date(2025, 9, 27))].value == 416  # from its own 10-K, not the 999 comparative
    assert facts[("revenue", date(2026, 9, 26))].value == 478


def test_identical_duplicates_collapse(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", assets=2000)
    cf.add("Assets", 2000, "A1", "2024-12-31")
    _, _, facts, issues = run(cf)
    f = facts[("total_assets", date(2024, 12, 31))]
    assert f.ok and f.value == 2000 and any("collapsed" in n for n in f.notes)
    assert not [i for i in issues if i.category == "conflict"]


def test_conflicting_values_are_withheld_and_reported(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ocf=120)
    cf.add("NetCashProvidedByUsedInOperatingActivities", 125, "A1", "2024-12-31", "2024-01-01")
    _, _, facts, issues = run(cf)
    f = facts[("operating_cash_flow", date(2024, 12, 31))]
    assert f.status == "conflict" and f.value is None
    assert any(i.category == "conflict" and i.line_item == "operating_cash_flow" for i in issues)


def test_tag_priority_never_sums_overlapping_concepts(cf):
    # Walmart pattern: total Revenues and contract revenue (net sales) both tagged.
    cf.annual("A1", "2024-02-01", "2025-01-31", "2025-03-14", revenue=681)
    cf.add("RevenueFromContractWithCustomerExcludingAssessedTax", 674, "A1", "2025-01-31", "2024-02-01")
    _, _, facts, _ = run(cf)
    f = facts[("revenue", date(2025, 1, 31))]
    assert f.tag == "Revenues" and f.value == 681
    assert any("never summed" in n and "674" in n for n in f.notes)


def test_lower_priority_tag_used_with_note(cf):
    cf.annual("A1", "2023-10-01", "2024-09-28", "2024-11-01", revenue=391,
              rev_tag="RevenueFromContractWithCustomerExcludingAssessedTax")
    _, _, facts, _ = run(cf)
    f = facts[("revenue", date(2024, 9, 28))]
    assert f.tag == "RevenueFromContractWithCustomerExcludingAssessedTax"
    assert any("Preferred tag Revenues not reported" in n for n in f.notes)


def test_tag_change_across_years_is_disclosed(cf):
    cf.annual("A1", "2023-01-01", "2023-12-31", "2024-02-20", rev_tag="SalesRevenueNet")
    cf.annual("A2", "2024-01-01", "2024-12-31", "2025-02-20")
    _, _, _, issues = run(cf)
    assert any(i.category == "tag_change" for i in issues)


def test_missing_tag_stays_none_never_zero(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", cash=None)
    _, _, facts, _ = run(cf)
    f = facts[("cash", date(2024, 12, 31))]
    assert f.status == "missing" and f.value is None


def test_non_usd_units_are_ignored_and_noted(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", revenue=None)
    cf.add("Revenues", 900, "A1", "2024-12-31", "2024-01-01", unit="EUR")
    _, _, facts, _ = run(cf)
    f = facts[("revenue", date(2024, 12, 31))]
    assert f.status == "missing" and any("non-USD" in n for n in f.notes)


def test_amendment_is_disclosed_but_original_values_used(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ni=100)
    cf.add("NetIncomeLoss", 90, "A1A", "2024-12-31", "2024-01-01", form="10-K/A", filed="2025-06-01")
    cf.add("Assets", 2000, "A1A", "2024-12-31", form="10-K/A", filed="2025-06-01")
    cf.filing("A1A", "2025-06-01", "2024-12-31", form="10-K/A")
    periods, filings, facts, issues = run(cf)
    assert len(periods) == 1 and filings[date(2024, 12, 31)].accession == "A1"
    assert facts[("net_income", date(2024, 12, 31))].value == 100
    assert [i for i in issues if i.category == "amendment" and "A1A" in i.message]


def test_later_restatement_detected_original_kept(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", revenue=1000)
    cf.annual("A2", "2025-01-01", "2025-12-31", "2026-02-20", revenue=1100,
              prior=("2024-01-01", "2024-12-31", 950))
    _, _, facts, issues = run(cf)
    assert facts[("revenue", date(2024, 12, 31))].value == 1000
    rest = [i for i in issues if i.category == "restatement"]
    assert len(rest) == 1 and rest[0].severity == "warning" and "-5.00%" in rest[0].message


def test_derived_liabilities_subtracts_total_equity_incl_nci_and_temporary_equity(cf):
    cf.annual("A1", "2024-02-01", "2025-01-31", "2025-03-14", assets=1000, liab=None, eq=280)
    cf.add("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", 300, "A1", "2025-01-31")
    cf.add("RedeemableNoncontrollingInterestEquityCarryingAmount", 50, "A1", "2025-01-31")
    _, _, facts, _ = run(cf)
    f = facts[("total_liabilities", date(2025, 1, 31))]
    assert f.derived and f.value == 650 and f.taxonomy == "derived"
    assert set(f.derived_from) == {"F:liabilities_and_equity:2025-01-31", "F:total_equity_incl_nci:2025-01-31",
                                   "F:temporary_equity:2025-01-31"}


def test_derived_liabilities_states_its_assumptions(cf):
    cf.annual("A1", "2024-06-01", "2025-05-31", "2025-07-17", assets=1000, liab=None, eq=400)
    _, _, facts, _ = run(cf)
    f = facts[("total_liabilities", date(2025, 5, 31))]
    assert f.value == 600
    assert any("assumed equal to parent equity" in n for n in f.notes)
    assert any("assumed none" in n for n in f.notes)


def test_reported_liabilities_cross_checked_against_identity(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", assets=2000, liab=1200, eq=800)
    cf.annual("A2", "2025-01-01", "2025-12-31", "2026-02-20", assets=2000, liab=1500, eq=800)  # 1500 != 1200
    _, _, facts, issues = run(cf)
    assert any("Cross-check" in n for n in facts[("total_liabilities", date(2024, 12, 31))].notes)
    recon = [i for i in issues if i.category == "reconciliation"]
    assert len(recon) == 1 and recon[0].period_end == date(2025, 12, 31)
    assert facts[("total_liabilities", date(2025, 12, 31))].value == 1500  # reported value kept


def test_period_mismatch_and_unverified_filing_are_flagged(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", register=False)
    cf.filing("A1", "2025-02-20", "2024-12-28")  # index says a different period
    cf.annual("A2", "2025-01-01", "2025-12-31", "2026-02-20", register=False)  # not in index at all
    _, filings, _, issues = run(cf, company=REAL_CIK_CO)
    cats = {i.category for i in issues}
    assert {"period_mismatch", "unverified_filing"} <= cats
    assert filings[date(2025, 12, 31)].index_url is None  # unverified -> no link


def test_links_built_only_for_verified_real_filings(cf):
    cf.annual("0000123456-25-000001", "2024-01-01", "2024-12-31", "2025-02-20")
    _, filings, facts, _ = run(cf, company=REAL_CIK_CO)
    f = filings[date(2024, 12, 31)]
    assert f.index_url == ("https://www.sec.gov/Archives/edgar/data/123456/000012345625000001/"
                           "0000123456-25-000001-index.htm")
    assert facts[("revenue", date(2024, 12, 31))].concept_url.endswith("CIK0000123456/us-gaap/Revenues.json")


def test_two_original_10ks_for_one_period_uses_earliest_and_warns(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    cf.annual("A1b", "2024-01-01", "2024-12-31", "2025-04-01")
    _, filings, _, issues = run(cf)
    assert filings[date(2024, 12, 31)].accession == "A1"
    assert any(i.category == "duplicate_period" for i in issues)


def test_window_keeps_latest_years_ascending(cf):
    for y in range(2018, 2026):
        cf.annual(f"A{y}", f"{y}-01-01", f"{y}-12-31", f"{y + 1}-02-20")
    periods, _, _, _ = run(cf, years=3)
    assert periods == [date(2023, 12, 31), date(2024, 12, 31), date(2025, 12, 31)]


# ---------------------------------------------------------------- v1.1: free cash flow and total debt

def test_free_cash_flow_is_ocf_minus_capex_from_same_filing(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ocf=500)
    cf.add("PaymentsToAcquirePropertyPlantAndEquipment", 120, "A1", "2024-12-31", "2024-01-01")
    _, _, facts, _ = run(cf)
    f = facts[("free_cash_flow", date(2024, 12, 31))]
    assert f.value == 380 and f.derived and "F:capex:2024-12-31" in f.derived_from


def test_free_cash_flow_missing_when_capex_missing(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    _, _, facts, _ = run(cf)
    f = facts[("free_cash_flow", date(2024, 12, 31))]
    assert f.status == "missing" and f.value is None  # never treated as zero capex


def test_productive_assets_capex_tag_is_noted(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ocf=500)
    cf.add("PaymentsToAcquireProductiveAssets", 100, "A1", "2024-12-31", "2024-01-01")
    _, _, facts, _ = run(cf)
    assert any("intangible" in n for n in facts[("free_cash_flow", date(2024, 12, 31))].notes)


def test_debt_prefers_company_current_total_over_overlapping_components(cf):
    # Johnson & Johnson pattern: short-term borrowings already include current maturities.
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    for tag, v in (("DebtCurrent", 85), ("ShortTermBorrowings", 85), ("LongTermDebtCurrent", 20),
                   ("LongTermDebtNoncurrent", 400)):
        cf.add(tag, v, "A1", "2024-12-31")
    _, _, facts, _ = run(cf)
    assert facts[("total_debt", date(2024, 12, 31))].value == 485  # not 505


def test_debt_short_term_uses_broad_tag_not_component(cf):
    # Coca-Cola pattern: loans and notes payable (total) and commercial paper (a component of it).
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    for tag, v in (("NotesAndLoansPayable", 155), ("CommercialPaper", 150), ("LongTermDebtCurrent", 18),
                   ("LongTermDebtNoncurrent", 400)):
        cf.add(tag, v, "A1", "2024-12-31")
    _, _, facts, _ = run(cf)
    assert facts[("total_debt", date(2024, 12, 31))].value == 155 + 18 + 400


def test_debt_split_cross_check_flags_mismatch(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    for tag, v in (("LongTermDebtCurrent", 72), ("LongTermDebtNoncurrent", 3997), ("LongTermDebt", 3997)):
        cf.add(tag, v, "A1", "2024-12-31")
    _, _, _, issues = run(cf)
    assert any(i.category == "reconciliation" and i.line_item == "total_debt" for i in issues)


def test_lease_inclusive_debt_tag_is_disclosed(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    cf.add("LongTermDebtAndCapitalLeaseObligations", 4634, "A1", "2024-12-31")
    _, _, facts, _ = run(cf)
    assert any("includes finance lease" in n for n in facts[("total_debt", date(2024, 12, 31))].notes)


def test_debt_unavailable_without_long_term_debt(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    cf.add("ShortTermBorrowings", 50, "A1", "2024-12-31")
    _, _, facts, _ = run(cf)
    assert facts[("total_debt", date(2024, 12, 31))].status == "missing"
