"""Headless UI checks with Streamlit's AppTest: every view renders, the evidence dialog opens, and AI commentary
from a previous analysis never survives a change of company, window, or thresholds."""

import pytest
from streamlit.testing.v1 import AppTest

from cra import ai, config
from cra.pipeline import analyze, load_demo
from cra.rules import DEFAULT_THRESHOLDS

VIEWS = ["Overview", "Trends", "Review", "Evidence", "Memo", "Methodology"]


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "")  # forces the offline demo as the default source
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")  # shows the AI section; no call is made


def app() -> AppTest:
    return AppTest.from_file("../app.py", default_timeout=90)


def html_text(at: AppTest) -> str:
    return " ".join(str(el.proto.body) for el in at.get("html"))


def fake_result(a):
    raw = {"observations": [{"text": "Revenue declined 9.0%.", "fiscal_period_end": str(a.latest),
                             "evidence_ids": [f"M:revenue_growth:{a.latest}", "M:invented:2026-01-31"]}],
           "interpretations": [], "open_questions": [{"text": "What drove the decline?"}]}
    return {"model": "fake", "generated_at": "2026-11-30T00:00:00+00:00", "from_cache": False,
            "sections": ai.validate(raw, a)}


@pytest.mark.parametrize("view", VIEWS)
def test_every_view_renders_without_errors(offline, view):
    at = app()
    at.session_state["view"] = view
    at.run()
    assert not at.exception, at.exception
    text = html_text(at)
    assert "Fernwood Provisions Co." in text and "Synthetic demo" in text  # persistent synthetic label


def test_evidence_dialog_opens_from_a_metric(offline):
    at = app().run()
    at.button(key="kpi_ev_net_margin").click().run()
    assert not at.exception
    assert "Net income / Revenue" in html_text(at)  # the formula shown inside the evidence panel


def test_ai_result_renders_with_citation_check_and_is_dropped_when_analysis_changes(offline):
    a = analyze(load_demo(), 5, dict(DEFAULT_THRESHOLDS))
    key = ai.cache_key(ai.build_payload(a), config.anthropic_model())
    at = app()
    at.session_state["ai_results"] = {key: fake_result(a)}
    at.session_state["view"] = "Memo"
    at.run()
    assert not at.exception
    assert any("AI-generated" in w.value for w in at.warning)
    assert any("unknown evidence ids" in e.value for e in at.error)  # invented id flagged in the UI

    at.sidebar.slider(key="years").set_value(3).run()  # different window -> different payload -> hidden
    assert not at.exception
    assert not any("AI-generated" in w.value for w in at.warning)
