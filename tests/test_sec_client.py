"""SEC client failure handling with a scripted fake session. No network."""

import json

import pytest
import requests

from cra.pipeline import fetch_live
from cra.sec_client import (SecAccessDenied, SecClient, SecConfigError, SecDataError, SecRateLimited,
                            SecUnavailable)

URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"


class Resp:
    def __init__(self, status=200, body=b"{}", headers=None):
        self.status_code, self.content, self.headers = status, body, headers or {}


class FakeSession:
    def __init__(self, script):
        self.script, self.calls = list(script), []

    def get(self, url, headers=None, timeout=None):
        self.calls.append((url, headers, timeout))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client(tmp_path, script, **kw):
    sleeps = []
    c = SecClient("Test Runner test@example.org", tmp_path, session=FakeSession(script), sleep=sleeps.append,
                  clock=lambda: 0.0, **kw)
    return c, sleeps


def test_missing_user_agent_refused(tmp_path):
    with pytest.raises(SecConfigError):
        SecClient(None, tmp_path)


def test_user_agent_and_timeout_sent(tmp_path):
    c, _ = client(tmp_path, [Resp(body=b'{"ok": 1}')])
    c.get_json(URL)
    _, headers, timeout = c.session.calls[0]
    assert headers["User-Agent"] == "Test Runner test@example.org" and timeout == 20.0


def test_403_is_not_retried(tmp_path):
    c, _ = client(tmp_path, [Resp(403)])
    with pytest.raises(SecAccessDenied, match="SEC_USER_AGENT"):
        c.get_json(URL)
    assert len(c.session.calls) == 1


def test_429_respects_retry_after_then_succeeds(tmp_path):
    c, sleeps = client(tmp_path, [Resp(429, headers={"Retry-After": "3"}), Resp(body=b'{"a": 1}')])
    assert c.get_json(URL).data == {"a": 1}
    assert 3.0 in sleeps


def test_persistent_429_gives_up_after_bounded_retries(tmp_path):
    c, _ = client(tmp_path, [Resp(429)] * 4, max_retries=3)
    with pytest.raises(SecRateLimited):
        c.get_json(URL)
    assert len(c.session.calls) == 4


def test_server_errors_and_network_errors_exhaust_to_unavailable(tmp_path):
    c, _ = client(tmp_path, [Resp(503), requests.ConnectionError("down"), Resp(500)], max_retries=2)
    with pytest.raises(SecUnavailable):
        c.get_json(URL)


def test_network_blip_then_success(tmp_path):
    c, _ = client(tmp_path, [requests.Timeout("slow"), Resp(body=b'{"b": 2}')])
    assert c.get_json(URL).data == {"b": 2}


@pytest.mark.parametrize("body", [b"<html>blocked</html>", b"[1, 2]", b""])
def test_malformed_responses_raise_data_error(tmp_path, body):
    c, _ = client(tmp_path, [Resp(body=body)])
    with pytest.raises(SecDataError):
        c.get_json(URL)


def test_cache_hit_skips_network_and_keeps_hash(tmp_path):
    c, _ = client(tmp_path, [Resp(body=b'{"c": 3}')])
    first = c.get_json(URL)
    second = c.get_json(URL)  # script is empty now: a network call would raise IndexError
    assert second.from_cache and not first.from_cache and second.sha256 == first.sha256
    assert second.retrieved_at == first.retrieved_at  # cache reports when the SEC bytes were fetched


def test_expired_cache_refetches(tmp_path):
    c, _ = client(tmp_path, [Resp(body=b'{"v": 1}'), Resp(body=b'{"v": 2}')], ttl_hours=0)
    c.get_json(URL)
    assert c.get_json(URL).data == {"v": 2}


def test_requests_are_paced(tmp_path):
    t = {"now": 0.0}
    sleeps = []
    c = SecClient("UA u@example.org", tmp_path, session=FakeSession([Resp(), Resp()]), sleep=sleeps.append,
                  clock=lambda: t["now"], min_interval=0.25)
    c.get_json(URL, use_cache=False)
    c.get_json(URL, use_cache=False)
    assert sleeps and sleeps[0] == pytest.approx(0.25)


class FakeClient:
    """Stands in for SecClient inside the pipeline."""

    def __init__(self, docs):
        self.docs, self.requested = docs, []

    def get_json(self, url):
        from cra.sec_client import FetchResult
        self.requested.append(url)
        return FetchResult(url, self.docs[url], "2026-11-30T00:00:00+00:00", "0" * 64, False)


def test_companyfacts_without_us_gaap_is_rejected():
    fc = FakeClient({URL: {"cik": 320193, "facts": {"dei": {}}}})
    with pytest.raises(SecDataError, match="no us-gaap"):
        fetch_live("AAPL", fc)


def test_companyfacts_for_wrong_cik_is_rejected():
    fc = FakeClient({URL: {"cik": 1, "facts": {"us-gaap": {"Assets": {}}}}})
    with pytest.raises(SecDataError, match="CIK"):
        fetch_live("AAPL", fc)


def test_extra_submissions_page_fetched_only_when_a_10k_is_missing():
    assets = [{"end": "2024-01-31", "val": 1, "accn": "OLD-1", "form": "10-K", "filed": "2024-03-15"}]
    recent = {"accessionNumber": [], "form": [], "filingDate": [], "reportDate": [], "primaryDocument": []}
    page = {"accessionNumber": ["OLD-1"], "form": ["10-K"], "filingDate": ["2024-03-15"],
            "reportDate": ["2024-01-31"], "primaryDocument": ["x.htm"]}
    subs_url = "https://data.sec.gov/submissions/CIK0000104169.json"
    page_url = "https://data.sec.gov/submissions/CIK0000104169-submissions-001.json"
    fc = FakeClient({
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000104169.json":
            {"cik": 104169, "facts": {"us-gaap": {"Assets": {"units": {"USD": assets}}}}},
        subs_url: {"filings": {"recent": recent, "files": [{"name": "CIK0000104169-submissions-001.json"}]}},
        page_url: page,
    })
    bundle = fetch_live("WMT", fc)
    assert page_url in fc.requested and any(r["accessionNumber"] == "OLD-1" for r in bundle.rows)


def test_unsupported_ticker_rejected():
    with pytest.raises(ValueError, match="not a supported"):
        fetch_live("JPM", FakeClient({}))


def test_fixture_json_roundtrip_is_plain_json():
    assert json.loads(json.dumps({"x": 1})) == {"x": 1}
