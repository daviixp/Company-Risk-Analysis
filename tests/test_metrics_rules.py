"""Metric edge cases and rule behaviour: denominators, growth comparisons, coverage, thresholds."""

from datetime import date

from conftest import CF, FIXTURE_CO

from cra.extraction import extract
from cra.memo import deterministic_memo
from cra.metrics import compute_all
from cra.pipeline import SourceBundle, analyze
from cra.rules import coverage, evaluate_rules


def analysis(cf: CF, years=5, thresholds=None):
    return analyze(SourceBundle(FIXTURE_CO, cf.facts, cf.rows, "2026-11-30", "synthetic_demo", "fixture"),
                   years, thresholds)


def metric(a, mid, p):
    return a.metric(mid, date.fromisoformat(p))


def test_negative_equity_makes_liabilities_to_equity_not_meaningful(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", assets=1000, liab=1100, eq=-100)
    a = analysis(cf)
    le = metric(a, "liabilities_to_equity", "2024-12-31")
    assert le.status == "not_meaningful" and le.value is None and "deficit" in le.reason
    assert metric(a, "liabilities_to_assets", "2024-12-31").value == 1.1  # still informative
    assert a.rules and any(r.rule_id == "negative_equity" and r.status == "triggered" for r in a.rules)


def test_zero_equity_and_zero_current_liabilities(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", eq=0, cl=0)
    a = analysis(cf)
    assert metric(a, "liabilities_to_equity", "2024-12-31").status == "not_meaningful"
    assert metric(a, "current_ratio", "2024-12-31").status == "not_meaningful"


def test_growth_uses_same_filing_comparative_not_prior_original(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", revenue=1000)
    cf.annual("A2", "2025-01-01", "2025-12-31", "2026-02-20", revenue=1100, prior=("2024-01-01", "2024-12-31", 1050))
    g = metric(analysis(cf), "revenue_growth", "2025-12-31")
    assert abs(g.value - (1100 / 1050 - 1)) < 1e-12  # restated comparative, one presentation basis
    assert g.inputs[1][1].fact_id == "F:revenue_prior:2025-12-31"


def test_growth_cross_filing_fallback_is_labelled(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", revenue=1000)
    cf.annual("A2", "2025-01-01", "2025-12-31", "2026-02-20", revenue=1100)  # no comparative in A2
    g = metric(analysis(cf), "revenue_growth", "2025-12-31")
    assert abs(g.value - 0.1) < 1e-12 and any("Same-filing comparative unavailable" in n for n in g.notes)


def test_growth_unavailable_across_a_gap_year(cf):
    cf.annual("A1", "2022-01-01", "2022-12-31", "2023-02-20", revenue=1000)
    cf.annual("A3", "2024-01-01", "2024-12-31", "2025-02-20", revenue=1200)  # FY2023 10-K missing
    a = analysis(cf)
    assert metric(a, "revenue_growth", "2024-12-31").status == "unavailable"
    lev = next(r for r in a.rules if r.rule_id == "rising_leverage" and r.period_end == date(2024, 12, 31))
    assert lev.status == "not_evaluable" and "not adjacent" in lev.detail


def test_nonpositive_prior_revenue_makes_growth_not_meaningful(cf):
    cf.annual("A1", "2025-01-01", "2025-12-31", "2026-02-20", revenue=500, prior=("2024-01-01", "2024-12-31", 0))
    assert metric(analysis(cf), "revenue_growth", "2025-12-31").status == "not_meaningful"


def test_calculation_string_reproduces_value(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ca=800, cl=500)
    m = metric(analysis(cf), "current_ratio", "2024-12-31")
    assert m.calculation.startswith("$800 / $500 = 1.600000")


def test_missing_data_reduces_coverage_and_is_not_a_pass(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ocf=None)
    a = analysis(cf)
    r = next(r for r in a.rules if r.rule_id == "negative_operating_cash_flow")
    assert r.status == "not_evaluable"
    cov = coverage(a.metrics, a.rules)
    assert cov["rules_not_evaluable"] >= 1 and cov["rules_evaluated"] < cov["rules_total"]
    assert metric(a, "ocf_margin", "2024-12-31").status == "unavailable"


def test_thresholds_are_editable(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ca=900, cl=1000)
    def low_cr(t):
        return next(r for r in analysis(cf, thresholds=t).rules if r.rule_id == "low_current_ratio").status
    assert low_cr(None) == "triggered"
    assert low_cr({"current_ratio_min": 0.85}) == "not_triggered"


def test_cash_conversion_not_evaluated_when_net_income_negative(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ni=-50, ocf=10)
    r = next(r for r in analysis(cf).rules if r.rule_id == "weak_cash_conversion")
    assert r.status == "not_evaluable" and "not meaningful" in r.detail


def test_no_flags_never_becomes_low_risk(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20", ocf=150, prior=("2023-01-01", "2023-12-31", 900))
    a = analysis(cf)
    assert not [r for r in a.rules if r.status == "triggered"]
    memo = deterministic_memo(a).lower()
    assert "not evidence of low risk" in memo
    assert "is low risk" not in memo and "low-risk" not in memo


def test_compute_and_evaluate_are_pure_functions_of_facts(cf):
    cf.annual("A1", "2024-01-01", "2024-12-31", "2025-02-20")
    periods, _, facts, _ = extract(cf.facts, cf.rows, FIXTURE_CO, 5)
    m1, m2 = compute_all(facts, periods), compute_all(facts, periods)
    assert m1 == m2 and evaluate_rules(facts, m1, periods) == evaluate_rules(facts, m2, periods)
