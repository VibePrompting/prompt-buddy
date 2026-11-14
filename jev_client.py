"""TypeSafe Jev (System One) client: a single HTTP call, no external package.

POST https://api.typesafe.ai/v1/systemone, `Authorization: Bearer <key>`.
Request: {"state": ..., "model": "jev-latest", "questions": {key: {type, instructions, criteria}}}
Response: {"model", "answers": {key: {...}}, "usage"} – Noul: `noul` (0–1); Choice: `choice`,
`probabilities`, `confidence`; Score: `score`, `probabilities`, `confidence`.
(Source: docs.typesafe.ai/api and /primitives, 2026-10-14.)

Protection: a timeout (4 s by default) and a circuit breaker: after repeated transient errors
(network, timeout, 429, 5xx) it does not retry for a minute, so Prompt Buddy does not wait
needlessly; the caller then switches to Haiku.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request

import config
from i18n import t

API_URL = os.environ.get("TYPESAFE_API_BASE", "https://api.typesafe.ai").rstrip("/") + "/v1/systemone"
TIMEOUT_S = 4.0
BREAKER_FAILS = 3
BREAKER_PAUSE_S = 60.0

_HTTP_MESSAGES = {401: "j_401", 422: "j_422", 429: "j_429", 529: "j_529"}   # i18n-kulcsok
_TRANSIENT = {408, 429, 500, 502, 503, 504, 529}

_lock = threading.Lock()
_fails = 0
_paused_until = 0.0


class JevError(Exception):
    pass


def _record(ok: bool, transient: bool = True) -> None:
    global _fails, _paused_until
    with _lock:
        if ok:
            _fails = 0
        elif transient:
            _fails += 1
            if _fails >= BREAKER_FAILS:
                _paused_until = time.time() + BREAKER_PAUSE_S
                _fails = 0


def paused() -> bool:
    with _lock:
        return time.time() < _paused_until


def reset_breaker() -> None:
    global _fails, _paused_until
    with _lock:
        _fails, _paused_until = 0, 0.0


def system_one(state, questions: dict, model: str = "jev-latest", timeout: float = TIMEOUT_S) -> dict:
    """The `answers` map of the response. JevError on every error (key, network, format)."""
    key = config.get_typesafe_key()
    if not key:
        raise JevError(t("j_no_key"))
    if paused():
        raise JevError(t("j_paused"))
    body = json.dumps({"state": state, "model": model, "questions": questions},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        API_URL, data=body, method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        _record(False, transient=exc.code in _TRANSIENT)
        msg = t(_HTTP_MESSAGES[exc.code]) if exc.code in _HTTP_MESSAGES else t("j_status", code=exc.code)
        raise JevError(msg) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        _record(False)
        raise JevError(t("j_conn")) from exc
    except ValueError as exc:
        _record(False)
        raise JevError(t("j_parse")) from exc
    answers = data.get("answers") if isinstance(data, dict) else None
    if not isinstance(answers, dict) or (questions and not answers):
        _record(False)
        raise JevError(t("j_incomplete"))
    _record(True)
    return answers


def ping(timeout: float = 6.0) -> tuple[bool, str]:
    """Key and connection test for Settings: one minimal Noul question."""
    import time as _t
    t0 = _t.time()
    try:
        ans = system_one("Write a short letter.", {"ok": {
            "type": "noul", "instructions": "Does the text ask for some written task?"}},
            timeout=timeout)
    except JevError as exc:
        return False, str(exc)
    p = (ans.get("ok") or {}).get("noul")
    return True, t("j_ok", ms=f"{(_t.time() - t0) * 1000:.0f}", p=p if p is not None else "?")
