"""HTTP API contract: shapes, errors, validation, stale-AI protection, and no secrets in responses. No network."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

import api.main as api_main
from cra import ai
from cra.companies import Company
from cra.pipeline import analyze, load_demo

SECRET_KEY = "sk-ant-api03-TEST-SECRET-DO-NOT-LEAK"
SECRET_UA = "Secret Person secret.person@example.org"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET_KEY)
    monkeypatch.setenv("SEC_USER_AGENT", SECRET_UA)
    return TestClient(api_main.app)


def test_meta_and_companies(client):
    meta = client.get("/api/meta").json()
    assert meta["methodology_version"] == "1.1.0" and meta["ai_available"] is True
    assert {m["metric_id"] for m in meta["metrics"]} >= {"fcf_margin", "debt_to_equity", "current_ratio"}
    tickers = [c["ticker"] for c in client.get("/api/companies").json()]
    assert len(tickers) == 16 and tickers[-1] == "DEMO" and "MCD" in tickers


def test_demo_analysis_shape_and_values(client):
    a = client.get("/api/analysis/DEMO").json()
    assert a["company"]["synthetic"] and a["periods"][-1] == "2026-01-31"
    m = {x["id"]: x for x in a["metrics"]}
    assert m["M:debt_to_equity:2025-02-01"]["value"] == pytest.approx(1350 / 1100)
    assert m["M:cash_ratio:2026-01-31"]["status"] == "unavailable"
    fcf = a["facts"]["F:free_cash_flow:2025-02-01"]
    assert fcf["value"] == -122_000_000 and fcf["derived_from"] == ["F:operating_cash_flow:2025-02-01", "F:capex:2025-02-01"]
    assert all(f["index_url"] is None for f in a["filings"])  # synthetic: never SEC links
    assert a["memo_markdown"].startswith("# Fernwood")


def test_years_and_thresholds_are_validated(client):
    assert client.get("/api/analysis/DEMO?years=9").status_code == 422
    r = client.get("/api/analysis/DEMO?current_ratio_min=abc")
    assert r.status_code == 422 and r.json()["detail"]["kind"] == "bad_threshold"
    three = client.get("/api/analysis/DEMO?years=3&current_ratio_min=0.5").json()
    assert len(three["periods"]) == 3 and three["thresholds"]["current_ratio_min"] == 0.5


def test_unsupported_ticker_is_404(client):
    r = client.get("/api/analysis/JPM")
    assert r.status_code == 404 and r.json()["detail"]["kind"] == "unsupported"


def test_missing_sec_user_agent_is_a_clear_503(client, monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "")
    monkeypatch.setattr(api_main, "_client", None)
    monkeypatch.setattr(api_main, "_bundles", {})
    r = client.get("/api/analysis/AAPL")
    assert r.status_code == 503 and r.json()["detail"]["kind"] == "sec_not_configured"


def test_peers_keep_each_company_fiscal_year(client, monkeypatch):
    fake = {"AAA": Company("AAA", "A Co", 1, "x", sector="Tech"), "BBB": Company("BBB", "B Co", 2, "x", sector="Tech")}
    monkeypatch.setattr(api_main, "SUPPORTED", fake)
    monkeypatch.setattr(api_main, "_bundle", lambda t: load_demo())
    rows = client.get("/api/peers").json()["rows"]
    assert [r["company"]["ticker"] for r in rows] == ["AAA", "BBB"]
    assert rows[0]["period_end"] == "2026-01-31" and len(rows[0]["series"]["fcf_margin"]) == 5
    assert {f["rule_id"] for f in rows[0]["flags"]} >= {"negative_free_cash_flow", "low_current_ratio"}


def test_export_drops_commentary_that_does_not_match_this_analysis(client):
    a = analyze(load_demo(), 5)
    stale = {"cache_key": "not-this-analysis", "model": "m", "sections": {}}
    z = zipfile.ZipFile(io.BytesIO(client.post("/api/export/DEMO", json={"ai_commentary": stale}).content))
    assert json.loads(z.read("analysis.json"))["ai_commentary"] is None
    good = {"cache_key": ai.cache_key(ai.build_payload(a), "m"), "model": "m", "sections": {}}
    z = zipfile.ZipFile(io.BytesIO(client.post("/api/export/DEMO", json={"ai_commentary": good}).content))
    assert json.loads(z.read("analysis.json"))["ai_commentary"]["cache_key"] == good["cache_key"]


def test_ai_cached_never_calls_the_model(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api_main.config, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(ai, "_call_claude", lambda *a, **k: pytest.fail("must not call the API"))
    assert client.post("/api/ai/DEMO/cached", json={}).json() == {"commentary": None}


def test_no_secret_appears_in_any_response(client):
    bodies = [client.get(p).text for p in ("/api/meta", "/api/companies", "/api/analysis/DEMO")]
    bodies.append(client.post("/api/export/DEMO", json={}).content.decode("latin-1"))
    for body in bodies:
        assert SECRET_KEY not in body and SECRET_UA not in body and "secret.person" not in body


def test_api_paths_never_fall_through_to_the_frontend(client):
    assert client.get("/api/does-not-exist").status_code == 404
