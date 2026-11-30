"""Runtime configuration read from environment variables (optionally loaded from a local .env file).

Secrets never live in code. The SEC User-Agent and Anthropic key are read here and nowhere else.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DEMO_DIR = DATA_DIR / "demo"
CACHE_DIR = DATA_DIR / "cache"

load_dotenv(ROOT / ".env", override=False)

DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-5"


def sec_user_agent() -> str | None:
    """Return the configured SEC User-Agent, or None if missing or still the placeholder.

    The SEC asks automated clients to declare a contact ("Name email@domain"). We refuse to guess one.
    """
    ua = os.getenv("SEC_USER_AGENT", "").strip()
    if not ua or "@" not in ua or "example.com" in ua.lower():
        return None
    return ua


def sec_cache_ttl_hours() -> float:
    try:
        return max(0.0, float(os.getenv("SEC_CACHE_TTL_HOURS", "24")))
    except ValueError:
        return 24.0


def anthropic_key_configured() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY", "").strip())


def anthropic_model() -> str:
    return os.getenv("ANTHROPIC_MODEL", "").strip() or DEFAULT_ANTHROPIC_MODEL
