"""Reusable UI pieces. Display-only HTML is escaped and never imitates a control; every interactive element is a
real Streamlit widget. Nothing here calculates financial values: it formats results from the `cra` package."""

from __future__ import annotations

from datetime import datetime
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cra import fmt
from cra.metrics import METRIC_DEFS
from cra.models import Analysis, Fact, MetricResult
from cra.rules import RULE_DEFS

from . import theme

KPI_METRICS = ["net_margin", "ocf_margin", "current_ratio", "liabilities_to_assets"]


def e(x) -> str:
    return escape("" if x is None else str(x))


def html(markup: str) -> None:
    st.html(markup)


def pill(text: str, kind: str = "neutral") -> str:
    return f'<span class="cra-pill {kind}">{e(text)}</span>'


def nice_time(iso: str) -> str:
    """'2026-11-30T21:11:20+00:00' -> 'Nov 30, 2026, 21:11 UTC'. Dates without time pass through."""
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{t.strftime('%b')} {t.day}, {t.year}" + (f", {t.strftime('%H:%M')} UTC" if "T" in iso else "")


def nice_date(d) -> str:
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def prior(a: Analysis):
    return a.periods[-2] if len(a.periods) > 1 else None


def change_text(a: Analysis, mid: str, cur, prev) -> str | None:
    """Prior-period change, only when both values are valid. Percentage points for margins/shares, x for multiples."""
    m1, m0 = a.metric(mid, cur), (a.metric(mid, prev) if prev else None)
    if not (m1 and m1.ok and m0 and m0.ok):
        return None
    d = m1.value - m0.value
    arrow = "↑" if d > 0 else "↓" if d < 0 else "→"
    amount = fmt.pp(d) if METRIC_DEFS[mid].unit == "%" else f"{d:+.2f}x"
    return f"{arrow} <b>{e(amount)}</b> vs {e(fmt.fye(prev))}"


# ------------------------------------------------------------------------------------------------
# Header and findings
# ------------------------------------------------------------------------------------------------

def mode_pill(a: Analysis) -> str:
    return pill("Synthetic demo · fictional company", "synthetic") if a.company.synthetic else pill("Live SEC data", "live")


def header_html(a: Analysis) -> str:
    c, cur = a.company, a.latest
    f = a.filings[cur]
    cik = f"CIK {c.cik}" if c.cik else "No CIK (fictional)"
    retrieved = "Generated " + nice_time(a.retrieved_at) if c.synthetic else "Retrieved " + nice_time(a.retrieved_at)
    return f"""
    <div class="cra-eyebrow">{e(c.ticker)} · {e(cik)} · {e(c.fiscal_year_note)}</div>
    <div class="cra-title">{e(c.name)}</div>
    <div class="cra-meta">
      {mode_pill(a)}
      <span>Fiscal years <b>{e(fmt.fye(a.periods[0]))}</b> to <b>{e(fmt.fye(cur))}</b></span>
      <span class="cra-sep"></span>
      <span>Latest 10-K filed <b>{e(nice_date(f.filed))}</b></span>
      <span class="cra-sep"></span>
      <span>{e(retrieved)}</span>
    </div>"""


def findings_lede(a: Analysis) -> str:
    """Plain-language summary of numbers the engine already computed. No new calculations, no judgment words."""
    cur, prev = a.latest, prior(a)
    parts = []
    g, rev = a.metric("revenue_growth", cur), a.fact("revenue", cur)
    if g and g.ok and rev.ok:
        verb = "grew" if g.value >= 0 else "declined"
        parts.append(f"revenue {verb} <b>{e(fmt.pct(abs(g.value)))}</b> to <b>{e(fmt.usd(rev.value))}</b>")
    nm = a.metric("net_margin", cur)
    if nm and nm.ok:
        ch = a.metric("net_margin", prev) if prev else None
        delta = f" ({e(fmt.pp(nm.value - ch.value))})" if ch and ch.ok else ""
        parts.append(f"net margin was <b>{e(fmt.pct(nm.value))}</b>{delta}")
    cr = a.metric("current_ratio", cur)
    if cr and cr.ok:
        parts.append(f"the current ratio was <b>{e(fmt.multiple(cr.value))}</b>")
    body = ", ".join(parts[:-1]) + (", and " if len(parts) > 1 else "") + parts[-1] if parts else "key inputs were unavailable"
    hits = [RULE_DEFS[r.rule_id].name.lower() for r in a.rules if r.period_end == cur and r.status == "triggered"]
    ne = sum(r.status == "not_evaluable" and r.period_end == cur for r in a.rules)
    if hits:
        flags = f"{len(hits)} screening rule{'s' if len(hits) != 1 else ''} flagged for review: {e(', '.join(hits))}."
    else:
        flags = "No screening rule fired, which is not a finding of low risk."
    gaps = f" {ne} check{'s' if ne != 1 else ''} could not be evaluated." if ne else ""
    return (f'<p class="cra-lede">In the fiscal year ended {e(nice_date(cur))}, {body}. {flags}'
            f'<span class="muted">{gaps}</span></p>')


# ------------------------------------------------------------------------------------------------
# KPI strip with evidence actions
# ------------------------------------------------------------------------------------------------

def kpi_html(a: Analysis, mid: str | None) -> str:
    cur, prev = a.latest, prior(a)
    if mid is None:  # revenue: dollars plus growth (a percentage change, not percentage points)
        rev, g = a.fact("revenue", cur), a.metric("revenue_growth", cur)
        value = f'<div class="cra-kpi-value">{e(fmt.usd(rev.value))}</div>' if rev.ok else '<div class="cra-kpi-value na">Unavailable</div>'
        delta = (f'{"↑" if g.value > 0 else "↓"} <b>{e(fmt.pct(g.value))}</b> revenue growth' if g and g.ok
                 else "Growth unavailable")
        label = "Revenue"
    else:
        d, m = METRIC_DEFS[mid], a.metric(mid, cur)
        label = d.name
        value = (f'<div class="cra-kpi-value">{e(fmt.metric_value(m.value, d.unit))}</div>' if m.ok
                 else f'<div class="cra-kpi-value na">{e(m.status.replace("_", " ").capitalize())}</div>')
        delta = change_text(a, mid, cur, prev) or ("No valid prior-year comparison" if m.ok
                                                    else "Not computed: see evidence for the reason")
    return (f'<div class="cra-kpi"><div class="cra-kpi-label">{e(label)}</div>{value}<div class="cra-kpi-delta">{delta}</div>'
            f'<div class="cra-kpi-period">{e(fmt.fye(cur))}</div></div>')


def kpi_strip(a: Analysis) -> None:
    items = [None, *KPI_METRICS]
    with st.container(key="kpis"):
        cols = st.columns(len(items), gap="small")
        for col, mid in zip(cols, items):
            with col:
                html(kpi_html(a, mid))
                target = mid or "revenue_growth"
                if st.button("Show evidence", key=f"kpi_ev_{target}", type="tertiary", icon=":material/manage_search:",
                             help=f"Inputs, tags, filing and calculation for {METRIC_DEFS[target].name}"):
                    evidence_dialog(a, target, a.latest)


# ------------------------------------------------------------------------------------------------
# Evidence panel (shared by the side dialog and the Evidence view)
# ------------------------------------------------------------------------------------------------

def _input_tile(role: str, f: Fact) -> str:
    val = f'<div class="val">{e(fmt.usd_full(f.value))}</div>' if f.ok else f'<div class="val na">{e(f.status.capitalize())}</div>'
    period = f"{f.period_start} to {f.period_end}" if f.period_start else f"at {f.period_end}"
    tag = f.tag if f.derived else f"{f.taxonomy}:{f.tag}" if f.tag else "no matching tag"
    return (f'<div class="cra-input"><div class="role">{e(role)}</div><div class="lab">{e(f.label)}</div>{val}'
            f'<div class="src"><code>{e(tag)}</code><br>{e(period)} · {e(f.unit)}<br>{e(f.form)} '
            f'<code>{e(f.accession)}</code></div></div>')


def evidence_link(a: Analysis, eid: str) -> tuple[str, str | None]:
    """Describe an evidence id and find the verified SEC filing it traces to (None for synthetic data)."""
    rec = a.evidence_index().get(eid)
    if isinstance(rec, Fact):
        return f"{rec.label}, {fmt.fye(rec.period_end)}: {fmt.usd(rec.value) if rec.ok else rec.status}", rec.filing_url
    if isinstance(rec, MetricResult):
        d = METRIC_DEFS[rec.metric_id]
        url = next((f.filing_url for _, f in rec.inputs if f.filing_url), None)
        return f"{d.name}, {fmt.fye(rec.period_end)}: {fmt.metric_value(rec.value, d.unit) if rec.ok else rec.status}", url
    if rec is not None:
        return f"{RULE_DEFS[rec.rule_id].name}, {fmt.fye(rec.period_end)}: {rec.status.replace('_', ' ')}", a.filings[rec.period_end].index_url
    return "Unknown id (not in this analysis)", None


def evidence_panel(a: Analysis, mid: str, pe) -> None:
    d, m = METRIC_DEFS[mid], a.metric(mid, pe)
    status = pill("Computed", "ok") if m.ok else pill(m.status.replace("_", " ").capitalize(), "review")
    value = (f'<div class="cra-ev-value">{e(fmt.metric_value(m.value, d.unit))}</div>' if m.ok
             else f'<div class="cra-ev-value na">No value</div>')
    html(f"""
    <div class="cra-ev-head">
      <div><div class="cra-eyebrow">{e(d.category)} · {e(fmt.fye(pe))}</div>
           <div class="cra-ev-name">{e(d.name)}</div>
           <div style="margin-top:6px">{status} <span class="cra-id">{e(m.evidence_id)}</span></div></div>
      {value}
    </div>
    <dl class="cra-def">
      <dt>Formula</dt><dd><span class="cra-formula">{e(d.formula)}</span></dd>
      <dt>Definition</dt><dd>{e(d.definition)}</dd>
      <dt>Reading it</dt><dd>{e(d.interpretation)}</dd>
      <dt>Limitations</dt><dd>{e(d.limitations)}</dd>
    </dl>""")

    if not m.ok:
        html(f'<div class="cra-callout review"><b>Not computed.</b> {e(m.reason)}</div>')
    if len(m.inputs) == 2:
        (r1, f1), (r2, f2) = m.inputs
        tail = " − 1" if mid == "revenue_growth" else ""
        res = e(fmt.metric_value(m.value, d.unit)) if m.ok else "n/a"
        html(f'<div class="cra-eq">{_input_tile("Numerator", f1)}<div class="op">÷</div>{_input_tile("Denominator", f2)}'
             f'<div class="op">{e(tail)} =</div><div class="res">{res}</div></div>')

    # Every caveat is visible text, not a tooltip.
    for role, f in m.inputs:
        if f.derived:
            idx = a.evidence_index()
            comps = "".join(f"<li>{e(idx[i].label)}: <span class='cra-num'>{e(fmt.usd_full(idx[i].value))}</span> "
                            f"<span class='cra-id'>{e(idx[i].tag)}</span></li>" for i in f.derived_from)
            html(f'<div class="cra-callout review"><b>{e(f.label)} is derived</b> from the balance-sheet identity in the '
                 f'same filing: <span class="cra-formula">{e(f.formula)}</span><ul style="margin:6px 0 0 18px">{comps}</ul></div>')
        for n in f.notes:
            kind = "review" if any(w in n for w in ("CONFLICT", "assumed", "No ", "Ignored", "unavailable")) else "info"
            html(f'<div class="cra-callout {kind}"><b>{e(f.label)}:</b> {e(n)}</div>')
    for n in m.notes:
        html(f'<div class="cra-callout review"><b>Calculation note:</b> {e(n)}</div>')

    if m.calculation:
        num, den = m.inputs[0][1], m.inputs[1][1]
        tail = " - 1" if mid == "revenue_growth" else ""
        st.markdown("**Reproduce it**")
        st.code(f"numerator = {num.value:_.0f}    # {num.taxonomy}:{num.tag}, {num.period_end}, {num.accession}\n"
                f"denominator = {den.value:_.0f}  # {den.taxonomy}:{den.tag}, {den.period_end}, {den.accession}\n"
                f"print(numerator / denominator{tail})  # {m.calculation.split('= ')[-1]}", language="python")

    filing = a.filings[pe]
    if filing.index_url:
        c1, c2, c3 = st.columns([1, 1, 2])
        c1.link_button("SEC filing index", filing.index_url, icon=":material/open_in_new:", width="stretch")
        if filing.viewer_url:
            c2.link_button("Inline XBRL viewer", filing.viewer_url, icon=":material/open_in_new:", width="stretch")
        c3.caption(f"{filing.form} {filing.accession}, filed {nice_date(filing.filed)}. Links are built from the "
                   f"verified SEC submissions index, never from model output.")
    elif a.company.synthetic:
        html('<div class="cra-callout synthetic"><b>Synthetic demo.</b> No SEC filing exists for this fictional '
             'company, so no source link is shown.</div>')


@st.dialog("Show the evidence", width="large")
def evidence_dialog(a: Analysis, mid: str, pe) -> None:
    evidence_panel(a, mid, pe)
    st.caption("Press Esc or the close button to return. The full Evidence view also lists every extracted fact.")


# ------------------------------------------------------------------------------------------------
# Review, coverage, tables, charts
# ------------------------------------------------------------------------------------------------

def review_list_html(a: Analysis, limit: int = 5) -> str:
    cur = a.latest
    hits = [r for r in a.rules if r.status == "triggered"]
    hits.sort(key=lambda r: (r.period_end != cur, -r.period_end.toordinal()))
    if not hits:
        return ('<p class="cra-note" style="margin-top:0">No rule fired in the selected years. That is not evidence of '
                'low risk: the rules cover seven numerical signals and some checks may not be evaluable.</p>')
    rows = "".join(
        f'<li>{pill("Review", "review")}<div><div class="t">{e(RULE_DEFS[r.rule_id].name)}</div>'
        f'<div class="d">{e(fmt.fye(r.period_end))} · {e(r.detail)}</div></div></li>' for r in hits[:limit])
    more = f'<p class="cra-note">+ {len(hits) - limit} more in Review.</p>' if len(hits) > limit else ""
    return f'<ul class="cra-list">{rows}</ul>{more}'


def coverage_html(cov: dict, a: Analysis) -> str:
    def meter(label, n, total):
        pct = 100 * n / total if total else 0
        return (f'<div class="cra-meter"><div class="cra-meter-row"><span>{e(label)}</span><b>{n} of {total}</b></div>'
                f'<div class="cra-bar" role="img" aria-label="{e(label)}: {n} of {total}"><span style="width:{pct:.0f}%"></span></div></div>')
    warn = sum(i.severity == "warning" for i in a.issues)
    derived = sum(1 for p in a.periods if (f := a.fact("total_liabilities", p)) and f.derived)
    notes = [f"{warn} data-quality warning{'s' if warn != 1 else ''}" if warn else "No data-quality warnings"]
    if derived:
        notes.append(f"total liabilities derived for {derived} of {len(a.periods)} years")
    return (meter("Metric values computed", cov["metrics_computed"], cov["metrics_total"])
            + meter("Rule checks evaluable", cov["rules_evaluated"], cov["rules_total"])
            + f'<p class="cra-note">{e("; ".join(notes)).capitalize()}. Unevaluable checks are gaps, not passes.</p>')


def bar_chart(a: Analysis, title: str, series: list[tuple[str, str]], height=330) -> None:
    fig = go.Figure()
    x = [p.isoformat() for p in a.periods]
    for (label, key), color in zip(series, theme.SERIES):
        ys = [(f.value / 1e9) if (f := a.fact(key, p)) and f.ok else None for p in a.periods]
        fig.add_trace(go.Bar(x=x, y=ys, name=label, marker=dict(color=color, line=dict(width=0)),
                             hovertemplate=f"{label}<br>FYE %{{x}}: $%{{y:,.2f}}B<extra></extra>"))
    theme.style_figure(fig, title=title, ytitle="USD billions", height=height)
    st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False, "displayModeBar": False})


def line_chart(a: Analysis, title: str, ytitle: str, metrics: list[str], *, unit: str, ref: float | None = None,
               ref_label: str = "", height=330) -> None:
    fig = go.Figure()
    x = [p.isoformat() for p in a.periods]
    hover = "%{y:.1%}" if unit == "%" else "%{y:.2f}x"
    for mid, color, dash in zip(metrics, theme.SERIES, theme.DASHES):
        ys = [m.value if (m := a.metric(mid, p)) and m.ok else None for p in a.periods]
        name = METRIC_DEFS[mid].name
        fig.add_trace(go.Scatter(x=x, y=ys, name=name, mode="lines+markers", connectgaps=False,
                                 line=dict(color=color, width=2, shape="linear", dash=dash), marker=dict(size=7, color=color),
                                 hovertemplate=f"{name}<br>FYE %{{x}}: {hover}<extra></extra>"))
    if ref is not None:
        fig.add_hline(y=ref, line=dict(color=theme.AMBER, dash="dot", width=1.2), annotation_text=ref_label,
                      annotation_position="top left", annotation_font=dict(color=theme.AMBER, size=11))
    theme.style_figure(fig, title=title, ytitle=ytitle, height=height, tickformat=".0%" if unit == "%" else None)
    st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False, "displayModeBar": False})


def filings_frame(a: Analysis) -> pd.DataFrame:
    return pd.DataFrame([{
        "Fiscal year end": p, "Form": f.form, "Accession": f.accession, "Filed": f.filed,
        "In SEC index": "Verified" if f.verified else "Not found", "Filing": f.index_url, "Inline XBRL": f.viewer_url,
    } for p, f in sorted(a.filings.items(), reverse=True)])


LINK = st.column_config.LinkColumn
