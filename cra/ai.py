"""Optional Claude commentary: explanation AFTER verification.

Claude never calculates anything. It receives a bounded JSON payload of results this package already computed,
must cite the payload's evidence ids, and every id it returns is checked against the analysis in code.
Unknown ids are flagged, model-written URLs are stripped, and links are only ever built by our own code.
The API key is read by the SDK from the server-side environment and never enters the payload, logs, or exports.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import config, fmt
from .metrics import METRIC_DEFS
from .models import Analysis
from .rules import RULE_DEFS, coverage

PROMPT_VERSION = "1"
MAX_ISSUES = 12
FALLBACK_CAPABLE = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1"}

SYSTEM_PROMPT = """You help a junior financial analyst review one company's annual financial statements.

You receive a JSON payload of metrics, input facts, screening-rule results, coverage gaps, and data-quality notes.
Every number was already calculated and verified by deterministic code from SEC 10-K XBRL data. Each record has
an evidence id such as "M:net_margin:2025-09-27", "F:revenue:2025-09-27", or "R:revenue_decline:2025-09-27".

Write three lists:
1. observations: statements directly supported by values in the payload. Each one names the fiscal period end
   it describes (fiscal_period_end, YYYY-MM-DD, taken from the payload) and cites the evidence ids that support
   it. Quote numbers exactly as given; do not calculate new ratios or totals.
2. interpretations: possible explanations that require further investigation, phrased as hypotheses
   ("may", "could indicate"), each citing the evidence ids that motivated it.
3. open_questions: missing information and specific questions the analyst should research next, such as
   items to check in MD&A, footnotes, or segment disclosures. Mention coverage gaps from the payload.

Ground rules: you have not read any 10-K text (risk factors, MD&A, footnotes, covenants, litigation), so do
not claim knowledge of it. Cite only evidence ids that appear in the payload. Do not include URLs. Do not give
investment recommendations, credit ratings, or bankruptcy predictions. Keep each statement to one or two
sentences; aim for 4-8 observations, 2-5 interpretations, and 3-6 questions."""

_STATEMENT = {"type": "object", "properties": {
    "text": {"type": "string"}, "fiscal_period_end": {"type": "string"},
    "evidence_ids": {"type": "array", "items": {"type": "string"}}},
    "required": ["text", "fiscal_period_end", "evidence_ids"], "additionalProperties": False}
_INTERP = {"type": "object", "properties": {
    "text": {"type": "string"}, "evidence_ids": {"type": "array", "items": {"type": "string"}}},
    "required": ["text", "evidence_ids"], "additionalProperties": False}
_QUESTION = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"],
             "additionalProperties": False}
SCHEMA = {"type": "object", "properties": {
    "observations": {"type": "array", "items": _STATEMENT},
    "interpretations": {"type": "array", "items": _INTERP},
    "open_questions": {"type": "array", "items": _QUESTION}},
    "required": ["observations", "interpretations", "open_questions"], "additionalProperties": False}

URL_RE = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)


class AICommentaryError(Exception):
    pass


def build_payload(a: Analysis) -> dict:
    """Bounded, structured input: only computed results and their ids. No secrets, no raw filings."""
    metrics = [{"id": m.evidence_id, "metric": METRIC_DEFS[m.metric_id].name, "fiscal_period_end": str(m.period_end),
                "value": None if m.value is None else round(m.value, 6), "unit": METRIC_DEFS[m.metric_id].unit,
                "display": fmt.metric_value(m.value, METRIC_DEFS[m.metric_id].unit) if m.ok else None,
                "status": m.status, "reason": m.reason} for m in a.metrics]
    facts = [{"id": f.fact_id, "line_item": f.label, "fiscal_period_end": str(p), "value_usd": f.value,
              "display": fmt.usd(f.value) if f.ok else None, "status": f.status, "derived": f.derived}
             for (key, p), f in sorted(a.facts.items(), key=lambda kv: (kv[0][1], kv[0][0]))
             if key in ("revenue", "revenue_prior", "net_income", "operating_cash_flow", "total_assets",
                        "total_liabilities", "shareholders_equity", "cash", "current_assets", "current_liabilities")]
    rules = [{"id": r.evidence_id, "rule": RULE_DEFS[r.rule_id].name, "fiscal_period_end": str(r.period_end),
              "status": r.status, "detail": r.detail, "supporting_ids": list(r.evidence_ids)} for r in a.rules]
    issues = [{"severity": i.severity, "category": i.category, "message": i.message} for i in a.issues][:MAX_ISSUES]
    return {"company": a.company.name, "ticker": a.company.ticker, "synthetic_demo": a.company.synthetic,
            "fiscal_period_ends": [str(p) for p in a.periods], "methodology_version": a.methodology_version,
            "metrics": metrics, "facts": facts, "rule_results": rules, "coverage": coverage(a.metrics, a.rules),
            "data_quality_notes": issues}


def cache_key(payload: dict, model: str) -> str:
    blob = json.dumps({"p": payload, "m": model, "v": PROMPT_VERSION}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


def _clean(text: str) -> tuple[str, bool]:
    cleaned, n = URL_RE.subn("[link removed]", text)
    return cleaned, n > 0


def validate(raw: dict, a: Analysis) -> dict:
    """Check every statement's citations against the analysis. Returns sections of annotated statements."""
    known = a.evidence_index()
    periods = {str(p) for p in a.periods}
    out = {}
    for section in ("observations", "interpretations", "open_questions"):
        items = []
        for s in raw.get(section, []) or []:
            text, had_url = _clean(str(s.get("text", "")))
            ids = [str(i) for i in s.get("evidence_ids", []) or []]
            unknown = [i for i in ids if i not in known]
            problems = []
            if unknown:
                problems.append("cites unknown evidence ids: " + ", ".join(unknown))
            if section != "open_questions" and not ids:
                problems.append("no evidence cited")
            period = s.get("fiscal_period_end")
            if section == "observations" and period not in periods:
                problems.append(f"fiscal period {period!r} is not in this analysis")
            if had_url:
                problems.append("model-written URL removed")
            items.append({"text": text, "fiscal_period_end": period, "evidence_ids": [i for i in ids if i in known],
                          "unknown_ids": unknown, "citation_check": "failed" if problems else "passed",
                          "problems": problems, "review": "not reviewed"})
        out[section] = items
    return out


def _call_claude(payload: dict, model: str, client) -> dict:
    import anthropic

    client = client or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    kwargs = dict(model=model, max_tokens=16000, system=SYSTEM_PROMPT,
                  messages=[{"role": "user", "content": json.dumps(payload, default=str)}],
                  output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}})
    try:
        if model in FALLBACK_CAPABLE:  # server-side refusal fallback (beta); routes by refusal category
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            resp = client.messages.create(**kwargs)
    except anthropic.AuthenticationError as e:
        raise AICommentaryError("The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in .env.") from e
    except anthropic.NotFoundError as e:
        raise AICommentaryError(f"Model {model!r} was not found. Check ANTHROPIC_MODEL in .env.") from e
    except anthropic.RateLimitError as e:
        raise AICommentaryError("The Claude API is rate-limiting requests. Wait a minute and retry.") from e
    except anthropic.APIStatusError as e:
        raise AICommentaryError(f"Claude API error (HTTP {e.status_code}). Calculated results are unaffected.") from e
    except anthropic.APIConnectionError as e:
        raise AICommentaryError("Could not reach the Claude API. Check your network connection.") from e

    if resp.stop_reason == "refusal":
        raise AICommentaryError("Claude declined to write commentary for this payload.")
    if resp.stop_reason == "max_tokens":
        raise AICommentaryError("Commentary was cut off (max_tokens). Try again.")
    text = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), "")
    try:
        return json.loads(text)
    except ValueError as e:
        raise AICommentaryError("Claude returned commentary that was not valid JSON.") from e


def generate(a: Analysis, model: str | None = None, client=None, cache_dir: Path | None = None) -> dict:
    """Generate (or load cached) commentary. Only ever called from an explicit user action."""
    model = model or config.anthropic_model()
    payload = build_payload(a)
    key = cache_key(payload, model)
    cache_file = (cache_dir or config.CACHE_DIR / "ai") / f"{key}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text())
        cached["from_cache"] = True
        return cached
    raw = _call_claude(payload, model, client)
    result = {
        "cache_key": key, "model": model, "prompt_version": PROMPT_VERSION,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "company": a.company.ticker, "latest_fiscal_period_end": str(a.latest),
        "label": "AI-generated commentary. Requires human review. Citations are checked for existence, not truth.",
        "sections": validate(raw, a), "from_cache": False,
    }
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(result, indent=2))
    return result
