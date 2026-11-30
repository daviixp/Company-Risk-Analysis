"""Number and date formatting shared by the memo, UI, and exports."""

from __future__ import annotations

from datetime import date


def usd(v: float | None, digits: int = 2) -> str:
    if v is None:
        return "n/a"
    sign, a = ("-" if v < 0 else ""), abs(v)
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= scale:
            return f"{sign}${a / scale:,.{digits}f}{suffix}"
    return f"{sign}${a:,.0f}"


def usd_full(v: float | None) -> str:
    return "n/a" if v is None else f"{'-' if v < 0 else ''}${abs(v):,.0f}"


def pct(v: float | None, digits: int = 1) -> str:
    return "n/a" if v is None else f"{v * 100:.{digits}f}%"


def pp(delta: float | None) -> str:
    """Change between two fractions, in percentage points."""
    return "n/a" if delta is None else f"{delta * 100:+.1f} pp"


def multiple(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}x"


def metric_value(v: float | None, unit: str) -> str:
    return pct(v) if unit == "%" else multiple(v)


def fye(d: date | None) -> str:
    """Fiscal period label built from the actual period end date, e.g. 'FYE Sep 26, 2026'."""
    return "n/a" if d is None else f"FYE {d.strftime('%b')} {d.day}, {d.year}"
