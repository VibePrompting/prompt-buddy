"""The AI providers behind analyzer._ask_full: Anthropic (Claude) and OpenAI or any
OpenAI-compatible endpoint (OpenRouter, Ollama, Groq …) through its base URL.

Routing is by model id: "claude-…" goes to Anthropic, everything else to the OpenAI-compatible
provider (the models are per-task settings, see config.PRESETS). Both return
(text, stop_reason) with the stop reason normalised to "end_turn" | "max_tokens", log the call
in the cost log with Anthropic-style token fields, and raise AnalysisError with the same
messages. The OpenAI side uses only urllib (no extra package), like jev_client.py.

API keys never leave this module in a message: provider error texts pass through redact().
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from types import SimpleNamespace

import config
import usage
from i18n import t as tr

OPENAI_TIMEOUT_S = 45.0
RETRY_PAUSE_S = 0.5
_RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}
_MSG_MAX = 200

# reasoning_effort per OpenAI model (prefix match, so dated ids work too). When the caller gives
# no effort, the model's fast default from this table is sent (Luna's own default is "medium",
# too slow while typing). "none" goes only to the models known to accept it; the GPT-6.2 models
# reject it (OpenAI latest-model guide, 2026-11-18: "use low instead"), so it becomes "low".
OPENAI_DEFAULT_EFFORT = {"gpt-6-luna": "none"}
OPENAI_ACCEPTS_NONE = ("gpt-6-luna",)

_SK = re.compile(r"sk-[A-Za-z0-9_\-*.]{4,}")


class AnalysisError(Exception):
    """An error the panel shows to the user. fatal: no key, bad key, rate limit or no network,
    so a batch of calls (e.g. the skill keywords) should stop instead of trying the next item."""

    def __init__(self, msg: str = "", fatal: bool = False) -> None:
        super().__init__(msg)
        self.fatal = fatal


def for_model(model: str) -> str:
    """'anthropic' for Claude models, 'openai' for every other model id."""
    return "anthropic" if model.startswith("claude-") else "openai"


def redact(text: str, key: str | None = None) -> str:
    """The text without the API key and without anything that looks like an sk-… key."""
    if key:
        text = text.replace(key, "sk-…")
    return _SK.sub("sk-…", text)


def _prefixed(table, model: str):
    for k in table:
        if model == k or model.startswith(k + "-"):
            return table[k] if isinstance(table, dict) else True
    return None


def openai_effort(model: str, effort: str | None) -> str | None:
    """The reasoning_effort to send, or None to leave the field out."""
    if effort is None:
        return _prefixed(OPENAI_DEFAULT_EFFORT, model)
    if effort == "none" and not _prefixed(OPENAI_ACCEPTS_NONE, model) and model.startswith("gpt-"):
        return "low"
    return effort


# -- Anthropic -------------------------------------------------------------------
def ask_anthropic(client_factory, model: str, system: str, user: str, max_tokens: int,
                  schema: dict | None, effort: str | None, timeout: float | None, kind: str,
                  cached_prefix: str) -> tuple[str, str]:
    """The Anthropic call (unchanged from analyzer._ask_full before 2026-11-18)."""
    output_config: dict = {}
    if schema:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    if effort and not model.startswith("claude-haiku-4"):   # Haiku 4.5 does not accept effort
        output_config["effort"] = effort
    kwargs = {"output_config": output_config} if output_config else {}
    content = user if not cached_prefix else [
        {"type": "text", "text": cached_prefix, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": user}]
    try:
        import anthropic
        client = client_factory() if timeout is None else client_factory().with_options(timeout=timeout)
        t0 = time.time()
        msg = client.messages.create(
            model=model, max_tokens=max_tokens, system=system,
            messages=[{"role": "user", "content": content}], **kwargs)
        usage.record(kind, model, getattr(msg, "usage", None), int((time.time() - t0) * 1000),
                     msg.stop_reason or "")
    except AnalysisError:
        raise
    except anthropic.AuthenticationError as exc:
        raise AnalysisError(tr("e_bad_key"), fatal=True) from exc
    except anthropic.RateLimitError as exc:
        raise AnalysisError(tr("e_rate"), fatal=True) from exc
    except anthropic.APIConnectionError as exc:
        raise AnalysisError(tr("e_conn"), fatal=True) from exc
    except anthropic.APIStatusError as exc:
        raise AnalysisError(tr("e_status", code=exc.status_code, msg=exc.message)) from exc
    if msg.stop_reason == "refusal":
        raise AnalysisError(tr("e_refusal"))
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
    return text, msg.stop_reason or ""


# -- OpenAI and compatible ----------------------------------------------------------
def _is_openai(base_url: str) -> bool:
    return config.is_openai_host(base_url)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are not followed: urllib would copy the Authorization header to the new host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _error_message(raw: bytes) -> str:
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
        msg = (data.get("error") or {}).get("message") if isinstance(data, dict) else None
        if isinstance(msg, str) and msg:
            return msg
    except ValueError:
        pass
    return raw.decode("utf-8", "replace").strip()


def _post(url: str, body: dict, key: str | None, timeout: float) -> dict:
    """One POST with a single retry on transient errors. AnalysisError on every failure."""
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for attempt in (1, 2):
        req = urllib.request.Request(url, data=data, method="POST", headers=headers)
        try:
            with _opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in _RETRY_STATUS and attempt == 1:
                time.sleep(RETRY_PAUSE_S)
                continue
            if exc.code in (401, 403):
                raise AnalysisError(tr("e_bad_key"), fatal=True) from None
            if exc.code == 429:
                raise AnalysisError(tr("e_rate"), fatal=True) from None
            msg = redact(_error_message(exc.read() or b""), key)[:_MSG_MAX]
            raise AnalysisError(tr("e_status", code=exc.code, msg=msg)) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt == 1:
                time.sleep(RETRY_PAUSE_S)
                continue
            raise AnalysisError(tr("e_conn"), fatal=True) from exc
        try:
            out = json.loads(raw.decode("utf-8"))
        except ValueError as exc:
            raise AnalysisError(tr("e_parse")) from exc
        if not isinstance(out, dict):
            raise AnalysisError(tr("e_parse"))
        return out
    raise AnalysisError(tr("e_conn"), fatal=True)      # not reached


def _openai_usage(u) -> SimpleNamespace:
    """OpenAI usage → Anthropic-style fields for the cost log (cached input is a cache read)."""
    u = u if isinstance(u, dict) else {}
    prompt = u.get("prompt_tokens") if isinstance(u.get("prompt_tokens"), int) else 0
    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
    cached = cached if isinstance(cached, int) else 0
    out = u.get("completion_tokens") if isinstance(u.get("completion_tokens"), int) else 0
    return SimpleNamespace(input_tokens=max(0, prompt - cached), output_tokens=out,
                           cache_creation_input_tokens=0, cache_read_input_tokens=cached)


def ask_openai(model: str, system: str, user: str, max_tokens: int, schema: dict | None,
               effort: str | None, timeout: float | None, kind: str, cached_prefix: str,
               key: str | None = None, base_url: str | None = None) -> tuple[str, str]:
    """Chat Completions call. key / base_url: given explicitly (connection test) or from the
    settings. A key is required for OpenAI's own endpoint; a compatible endpoint may run without."""
    cfg = config.load()
    base_url = (base_url or cfg.get("openai_base_url") or config.DEFAULTS["openai_base_url"]).rstrip("/")
    key = key if key is not None else config.get_api_key("openai", base_url)
    if not key and _is_openai(base_url):
        raise AnalysisError(tr("e_no_key"), fatal=True)
    body: dict = {"model": model, "max_completion_tokens": max_tokens, "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": f"{cached_prefix}\n\n{user}" if cached_prefix else user}]}
    if schema:
        body["response_format"] = {"type": "json_schema",
                                   "json_schema": {"name": "result", "schema": schema, "strict": True}}
    eff = openai_effort(model, effort)
    if eff:
        body["reasoning_effort"] = eff
    t0 = time.time()
    data = _post(base_url + "/chat/completions", body, key, timeout or OPENAI_TIMEOUT_S)
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise AnalysisError(tr("e_parse"))
    finish = choices[0].get("finish_reason") or ""
    message = choices[0].get("message") or {}
    stop = {"length": "max_tokens", "content_filter": "refusal"}.get(finish, "end_turn")
    usage.record(kind, model, _openai_usage(data.get("usage")), int((time.time() - t0) * 1000), stop)
    if stop == "refusal" or message.get("refusal"):
        raise AnalysisError(tr("e_refusal"))
    content = message.get("content")
    return (content if isinstance(content, str) else "").strip(), stop


# -- connection test (Settings) ----------------------------------------------------
def ping(provider: str, cfg: dict, key: str | None = None, base_url: str | None = None) -> tuple[bool, str]:
    """One tiny call with the scoring model shown in Settings. key / base_url: the typed values,
    tried without saving them. -> (ok, message for the user)."""
    model = cfg.get("analyze_model") or config.PRESETS[provider]["analyze_model"]
    t0 = time.time()
    try:
        if provider == "anthropic":
            key = key or config.get_api_key("anthropic")
            if not key:
                raise AnalysisError(tr("e_no_key"), fatal=True)
            import anthropic
            client = anthropic.Anthropic(api_key=key, timeout=15.0, max_retries=0)
            ask_anthropic(lambda: client, model, "Reply with OK.", "OK?", 16, None, None, None,
                          "test", "")
        else:
            ask_openai(model, "Reply with OK.", "OK?", 16, None, None, 15.0, "test", "",
                       key=key, base_url=base_url)
    except AnalysisError as exc:
        return False, redact(str(exc), key)
    except Exception as exc:          # noqa: BLE001 - a test button must never crash the dialog
        return False, redact(tr("s_failed", err=exc), key)
    return True, tr("s_llm_ok", model=model, ms=f"{(time.time() - t0) * 1000:.0f}")
