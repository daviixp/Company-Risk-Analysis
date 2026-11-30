"""Hand-calculated fixture: the synthetic demo company, checked against numbers worked out by hand.

Inputs (USD millions, as originally reported in each year's own 10-K):
FYE         revenue  NI     OCF          CA     CL     cash  assets  liab         equity
2022-01-29  4,000    240    360|365 (!)  1,500  1,000  400   3,000   1,800        1,200
2023-01-28  4,400    286    429          1,650  1,100  440   3,300   2,000        1,300
2024-02-03  4,840    290.4  435.6        1,760  1,320  330   3,600   2,300        1,300   (53-week year)
2025-02-01  4,600    179.4  138          1,700  1,600  200   3,700   2,600        1,100
2026-01-31  4,140    -41.4  -82.8        1,500  1,875  n/a   3,750   2,900 (der.) 850
Revenue comparatives in each 10-K: 3,800 (FY2020), 4,000, 4,400, 4,840, 4,550 (FY2024 restated from 4,600).
Capex: 200, 250, 300, 260, 150. Debt (short-term + current LTD + noncurrent LTD): 50+100+600, (none tagged)+100+700,
120+150+800, 300+150+900, DebtCurrent 500 + 1,000.
"""

from datetime import date

import pytest

from cra.pipeline import analyze, load_demo

P = [date(2022, 1, 29), date(2023, 1, 28), date(2024, 2, 3), date(2025, 2, 1), date(2026, 1, 31)]
NA = None  # metric unavailable

EXPECTED = {  # worked by hand from the table above
    "current_ratio":         [1500 / 1000, 1650 / 1100, 1760 / 1320, 1700 / 1600, 1500 / 1875],
    "cash_ratio":            [400 / 1000, 440 / 1100, 330 / 1320, 200 / 1600, NA],
    "liabilities_to_assets": [1800 / 3000, 2000 / 3300, 2300 / 3600, 2600 / 3700, 2900 / 3750],
    "liabilities_to_equity": [1800 / 1200, 2000 / 1300, 2300 / 1300, 2600 / 1100, 2900 / 850],
    "net_margin":            [0.06, 0.065, 0.06, 0.039, -0.01],
    "ocf_margin":            [NA, 0.0975, 0.09, 0.03, -0.02],
    "revenue_growth":        [4000 / 3800 - 1, 0.10, 0.10, 4600 / 4840 - 1, 4140 / 4550 - 1],
    "fcf_margin":            [NA, (429 - 250) / 4400, (435.6 - 300) / 4840, (138 - 260) / 4600, (-82.8 - 150) / 4140],
    "debt_to_equity":        [750 / 1200, 800 / 1300, 1070 / 1300, 1350 / 1100, 1500 / 850],
}
TRIGGERED = {  # rule -> fiscal year ends where it fires
    "revenue_decline": {P[3], P[4]},
    "net_margin_compression": {P[3], P[4]},  # -2.1 pp and -4.9 pp
    "negative_operating_cash_flow": {P[4]},
    "negative_free_cash_flow": {P[3], P[4]},  # 138 - 260 = -122; -82.8 - 150 = -232.8
    "low_current_ratio": {P[4]},  # 0.80x
    "rising_leverage": {P[3], P[4]},  # +6.4 pp and +7.1 pp
    "negative_equity": set(),
    "weak_cash_conversion": {P[3]},  # 138 / 179.4 = 0.77x; FY2025 not evaluable (net loss)
}


@pytest.fixture(scope="module")
def demo():
    return analyze(load_demo(), 5)


def test_periods_follow_52_53_week_calendar(demo):
    assert demo.periods == P
    assert (P[2] - date(2023, 1, 29)).days == 370  # the 53-week year was accepted as annual


@pytest.mark.parametrize("mid", list(EXPECTED))
def test_metrics_match_hand_calculation(demo, mid):
    for p, want in zip(P, EXPECTED[mid]):
        m = demo.metric(mid, p)
        if want is None:
            assert m.status == "unavailable" and m.value is None, (mid, p)
        else:
            assert m.status == "ok" and m.value == pytest.approx(want, abs=1e-12), (mid, p, m.value)


def test_triggered_rules_match_hand_evaluation(demo):
    got = {rid: {r.period_end for r in demo.rules if r.rule_id == rid and r.status == "triggered"} for rid in TRIGGERED}
    assert got == TRIGGERED
    assert sum(r.status == "triggered" for r in demo.rules) == 11


def test_messy_cases_are_surfaced(demo):
    cats = {i.category for i in demo.issues}
    assert {"conflict", "amendment", "restatement", "tag_change"} <= cats
    assert demo.fact("operating_cash_flow", P[0]).status == "conflict"
    assert demo.fact("total_liabilities", P[4]).derived
    assert demo.fact("revenue", P[3]).value == 4_600_000_000  # as originally reported, not 4,550


def test_quarterly_and_10q_facts_ignored(demo):
    assert demo.fact("revenue", P[2]).value == 4_840_000_000  # not the 1,452 fourth-quarter fact
    assert P[2] not in {date(2025, 5, 3)} and date(2025, 5, 3) not in demo.periods


def test_synthetic_demo_never_produces_sec_links(demo):
    assert demo.company.synthetic and "fictional" in demo.company.name.lower()
    assert all(f.index_url is None and f.viewer_url is None for f in demo.filings.values())
    assert all(f.filing_url is None and f.concept_url is None for f in demo.facts.values())
    assert all(f.accession.startswith("SYN-") for f in demo.filings.values())


def test_debt_assumptions_and_routes_are_disclosed(demo):
    fy22, fy25 = demo.fact("total_debt", P[1]), demo.fact("total_debt", P[4])
    assert any("No short-term borrowings tag" in n and "assumed none" in n for n in fy22.notes)
    assert any("DebtCurrent" in n for n in fy25.notes) and "F:debt_current_total:2026-01-31" in fy25.derived_from
    assert all(any("Excludes operating and finance lease" in n for n in demo.fact("total_debt", p).notes) for p in P)
