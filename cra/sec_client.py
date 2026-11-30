"""Polite SEC EDGAR client: declared User-Agent, disk cache, request pacing, timeouts, bounded retries.

SEC fair-access guidance (sec.gov/privacy.htm, Webmaster FAQ): at most 10 requests/second and a declared
User-Agent. We pace at <= 4 requests/second and never retry a 403 (that means "identify yourself" or
"you are blocked", and hammering would make it worse).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import requests


class SecError(Exception):
    """Base class. Messages are written for the app user, not for a stack trace."""


class SecConfigError(SecError):
    pass


class SecAccessDenied(SecError):
    pass


class SecRateLimited(SecError):
    pass


class SecUnavailable(SecError):
    pass


class SecDataError(SecError):
    pass


@dataclass(frozen=True)
class FetchResult:
    url: str
    data: dict
    retrieved_at: str  # ISO-8601 UTC time the bytes were downloaded from the SEC
    sha256: str  # hash of the exact response bytes, so an export can prove which response it used
    from_cache: bool


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class SecClient:
    def __init__(self, user_agent: str | None, cache_dir: Path, ttl_hours: float = 24.0, *,
                 session: requests.Session | None = None, min_interval: float = 0.25, timeout: float = 20.0,
                 max_retries: int = 3, backoff: float = 1.0, sleep=time.sleep, clock=time.monotonic):
        if not user_agent:
            raise SecConfigError(
                "Live SEC data needs SEC_USER_AGENT (your name and contact email) in the .env file. "
                "The offline demo works without it.")
        self.user_agent = user_agent
        self.cache_dir = Path(cache_dir)
        self.ttl_seconds = ttl_hours * 3600
        self.session = session or requests.Session()
        self.min_interval, self.timeout, self.max_retries, self.backoff = min_interval, timeout, max_retries, backoff
        self._sleep, self._clock, self._last = sleep, clock, None
        self._lock = threading.Lock()  # the API serves requests on threads; pacing must stay global

    # -- cache ---------------------------------------------------------------------------------------
    def _paths(self, url: str) -> tuple[Path, Path]:
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("://", 1)[-1])[-150:]
        return self.cache_dir / f"{stem}.body", self.cache_dir / f"{stem}.meta.json"

    def _read_cache(self, url: str) -> FetchResult | None:
        body_p, meta_p = self._paths(url)
        if not (body_p.exists() and meta_p.exists()):
            return None
        meta = json.loads(meta_p.read_text())
        age = datetime.now(timezone.utc) - datetime.fromisoformat(meta["retrieved_at"])
        if age.total_seconds() > self.ttl_seconds:
            return None
        raw = body_p.read_bytes()
        return FetchResult(url, self._parse(url, raw), meta["retrieved_at"], meta["sha256"], True)

    def _write_cache(self, url: str, raw: bytes, retrieved_at: str, sha: str) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        body_p, meta_p = self._paths(url)
        body_p.write_bytes(raw)
        meta_p.write_text(json.dumps({"url": url, "retrieved_at": retrieved_at, "sha256": sha}))

    # -- network -------------------------------------------------------------------------------------
    @staticmethod
    def _parse(url: str, raw: bytes) -> dict:
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeDecodeError) as e:
            raise SecDataError(f"SEC returned a response that is not valid JSON for {url}.") from e
        if not isinstance(data, dict):
            raise SecDataError(f"SEC response for {url} has an unexpected structure.")
        return data

    def _pace(self) -> None:
        if self._last is not None:
            wait = self.min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()

    def get_json(self, url: str, use_cache: bool = True) -> FetchResult:
        with self._lock:
            return self._get_json(url, use_cache)

    def _get_json(self, url: str, use_cache: bool) -> FetchResult:
        if use_cache and (hit := self._read_cache(url)):
            return hit
        headers = {"User-Agent": self.user_agent, "Accept-Encoding": "gzip, deflate"}
        last_problem = ""
        for attempt in range(self.max_retries + 1):
            self._pace()
            try:
                resp = self.session.get(url, headers=headers, timeout=self.timeout)
            except requests.RequestException as e:
                last_problem = f"network error ({type(e).__name__})"
                self._sleep(self.backoff * 2 ** attempt)
                continue
            if resp.status_code == 200:
                raw = resp.content
                data = self._parse(url, raw)
                retrieved_at, sha = _utcnow(), hashlib.sha256(raw).hexdigest()
                self._write_cache(url, raw, retrieved_at, sha)
                return FetchResult(url, data, retrieved_at, sha, False)
            if resp.status_code == 403:
                raise SecAccessDenied(
                    "The SEC refused the request (HTTP 403). Check that SEC_USER_AGENT contains a real name and "
                    "contact email. If it does, your network may be temporarily blocked; wait and retry later.")
            if resp.status_code == 404:
                raise SecDataError(f"The SEC has no document at {url} (HTTP 404).")
            if resp.status_code == 429:
                last_problem = "rate limited (HTTP 429)"
                retry_after = resp.headers.get("Retry-After", "")
                delay = float(retry_after) if retry_after.isdigit() else self.backoff * 2 ** attempt
                self._sleep(min(delay, 60.0))
                continue
            if resp.status_code >= 500:
                last_problem = f"SEC server error (HTTP {resp.status_code})"
                self._sleep(self.backoff * 2 ** attempt)
                continue
            raise SecDataError(f"Unexpected HTTP {resp.status_code} from the SEC for {url}.")
        if "429" in last_problem:
            raise SecRateLimited(f"The SEC is rate-limiting requests; gave up after {self.max_retries + 1} attempts. "
                                 "Wait a minute and retry (cached data is still available).")
        raise SecUnavailable(f"Could not reach the SEC after {self.max_retries + 1} attempts: {last_problem}.")
