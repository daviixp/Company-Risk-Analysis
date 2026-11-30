"""Tables and the downloadable analysis bundle (JSON + CSV + memo). Contains no secrets by construction:
only analysis records are serialized, never configuration or environment values."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import asdict
from datetime import date, datetime, timezone

import pandas as pd

from . import fmt
from .extraction import LINE_ITEMS
from .memo import LIMITATIONS
from .metrics import METRIC_DEFS, METRICS
from .models import Analysis
from .rules import RULE_DEFS, RULES, coverage

ISSUE_COLUMNS = ["severity", "category", "period_end", "line_item", "message"]


def facts_frame(a: Analysis) -> pd.DataFrame:
    rows = []
    for (key, p), f in sorted(a.facts.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        rows.append({
            "evidence_id": f.fact_id, "fiscal_period_end": p, "line_item": key, "label": f.label,
            "status": f.status, "value_usd": f.value, "taxonomy": f.taxonomy, "tag": f.tag, "unit": f.unit,
            "period_start": f.period_start, "period_end": f.period_end, "form": f.form, "filed": f.filed,
            "accession": f.accession, "filing_url": f.filing_url, "concept_url": f.concept_url,
            "derived_from": "; ".join(f.derived_from), "formula": f.formula, "notes": " | ".join(f.notes),
            "core_input": LINE_ITEMS[key].core if key in LINE_ITEMS else True,
        })
    return pd.DataFrame(rows)


def metrics_frame(a: Analysis) -> pd.DataFrame:
    return pd.DataFrame([{
        "evidence_id": m.evidence_id, "fiscal_period_end": m.period_end, "metric": METRIC_DEFS[m.metric_id].name,
        "metric_id": m.metric_id, "unit": METRIC_DEFS[m.metric_id].unit, "value": m.value,
        "display": fmt.metric_value(m.value, METRIC_DEFS[m.metric_id].unit) if m.ok else m.status,
        "status": m.status, "reason": m.reason, "formula": METRIC_DEFS[m.metric_id].formula,
        "calculation": m.calculation, "input_ids": "; ".join(f.fact_id for _, f in m.inputs),
        "notes": " | ".join(m.notes),
    } for m in a.metrics])


def rules_frame(a: Analysis) -> pd.DataFrame:
    return pd.DataFrame([{
        "evidence_id": r.evidence_id, "fiscal_period_end": r.period_end, "rule": RULE_DEFS[r.rule_id].name,
        "rule_id": r.rule_id, "status": r.status, "observed": r.observed, "threshold": r.threshold,
        "detail": r.detail, "evidence_ids": "; ".join(r.evidence_ids),
    } for r in a.rules])


def issues_frame(a: Analysis) -> pd.DataFrame:
    return pd.DataFrame([asdict(i) for i in a.issues], columns=ISSUE_COLUMNS)


def _records(df: pd.DataFrame) -> list[dict]:
    """DataFrame rows with NaN turned back into None, so missing values stay JSON null (never 0 or NaN)."""
    return df.astype(object).where(df.notna(), None).to_dict(orient="records")


def _json_default(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    raise TypeError(f"not serializable: {type(o)}")


def analysis_dict(a: Analysis, ai_commentary: dict | None = None) -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "methodology_version": a.methodology_version,
        "company": asdict(a.company),
        "source": {"type": a.source, "description": a.source_description, "retrieved_at": a.retrieved_at,
                   "documents": a.documents},
        "fiscal_periods": a.periods,
        "filings": [asdict(a.filings[p]) for p in a.periods],
        "thresholds": a.thresholds,
        "coverage": coverage(a.metrics, a.rules),
        "facts": _records(facts_frame(a)),
        "metrics": _records(metrics_frame(a)),
        "rules": _records(rules_frame(a)),
        "data_quality_issues": [asdict(i) for i in a.issues],
        "methodology": {
            "metrics": [asdict(d) for d in METRICS],
            "rules": [asdict(r) for r in RULES],
            "line_items": [asdict(li) for li in LINE_ITEMS.values()],
            "limitations": LIMITATIONS,
        },
        "ai_commentary": ai_commentary,
    }


def to_json(a: Analysis, ai_commentary: dict | None = None) -> str:
    return json.dumps(analysis_dict(a, ai_commentary), indent=2, default=_json_default, allow_nan=False)


def bundle_zip(a: Analysis, memo_md: str, ai_commentary: dict | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("analysis.json", to_json(a, ai_commentary))
        z.writestr("facts.csv", facts_frame(a).to_csv(index=False))
        z.writestr("metrics.csv", metrics_frame(a).to_csv(index=False))
        z.writestr("flags.csv", rules_frame(a).to_csv(index=False))
        z.writestr("data_quality_issues.csv", issues_frame(a).to_csv(index=False))
        z.writestr("memo.md", memo_md)
        z.writestr("README.txt", (
            f"Company Risk Analyst bundle: {a.company.name} ({a.company.ticker})\n"
            f"Methodology v{a.methodology_version}. Source: {a.source_description}\n"
            f"Retrieved: {a.retrieved_at}\n\n"
            "analysis.json            everything below plus filings, thresholds, coverage, methodology, SHA-256 of\n"
            "                         each raw source document, and AI commentary with review status (if any)\n"
            "facts.csv                every selected input with tag, period, accession, filing link, notes\n"
            "metrics.csv              every ratio with status, reproducible calculation, and input evidence ids\n"
            "flags.csv                every rule check (triggered / not triggered / not evaluable)\n"
            "data_quality_issues.csv  conflicts, restatements, amendments, tag changes\n"
            "memo.md                  deterministic memo (no AI)\n"
            + ("\nSYNTHETIC DEMO DATA: fictional company, invented numbers.\n" if a.company.synthetic else "")))
    return buf.getvalue()
