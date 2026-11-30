"""Ratio definitions and deterministic calculation. No LLM, no UI, no network."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import fmt
from .models import Fact, MetricResult


@dataclass(frozen=True)
class MetricDef:
    metric_id: str
    name: str
    category: str
    formula: str
    unit: str  # "x" (multiple) or "%"
    numerator: str  # line item key
    denominator: str
    definition: str
    interpretation: str
    limitations: str
    nonpositive_denominator: str  # why a zero/negative denominator makes the ratio meaningless


METRICS: list[MetricDef] = [
    MetricDef(
        "current_ratio", "Current ratio", "Liquidity", "Current assets / Current liabilities", "x",
        "current_assets", "current_liabilities",
        "How many dollars of short-term assets back each dollar of obligations due within a year.",
        "Higher means more short-term cushion. Below 1.0x, current obligations exceed current assets.",
        "Retailers and consumer brands with fast inventory turnover and supplier financing (e.g. Walmart, "
        "Coca-Cola) routinely run near or below 1.0x without distress. Compare a company with its own history "
        "and its peers, not with a universal cutoff.",
        "Current liabilities of zero or less make the ratio undefined."),
    MetricDef(
        "cash_ratio", "Cash ratio", "Liquidity", "Cash and cash equivalents / Current liabilities", "x",
        "cash", "current_liabilities",
        "The strictest liquidity test: cash on hand per dollar of current obligations.",
        "Shows what could be paid immediately without selling inventory or collecting receivables.",
        "Excludes short-term marketable securities, so it understates liquidity for companies such as Apple and "
        "Microsoft that hold most of their liquidity in securities.",
        "Current liabilities of zero or less make the ratio undefined."),
    MetricDef(
        "liabilities_to_assets", "Liabilities to assets", "Balance sheet leverage",
        "Total liabilities / Total assets", "%", "total_liabilities", "total_assets",
        "The share of the company's assets funded by liabilities rather than equity.",
        "Higher means more of the balance sheet is owed to others. Rising values deserve a look at what is "
        "growing: debt, leases, payables, deferred revenue, or tax liabilities.",
        "Total liabilities include operating items (payables, deferred revenue, leases) and are NOT "
        "interest-bearing debt. Large buybacks shrink equity and raise this ratio without new borrowing.",
        "Total assets of zero or less make the ratio undefined."),
    MetricDef(
        "liabilities_to_equity", "Liabilities to equity", "Balance sheet leverage",
        "Total liabilities / Shareholders' equity", "x", "total_liabilities", "shareholders_equity",
        "Liabilities per dollar of shareholders' equity (parent equity, excluding noncontrolling interests).",
        "Higher means a thinner equity buffer. Sensitive to buybacks and accumulated losses.",
        "Total liabilities are not debt. When equity is zero or negative (a shareholders' deficit, common after "
        "years of buybacks), the ratio is not meaningful: a negative ratio would look 'better' as the deficit grows.",
        "Shareholders' equity is zero or negative (deficit), so liabilities/equity has no meaningful interpretation; "
        "a negative ratio would falsely look lower-leveraged as the deficit grows. See liabilities/assets instead."),
    MetricDef(
        "net_margin", "Net profit margin", "Profitability", "Net income / Revenue", "%",
        "net_income", "revenue",
        "Cents of net income earned per dollar of revenue.",
        "Falling margins can signal pricing pressure, cost growth, or one-time charges; check the drivers.",
        "Includes non-recurring items (impairments, tax charges, litigation), so one-year changes can mislead.",
        "Revenue of zero or less makes a margin undefined."),
    MetricDef(
        "ocf_margin", "Operating cash flow margin", "Cash generation", "Operating cash flow / Revenue", "%",
        "operating_cash_flow", "revenue",
        "Cents of operating cash generated per dollar of revenue.",
        "Shows whether reported sales turn into cash. A gap versus net margin points to working-capital or "
        "accrual effects worth investigating.",
        "Working-capital timing, tax payments, and deposits can swing a single year. Not free cash flow "
        "(capital expenditure is not deducted).",
        "Revenue of zero or less makes a margin undefined."),
    MetricDef(
        "fcf_margin", "Free cash flow margin", "Cash generation",
        "(Operating cash flow - Capital expenditures) / Revenue", "%", "free_cash_flow", "revenue",
        "Cents of cash left per dollar of revenue after paying for property, plant and equipment.",
        "Shows whether the business funds its own investment. Persistently negative values mean reliance on cash "
        "reserves, borrowing, or equity.",
        "Heavy investment years (data centers, stores) depress it by design. Excludes acquisitions, leases paid in "
        "kind, and capitalized software outside PP&E.",
        "Revenue of zero or less makes a margin undefined."),
    MetricDef(
        "debt_to_equity", "Debt to equity", "Balance sheet leverage", "Total debt / Shareholders' equity", "x",
        "total_debt", "shareholders_equity",
        "Borrowings per dollar of shareholders' equity. Unlike liabilities, debt carries contractual interest.",
        "Higher means more financial leverage. Compare with interest costs and cash flow in the debt footnote.",
        "Total debt here excludes lease liabilities (unless inside the company's own tag) and is assembled from tags "
        "that companies use inconsistently; check the evidence components. Buybacks shrink equity and raise it.",
        "Shareholders' equity is zero or negative (deficit), so debt/equity has no meaningful interpretation; "
        "use the debt and cash-flow figures directly."),
    MetricDef(
        "revenue_growth", "Revenue growth", "Growth", "Current annual revenue / Prior annual revenue - 1", "%",
        "revenue", "revenue_prior",
        "Year-over-year change in annual revenue.",
        "Declines deserve investigation of volume, price, currency, and divestitures.",
        "Both years are taken from the CURRENT 10-K (its comparative column), so the comparison uses one "
        "presentation basis. Acquisitions, divestitures, currency, and 53-week years all distort growth.",
        "Prior-year revenue of zero or less makes growth undefined."),
]
METRIC_DEFS = {m.metric_id: m for m in METRICS}


def _input_label(prefix: str, f: Fact) -> str:
    return f"{prefix}: {f.label}"


def compute_metric(defn: MetricDef, period_end: date, num: Fact | None, den: Fact | None,
                   prior_fallback: Fact | None = None) -> MetricResult:
    """Compute one metric for one fiscal period from already-selected facts."""
    notes: list[str] = []
    if defn.metric_id == "revenue_growth" and (den is None or not den.ok) and prior_fallback is not None \
            and num is not None and num.ok and num.period_start is not None and prior_fallback.ok \
            and (num.period_start - prior_fallback.period_end).days == 1:
        notes.append("Same-filing comparative unavailable; used prior year's own 10-K value (as originally reported). "
                     "If the prior year was later restated, this growth rate mixes presentation bases.")
        if prior_fallback.tag != num.tag:
            notes.append(f"Tags differ between years ({prior_fallback.tag} vs {num.tag}).")
        den = prior_fallback

    inputs = tuple((role, f) for role, f in (("Numerator", num), ("Denominator", den)) if f is not None)
    inputs = tuple((_input_label(role, f), f) for role, f in inputs)

    for role, f in (("Numerator", num), ("Denominator", den)):
        if f is None or not f.ok:
            status = "missing" if f is None else f.status
            return MetricResult(defn.metric_id, period_end, None, "unavailable",
                                f"{role} unavailable ({status}): {f.notes[0] if f and f.notes else 'not reported'}",
                                inputs, None, tuple(notes))
    if den.value == 0 or den.value < 0:
        return MetricResult(defn.metric_id, period_end, None, "not_meaningful", defn.nonpositive_denominator,
                            inputs, f"{fmt.usd_full(num.value)} / {fmt.usd_full(den.value)}", tuple(notes))

    value = num.value / den.value - (1 if defn.metric_id == "revenue_growth" else 0)
    calc = f"{fmt.usd_full(num.value)} / {fmt.usd_full(den.value)}"
    calc += f" - 1 = {value:.6f}" if defn.metric_id == "revenue_growth" else f" = {value:.6f}"
    calc += f"  ->  {fmt.metric_value(value, defn.unit)}"
    return MetricResult(defn.metric_id, period_end, value, "ok", None, inputs, calc, tuple(notes))


def compute_all(facts: dict, periods: list[date]) -> list[MetricResult]:
    results = []
    for i, p in enumerate(periods):
        for d in METRICS:
            fallback = facts.get(("revenue", periods[i - 1])) if d.metric_id == "revenue_growth" and i > 0 else None
            results.append(compute_metric(d, p, facts.get((d.numerator, p)), facts.get((d.denominator, p)), fallback))
    return results
