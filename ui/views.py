"""The six workspace views. Each receives the finished Analysis; none of them calculates financial values."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from cra import METHODOLOGY_VERSION, ai, config, fmt
from cra.export import bundle_zip, facts_frame, issues_frame, to_json
from cra.extraction import LINE_ITEMS, SELECTION_POLICY
from cra.memo import LIMITATIONS
from cra.metrics import METRIC_DEFS, METRICS
from cra.models import Analysis
from cra.rules import RULE_DEFS, RULES

from . import components as ui
from .components import LINK, e, html, pill


@dataclass
class Ctx:
    a: Analysis
    memo: str
    cov: dict


def section(title: str, sub: str | None = None) -> None:
    html(f'<div class="cra-section-title">{e(title)}</div>' + (f'<p class="cra-section-sub">{e(sub)}</p>' if sub else ""))


# ------------------------------------------------------------------------------------------------
def overview(ctx: Ctx) -> None:
    a = ctx.a
    html(ui.findings_lede(a))
    ui.kpi_strip(a)
    st.space("small")
    left, right = st.columns([1.75, 1], gap="medium")
    with left, st.container(key="panel-chart"):
        ui.bar_chart(a, "Revenue, net income and operating cash flow",
                     [("Revenue", "revenue"), ("Net income", "net_income"), ("Operating cash flow", "operating_cash_flow")],
                     height=430)
    with right, st.container(key="panel-review"):
        section("Needs review", "Screening rules that fired, latest year first")
        html(ui.review_list_html(a))
        st.button("Open review", key="go_review", type="tertiary", icon=":material/arrow_forward:",
                  on_click=st.session_state.__setitem__, args=("view", "Review"))
        section("Data coverage")
        html(ui.coverage_html(ctx.cov, a))
    st.space("small")
    with st.container(key="panel-filings"):
        section("Source filings", "Original 10-K filings in the selected window. Each accession is checked against "
                                  "the SEC submissions index before a link is shown.")
        st.dataframe(ui.filings_frame(a), hide_index=True, width="stretch",
                     column_config={"Filing": LINK("Filing", display_text="Open filing"),
                                    "Inline XBRL": LINK("Inline XBRL", display_text="Open viewer")})


# ------------------------------------------------------------------------------------------------
def trends(ctx: Ctx) -> None:
    a = ctx.a
    html('<p class="cra-section-sub">Dollars, percentages and multiples sit on separate charts. A gap means the value '
         'is unavailable for that year; nothing is plotted as zero. Hover a point for its exact value.</p>')
    c1, c2 = st.columns(2, gap="medium")
    with c1, st.container(key="surface-t1"):
        ui.bar_chart(a, "Revenue, net income and operating cash flow",
                     [("Revenue", "revenue"), ("Net income", "net_income"), ("Operating cash flow", "operating_cash_flow")])
    with c2, st.container(key="surface-t2"):
        ui.line_chart(a, "Margins and growth", "Percent", ["net_margin", "ocf_margin", "revenue_growth"], unit="%")
    c3, c4 = st.columns(2, gap="medium")
    with c3, st.container(key="surface-t3"):
        t = a.thresholds["current_ratio_min"]
        ui.line_chart(a, "Liquidity", "Multiple (x)", ["current_ratio", "cash_ratio"], unit="x", ref=t,
                      ref_label=f"Current-ratio review line {t:g}x")
    with c4, st.container(key="surface-t4"):
        ui.line_chart(a, "Balance sheet leverage", "Percent of total assets", ["liabilities_to_assets"], unit="%")
    c5, c6 = st.columns(2, gap="medium")
    with c5, st.container(key="surface-t5"):
        ui.line_chart(a, "Liabilities to equity", "Multiple (x)", ["liabilities_to_equity"], unit="x")
    with c6, st.container(key="surface-t6"):
        derived = [fmt.fye(p) for p in a.periods if (f := a.fact("total_liabilities", p)) and f.derived]
        section("Reading these charts")
        st.markdown(
            "- Scales start at zero so changes are not exaggerated.\n"
            "- Total liabilities are all obligations, **not** interest-bearing debt.\n"
            + (f"- Total liabilities are **derived** from the balance-sheet identity for {', '.join(derived)}.\n" if derived else "")
            + "- Liabilities to equity is left blank when equity is zero or negative (not meaningful).")

    with st.container(key="surface-metric-table"):
        section("All metrics", "Right-aligned values; blank cells are unavailable or not meaningful (see Evidence).")
        rows = {}
        for d in METRICS:
            rows[d.name] = [m.value * (100 if d.unit == "%" else 1) if (m := a.metric(d.metric_id, p)) and m.ok else None
                            for p in a.periods]
        df = pd.DataFrame(rows, index=[fmt.fye(p) for p in a.periods]).T
        df.insert(0, "Unit", ["%" if d.unit == "%" else "x" for d in METRICS])
        st.dataframe(df, width="stretch",
                     column_config={c: st.column_config.NumberColumn(c, format="%.2f") for c in df.columns if c != "Unit"})


# ------------------------------------------------------------------------------------------------
def review(ctx: Ctx) -> None:
    a = ctx.a
    html('<p class="cra-section-sub">Seven transparent rules mark changes worth investigating. There is deliberately '
         'no overall risk score: it would hide which signal fired and would let missing data look safe.</p>')
    sym = {"triggered": "▲ Review", "not_triggered": "–", "not_evaluable": "? Not evaluable"}
    grid = pd.DataFrame({fmt.fye(p): [sym[next(r.status for r in a.rules if r.rule_id == d.rule_id and r.period_end == p)]
                                      for d in RULES] for p in a.periods}, index=[d.name for d in RULES])

    def _style(v):
        return ("background-color:#FFF4E3;color:#8A4A00;font-weight:600" if v.startswith("▲")
                else "color:#5E5E66;font-style:italic" if v.startswith("?") else "color:#A1A1A8")
    with st.container(key="surface-grid"):
        section("Rule results by fiscal year", "▲ Review = rule fired · – = evaluated, did not fire · ? = could not be evaluated")
        st.dataframe(grid.style.map(_style), width="stretch")

    hits = sorted([r for r in a.rules if r.status == "triggered"], key=lambda r: r.period_end, reverse=True)
    section(f"Flags to investigate ({len(hits)})")
    if not hits:
        html('<div class="cra-callout info">No rule fired in the selected window. Coverage gaps below still apply.</div>')
    for i, r in enumerate(hits):
        d = RULE_DEFS[r.rule_id]
        trig = d.trigger.format(t=f"{a.thresholds[d.threshold_key]:g}" if d.threshold_key else "")
        with st.container(key=f"surface-flag-{i}"):
            html(f'<div class="cra-ev-head"><div>{pill("Review", "review")} <span class="cra-section-title" '
                 f'style="margin-left:6px">{e(d.name)}</span></div><span class="cra-eyebrow">{e(fmt.fye(r.period_end))}</span></div>'
                 f'<dl class="cra-def"><dt>Observed</dt><dd class="cra-num">{e(r.detail)}</dd><dt>Trigger</dt><dd>{e(trig)}</dd>'
                 f'<dt>Why it matters</dt><dd>{e(d.why)}</dd><dt>Caveat</dt><dd>{e(d.caveat)}</dd>'
                 f'<dt>Next step</dt><dd>{e(d.question)}</dd></dl>')
            rows = [{"Evidence id": eid, "What it is": ui.evidence_link(a, eid)[0], "Filing": ui.evidence_link(a, eid)[1]}
                    for eid in r.evidence_ids]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                         column_config={"Filing": LINK("Filing", display_text="Open filing")})
    ne = [r for r in a.rules if r.status == "not_evaluable"]
    with st.expander(f"Not evaluable ({len(ne)}): gaps in coverage, not passes", icon=":material/help:"):
        st.dataframe(pd.DataFrame([{"Rule": RULE_DEFS[r.rule_id].name, "Fiscal year end": r.period_end, "Reason": r.detail}
                                   for r in ne]), hide_index=True, width="stretch")


# ------------------------------------------------------------------------------------------------
def evidence(ctx: Ctx) -> None:
    a = ctx.a
    html('<p class="cra-section-sub">Choose any metric and fiscal year. Every value traces to an XBRL tag, a fiscal '
         'period, and a filing accession, with a calculation you can rerun.</p>')
    c1, c2 = st.columns([1.4, 1])
    mid = c1.selectbox("Metric", [d.metric_id for d in METRICS], format_func=lambda m: METRIC_DEFS[m].name,
                       key="ev_metric")
    pe = c2.selectbox("Fiscal year end", list(reversed(a.periods)), format_func=fmt.fye, key="ev_period")
    with st.container(key="surface-evidence"):
        ui.evidence_panel(a, mid, pe)

    with st.container(key="surface-facts"):
        section("All extracted facts", "Every selected input with its tag, period, filing and selection notes. "
                                       "Values in USD; empty value = missing or withheld, never zero.")
        ff = facts_frame(a)
        pick = st.multiselect("Filter line items", sorted(ff["label"].unique()), placeholder="All line items")
        view = ff[ff["label"].isin(pick)] if pick else ff
        st.dataframe(view, hide_index=True, width="stretch", height=380,
                     column_config={"value_usd": st.column_config.NumberColumn("value_usd", format="localized"),
                                    "filing_url": LINK("filing_url", display_text="Open"),
                                    "concept_url": LINK("concept_url", display_text="API")})
        st.download_button("Download facts (CSV)", ff.to_csv(index=False), f"{a.company.ticker}_facts.csv", "text/csv",
                           icon=":material/download:")

    with st.container(key="surface-issues"):
        section(f"Data-quality issues ({len(a.issues)})", "Conflicts, restatements, amendments, tag changes and "
                                                           "reconciliation checks found in the selected window.")
        if a.issues:
            st.dataframe(issues_frame(a), hide_index=True, width="stretch")
        else:
            html('<div class="cra-callout info">None detected in the selected window.</div>')
        with st.expander("Source documents and SHA-256 hashes", icon=":material/fingerprint:"):
            st.dataframe(pd.DataFrame(a.documents), hide_index=True, width="stretch",
                         column_config={"url": LINK("url")})
            st.caption("Hashes of the exact response bytes, so an exported bundle can prove which SEC response it used.")


# ------------------------------------------------------------------------------------------------
def memo(ctx: Ctx) -> dict | None:
    a = ctx.a
    with st.container(key="surface-memo"):
        html(f'<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">{pill("Deterministic", "neutral")}'
             f'{pill("Generated by rules, not AI", "neutral")}</div>')
        st.markdown(ctx.memo.replace("\n## ", "\n#### ").replace("# ", "### ", 1))

    result = _ai_section(a)

    with st.container(key="surface-exports"):
        section("Exports", "Everything needed to reproduce or audit this analysis.")
        c1, c2, c3 = st.columns(3)
        c1.download_button("Analysis bundle (.zip)", bundle_zip(a, ctx.memo, result), f"{a.company.ticker}_analysis_bundle.zip",
                           "application/zip", icon=":material/folder_zip:", width="stretch")
        c1.caption("analysis.json, facts, metrics, flags and issues CSVs, memo, methodology, source hashes")
        c2.download_button("Memo (.md)", ctx.memo, f"{a.company.ticker}_memo.md", "text/markdown",
                           icon=":material/description:", width="stretch")
        c2.caption("The deterministic memo above, as Markdown")
        c3.download_button("Analysis (.json)", to_json(a, result), f"{a.company.ticker}_analysis.json", "application/json",
                           icon=":material/data_object:", width="stretch")
        c3.caption("Every fact, metric, rule result and issue" + (", plus reviewed AI commentary" if result else ""))
    return result


def _ai_section(a: Analysis) -> dict | None:
    model = config.anthropic_model()
    key = ai.cache_key(ai.build_payload(a), model)
    result = st.session_state.setdefault("ai_results", {}).get(key)
    with st.container(key="surface-ai"):
        html(f'<div class="cra-ev-head"><div class="cra-section-title">AI commentary</div>{pill("Optional · requires review", "review")}</div>'
             '<p class="cra-section-sub">Claude explains the verified results above; it never calculates them. It sees only '
             'computed values with evidence ids. Every cited id is checked in code and links are built by this app.</p>')
        if not config.anthropic_key_configured():
            html('<div class="cra-callout info"><b>Off.</b> Add <code>ANTHROPIC_API_KEY</code> to <code>.env</code> to enable. '
                 'API usage is billed per token through the Claude Console and is separate from a Claude.ai subscription. '
                 'Everything else works without it.</div>')
            return None
        if result is None:
            st.caption(f"Model `{model}`. One call per unique analysis; cached so reruns don't re-bill.")
            if st.button("Generate AI commentary", icon=":material/auto_awesome:"):
                try:
                    with st.spinner("Asking Claude to explain the verified results..."):
                        result = ai.generate(a, model)
                    st.session_state["ai_results"][key] = result
                except ai.AICommentaryError as err:
                    html(f'<div class="cra-callout adverse"><b>Commentary failed.</b> {e(err)} The calculated results are unaffected.</div>')
                    return None
        if result:
            st.warning(f"**AI-generated. Requires human review.** {a.company.ticker} · {fmt.fye(a.latest)} · model "
                       f"`{result['model']}` · generated {ui.nice_time(result['generated_at'])}"
                       f"{' (cached)' if result.get('from_cache') else ''}. Citation checks confirm ids exist, not that "
                       "statements are true.")
            titles = {"observations": "Direct observations", "interpretations": "Possible interpretations",
                      "open_questions": "Missing information and questions"}
            reviewed = total = 0
            for section_key, title in titles.items():
                st.markdown(f"**{title}**")
                for i, s in enumerate(result["sections"][section_key]):
                    with st.container(border=True):
                        st.markdown(s["text"])
                        for eid in s["evidence_ids"]:
                            desc, url = ui.evidence_link(a, eid)
                            html(f'<div class="cra-note" style="margin-top:2px"><span class="cra-id">{e(eid)}</span> '
                                 f'{e(desc)}{f" · <a href={chr(34)}{e(url)}{chr(34)} target=_blank>filing</a>" if url else ""}</div>')
                        if s["problems"]:
                            st.error("Citation check failed: " + "; ".join(s["problems"]))
                        if section_key != "open_questions":
                            total += 1
                            choice = st.radio("Manual review", ["not reviewed", "supported by cited evidence", "not supported"],
                                              key=f"rev_{key}_{section_key}_{i}", horizontal=True)
                            s["review"] = choice
                            reviewed += choice != "not reviewed"
            st.progress(reviewed / total if total else 0.0, text=f"Manual review: {reviewed} of {total} statements checked")
    return result


# ------------------------------------------------------------------------------------------------
def methodology(ctx: Ctx) -> None:
    a = ctx.a
    with st.container(key="surface-method"):
        html(f'<div class="cra-section-title">Methodology v{e(METHODOLOGY_VERSION)}</div>'
             '<p class="cra-section-sub">Question this app answers: what changed in this company\'s financial condition, '
             'which numerical signals deserve investigation, and what evidence supports that conclusion?</p>')
        st.markdown("#### Period and fact selection policy")
        st.markdown("\n".join(f"{i}. **{t}.** {txt}" for i, (t, txt) in enumerate(SELECTION_POLICY, 1)))
    with st.container(key="surface-method-tags"):
        section("Line items and XBRL tags", "Priority order; the first tag found in the filing wins.")
        st.dataframe(pd.DataFrame([{"Line item": li.label, "Type": li.kind, "Tags (first match wins)": " > ".join(li.tags),
                                    "Role": "core" if li.core else "supporting", "Definition": li.definition}
                                   for li in LINE_ITEMS.values()]), hide_index=True, width="stretch")
    with st.container(key="surface-method-metrics"):
        section("Metrics")
        st.dataframe(pd.DataFrame([{"Metric": d.name, "Formula": d.formula, "Unit": d.unit, "Interpretation": d.interpretation,
                                    "Limitations": d.limitations, "When not computed": d.nonpositive_denominator}
                                   for d in METRICS]), hide_index=True, width="stretch")
    with st.container(key="surface-method-rules"):
        section("Screening rules", "Shown with the thresholds currently set in the sidebar.")
        st.dataframe(pd.DataFrame([{"Rule": r.name, "Trigger": r.trigger.format(t=f"{a.thresholds[r.threshold_key]:g}" if r.threshold_key else ""),
                                    "Why it matters": r.why, "Caveat": r.caveat} for r in RULES]),
                     hide_index=True, width="stretch")
    with st.container(key="surface-method-limits"):
        section("Deliberately not included")
        st.markdown("- **No composite risk score or credit rating.** It would hide which signal fired and let missing data look safe.\n"
                    "- **No debt, debt/EBITDA, interest coverage, quick ratio or free cash flow** until their inputs are reconciled and tested.\n"
                    "- **No 10-K text analysis.** Risk factors, MD&A, covenants and litigation are not read.")
        section("Limitations")
        st.markdown("\n".join(f"- {x}" for x in LIMITATIONS))
        section("Data sources")
        st.markdown("- SEC EDGAR XBRL `companyfacts` and `submissions` APIs, requested with a declared User-Agent, at most "
                    "4 requests per second, cached locally, with bounded retries.\n"
                    "- Ticker to CIK mappings verified against the SEC's `company_tickers.json`.\n"
                    "- Offline demo: synthetic JSON from `scripts/build_demo_data.py` for a fictional company.")
