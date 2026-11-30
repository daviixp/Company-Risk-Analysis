"""Company Risk Analyst: Streamlit research workstation.  Run:  streamlit run app.py

This file only renders. Every number comes from the `cra` package, which never imports Streamlit.
"""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cra import METHODOLOGY_VERSION, ai, config, fmt
from cra.companies import SUPPORTED
from cra.export import bundle_zip, facts_frame, issues_frame, metrics_frame, to_json
from cra.extraction import LINE_ITEMS, SELECTION_POLICY
from cra.memo import LIMITATIONS, deterministic_memo
from cra.metrics import METRIC_DEFS, METRICS
from cra.models import Analysis, Fact, MetricResult
from cra.pipeline import analyze, fetch_live, load_demo
from cra.rules import RULE_DEFS, RULES, coverage
from cra.sec_client import SecClient, SecError

st.set_page_config(page_title="Company Risk Analyst", page_icon="📑", layout="wide")

NAVY, BLUE, GREY, AMBER = "#1f3a5f", "#5b8db8", "#94a3b8", "#b45309"
st.markdown(f"""
<style>
  .block-container {{padding-top: 1.4rem; max-width: 1320px;}}
  h1 {{font-size: 1.9rem !important; margin-bottom: 0 !important;}}
  [data-testid="stMetricValue"] {{font-variant-numeric: tabular-nums; font-size: 1.55rem;}}
  .cra-sub {{color: #475569; font-size: .92rem; margin: .1rem 0 .8rem 0;}}
  .cra-banner {{border-left: 4px solid {AMBER}; background: #fff7ed; padding: .55rem .9rem; border-radius: 4px;
               margin: .2rem 0 .9rem 0; color: #7c2d12;}}
  .cra-live {{border-left: 4px solid {NAVY}; background: #f1f5f9; padding: .55rem .9rem; border-radius: 4px;
             margin: .2rem 0 .9rem 0; color: #0f172a;}}
  .cra-id {{font-family: ui-monospace, Consolas, monospace; font-size: .78rem; background: #eef2f7;
           padding: .05rem .35rem; border-radius: 3px; color: #1e293b;}}
  .cra-flag {{color: {AMBER}; font-weight: 600;}}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------------------------------------
# Data loading
# ------------------------------------------------------------------------------------------------

@st.cache_resource
def _sec_client() -> SecClient:
    return SecClient(config.sec_user_agent(), config.CACHE_DIR, config.sec_cache_ttl_hours())


@st.cache_data(show_spinner=False, ttl=3600)
def _load_bundle(source: str, ticker: str, years: int):
    return load_demo() if source == "demo" else fetch_live(ticker, _sec_client(), years)


# ------------------------------------------------------------------------------------------------
# Sidebar
# ------------------------------------------------------------------------------------------------

LIVE, DEMO = "Live SEC data", "Offline demo (fictional company)"
live_ok = config.sec_user_agent() is not None
with st.sidebar:
    st.markdown("### Company Risk Analyst")
    st.caption("Evidence-backed annual screening of SEC 10-K data")
    source = st.radio("Data source", [LIVE, DEMO], index=0 if live_ok else 1,
                      help="The demo uses invented numbers for a fictional company and works offline.")
    ticker = "DEMO"
    if source == LIVE:
        ticker = st.selectbox("Company", list(SUPPORTED), format_func=lambda t: f"{SUPPORTED[t].name} ({t})")
    years = st.slider("Fiscal years", 3, 5, 5, help="Most recent original 10-K filings, subject to availability.")
    with st.expander("Screening thresholds"):
        steps = {"revenue_decline_pct": 0.5, "margin_drop_pp": 0.5, "current_ratio_min": 0.1,
                 "leverage_increase_pp": 0.5, "cash_conversion_min": 0.1}
        thresholds = {r.threshold_key: st.number_input(r.threshold_label, min_value=0.0, value=float(r.default),
                                                       step=steps[r.threshold_key], key=f"thr_{r.threshold_key}")
                      for r in RULES if r.threshold_key}
        st.caption("Generic screening cutoffs. Business model and industry change what is normal.")
    st.divider()
    st.caption(f"Methodology v{METHODOLOGY_VERSION}. A research aid: not investment advice, a credit rating, "
               f"or a bankruptcy prediction.")

if source == LIVE and not live_ok:
    st.warning("Live SEC data needs `SEC_USER_AGENT` (your name and contact email) in the `.env` file. "
               "See README > Live SEC access. The offline demo works without it.")
    st.stop()

try:
    with st.spinner("Loading SEC filings..." if source == LIVE else "Loading synthetic demo data..."):
        bundle = _load_bundle("live" if source == LIVE else "demo", ticker, years)
except SecError as e:
    st.error(str(e))
    st.info("Calculations need source data. Try again shortly, or switch to the offline demo in the sidebar.")
    st.stop()

a: Analysis = analyze(bundle, years, thresholds)
memo_md = deterministic_memo(a)
cov = coverage(a.metrics, a.rules)
st.session_state.setdefault("ai_results", {})

# ------------------------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------------------------

X = [p.isoformat() for p in a.periods]


def fact_value(key, p):
    f = a.fact(key, p)
    return f.value if f and f.ok else None


def metric_values(mid):
    return [m.value if (m := a.metric(mid, p)) and m.ok else None for p in a.periods]


def evidence_link(eid: str) -> tuple[str, str | None]:
    """Describe an evidence id and find the SEC filing it traces to (None for synthetic data)."""
    rec = a.evidence_index().get(eid)
    if isinstance(rec, Fact):
        return f"{rec.label}, {fmt.fye(rec.period_end)}: {fmt.usd(rec.value) if rec.ok else rec.status}", rec.filing_url
    if isinstance(rec, MetricResult):
        d = METRIC_DEFS[rec.metric_id]
        url = next((f.filing_url for _, f in rec.inputs if f.filing_url), None)
        return f"{d.name}, {fmt.fye(rec.period_end)}: {fmt.metric_value(rec.value, d.unit) if rec.ok else rec.status}", url
    if rec is not None:
        return f"{RULE_DEFS[rec.rule_id].name}, {fmt.fye(rec.period_end)}: {rec.status}", a.filings[rec.period_end].index_url
    return "Unknown id (not in this analysis)", None


def chart(title: str, ytitle: str, traces: list[tuple[str, list, str]], kind: str = "line", tickformat=None,
          ref: float | None = None, ref_label: str = "", hover: str = "%{y:.2f}"):
    fig = go.Figure()
    for name, ys, color in traces:
        common = dict(x=X, y=ys, name=name, hovertemplate=f"{name}<br>FYE %{{x}}: {hover}<extra></extra>")
        if kind == "bar":
            fig.add_trace(go.Bar(marker_color=color, **common))
        else:
            fig.add_trace(go.Scatter(mode="lines+markers", line=dict(color=color, width=2.4), marker=dict(size=8),
                                     connectgaps=False, **common))
    if ref is not None:
        fig.add_hline(y=ref, line=dict(color=AMBER, dash="dash", width=1.4), annotation_text=ref_label,
                      annotation_position="top left", annotation_font_color=AMBER)
    fig.update_layout(title=dict(text=title, font=dict(size=15)), height=340, margin=dict(l=10, r=10, t=50, b=10),
                      barmode="group", legend=dict(orientation="h", y=-0.22), plot_bgcolor="white",
                      font=dict(family="Inter, Segoe UI, sans-serif", size=12))
    fig.update_xaxes(title="Fiscal year end", type="category", showgrid=False)
    fig.update_yaxes(title=ytitle, gridcolor="#e2e8f0", zeroline=True, zerolinecolor="#94a3b8", tickformat=tickformat,
                     rangemode="tozero")  # honest scale: axes start at zero
    st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False})


def link_cfg(label="Filing"):
    return st.column_config.LinkColumn(label, display_text="Open")


# ------------------------------------------------------------------------------------------------
# Header
# ------------------------------------------------------------------------------------------------

c = a.company
st.title(c.name)
cik = f"CIK {c.cik}" if c.cik else "no CIK (fictional)"
st.markdown(f"<div class='cra-sub'>{c.ticker} · {cik} · {c.fiscal_year_note}</div>", unsafe_allow_html=True)
if c.synthetic:
    st.markdown("<div class='cra-banner'><b>SYNTHETIC DEMO.</b> Fernwood Provisions Co. is a fictional company and "
                "every number is invented to exercise the selection rules (53-week year, conflicts, restatement, "
                "amendment, missing tags). No SEC links are produced for it.</div>", unsafe_allow_html=True)
else:
    cached = all(d.get("from_cache") for d in a.documents)
    st.markdown(f"<div class='cra-live'><b>Live SEC EDGAR data</b> (XBRL company facts + submissions). Retrieved "
                f"{a.retrieved_at.replace('T', ' ').replace('+00:00', '')} UTC{' (served from local cache)' if cached else ''}. Results describe fiscal periods, not "
                f"today's condition.</div>", unsafe_allow_html=True)

if not a.periods:
    st.warning("No original 10-K filings with balance-sheet XBRL facts were found for this company.")
    st.stop()

tabs = st.tabs(["Overview", "Trends", "Review flags", "Evidence", "Memo", "Methodology"])

# ------------------------------------------------------------------------------------------------
# Overview
# ------------------------------------------------------------------------------------------------
with tabs[0]:
    cur, prev = a.latest, (a.periods[-2] if len(a.periods) > 1 else None)
    filing = a.filings[cur]
    st.markdown(f"**Selected period:** {fmt.fye(a.periods[0])} to **{fmt.fye(cur)}** · latest 10-K "
                f"`{filing.accession}` filed {filing.filed}")

    def card(col, label, mid, inverse=False):
        m1, m0 = a.metric(mid, cur), (a.metric(mid, prev) if prev else None)
        d = METRIC_DEFS[mid]
        if not (m1 and m1.ok):
            col.metric(label, "n/a", help=f"{m1.reason if m1 else ''}")
            return
        delta = None
        if m0 and m0.ok:
            diff = m1.value - m0.value
            delta = fmt.pp(diff) if d.unit == "%" else f"{diff:+.2f}x"
        col.metric(label, fmt.metric_value(m1.value, d.unit), delta, delta_color="inverse" if inverse else "normal",
                   help=f"{d.formula}. Evidence id {m1.evidence_id}. Delta vs prior fiscal year.")

    cols = st.columns(5)
    rev = a.fact("revenue", cur)
    g = a.metric("revenue_growth", cur)
    cols[0].metric("Revenue", fmt.usd(rev.value) if rev.ok else "n/a",
                   f"{fmt.pct(g.value)} YoY" if g and g.ok else None,
                   help=f"Evidence ids {rev.fact_id}, {g.evidence_id if g else ''}")
    card(cols[1], "Net margin", "net_margin")
    card(cols[2], "Operating cash flow margin", "ocf_margin")
    card(cols[3], "Current ratio", "current_ratio")
    card(cols[4], "Liabilities / assets", "liabilities_to_assets", inverse=True)

    st.markdown("#### Coverage")
    k = st.columns(4)
    k[0].metric("Metric values computed", f"{cov['metrics_computed']} / {cov['metrics_total']}",
                help="Unavailable or not-meaningful values are shown as gaps, never as zero.")
    k[1].metric("Rule checks evaluated", f"{cov['rules_evaluated']} / {cov['rules_total']}",
                help="Checks that cannot be evaluated reduce coverage. They are not passes.")
    k[2].metric("Flags triggered (all years)", cov["rules_triggered"])
    k[3].metric("Data-quality warnings", sum(i.severity == "warning" for i in a.issues))
    latest_hits = [r for r in a.rules if r.period_end == cur and r.status == "triggered"]
    if latest_hits:
        st.markdown(f"<span class='cra-flag'>▲ {len(latest_hits)} rule(s) triggered for {fmt.fye(cur)}:</span> "
                    + ", ".join(RULE_DEFS[r.rule_id].name for r in latest_hits) + ". See **Review flags**.",
                    unsafe_allow_html=True)
    else:
        st.info(f"No rule triggered for {fmt.fye(cur)}. That is not a finding of low risk; see Coverage and "
                f"Methodology for what the rules do not cover.")

    st.markdown("#### Filings analyzed")
    st.dataframe(pd.DataFrame([{
        "Fiscal year end": p, "Form": f.form, "Accession": f.accession, "Filed": f.filed,
        "In SEC index": "Yes" if f.verified else "No", "Period end source": f.period_end_source,
        "Filing index": f.index_url, "Inline XBRL viewer": f.viewer_url,
    } for p, f in sorted(a.filings.items(), reverse=True)]), hide_index=True, use_container_width=True,
        column_config={"Filing index": link_cfg("Filing index"), "Inline XBRL viewer": link_cfg("Inline XBRL viewer")})

# ------------------------------------------------------------------------------------------------
# Trends
# ------------------------------------------------------------------------------------------------
with tabs[1]:
    st.caption("Gaps in a line mean the value is unavailable for that year; nothing is plotted as zero. "
               "Hover for exact values. Every point is traceable in the Evidence tab.")
    b = 1e9
    left, right = st.columns(2)
    with left:
        chart("Revenue, net income and operating cash flow", "USD billions",
              [("Revenue", [v / b if v is not None else None for v in (fact_value("revenue", p) for p in a.periods)], NAVY),
               ("Net income", [v / b if v is not None else None for v in (fact_value("net_income", p) for p in a.periods)], BLUE),
               ("Operating cash flow", [v / b if v is not None else None for v in (fact_value("operating_cash_flow", p) for p in a.periods)], GREY)],
              kind="bar", hover="$%{y:,.2f}B")
    with right:
        chart("Profitability and growth", "Percent of revenue / YoY growth",
              [("Net margin", metric_values("net_margin"), NAVY), ("Operating cash flow margin", metric_values("ocf_margin"), BLUE),
               ("Revenue growth", metric_values("revenue_growth"), GREY)], tickformat=".0%", hover="%{y:.1%}")
    left, right = st.columns(2)
    with left:
        chart("Liquidity", "Multiple (x)", [("Current ratio", metric_values("current_ratio"), NAVY),
                                            ("Cash ratio", metric_values("cash_ratio"), BLUE)],
              ref=a.thresholds["current_ratio_min"], ref_label=f"Current-ratio flag {a.thresholds['current_ratio_min']:g}x",
              hover="%{y:.2f}x")
    with right:
        chart("Liabilities to assets", "Percent of total assets", [("Liabilities / assets", metric_values("liabilities_to_assets"), NAVY)],
              tickformat=".0%", hover="%{y:.1%}")
    left, right = st.columns(2)
    with left:
        chart("Liabilities to equity", "Multiple (x)", [("Liabilities / equity", metric_values("liabilities_to_equity"), NAVY)],
              hover="%{y:.2f}x")
    with right:
        derived = [fmt.fye(p) for p in a.periods if (f := a.fact("total_liabilities", p)) and f.derived]
        st.markdown("**Reading these charts**")
        st.markdown(
            "- Dollars, percentages, and multiples are on separate axes and never mixed.\n"
            "- Total liabilities are all obligations, not interest-bearing debt.\n"
            + (f"- Total liabilities are **derived** from the balance-sheet identity for: {', '.join(derived)}.\n" if derived else "")
            + "- Liabilities/equity is blank when equity is zero or negative (not meaningful).")
    st.markdown("#### Metric table")
    table = {METRIC_DEFS[d.metric_id].name: [fmt.metric_value(m.value, d.unit) if (m := a.metric(d.metric_id, p)) and m.ok
                                             else (m.status.replace('_', ' ') if m else 'n/a') for p in a.periods]
             for d in METRICS}
    st.dataframe(pd.DataFrame(table, index=[fmt.fye(p) for p in a.periods]).T, use_container_width=True)

# ------------------------------------------------------------------------------------------------
# Review flags
# ------------------------------------------------------------------------------------------------
with tabs[2]:
    st.caption("Transparent rules that mark changes worth investigating. There is deliberately no overall risk score: "
               "it would hide which signal fired and would let missing data look safe.")
    sym = {"triggered": "▲ Triggered", "not_triggered": "·", "not_evaluable": "? Not evaluable"}
    grid = pd.DataFrame({fmt.fye(p): [sym[next(r.status for r in a.rules if r.rule_id == d.rule_id and r.period_end == p)]
                                      for d in RULES] for p in a.periods}, index=[d.name for d in RULES])

    def _style(v):
        return ("background-color:#fff7ed;color:#9a3412;font-weight:600" if v.startswith("▲")
                else "color:#64748b;font-style:italic" if v.startswith("?") else "color:#94a3b8")
    st.dataframe(grid.style.map(_style), use_container_width=True)

    hits = sorted([r for r in a.rules if r.status == "triggered"], key=lambda r: r.period_end, reverse=True)
    st.markdown(f"#### Triggered ({len(hits)})")
    if not hits:
        st.info("No rule triggered in the selected window. Coverage gaps below still apply.")
    for r in hits:
        d = RULE_DEFS[r.rule_id]
        with st.container(border=True):
            st.markdown(f"<span class='cra-flag'>▲ {d.name}</span> · {fmt.fye(r.period_end)}", unsafe_allow_html=True)
            st.markdown(f"**Observed:** {r.detail}.  \n**Trigger:** {d.trigger.format(t=f'{a.thresholds[d.threshold_key]:g}' if d.threshold_key else '')}")
            st.markdown(f"**Why it matters:** {d.why}  \n**Caveat:** {d.caveat}")
            rows = []
            for eid in r.evidence_ids:
                desc, url = evidence_link(eid)
                rows.append({"Evidence id": eid, "What it is": desc, "Filing": url})
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True, column_config={"Filing": link_cfg()})
    ne = [r for r in a.rules if r.status == "not_evaluable"]
    with st.expander(f"Not evaluable ({len(ne)}): gaps in coverage, not passes"):
        st.dataframe(pd.DataFrame([{"Rule": RULE_DEFS[r.rule_id].name, "Fiscal year end": r.period_end, "Reason": r.detail}
                                   for r in ne]), hide_index=True, use_container_width=True)

# ------------------------------------------------------------------------------------------------
# Evidence
# ------------------------------------------------------------------------------------------------
with tabs[3]:
    st.markdown("### Show the evidence")
    st.caption("Pick any number. See its definition, exact inputs, their XBRL tags, fiscal dates, filing accessions, "
               "the selection policy applied, and a calculation you can reproduce by hand.")
    s1, s2 = st.columns([2, 1])
    mid = s1.selectbox("Metric", [d.metric_id for d in METRICS], format_func=lambda m: METRIC_DEFS[m].name)
    pe = s2.selectbox("Fiscal year end", list(reversed(a.periods)), format_func=fmt.fye)
    d, m = METRIC_DEFS[mid], a.metric(mid, pe)
    with st.container(border=True):
        h1, h2 = st.columns([1, 2])
        h1.metric(f"{d.name} · {fmt.fye(pe)}", fmt.metric_value(m.value, d.unit) if m.ok else m.status.replace("_", " "))
        h1.markdown(f"<span class='cra-id'>{m.evidence_id}</span>", unsafe_allow_html=True)
        h2.markdown(f"**Formula:** `{d.formula}`  \n**Definition:** {d.definition}  \n**Interpretation:** {d.interpretation}"
                    f"  \n**Limitations:** {d.limitations}")
        if not m.ok:
            st.warning(m.reason)
        st.markdown("**Inputs**")
        st.dataframe(pd.DataFrame([{
            "Role": role, "Evidence id": f.fact_id, "Value (USD)": fmt.usd_full(f.value) if f.ok else f.status,
            "Unit": f.unit, "XBRL tag": f"{f.taxonomy}:{f.tag}" if f.tag else "(none found)",
            "Period": f"{f.period_start} to {f.period_end}" if f.period_start else f"at {f.period_end}",
            "Form": f.form, "Accession": f.accession, "Filed": f.filed, "API fy/fp (not used)": f"{f.api_fy}/{f.api_fp}",
            "Filing": f.filing_url, "Concept API": f.concept_url,
        } for role, f in m.inputs]), hide_index=True, use_container_width=True,
            column_config={"Filing": link_cfg(), "Concept API": link_cfg("Concept API")})
        for role, f in m.inputs:
            notes = list(f.notes)
            if f.derived:
                st.markdown(f"**{f.label}: derivation**  \n`{f.formula}`")
                idx = a.evidence_index()
                st.dataframe(pd.DataFrame([{"Component": idx[i].label, "Evidence id": i, "XBRL tag": idx[i].tag,
                                            "Value (USD)": fmt.usd_full(idx[i].value)} for i in f.derived_from]),
                             hide_index=True, use_container_width=True)
            if notes:
                st.markdown(f"**Selection notes: {f.label}**\n" + "\n".join(f"- {n}" for n in notes))
        if m.notes:
            st.markdown("**Metric notes**\n" + "\n".join(f"- {n}" for n in m.notes))
        if m.calculation:
            num, den = m.inputs[0][1], m.inputs[1][1]
            tail = " - 1" if mid == "revenue_growth" else ""
            st.markdown("**Reproduce it**")
            st.code(f"numerator = {num.value:_.0f}    # {num.taxonomy}:{num.tag}, {num.period_end}, accession {num.accession}\n"
                    f"denominator = {den.value:_.0f}  # {den.taxonomy}:{den.tag}, {den.period_end}, accession {den.accession}\n"
                    f"print(numerator / denominator{tail})  # {m.calculation.split('= ')[-1]}", language="python")
        f0 = a.filings[pe]
        if f0.index_url:
            st.markdown(f"**Open the source:** [SEC filing index]({f0.index_url}) · "
                        + (f"[Inline XBRL viewer]({f0.viewer_url}) · " if f0.viewer_url else "")
                        + f"{f0.form} `{f0.accession}` filed {f0.filed}")
        elif c.synthetic:
            st.caption("Synthetic demo: no SEC filing exists for this fictional company, so no link is shown.")

    st.markdown("#### All extracted facts")
    ff = facts_frame(a)
    pick = st.multiselect("Line items", sorted(ff["label"].unique()), placeholder="All line items")
    view = ff[ff["label"].isin(pick)] if pick else ff
    st.dataframe(view.assign(value_usd=view["value_usd"].map(lambda v: fmt.usd_full(v) if pd.notna(v) else None)),
                 hide_index=True, use_container_width=True,
                 column_config={"filing_url": link_cfg(), "concept_url": link_cfg("Concept API")})
    st.download_button("Download facts (CSV)", ff.to_csv(index=False), f"{c.ticker}_facts.csv", "text/csv")

    st.markdown(f"#### Data-quality issues ({len(a.issues)})")
    if a.issues:
        st.dataframe(issues_frame(a), hide_index=True, use_container_width=True)
    else:
        st.caption("No conflicts, restatements, amendments, or tag changes detected in the selected window.")
    with st.expander("Source documents and hashes"):
        st.dataframe(pd.DataFrame(a.documents), hide_index=True, use_container_width=True,
                     column_config={"url": st.column_config.LinkColumn("url")})
        st.caption("SHA-256 of the exact response bytes, so an exported bundle can prove which SEC response it used.")

# ------------------------------------------------------------------------------------------------
# Memo
# ------------------------------------------------------------------------------------------------
with tabs[4]:
    with st.container(border=True):  # demote headings so the memo sits inside the page hierarchy
        st.markdown(memo_md.replace("\n## ", "\n#### ").replace("# ", "### ", 1))
    st.divider()
    st.markdown("### Optional AI commentary")
    st.caption("Claude explains the verified results above; it never calculates them. It receives only the computed "
               "metrics, facts, rule results, and coverage notes with their evidence ids. Every cited id is checked in "
               "code, and links are built by this app, never taken from the model.")
    model = config.anthropic_model()
    payload = ai.build_payload(a)
    key = ai.cache_key(payload, model)
    result = st.session_state["ai_results"].get(key)
    if not config.anthropic_key_configured():
        st.info("AI commentary is off. To enable it, put `ANTHROPIC_API_KEY` in `.env` (never in code). API usage is "
                "billed per token through the Claude Console and is separate from a Claude.ai chat subscription. "
                "Everything else in the app works without it.")
    elif result is None:
        st.caption(f"Model: `{model}` · one API call per unique payload; results are cached, so reruns don't re-bill.")
        if st.button("Generate AI commentary", type="primary"):
            try:
                with st.spinner("Asking Claude to explain the verified results..."):
                    result = ai.generate(a, model)
                st.session_state["ai_results"][key] = result
            except ai.AICommentaryError as e:
                st.error(f"{e} The calculated results above are unaffected.")
    if result:
        st.warning(f"**AI-generated. Requires human review.** {fmt.fye(a.latest)} · {c.ticker} · model `{result['model']}` "
                   f"· generated {result['generated_at']}{' (cached)' if result.get('from_cache') else ''}. "
                   "Citation checks confirm ids exist; they do not confirm the statement is true.")
        titles = {"observations": "Direct observations (supported by supplied data)",
                  "interpretations": "Possible interpretations (require investigation)",
                  "open_questions": "Missing information and questions to research"}
        reviewed = total = 0
        for section, title in titles.items():
            st.markdown(f"#### {title}")
            for i, s in enumerate(result["sections"][section]):
                with st.container(border=True):
                    st.markdown(s["text"])
                    for eid in s["evidence_ids"]:
                        desc, url = evidence_link(eid)
                        st.markdown(f"<span class='cra-id'>{eid}</span> {desc}" + (f" · [filing]({url})" if url else ""),
                                    unsafe_allow_html=True)
                    if s["problems"]:
                        st.error("Citation check failed: " + "; ".join(s["problems"]))
                    if section != "open_questions":
                        total += 1
                        choice = st.radio("Manual review", ["not reviewed", "supported by cited evidence", "not supported"],
                                          key=f"rev_{key}_{section}_{i}", horizontal=True, label_visibility="collapsed")
                        s["review"] = choice
                        reviewed += choice != "not reviewed"
        st.progress(reviewed / total if total else 0.0, text=f"Manual review: {reviewed} of {total} statements checked")

    st.divider()
    st.markdown("### Downloads")
    d1, d2, d3 = st.columns(3)
    d1.download_button("Analysis bundle (.zip)", bundle_zip(a, memo_md, result), f"{c.ticker}_analysis_bundle.zip",
                       "application/zip", type="primary",
                       help="analysis.json, facts/metrics/flags/issues CSVs, memo, methodology, source hashes")
    d2.download_button("Memo (.md)", memo_md, f"{c.ticker}_memo.md", "text/markdown")
    d3.download_button("Analysis (.json)", to_json(a, result), f"{c.ticker}_analysis.json", "application/json")

# ------------------------------------------------------------------------------------------------
# Methodology
# ------------------------------------------------------------------------------------------------
with tabs[5]:
    st.markdown(f"### Methodology v{METHODOLOGY_VERSION}")
    st.markdown("**Question this app answers:** what changed in this company's financial condition, which numerical "
                "signals deserve investigation, and what evidence supports that conclusion?")
    st.markdown("#### Period and fact selection policy")
    st.markdown("\n".join(f"{i}. **{t}.** {txt}" for i, (t, txt) in enumerate(SELECTION_POLICY, 1)))
    st.markdown("#### Line items and XBRL tag mapping (priority order)")
    st.dataframe(pd.DataFrame([{"Line item": li.label, "Type": li.kind, "Tags (first match wins)": " > ".join(li.tags),
                                "Role": "core" if li.core else "supporting (derivation only)", "Definition": li.definition}
                               for li in LINE_ITEMS.values()]), hide_index=True, use_container_width=True)
    st.markdown("#### Metrics")
    st.dataframe(pd.DataFrame([{"Metric": d.name, "Formula": d.formula, "Unit": d.unit, "Interpretation": d.interpretation,
                                "Limitations": d.limitations, "When unavailable": d.nonpositive_denominator}
                               for d in METRICS]), hide_index=True, use_container_width=True)
    st.markdown("#### Screening rules (current thresholds)")
    st.dataframe(pd.DataFrame([{"Rule": r.name,
                                "Trigger": r.trigger.format(t=f"{a.thresholds[r.threshold_key]:g}" if r.threshold_key else ""),
                                "Why it matters": r.why, "Caveat": r.caveat} for r in RULES]),
                 hide_index=True, use_container_width=True)
    st.markdown("#### Deliberately not included")
    st.markdown("- **No composite risk score.** It would hide which signal fired and would let missing data look safe.\n"
                "- **No debt, debt/EBITDA, interest coverage, quick ratio, or free cash flow** until their inputs "
                "(debt components, lease treatment, capex) are reconciled and tested.\n"
                "- **No 10-K text analysis.** Risk factors, MD&A, covenants, and litigation are not read.")
    st.markdown("#### Limitations")
    st.markdown("\n".join(f"- {x}" for x in LIMITATIONS))
    st.markdown("#### Data sources")
    st.markdown("- SEC EDGAR XBRL `companyfacts` and `submissions` APIs (data.sec.gov), requested with a declared "
                "User-Agent, paced at no more than 4 requests per second, cached locally, with bounded retries.\n"
                "- Ticker to CIK mappings verified against https://www.sec.gov/files/company_tickers.json.\n"
                "- Offline demo: synthetic JSON generated by `scripts/build_demo_data.py` for a fictional company.")
