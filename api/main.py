"""HTTP API over the `cra` engine, plus the built React frontend.

Run:  python -m api            (http://localhost:8000)

The API only serializes results the engine computed. It adds no financial logic. Secrets never leave the server:
the SEC User-Agent and Anthropic key are read from the environment and appear in no response.
"""

from __future__ import annotations

import threading
import time
from dataclasses import asdict
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cra import METHODOLOGY_VERSION, ai, config
from cra.companies import DEMO_COMPANY, SUPPORTED
from cra.export import bundle_zip, facts_frame
from cra.extraction import LINE_ITEMS, SELECTION_POLICY
from cra.memo import LIMITATIONS, deterministic_memo
from cra.metrics import METRICS
from cra.models import Analysis
from cra.pipeline import SourceBundle, analyze, fetch_live, load_demo
from cra.rules import DEFAULT_THRESHOLDS, RULES, coverage
from cra.sec_client import SecAccessDenied, SecClient, SecConfigError, SecError, SecRateLimited

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
BUNDLE_TTL_SECONDS = 3600
PEER_METRICS = [d.metric_id for d in METRICS]

app = FastAPI(title="Company Risk Analyst API", version=METHODOLOGY_VERSION,
              description="Deterministic, evidence-backed annual screening of SEC 10-K XBRL data.")

# ------------------------------------------------------------------------------------------------
# Source loading with a small in-process cache (the SEC client keeps its own 24h disk cache)
# ------------------------------------------------------------------------------------------------
_client: SecClient | None = None
_bundles: dict[str, tuple[float, SourceBundle]] = {}
_lock = threading.Lock()


def _sec() -> SecClient:
    global _client
    if _client is None:
        _client = SecClient(config.sec_user_agent(), config.CACHE_DIR, config.sec_cache_ttl_hours())
    return _client


def _bundle(ticker: str) -> SourceBundle:
    t = ticker.upper()
    if t == DEMO_COMPANY.ticker:
        return load_demo()
    if t not in SUPPORTED:
        raise HTTPException(404, detail={"kind": "unsupported", "message": f"{t} is not a supported company."})
    with _lock:
        hit = _bundles.get(t)
        if hit and time.time() - hit[0] < BUNDLE_TTL_SECONDS:
            return hit[1]
    bundle = fetch_live(t, _sec(), 5)  # always fetch 5 years; the requested window is applied in analyze()
    with _lock:
        _bundles[t] = (time.time(), bundle)
    return bundle


@app.exception_handler(SecError)
def _sec_error(_: Request, err: SecError) -> JSONResponse:
    kind = {SecConfigError: "sec_not_configured", SecAccessDenied: "sec_access_denied",
            SecRateLimited: "sec_rate_limited"}.get(type(err), "sec_unavailable")
    return JSONResponse({"detail": {"kind": kind, "message": str(err)}},
                        status_code=503 if kind == "sec_not_configured" else 502)


def _thresholds(request: Request) -> dict[str, float]:
    out = {}
    for key, default in DEFAULT_THRESHOLDS.items():
        raw = request.query_params.get(key)
        if raw is None:
            continue
        try:
            value = float(raw)
        except ValueError:
            raise HTTPException(422, detail={"kind": "bad_threshold", "message": f"{key} must be a number."})
        if not 0 <= value <= 1000:
            raise HTTPException(422, detail={"kind": "bad_threshold", "message": f"{key} must be between 0 and 1000."})
        out[key] = value
    return out


def _analysis(ticker: str, years: int, thresholds: dict[str, float]) -> Analysis:
    return analyze(_bundle(ticker), years, thresholds)


# ------------------------------------------------------------------------------------------------
# Serialization (shape is documented in web/src/types.ts)
# ------------------------------------------------------------------------------------------------

def _iso(v):
    return v.isoformat() if isinstance(v, date) else v


def _company(c) -> dict:
    return {"ticker": c.ticker, "name": c.name, "cik": c.cik, "sector": c.sector,
            "fiscal_year_note": c.fiscal_year_note, "synthetic": c.synthetic}


def _fact(f) -> dict:
    d = asdict(f)
    for k in ("period_start", "period_end", "filed"):
        d[k] = _iso(d[k])
    d["notes"], d["derived_from"] = list(f.notes), list(f.derived_from)
    return d


def serialize(a: Analysis) -> dict:
    return {
        "company": _company(a.company),
        "methodology_version": a.methodology_version,
        "source": {"type": a.source, "description": a.source_description, "retrieved_at": a.retrieved_at,
                   "documents": a.documents},
        "periods": [p.isoformat() for p in a.periods],
        "filings": [{**{k: _iso(v) for k, v in asdict(a.filings[p]).items()}} for p in a.periods],
        "facts": {f.fact_id: _fact(f) for f in a.facts.values()},
        "metrics": [{"id": m.evidence_id, "metric_id": m.metric_id, "period_end": m.period_end.isoformat(),
                     "value": m.value, "status": m.status, "reason": m.reason, "calculation": m.calculation,
                     "notes": list(m.notes), "inputs": [{"role": r, "fact_id": f.fact_id} for r, f in m.inputs]}
                    for m in a.metrics],
        "rules": [{"id": r.evidence_id, "rule_id": r.rule_id, "period_end": r.period_end.isoformat(),
                   "status": r.status, "observed": r.observed, "threshold": r.threshold, "detail": r.detail,
                   "evidence_ids": list(r.evidence_ids)} for r in a.rules],
        "issues": [{**asdict(i), "period_end": _iso(i.period_end)} for i in a.issues],
        "coverage": coverage(a.metrics, a.rules),
        "thresholds": a.thresholds,
        "memo_markdown": deterministic_memo(a),
    }


# ------------------------------------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------------------------------------

@app.get("/api/meta")
def meta() -> dict:
    return {
        "methodology_version": METHODOLOGY_VERSION,
        "live_available": config.sec_user_agent() is not None,
        "ai_available": config.anthropic_key_configured(),
        "ai_model": config.anthropic_model(),
        "metrics": [asdict(d) for d in METRICS],
        "rules": [asdict(r) for r in RULES],
        "line_items": [asdict(li) for li in LINE_ITEMS.values()],
        "selection_policy": [{"title": t, "text": x} for t, x in SELECTION_POLICY],
        "limitations": LIMITATIONS,
        "default_thresholds": DEFAULT_THRESHOLDS,
    }


@app.get("/api/companies")
def companies() -> list[dict]:
    return [_company(c) for c in SUPPORTED.values()] + [_company(DEMO_COMPANY)]


@app.get("/api/analysis/{ticker}")
def analysis(ticker: str, request: Request, years: int = Query(5, ge=3, le=5)) -> dict:
    return serialize(_analysis(ticker, years, _thresholds(request)))


@app.get("/api/peers")
def peers(request: Request, years: int = Query(5, ge=3, le=5)) -> dict:
    """Latest-fiscal-year metrics for every supported company. Each row keeps its own fiscal year end."""
    t = _thresholds(request)
    rows = []
    for c in SUPPORTED.values():
        try:
            a = _analysis(c.ticker, years, t)
        except (SecError, HTTPException) as err:
            rows.append({"company": _company(c), "error": getattr(err, "detail", None) or str(err)})
            continue
        cur = a.latest
        rows.append({
            "company": _company(c),
            "period_end": cur.isoformat(),
            "filing": {k: _iso(v) for k, v in asdict(a.filings[cur]).items()},
            "metrics": {m.metric_id: {"id": m.evidence_id, "value": m.value, "status": m.status, "reason": m.reason}
                        for m in a.metrics if m.period_end == cur},
            "series": {mid: [{"period_end": p.isoformat(), "value": (m.value if (m := a.metric(mid, p)) and m.ok else None)}
                             for p in a.periods] for mid in PEER_METRICS},
            "revenue": (f.value if (f := a.fact("revenue", cur)) and f.ok else None),
            "flags": [{"rule_id": r.rule_id, "detail": r.detail} for r in a.rules if r.period_end == cur and r.status == "triggered"],
            "coverage": coverage([m for m in a.metrics if m.period_end == cur], [r for r in a.rules if r.period_end == cur]),
            "warnings": sum(i.severity == "warning" for i in a.issues),
            "retrieved_at": a.retrieved_at,
        })
    return {"methodology_version": METHODOLOGY_VERSION, "years": years, "rows": rows}


class ExportBody(BaseModel):
    years: int = Field(5, ge=3, le=5)
    thresholds: dict[str, float] = {}
    ai_commentary: dict | None = None


@app.post("/api/export/{ticker}")
def export(ticker: str, body: ExportBody) -> Response:
    t = {k: v for k, v in body.thresholds.items() if k in DEFAULT_THRESHOLDS}
    a = _analysis(ticker, body.years, t)
    # Only commentary that matches this exact analysis is exported (guards against stale client state).
    ai_part = body.ai_commentary
    if ai_part and ai_part.get("cache_key") != ai.cache_key(ai.build_payload(a), ai_part.get("model", "")):
        ai_part = None
    data = bundle_zip(a, deterministic_memo(a), ai_part)
    name = f"{a.company.ticker}_analysis_bundle.zip"
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/facts/{ticker}.csv")
def facts_csv(ticker: str, request: Request, years: int = Query(5, ge=3, le=5)) -> Response:
    a = _analysis(ticker, years, _thresholds(request))
    return Response(facts_frame(a).to_csv(index=False), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{a.company.ticker}_facts.csv"'})


class AIBody(BaseModel):
    years: int = Field(5, ge=3, le=5)
    thresholds: dict[str, float] = {}


def _ai_analysis(ticker: str, body: AIBody) -> Analysis:
    return _analysis(ticker, body.years, {k: v for k, v in body.thresholds.items() if k in DEFAULT_THRESHOLDS})


@app.post("/api/ai/{ticker}/cached")
def ai_cached(ticker: str, body: AIBody) -> dict:
    """Return commentary already generated for this exact analysis, without calling the API (no cost)."""
    a = _ai_analysis(ticker, body)
    model = config.anthropic_model()
    path = config.CACHE_DIR / "ai" / f"{ai.cache_key(ai.build_payload(a), model)}.json"
    return {"commentary": ai.generate(a, model) if path.exists() else None}


@app.post("/api/ai/{ticker}")
def ai_generate(ticker: str, body: AIBody) -> dict:
    """Explicit user action: may call the Claude API (billed). Cached per payload, so repeats are free."""
    if not config.anthropic_key_configured():
        raise HTTPException(503, detail={"kind": "ai_not_configured",
                                         "message": "Add ANTHROPIC_API_KEY to .env to enable AI commentary."})
    try:
        return {"commentary": ai.generate(_ai_analysis(ticker, body))}
    except ai.AICommentaryError as err:
        raise HTTPException(502, detail={"kind": "ai_failed", "message": str(err)})


# ------------------------------------------------------------------------------------------------
# Frontend (built by `npm run build` in web/). Unknown non-API paths fall back to index.html.
# ------------------------------------------------------------------------------------------------
class _ImmutableAssets(StaticFiles):
    """Vite fingerprints asset file names, so they can be cached forever."""

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp


if (WEB_DIST / "assets").exists():
    app.mount("/assets", _ImmutableAssets(directory=WEB_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str) -> Response:
    if path.startswith("api/"):
        raise HTTPException(404)
    target = (WEB_DIST / path).resolve()
    if path and target.is_file() and WEB_DIST.resolve() in target.parents:
        return FileResponse(target)
    index = WEB_DIST / "index.html"
    if index.exists():  # always revalidate the shell so a new build's hashed assets are picked up immediately
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"message": "Frontend not built. Run `npm install` and `npm run build` in web/."}, 404)
