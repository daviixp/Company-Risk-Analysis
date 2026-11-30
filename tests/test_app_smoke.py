"""Headless UI checks with Streamlit's AppTest: the app renders, and old AI commentary never survives a change."""

import pytest
from streamlit.testing.v1 import AppTest

from cra import ai, config
from cra.pipeline import analyze, load_demo
from cra.rules import DEFAULT_THRESHOLDS


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "")  # forces the offline demo as the default source
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")  # shows the AI section; no call is made


def fake_result(a):
    raw = {"observations": [{"text": "Revenue declined 9.0%.", "fiscal_period_end": str(a.latest),
                             "evidence_ids": [f"M:revenue_growth:{a.latest}", "M:invented:2026-01-31"]}],
           "interpretations": [], "open_questions": [{"text": "What drove the decline?"}]}
    return {"model": "fake", "generated_at": "2026-11-30T00:00:00+00:00", "from_cache": False,
            "sections": ai.validate(raw, a)}


def test_demo_renders_all_tabs_without_errors(offline):
    at = AppTest.from_file("../app.py", default_timeout=90).run()
    assert not at.exception
    assert "Fernwood" in at.title[0].value
    assert len(at.tabs) == 6


def test_ai_result_renders_with_citation_check_and_is_dropped_when_analysis_changes(offline):
    a = analyze(load_demo(), 5, dict(DEFAULT_THRESHOLDS))
    key = ai.cache_key(ai.build_payload(a), config.anthropic_model())
    at = AppTest.from_file("../app.py", default_timeout=90)
    at.session_state["ai_results"] = {key: fake_result(a)}
    at.run()
    assert not at.exception
    assert any("AI-generated" in w.value for w in at.warning)
    assert any("unknown evidence ids" in e.value for e in at.error)  # invented id flagged in the UI

    at.sidebar.slider[0].set_value(3).run()  # different window -> different payload -> old commentary hidden
    assert not at.exception
    assert not any("AI-generated" in w.value for w in at.warning)
