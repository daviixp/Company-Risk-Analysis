"""Design tokens shared by CSS (ui/theme.css), Streamlit's theme (.streamlit/config.toml) and Plotly charts."""

from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

TEXT, TEXT_2, TEXT_3 = "#1D1D1F", "#5E5E66", "#6E6E76"
ACCENT, GRAPHITE, GREY, LIGHT_BLUE = "#0066CC", "#1D1D1F", "#8E8E96", "#5AA0E6"
AMBER = "#B26A00"
GRID, ZERO = "#ECECF0", "#C7C7CC"
FONT = ("-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI Variable Text', 'Segoe UI', Inter, "
        "Roboto, 'Helvetica Neue', Arial, sans-serif")
# Data series are graphite-to-grey (blue is reserved for actions and selection); lines also differ by dash.
SERIES = ["#2C2C30", "#86868F", "#C2C2C8", "#5E5E66"]
DASHES = ["solid", "dash", "dot", "dashdot"]


CSS_PATH = Path(__file__).with_name("theme.css")


def _css() -> str:
    return CSS_PATH.read_text(encoding="utf-8")  # ~15 KB; read each run so stylesheet edits show on rerun


def inject() -> None:
    """Load our own trusted stylesheet. In Streamlit 1.67 style-only st.html never reaches the DOM, so we use
    st.markdown with unsafe_allow_html (the content is this repo's file, never user or model input)."""
    st.markdown(f"<style>{_css()}</style>", unsafe_allow_html=True)


def style_figure(fig: go.Figure, *, title: str, ytitle: str, height: int = 320, tickformat: str | None = None,
                 zero_baseline: bool = True) -> go.Figure:
    """Quiet, precise chart styling: light grid, explicit units, fiscal-date categories, no decoration."""
    fig.update_layout(
        title=dict(text=f"<b>{title}</b>", font=dict(size=14, color=TEXT), x=0, xanchor="left", y=0.98),
        height=height, margin=dict(l=8, r=8, t=44, b=8), font=dict(family=FONT, size=12, color=TEXT_2),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", barmode="group", bargap=0.32,
        bargroupgap=0.08, legend=dict(orientation="h", y=-0.2, x=0, font=dict(size=12, color=TEXT_2)),
        hoverlabel=dict(bgcolor="white", bordercolor="#D2D2D7", font=dict(family=FONT, size=12, color=TEXT)),
        transition=dict(duration=0),
    )
    fig.update_xaxes(title=dict(text="Fiscal year end", font=dict(size=11, color=TEXT_3)), type="category", automargin=True,
                     showgrid=False, showline=True, linecolor=ZERO, ticks="", tickfont=dict(color=TEXT_2))
    fig.update_yaxes(title=dict(text=ytitle, font=dict(size=11, color=TEXT_3)), gridcolor=GRID, zeroline=True,
                     zerolinecolor=ZERO, zerolinewidth=1, tickformat=tickformat, tickfont=dict(color=TEXT_2),
                     rangemode="tozero" if zero_baseline else "normal", automargin=True)
    return fig
