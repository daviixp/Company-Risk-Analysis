"""Transparent screening rules. A triggered rule means "look here", never "this company is risky".

There is deliberately no composite score: an average of unlike signals would hide which one fired and why,
and missing data would silently make a company look safer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import fmt
from .models import Fact, MetricResult, RuleResult

ADJACENT_MIN_DAYS, ADJACENT_MAX_DAYS = 350, 380


@dataclass(frozen=True)
class RuleDef:
    rule_id: str
    name: str
    trigger: str  # human-readable trigger with {t} for the threshold
    threshold_key: str | None
    default: float | None
    threshold_label: str | None
    why: str
    caveat: str
    question: str  # what an analyst should go and read when it fires


RULES: list[RuleDef] = [
    RuleDef("revenue_decline", "Revenue decline", "Revenue fell by more than {t}% year over year",
            "revenue_decline_pct", 0.0,
            "Max tolerated revenue decline (%)",
            "Shrinking revenue pressures fixed-cost coverage and cash generation.",
            "Divestitures, currency translation, and a prior 53-week year can cause declines unrelated to demand.",
            "What drove the revenue decline (volume, price, currency, divestitures)? Read MD&A and segment notes."),
    RuleDef("net_margin_compression", "Net margin compression", "Net margin fell by at least {t} percentage points "
            "versus the prior fiscal year", "margin_drop_pp", 2.0, "Margin drop that triggers (pp)",
            "Falling profitability reduces the buffer available for debt service and reinvestment.",
            "One-time charges (impairments, tax, litigation) can cause a single-year drop. Each year is as originally reported.",
            "Is the margin drop recurring (costs, pricing) or one-time (impairment, tax, legal)? Check the income statement notes."),
    RuleDef("negative_operating_cash_flow", "Negative operating cash flow", "Operating cash flow below zero",
            None, None, None,
            "The core business consumed cash; the shortfall must be funded by cash on hand, borrowing, or equity.",
            "Large one-off payments (tax deposits, legal settlements) can make a single year negative.",
            "What absorbed operating cash (working capital, losses, one-off payments) and how was it funded?"),
    RuleDef("negative_free_cash_flow", "Negative free cash flow", "Free cash flow (OCF minus capex) below zero",
            None, None, None,
            "Operations did not cover investment spending; the gap was funded from cash, debt, or equity.",
            "Deliberate expansion (new stores, data centers) can make free cash flow negative for growing companies.",
            "Is the shortfall from weak operating cash flow or a planned investment cycle? Read the capex discussion in MD&A."),
    RuleDef("low_current_ratio", "Low current ratio", "Current ratio below {t}x", "current_ratio_min", 1.0,
            "Current ratio floor (x)",
            "Current obligations exceed current assets, so liquidity depends on continued cash generation or credit.",
            "Normal for some business models (fast inventory turns, negative working capital). Compare with peers.",
            "Is the low current ratio structural for this business model, and what credit facilities are available?"),
    RuleDef("rising_leverage", "Rising balance sheet leverage", "Liabilities-to-assets rose by at least {t} "
            "percentage points versus the prior fiscal year", "leverage_increase_pp", 5.0,
            "Leverage increase that triggers (pp)",
            "A rising share of assets funded by liabilities means a thinner equity cushion.",
            "Buybacks, dividends, and new lease accounting raise this ratio without new borrowing. Liabilities are not debt.",
            "Which liabilities grew (debt, leases, payables, tax) and why? Read the debt and lease footnotes."),
    RuleDef("negative_equity", "Shareholders' deficit", "Shareholders' equity at or below zero", None, None, None,
            "Accumulated losses or distributions exceed contributed capital.",
            "Can result from sustained buybacks at profitable companies; not by itself a sign of distress.",
            "Is the deficit from losses or from buybacks/dividends? Check the equity statement."),
    RuleDef("weak_cash_conversion", "Weak cash conversion", "Operating cash flow below {t}x net income "
            "(evaluated only when net income is positive)", "cash_conversion_min", 1.0,
            "Minimum OCF / net income (x)",
            "Earnings not backed by cash can indicate working-capital build or aggressive accruals.",
            "Tax deposits, growth in receivables/inventory, or timing can depress one year.",
            "Why did cash flow lag earnings (receivables, inventory, tax payments, one-off items)?"),
]
RULE_DEFS = {r.rule_id: r for r in RULES}
DEFAULT_THRESHOLDS = {r.threshold_key: r.default for r in RULES if r.threshold_key}


def _metric(metrics: dict, mid: str, p: date) -> MetricResult | None:
    return metrics.get((mid, p))


def _not_evaluable(rid: str, p: date, why: str, ids: tuple = ()) -> RuleResult:
    return RuleResult(rid, p, "not_evaluable", None, None, why, ids)


def _prior(periods: list[date], i: int) -> tuple[date | None, str | None]:
    if i == 0:
        return None, "No prior fiscal year in the selected window."
    prev, cur = periods[i - 1], periods[i]
    if not ADJACENT_MIN_DAYS <= (cur - prev).days <= ADJACENT_MAX_DAYS:
        return None, f"Prior fiscal year in window ({prev}) is not adjacent to {cur} (gap in filings)."
    return prev, None


def _change_rule(rid, metrics, periods, i, mid, label, threshold, direction) -> RuleResult:
    p = periods[i]
    prev, why = _prior(periods, i)
    if prev is None:
        return _not_evaluable(rid, p, why)
    cur_m, prev_m = _metric(metrics, mid, p), _metric(metrics, mid, prev)
    ids = tuple(m.evidence_id for m in (prev_m, cur_m) if m)
    if not (cur_m and prev_m and cur_m.ok and prev_m.ok):
        bad = cur_m if not (cur_m and cur_m.ok) else prev_m
        return _not_evaluable(rid, p, f"{label} unavailable for {fmt.fye(bad.period_end if bad else p)}: "
                                      f"{bad.reason if bad else 'not computed'}", ids)
    delta = cur_m.value - prev_m.value
    hit = delta <= -threshold / 100 if direction == "down" else delta >= threshold / 100
    detail = (f"{label} {fmt.pct(prev_m.value)} -> {fmt.pct(cur_m.value)} ({fmt.pp(delta)}); "
              f"triggers at {'-' if direction == 'down' else '+'}{threshold:g} pp")
    return RuleResult(rid, p, "triggered" if hit else "not_triggered", delta, threshold, detail, ids)


def evaluate_rules(facts: dict[tuple[str, date], Fact], metric_list: list[MetricResult], periods: list[date],
                   thresholds: dict[str, float] | None = None) -> list[RuleResult]:
    t = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    metrics = {(m.metric_id, m.period_end): m for m in metric_list}
    out: list[RuleResult] = []
    for i, p in enumerate(periods):
        # 1. revenue decline
        g = _metric(metrics, "revenue_growth", p)
        if g and g.ok:
            floor = -t["revenue_decline_pct"] or 0.0  # avoid printing "-0%"
            hit = g.value < floor / 100
            out.append(RuleResult("revenue_decline", p, "triggered" if hit else "not_triggered", g.value,
                                  t["revenue_decline_pct"],
                                  f"Revenue growth {fmt.pct(g.value, 2)}; triggers below {floor:g}%",
                                  (g.evidence_id,)))
        else:
            out.append(_not_evaluable("revenue_decline", p, f"Revenue growth unavailable: {g.reason if g else 'n/a'}",
                                      (g.evidence_id,) if g else ()))
        # 2. margin compression, 5. rising leverage
        out.append(_change_rule("net_margin_compression", metrics, periods, i, "net_margin", "Net margin",
                                t["margin_drop_pp"], "down"))
        # 3. negative OCF
        ocf = facts.get(("operating_cash_flow", p))
        if ocf and ocf.ok:
            out.append(RuleResult("negative_operating_cash_flow", p, "triggered" if ocf.value < 0 else "not_triggered",
                                  ocf.value, 0.0, f"Operating cash flow {fmt.usd(ocf.value)}", (ocf.fact_id,)))
        else:
            out.append(_not_evaluable("negative_operating_cash_flow", p,
                                      f"Operating cash flow {ocf.status if ocf else 'missing'}",
                                      (ocf.fact_id,) if ocf else ()))
        # 3b. negative free cash flow
        fcf = facts.get(("free_cash_flow", p))
        if fcf and fcf.ok:
            out.append(RuleResult("negative_free_cash_flow", p, "triggered" if fcf.value < 0 else "not_triggered",
                                  fcf.value, 0.0, f"Free cash flow {fmt.usd(fcf.value)}", (fcf.fact_id,)))
        else:
            out.append(_not_evaluable("negative_free_cash_flow", p,
                                      f"Free cash flow unavailable: {fcf.notes[0] if fcf and fcf.notes else 'not computed'}",
                                      (fcf.fact_id,) if fcf else ()))
        # 4. low current ratio
        cr = _metric(metrics, "current_ratio", p)
        if cr and cr.ok:
            hit = cr.value < t["current_ratio_min"]
            out.append(RuleResult("low_current_ratio", p, "triggered" if hit else "not_triggered", cr.value,
                                  t["current_ratio_min"],
                                  f"Current ratio {cr.value:.3f}x; triggers below {t['current_ratio_min']:g}x",
                                  (cr.evidence_id,)))
        else:
            out.append(_not_evaluable("low_current_ratio", p, f"Current ratio unavailable: {cr.reason if cr else 'n/a'}",
                                      (cr.evidence_id,) if cr else ()))
        out.append(_change_rule("rising_leverage", metrics, periods, i, "liabilities_to_assets",
                                "Liabilities/assets", t["leverage_increase_pp"], "up"))
        # 6. negative equity
        eq = facts.get(("shareholders_equity", p))
        if eq and eq.ok:
            out.append(RuleResult("negative_equity", p, "triggered" if eq.value <= 0 else "not_triggered", eq.value,
                                  0.0, f"Shareholders' equity {fmt.usd(eq.value)}", (eq.fact_id,)))
        else:
            out.append(_not_evaluable("negative_equity", p, f"Shareholders' equity {eq.status if eq else 'missing'}",
                                      (eq.fact_id,) if eq else ()))
        # 7. weak cash conversion
        ni = facts.get(("net_income", p))
        ids = tuple(f.fact_id for f in (ocf, ni) if f)
        if not (ocf and ocf.ok and ni and ni.ok):
            out.append(_not_evaluable("weak_cash_conversion", p, "Operating cash flow or net income unavailable.", ids))
        elif ni.value <= 0:
            out.append(_not_evaluable("weak_cash_conversion", p,
                                      "Net income is zero or negative, so OCF/net income is not meaningful "
                                      "(see the margin and cash-flow rules instead).", ids))
        else:
            ratio = ocf.value / ni.value
            hit = ratio < t["cash_conversion_min"]
            out.append(RuleResult("weak_cash_conversion", p, "triggered" if hit else "not_triggered", ratio,
                                  t["cash_conversion_min"],
                                  f"OCF / net income = {fmt.usd(ocf.value)} / {fmt.usd(ni.value)} = {ratio:.3f}x; "
                                  f"triggers below {t['cash_conversion_min']:g}x", ids))
    return out


def coverage(metric_list: list[MetricResult], rule_list: list[RuleResult]) -> dict:
    """Counts that make missing data visible. Unevaluated checks are reported, never treated as passes."""
    m_ok = sum(m.ok for m in metric_list)
    r_eval = [r for r in rule_list if r.status != "not_evaluable"]
    return {
        "metrics_total": len(metric_list),
        "metrics_computed": m_ok,
        "metrics_unavailable": sum(m.status == "unavailable" for m in metric_list),
        "metrics_not_meaningful": sum(m.status == "not_meaningful" for m in metric_list),
        "rules_total": len(rule_list),
        "rules_evaluated": len(r_eval),
        "rules_not_evaluable": len(rule_list) - len(r_eval),
        "rules_triggered": sum(r.status == "triggered" for r in rule_list),
    }
