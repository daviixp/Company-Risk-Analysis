"""Live integration checks against the real SEC API. Excluded from the default run.

Run:  pytest -m live
Network restrictions or SEC throttling make these fail for reasons unrelated to the code, which is why they are
kept separate from the offline suite.
"""

import pytest

from cra import config
from cra.companies import SEC_TICKERS_URL, SUPPORTED, verify_ciks
from cra.pipeline import analyze, fetch_live
from cra.sec_client import SecClient

pytestmark = [pytest.mark.live,
              pytest.mark.skipif(config.sec_user_agent() is None, reason="SEC_USER_AGENT not configured")]


@pytest.fixture(scope="module")
def client():
    return SecClient(config.sec_user_agent(), config.CACHE_DIR, config.sec_cache_ttl_hours())


def test_ciks_match_sec_official_mapping(client):
    assert verify_ciks(client.get_json(SEC_TICKERS_URL).data) == []


@pytest.mark.parametrize("ticker", list(SUPPORTED))
def test_live_company_passes_the_admission_gate(client, ticker):
    """The gate every supported company must pass: 5 verified 10-Ks, no conflicting facts or period mismatches,
    liabilities reconcile, and the core inputs present every year. Debt-split warnings are allowed (disclosed)."""
    a = analyze(fetch_live(ticker, client), 5)
    assert len(a.periods) == 5
    assert all(f.verified and f.index_url for f in a.filings.values())
    assert not [i for i in a.issues if i.category in ("conflict", "period_mismatch", "duplicate_period")]
    assert not [i for i in a.issues if i.category == "reconciliation" and i.line_item != "total_debt"]
    assert all(a.fact(k, p).ok for p in a.periods for k in ("revenue", "net_income", "operating_cash_flow",
                                                             "total_assets", "total_liabilities", "shareholders_equity"))


def test_identity_reproduces_reported_liabilities_where_tagged(client):
    for ticker in ("AAPL", "MSFT"):  # these companies tag Liabilities, so the identity is a cross-check
        a = analyze(fetch_live(ticker, client), 5)
        assert all(any("Cross-check" in n for n in a.fact("total_liabilities", p).notes) for p in a.periods)
