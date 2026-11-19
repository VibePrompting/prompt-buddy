"""The AI providers (providers.py): Anthropic unchanged, OpenAI / OpenAI-compatible via HTTP.

Uses a local fake OpenAI server (no real key or network, free), a fake Anthropic client, a fake
keyring and temporary settings and cost-log folders.

Run:
    python tests/test_providers.py

Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import types
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_providers_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

# fake keyring: a dict instead of Windows Credential Manager
KEYS: dict[tuple[str, str], str] = {}
_kr = types.ModuleType("keyring")
_kr.get_password = lambda service, user: KEYS.get((service, user))
_kr.set_password = lambda service, user, pw: KEYS.__setitem__((service, user), pw)


def _del(service, user):
    KEYS.pop((service, user), None)


_kr.delete_password = _del
sys.modules["keyring"] = _kr
for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(var, None)

import analyzer  # noqa: E402
import i18n  # noqa: E402
import usage  # noqa: E402

usage.USAGE_DIR = TMP / "cfg" / "usage"
i18n.set_language("en")

FAILS: list[str] = []
SEEN: list[dict] = []
MODE = {"script": []}          # list of (status, body) answered in order; the last one repeats

KEY = "sk-test-0123456789abcdef"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def chat_reply(content: str, finish: str = "stop", refusal=None, prompt=100, cached=0, completion=10) -> dict:
    return {"id": "x", "object": "chat.completion",
            "choices": [{"index": 0, "finish_reason": finish,
                         "message": {"role": "assistant", "content": content, "refusal": refusal}}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion,
                      "prompt_tokens_details": {"cached_tokens": cached}}}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        SEEN.append({"path": self.path, "auth": self.headers.get("Authorization"),
                     "body": json.loads(raw)})
        script = MODE["script"]
        status, body = script.pop(0) if len(script) > 1 else script[0]
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        try:
            self.send_response(status)
            if status in (301, 302, 307, 308) and MODE.get("redirect"):
                self.send_header("Location", MODE["redirect"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass


def serve(*script):
    MODE["script"] = list(script)
    SEEN.clear()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def raises(fn) -> Exception | None:
    try:
        fn()
    except Exception as exc:     # noqa: BLE001 - the test inspects any exception
        return exc
    return None


def main() -> int:
    import providers

    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{srv.server_address[1]}/v1"
    openai_cfg = {**config.DEFAULTS, **config.PRESETS["openai"], "llm_provider": "openai",
                  "openai_base_url": base_url, "mode": "api", "score_provider": "haiku"}
    config.save(openai_cfg)

    # -- config -------------------------------------------------------------
    print("Settings and keys")
    old = config.CFG_PATH.read_text(encoding="utf-8")
    config.CFG_PATH.write_text(json.dumps({"analyze_model": "claude-haiku-4-5"}), encoding="utf-8")
    c = config.load()
    check("an old config stays on Claude", c["llm_provider"] == "anthropic"
          and c["rewrite_model"] == "claude-sonnet-5-5" and c["keywords_model"] == "claude-haiku-5-5", str(c))
    config.CFG_PATH.write_text(old, encoding="utf-8")
    check("OpenAI preset: rewrite on gpt-6.2-sol", config.PRESETS["openai"]["rewrite_model"] == "gpt-6.2-sol")
    check("six task model keys", set(config.MODEL_KEYS) == {"analyze_model", "questions_model", "rewrite_model",
                                                             "complete_model", "keywords_model", "suggest_model"})
    config.set_api_key(KEY, "openai")
    check("OpenAI key in its own keyring account", KEYS.get(("PromptBuddy", "openai")) == KEY
          and config.get_api_key("openai") == KEY and config.get_api_key() is None)
    config.set_api_key("", "openai")
    os.environ["OPENAI_API_KEY"] = "sk-env"
    check("env fallback OPENAI_API_KEY", config.get_api_key("openai") == "sk-env")
    os.environ.pop("OPENAI_API_KEY")
    check("no key in config.json", KEY not in config.CFG_PATH.read_text(encoding="utf-8"))

    print("Routing by model id")
    check("claude-* → anthropic", providers.for_model("claude-haiku-4-5") == "anthropic")
    check("gpt-* → openai", providers.for_model("gpt-6-luna") == "openai")
    check("other (compatible endpoint) → openai", providers.for_model("llama3") == "openai")

    # -- OpenAI request -----------------------------------------------------------
    print("OpenAI request")
    config.set_api_key(KEY, "openai", base_url)
    serve((200, chat_reply('{"a": 1}')))
    schema = {"type": "object", "additionalProperties": False, "required": ["a"],
              "properties": {"a": {"type": "integer"}}}
    text, stop = analyzer._ask_full("gpt-6-luna", "SYS", "USER", 300, schema, None, kind="score",
                                    cached_prefix="FIXED")
    req = SEEN[-1]
    body = req["body"]
    check("endpoint and Bearer key", req["path"] == "/v1/chat/completions" and req["auth"] == f"Bearer {KEY}",
          str(req["path"]))
    check("model and messages", body["model"] == "gpt-6-luna" and body["messages"] == [
        {"role": "system", "content": "SYS"}, {"role": "user", "content": "FIXED\n\nUSER"}], str(body["messages"]))
    check("max_completion_tokens", body.get("max_completion_tokens") == 300 and "max_tokens" not in body)
    rf = body.get("response_format", {})
    check("strict JSON schema", rf.get("type") == "json_schema" and rf["json_schema"]["strict"] is True
          and rf["json_schema"]["schema"] == schema, str(rf))
    check("text and stop", text == '{"a": 1}' and stop == "end_turn", f"{text!r} {stop!r}")

    print("Thinking effort per model")

    def effort_of(model, effort):
        serve((200, chat_reply("ok")))
        analyzer._ask_full(model, "S", "U", 50, None, effort)
        return SEEN[-1]["body"].get("reasoning_effort", "<absent>")

    check("luna, none given → none (fast)", effort_of("gpt-6-luna", None) == "none")
    check("luna, low → low", effort_of("gpt-6-luna", "low") == "low")
    check("sol, none given → absent", effort_of("gpt-6.2-sol", None) == "<absent>")
    check("sol, none → low (rejected by the API)", effort_of("gpt-6.2-sol", "none") == "low")
    check("unknown model, none given → absent", effort_of("llama3", None) == "<absent>")
    check("unknown model, medium → medium", effort_of("llama3", "medium") == "medium")

    print("Stop reason and usage")
    serve((200, chat_reply("half", finish="length")))
    check("length → max_tokens", analyzer._ask_full("gpt-6-luna", "S", "U", 5)[1] == "max_tokens")
    serve((200, chat_reply("", finish="content_filter")))
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    check("content_filter → refusal error", isinstance(exc, analyzer.AnalysisError)
          and str(exc) == i18n.t("e_refusal"), str(exc))
    serve((200, chat_reply(None, refusal="I can't help with that.")))
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    check("refusal field → refusal error", str(exc) == i18n.t("e_refusal"), str(exc))
    for f in usage.USAGE_DIR.glob("*.jsonl"):
        f.unlink()
    serve((200, chat_reply("ok", prompt=100, cached=40, completion=10)))
    analyzer._ask_full("gpt-6-luna", "S", "U", 5, kind="questions")
    row = usage.read_all()[-1]
    want = (60 * 0.10 + 40 * 0.10 * 0.10 + 10 * 0.50) / 1_000_000
    check("tokens: cached counted as cache read", (row["in"], row["cache_read"], row["out"]) == (60, 40, 10), str(row))
    check("cost from the OpenAI price", abs((row["cost_usd"] or 0) - round(want, 6)) < 1e-9, str(row["cost_usd"]))
    check("sol and astra are priced", usage.price_of("gpt-6.2-sol") == (2.0, 10.0)
          and usage.price_of("gpt-6.2-astra") == (8.0, 40.0) and usage.price_of("gpt-6.1-terra") == (1.0, 5.0))

    print("Errors")
    config.set_api_key("", "openai")
    config.set_api_key("", "openai", base_url)
    no_key_cfg = {**openai_cfg, "openai_base_url": "https://api.openai.com/v1"}
    config.save(no_key_cfg)
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    check("no key → e_no_key, fatal", str(exc) == i18n.t("e_no_key") and getattr(exc, "fatal", False), str(exc))
    config.save(openai_cfg)
    serve((200, chat_reply("ok")))
    analyzer._ask_full("gpt-6-luna", "S", "U", 5)
    check("compatible endpoint without a key: no Authorization header", SEEN[-1]["auth"] is None,
          str(SEEN[-1]["auth"]))
    config.set_api_key(KEY, "openai", base_url)
    serve((401, {"error": {"message": f"Incorrect API key provided: sk-te***ef. ({KEY})", "type": "invalid_request_error"}}))
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    check("401 → e_bad_key, fatal", str(exc) == i18n.t("e_bad_key") and exc.fatal, str(exc))
    serve((429, {"error": {"message": "Rate limit reached"}}))
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    check("429 → e_rate, fatal, retried once", str(exc) == i18n.t("e_rate") and exc.fatal and len(SEEN) == 2,
          f"{exc} / {len(SEEN)} requests")
    serve((500, {"error": {"message": "server"}}), (200, chat_reply("recovered")))
    check("500 then 200: the retry succeeds", analyzer._ask_full("gpt-6-luna", "S", "U", 5)[0] == "recovered")
    serve((400, {"error": {"message": f"bad model, key {KEY}"}}))
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    msg = str(exc)
    check("400 → e_status with code and the provider's message, not fatal",
          "400" in msg and "bad model" in msg and not exc.fatal, msg)
    check("the key is redacted from the provider's message", KEY not in msg and "sk-te" not in msg, msg)
    serve((200, b"not json"))
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    check("unparsable body → e_parse", str(exc) == i18n.t("e_parse"), str(exc))
    config.save({**openai_cfg, "openai_base_url": f"http://127.0.0.1:{free_port()}/v1"})
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5, timeout=2.0))
    check("no connection → e_conn, fatal", str(exc) == i18n.t("e_conn") and exc.fatal, str(exc))
    config.save(openai_cfg)
    check("redact: the key and sk- tokens", providers.redact(f"x {KEY} y sk-abc123456789 z", KEY)
          == "x sk-… y sk-… z", providers.redact(f"x {KEY} y sk-abc123456789 z", KEY))
    log_text = "".join(p.read_text(encoding="utf-8") for p in usage.USAGE_DIR.glob("*.jsonl"))
    check("the key never reaches the cost log", KEY not in log_text)

    print("Review fixes: the key stays with its host, no redirects, atomic save")
    KEYS.clear()
    config.set_api_key("sk-openai-only-key-1234", "openai")
    check("the OpenAI key is not offered to another host",
          config.get_api_key("openai", "https://openrouter.ai/api/v1") is None
          and config.get_api_key("openai", "https://api.openai.com/v1") == "sk-openai-only-key-1234")
    config.set_api_key("sk-or-key-5678", "openai", "https://openrouter.ai/api/v1")
    check("a compatible host has its own key slot",
          config.get_api_key("openai", "https://openrouter.ai/api/v1") == "sk-or-key-5678"
          and config.get_api_key("openai") == "sk-openai-only-key-1234")
    serve((200, chat_reply("ok")))
    analyzer._ask_full("gpt-6-luna", "S", "U", 5)          # base URL: the local fake server (another host)
    check("a call to another host does not carry the OpenAI key", SEEN[-1]["auth"] is None, str(SEEN[-1]["auth"]))
    check("openai.com check is exact", providers._is_openai("https://api.openai.com/v1")
          and not providers._is_openai("https://notopenai.com/v1"))
    config.set_api_key(KEY, "openai", base_url)
    serve((302, b""))
    MODE["redirect"] = base_url.replace("/v1", "/leak")
    exc = raises(lambda: analyzer._ask_full("gpt-6-luna", "S", "U", 5))
    MODE.pop("redirect")
    check("a redirect is not followed (the key does not travel on)",
          isinstance(exc, analyzer.AnalysisError) and all(s["path"] != "/leak" for s in SEEN),
          f"{exc} / {[s['path'] for s in SEEN]}")
    replaced = []
    orig_replace = os.replace
    os.replace = lambda a, b: (replaced.append((str(a), str(b))), orig_replace(a, b))[1]
    try:
        config.save(openai_cfg)
    finally:
        os.replace = orig_replace
    check("config.save replaces the file in one step (no half-written file for a reader)",
          replaced and replaced[-1][1] == str(config.CFG_PATH)
          and json.loads(config.CFG_PATH.read_text(encoding="utf-8"))["openai_base_url"] == base_url, str(replaced))
    config.set_api_key(KEY, "openai", base_url)

    print("End to end with OpenAI models")
    q_json = json.dumps({"questions": [{"id": "q1", "question": "Who is it for?", "options": ["team", "boss"],
                                        "multi": False, "why": "audience"}], "filled": [], "covered": []})
    serve((200, chat_reply(q_json)))
    q = analyzer.questions("Write a short summary of the release notes", [], openai_cfg)
    check("questions with gpt-6-luna", SEEN[-1]["body"]["model"] == "gpt-6-luna"
          and [x["question"] for x in q["questions"]] == ["Who is it for?"], str(q)[:200])
    fix_json = json.dumps({"edits": [{"op": "replace", "find": "summery", "replace": "summary",
                                      "category": "helyesiras", "reason": "typo"}]})
    serve((200, chat_reply(fix_json)))
    edits = analyzer.autofix("Write a short summery of the release notes", 2, openai_cfg)
    check("autofix with gpt-6.2-sol", SEEN[-1]["body"]["model"] == "gpt-6.2-sol"
          and [e["replace"] for e in edits] == ["summary"], str(edits))

    print("Anthropic unchanged")
    captured: list[dict] = []

    class FakeClient:
        messages = None

        def __init__(self):
            self.messages = self

        def with_options(self, **_kw):
            return self

        def create(self, **kw):
            captured.append(kw)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text='{"edits": []}')], stop_reason="end_turn",
                                   usage=SimpleNamespace(input_tokens=1, output_tokens=1,
                                                         cache_creation_input_tokens=0, cache_read_input_tokens=0))

    orig = analyzer._client
    analyzer._client = FakeClient
    try:
        claude_cfg = {**config.DEFAULTS, "mode": "api"}
        analyzer.autofix("Write a short summery of the release notes", 2, claude_cfg)
    finally:
        analyzer._client = orig
    kw = captured[-1]
    check("same request fields", set(kw) == {"model", "max_tokens", "system", "messages", "output_config"}, str(set(kw)))
    content = kw["messages"][0]["content"]
    check("cache marker on the fixed part", isinstance(content, list)
          and content[0].get("cache_control") == {"type": "ephemeral"}, str(content)[:120])
    check("effort and schema as before", kw["output_config"].get("effort") == "low"
          and kw["output_config"]["format"]["type"] == "json_schema")
    check("no HTTP request for Claude", all(s["body"]["model"] != "claude-sonnet-5-5" for s in SEEN))

    print("Skill keywords stop on a fatal error")
    import tools_catalog
    import vault
    from tools_catalog import Tool
    vp = TMP / "vault"
    vault.ensure(str(vp))
    tools = [Tool(f"t{i}", "skill", f"t{i}", "does a thing", tools_catalog.CODE) for i in range(3)]
    orig_cached = tools_catalog.cached
    tools_catalog.cached = lambda home=None: tools
    try:
        serve((401, {"error": {"message": "bad"}}))
        n = analyzer.fill_tool_keywords({**openai_cfg, "vault_path": str(vp), "recommend_auto_keywords": True})
    finally:
        tools_catalog.cached = orig_cached
    check("one request, then stop", n == 0 and len(SEEN) == 1
          and SEEN[0]["body"]["model"] == "gpt-6-luna", f"n={n}, {len(SEEN)} requests")

    srv.shutdown()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
