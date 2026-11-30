"""AI citation validation, caching (no repeat charges), state isolation between companies, exports, secrets."""

import io
import json
import zipfile
from types import SimpleNamespace

import pytest

from cra import ai
from cra.companies import verify_ciks
from cra.export import bundle_zip, to_json
from cra.memo import deterministic_memo
from cra.pipeline import analyze, load_demo

SECRET = "sk-ant-api03-TEST-SECRET-DO-NOT-LEAK"


@pytest.fixture(scope="module")
def demo():
    return analyze(load_demo(), 5)


class FakeAnthropic:
    """Records calls; returns a canned structured response."""

    def __init__(self, raw, stop_reason="end_turn"):
        self.calls = []
        msg = SimpleNamespace(stop_reason=stop_reason,
                              content=[SimpleNamespace(type="thinking", thinking=""),
                                       SimpleNamespace(type="text", text=json.dumps(raw))])

        def create(**kw):
            self.calls.append(kw)
            return msg
        self.messages = SimpleNamespace(create=create)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


GOOD = {
    "observations": [{"text": "Net margin fell to -1.0%.", "fiscal_period_end": "2026-01-31",
                      "evidence_ids": ["M:net_margin:2026-01-31"]}],
    "interpretations": [{"text": "Costs may be rising faster than sales.", "evidence_ids": ["M:net_margin:2026-01-31"]}],
    "open_questions": [{"text": "What drove the revenue decline?"}],
}


def test_unknown_ids_urls_and_uncited_claims_are_flagged(demo):
    raw = {
        "observations": [
            {"text": "Revenue fell 9%. See https://evil.example.com/10k", "fiscal_period_end": "2026-01-31",
             "evidence_ids": ["M:revenue_growth:2026-01-31", "M:made_up:2026-01-31"]},
            {"text": "Margins collapsed.", "fiscal_period_end": "2026-01-31", "evidence_ids": []},
            {"text": "Old year.", "fiscal_period_end": "2019-01-31", "evidence_ids": ["M:net_margin:2026-01-31"]},
        ],
        "interpretations": [], "open_questions": [],
    }
    out = ai.validate(raw, demo)["observations"]
    assert out[0]["unknown_ids"] == ["M:made_up:2026-01-31"] and out[0]["evidence_ids"] == ["M:revenue_growth:2026-01-31"]
    assert "https://" not in out[0]["text"] and "[link removed]" in out[0]["text"]
    assert out[0]["citation_check"] == "failed"
    assert "no evidence cited" in out[1]["problems"]
    assert any("not in this analysis" in p for p in out[2]["problems"])


def test_valid_commentary_passes_and_is_labelled(demo, tmp_path):
    fake = FakeAnthropic(GOOD)
    res = ai.generate(demo, "claude-opus-5-5", client=fake, cache_dir=tmp_path)
    assert res["sections"]["observations"][0]["citation_check"] == "passed"
    assert "Requires human review" in res["label"] and res["company"] == "DEMO"
    assert res["latest_fiscal_period_end"] == "2026-01-31" and res["model"] == "claude-opus-5-5"
    call = fake.calls[0]
    assert call["fallbacks"] == "default" and call["output_config"]["format"]["type"] == "json_schema"


def test_second_generation_uses_cache_no_repeat_charge(demo, tmp_path):
    fake = FakeAnthropic(GOOD)
    ai.generate(demo, "claude-opus-5-5", client=fake, cache_dir=tmp_path)
    again = ai.generate(demo, "claude-opus-5-5", client=fake, cache_dir=tmp_path)
    assert len(fake.calls) == 1 and again["from_cache"]


def test_changing_company_or_thresholds_changes_cache_key(demo):
    other = analyze(load_demo(), 5, {"current_ratio_min": 0.5})
    assert ai.cache_key(ai.build_payload(demo), "m") != ai.cache_key(ai.build_payload(other), "m")
    three_years = analyze(load_demo(), 3)
    assert ai.cache_key(ai.build_payload(demo), "m") != ai.cache_key(ai.build_payload(three_years), "m")


def test_refusal_and_truncation_raise_without_touching_results(demo, tmp_path):
    for reason in ("refusal", "max_tokens"):
        with pytest.raises(ai.AICommentaryError):
            ai.generate(demo, "claude-opus-5-5", client=FakeAnthropic(GOOD, reason), cache_dir=tmp_path / reason)
    assert demo.metric("current_ratio", demo.latest).ok  # calculated results unaffected


def test_payload_is_bounded_and_contains_no_secret(demo, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    blob = json.dumps(ai.build_payload(demo), default=str)
    assert SECRET not in blob and len(blob) < 60_000
    assert "metrics" in json.loads(blob)


def test_bundle_contents_nulls_and_no_secrets(demo, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    z = zipfile.ZipFile(io.BytesIO(bundle_zip(demo, deterministic_memo(demo))))
    assert set(z.namelist()) == {"analysis.json", "facts.csv", "metrics.csv", "flags.csv", "data_quality_issues.csv",
                                 "memo.md", "README.txt"}
    everything = b"".join(z.read(n) for n in z.namelist()).decode()
    assert SECRET not in everything
    data = json.loads(z.read("analysis.json"))
    assert data["methodology_version"] == demo.methodology_version
    cash = next(f for f in data["facts"] if f["evidence_id"] == "F:cash:2026-01-31")
    assert cash["value_usd"] is None and cash["status"] == "missing"  # missing stays null, never 0
    assert all(len(d["sha256"]) == 64 for d in data["source"]["documents"])


def test_json_export_is_strict_json(demo):
    json.loads(to_json(demo))  # allow_nan=False inside: NaN would raise


def test_memo_cites_evidence_ids_that_exist(demo):
    import re
    memo = deterministic_memo(demo)
    ids = set(re.findall(r"[MFR]:[a-z_]+:\d{4}-\d{2}-\d{2}", memo))
    assert ids and ids <= set(demo.evidence_index())
    assert "SYNTHETIC DEMO" in memo


def test_cik_mapping_verified_against_sec_ticker_snapshot():
    snapshot = json.load(open("tests/fixtures/company_tickers_subset.json"))
    assert verify_ciks(snapshot) == []
    snapshot["0"]["cik_str"] = 1
    assert verify_ciks(snapshot)
