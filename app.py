"""Company Risk Analyst: Streamlit research workspace.  Run:  streamlit run app.py

This file wires data loading, the sidebar, the workspace header, and view routing. Rendering lives in `ui/`;
every number comes from the `cra` package, which never imports Streamlit.
"""

from __future__ import annotations

import streamlit as st

from cra import METHODOLOGY_VERSION, ai, config
from cra.companies import SUPPORTED
from cra.export import bundle_zip
from cra.memo import deterministic_memo
from cra.pipeline import analyze, fetch_live, load_demo
from cra.rules import RULES, coverage
from cra.sec_client import SecClient, SecError
from ui import components as ui
from ui import theme, views

st.set_page_config(page_title="Company Risk Analyst", page_icon=":material/query_stats:", layout="wide",
                   initial_sidebar_state="auto")
theme.inject()

VIEWS = {  # label -> (icon, render function)
    "Overview": (":material/space_dashboard:", views.overview),
    "Trends": (":material/show_chart:", views.trends),
    "Review": (":material/flag:", views.review),
    "Evidence": (":material/manage_search:", views.evidence),
    "Memo": (":material/description:", views.memo),
    "Methodology": (":material/menu_book:", views.methodology),
}
LIVE, DEMO = "Live SEC", "Offline demo"
live_ok = config.sec_user_agent() is not None


@st.cache_resource
def _sec_client() -> SecClient:
    return SecClient(config.sec_user_agent(), config.CACHE_DIR, config.sec_cache_ttl_hours())


@st.cache_data(show_spinner=False, ttl=3600)
def _load_bundle(source: str, ticker: str, years: int):
    return load_demo() if source == "demo" else fetch_live(ticker, _sec_client(), years)


def _use_demo() -> None:
    st.session_state["source"] = DEMO


# Deep links: ?view=evidence opens that view. The radio stays the single source of truth afterwards.
if "view" not in st.session_state:
    wanted = st.query_params.get("view", "").capitalize()
    st.session_state["view"] = wanted if wanted in VIEWS else "Overview"
st.session_state.setdefault("source", LIVE if live_ok else DEMO)

# ------------------------------------------------------------------------------------------------
# Sidebar: select company -> navigate
# ------------------------------------------------------------------------------------------------
with st.sidebar:
    ui.html('<div class="cra-brand"><div class="cra-brand-mark" aria-hidden="true"></div>'
            '<div><div class="cra-brand-name">Company Risk Analyst</div>'
            '<div class="cra-brand-sub">Evidence-backed 10-K screening</div></div></div>')
    ui.html('<div class="cra-side-label">Company</div>')
    source = st.segmented_control("Data source", [LIVE, DEMO], key="source", label_visibility="collapsed",
                                  help="The offline demo uses invented numbers for a fictional company.") or DEMO
    ticker = "DEMO"
    if source == LIVE:
        ticker = st.selectbox("Company", list(SUPPORTED), format_func=lambda t: f"{SUPPORTED[t].name} ({t})",
                              key="ticker")
    else:
        ui.html('<div class="cra-callout synthetic" style="margin-top:4px"><b>Fictional company.</b> Synthetic numbers '
                'built to exercise every selection rule.</div>')
    years = st.slider("Fiscal years", 3, 5, 5, key="years", help="Most recent original 10-K filings, subject to availability.")
    with st.expander("Screening thresholds", icon=":material/tune:"):
        steps = {"revenue_decline_pct": 0.5, "margin_drop_pp": 0.5, "current_ratio_min": 0.1,
                 "leverage_increase_pp": 0.5, "cash_conversion_min": 0.1}
        thresholds = {r.threshold_key: st.number_input(r.threshold_label, min_value=0.0, value=float(r.default),
                                                       step=steps[r.threshold_key], key=f"thr_{r.threshold_key}")
                      for r in RULES if r.threshold_key}
        st.caption("Generic screening cutoffs. Industry and business model change what is normal.")
    ui.html('<div class="cra-side-label">Workspace</div>')
    view = st.radio("Workspace", list(VIEWS), key="view", label_visibility="collapsed",
                    format_func=lambda v: f"{VIEWS[v][0]} {v}")
    st.query_params["view"] = view.lower()
    st.divider()
    ui.html(f'<div class="cra-side-foot">Methodology v{METHODOLOGY_VERSION}. A research aid: not investment advice, '
            f'a credit rating, or a bankruptcy prediction.</div>')

# ------------------------------------------------------------------------------------------------
# Data (with useful error states)
# ------------------------------------------------------------------------------------------------
if source == LIVE and not live_ok:
    ui.html('<div class="cra-card"><div class="cra-section-title">Live SEC data needs your contact details</div>'
            '<p class="cra-section-sub">The SEC asks automated tools to identify themselves. Add '
            '<code>SEC_USER_AGENT=Your Name your.email@example.com</code> to the <code>.env</code> file and restart. '
            'The offline demo works without it.</p></div>')
    st.button("Open the offline demo", type="primary", on_click=_use_demo, icon=":material/play_arrow:")
    st.stop()

try:
    with st.spinner("Loading SEC filings..." if source == LIVE else "Loading synthetic demo data..."):
        bundle = _load_bundle("live" if source == LIVE else "demo", ticker, years)
except SecError as err:
    ui.html(f'<div class="cra-callout adverse"><b>Could not load SEC data.</b> {ui.e(err)}</div>')
    st.button("Open the offline demo instead", type="primary", on_click=_use_demo, icon=":material/play_arrow:")
    st.stop()

a = analyze(bundle, years, thresholds)
if not a.periods:
    ui.html('<div class="cra-callout review"><b>No annual data.</b> No original 10-K filings with balance-sheet XBRL '
            'facts were found for this company.</div>')
    st.stop()
ctx = views.Ctx(a, deterministic_memo(a), coverage(a.metrics, a.rules))

# ------------------------------------------------------------------------------------------------
# Workspace header: identity, period, data mode, filing vs retrieval time, one primary action
# ------------------------------------------------------------------------------------------------
ai_result = st.session_state.get("ai_results", {}).get(ai.cache_key(ai.build_payload(a), config.anthropic_model()))
with st.container(key="workspace-header"):
    left, right = st.columns([3.3, 1], vertical_alignment="center")
    with left:
        ui.html(ui.header_html(a))
    with right:
        st.download_button("Export bundle", bundle_zip(a, ctx.memo, ai_result), f"{a.company.ticker}_analysis_bundle.zip",
                           "application/zip", type="primary", icon=":material/download:", width="stretch",
                           help="Zip with analysis.json, CSVs, memo, methodology and SEC source hashes")
        st.button("Show evidence", icon=":material/manage_search:", width="stretch", key="hdr_evidence",
                  on_click=st.session_state.__setitem__, args=("view", "Evidence"))

VIEWS[view][1](ctx)
