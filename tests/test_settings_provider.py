"""Settings: the AI provider, its API key, the base URL and the model per task.

Run:
    python tests/test_settings_provider.py

No API calls: the dialog is built without a screen (offscreen) with temporary settings, a fake
keyring and a fake connection test. Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_settings_prov_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
KEYS: dict[tuple[str, str], str] = {}
_kr = types.ModuleType("keyring")
_kr.get_password = lambda s, u: KEYS.get((s, u))
_kr.set_password = lambda s, u, p: KEYS.__setitem__((s, u), p)
_kr.delete_password = lambda s, u: KEYS.pop((s, u), None)
sys.modules["keyring"] = _kr
for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(var, None)

from PySide6.QtWidgets import QApplication  # noqa: E402

import app  # noqa: E402
import i18n  # noqa: E402
import providers  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def models(dlg) -> dict:
    return {k: c.currentText() for k, c in dlg.models.items()}


def new_cfg(**kw) -> dict:
    return {**config.DEFAULTS, "vault_path": str(TMP / "vault"), **kw}


def main() -> int:
    QApplication.instance() or QApplication([])
    i18n.set_language("en")

    print("Default: Claude")
    dlg = app.SettingsDialog(new_cfg())
    check("Claude is chosen", dlg.llm.currentData() == "anthropic")
    check("the Claude models are shown", models(dlg) == config.PRESETS["anthropic"], str(models(dlg)))
    check("no base URL row for Claude", not dlg.base_url.isVisibleTo(dlg.page_widget("ai")))
    check("the key field asks for an Anthropic key", "sk-ant" in dlg.key.placeholderText(), dlg.key.placeholderText())

    print("Switching to OpenAI")
    dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
    check("the OpenAI presets fill the models", models(dlg) == config.PRESETS["openai"], str(models(dlg)))
    check("the base URL row shows", dlg.base_url.isVisibleTo(dlg.page_widget("ai")))
    check("the key field asks for an OpenAI key", "sk-ant" not in dlg.key.placeholderText()
          and "sk-" in dlg.key.placeholderText(), dlg.key.placeholderText())
    dlg.llm.setCurrentIndex(dlg.llm.findData("anthropic"))
    check("back to Claude: the Claude models again", models(dlg) == config.PRESETS["anthropic"])
    saved_openai = {**config.PRESETS["openai"], "rewrite_model": "gpt-6.2-astra"}
    dlg = app.SettingsDialog(new_cfg(provider_models={"openai": saved_openai}))
    dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
    check("saved OpenAI models win over the presets", models(dlg) == saved_openai, str(models(dlg)))

    print("Saving")
    cfg = new_cfg()
    dlg = app.SettingsDialog(cfg)
    dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
    dlg.base_url.setText("https://api.openai.com/v1")
    dlg._save()
    check("OpenAI without a key is refused", dlg.result() == 0 and cfg["llm_provider"] == "anthropic"
          and dlg.llm_status.text() == i18n.t("s_llm_needs_key"), dlg.llm_status.text())
    dlg.key.setText("sk-openai-secret-123456")
    dlg.models["complete_model"].setEditText("my-own-model")
    dlg._save()
    check("OpenAI with a typed key is saved", dlg.result() == 1 and cfg["llm_provider"] == "openai")
    check("the key went to the openai keyring account",
          KEYS.get(("PromptBuddy", "openai")) == "sk-openai-secret-123456" and ("PromptBuddy", "anthropic") not in KEYS)
    check("the task models are saved, free text kept",
          cfg["rewrite_model"] == "gpt-6.2-sol" and cfg["complete_model"] == "my-own-model"
          and cfg["provider_models"]["openai"]["complete_model"] == "my-own-model", str(cfg["provider_models"]))
    on_disk = config.CFG_PATH.read_text(encoding="utf-8")
    check("no key in config.json", "sk-openai-secret" not in on_disk)
    check("config.json has the provider", json.loads(on_disk)["llm_provider"] == "openai")

    KEYS.clear()
    cfg = new_cfg()
    dlg = app.SettingsDialog(cfg)
    dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
    dlg.base_url.setText("http://localhost:11434/v1")
    dlg.models["analyze_model"].setEditText("llama3")
    dlg._save()
    check("a local compatible endpoint needs no key", dlg.result() == 1
          and cfg["openai_base_url"] == "http://localhost:11434/v1" and cfg["analyze_model"] == "llama3")

    cfg = new_cfg()
    dlg = app.SettingsDialog(cfg)
    dlg._save()
    check("Claude without a key still saves (as before)", dlg.result() == 1 and cfg["llm_provider"] == "anthropic")
    cfg = new_cfg()
    dlg = app.SettingsDialog(cfg)
    dlg.provider.setCurrentIndex(dlg.provider.findData("jev"))
    dlg._save()
    check("Jev without a TypeSafe key is still refused",
          dlg.result() == 0 and dlg.jev_status.text() == i18n.t("s_jev_needs_key"), dlg.jev_status.text())

    print("Review fixes")
    KEYS.clear()
    cfg = new_cfg(rewrite_model="claude-opus-5-5")
    dlg = app.SettingsDialog(cfg)
    dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
    dlg.key.setText("sk-openai-key-000111")
    dlg._save()
    dlg = app.SettingsDialog(cfg)
    dlg.llm.setCurrentIndex(dlg.llm.findData("anthropic"))
    check("a custom Claude model survives switching to OpenAI and back",
          models(dlg)["rewrite_model"] == "claude-opus-5-5", str(models(dlg)))
    cfg = new_cfg(llm_provider="openai")
    dlg = app.SettingsDialog(cfg)
    dlg.base_url.setText("https://openrouter.ai/api/v1")
    dlg._show_provider()
    check("another host does not show the OpenAI key as set", dlg.key.placeholderText() != i18n.t("s_key_set"),
          dlg.key.placeholderText())
    dlg.key.setText("sk-or-key-222333")
    dlg._save()
    check("the key of another host goes to its own slot",
          config.get_api_key("openai", "https://openrouter.ai/api/v1") == "sk-or-key-222333"
          and config.get_api_key("openai") == "sk-openai-key-000111")
    seen_url = []
    orig_start = app.start_tool_keywords
    app.start_tool_keywords = lambda c: seen_url.append(config.load().get("openai_base_url"))
    try:
        cfg = new_cfg(llm_provider="openai", recommend_auto_keywords=False)
        dlg = app.SettingsDialog(cfg)
        dlg.base_url.setText("http://localhost:11434/v1")
        dlg.auto_keywords.setCurrentIndex(dlg.auto_keywords.findData(True))
        dlg._save()
    finally:
        app.start_tool_keywords = orig_start
    check("the keyword run starts after the settings are saved",
          seen_url == ["http://localhost:11434/v1"], str(seen_url))

    print("Connection test")
    KEYS.clear()
    calls = []

    def fake_ping(provider, cfg, key=None, base_url=None):
        calls.append((provider, key, base_url, cfg.get("analyze_model")))
        return (key == "sk-good"), ("ok" if key == "sk-good" else "Invalid API key")

    orig = providers.ping
    providers.ping = fake_ping
    try:
        cfg = new_cfg()
        dlg = app.SettingsDialog(cfg)
        dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
        dlg.key.setText("sk-bad")
        dlg._test_llm()
        check("a bad typed key: failure shown, nothing stored",
              "⚠" in dlg.llm_status.text() and not KEYS, dlg.llm_status.text())
        check("the test uses the typed key, the URL and the shown score model",
              calls[-1] == ("openai", "sk-bad", "https://api.openai.com/v1", "gpt-6-luna"), str(calls[-1]))
        dlg.key.setText("sk-good")
        dlg._test_llm()
        check("a good typed key: success shown, still not stored before Save",
              "✓" in dlg.llm_status.text() and not KEYS, dlg.llm_status.text())
    finally:
        providers.ping = orig

    print("Next-prompt suggestions")
    cfg = new_cfg()
    dlg = app.SettingsDialog(cfg)
    check("the switch is on by default", dlg.next_suggest.currentData() is True)
    dlg.next_suggest.setCurrentIndex(dlg.next_suggest.findData(False))
    dlg._save()
    check("switching it off is saved", cfg["next_suggest"] is False
          and json.loads(config.CFG_PATH.read_text(encoding="utf-8"))["next_suggest"] is False)
    dlg = app.SettingsDialog(new_cfg())
    check("its model row shows the Claude preset", "suggest_model" in dlg.models
          and dlg.models["suggest_model"].currentText() == "claude-haiku-5-5")
    dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
    check("and follows the OpenAI preset", dlg.models["suggest_model"].currentText() == "gpt-6-luna")

    print("Provider-neutral texts")
    check("mode text does not name Claude", "Claude" not in i18n.t("s_mode_api"), i18n.t("s_mode_api"))
    check("scoring default does not name Haiku", "Haiku" not in i18n.t("s_prov_haiku"), i18n.t("s_prov_haiku"))
    i18n.set_language("hu")
    check("Hungarian texts exist", i18n.t("s_llm") != "s_llm" and i18n.t("s_m_rewrite") != "s_m_rewrite")

    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
