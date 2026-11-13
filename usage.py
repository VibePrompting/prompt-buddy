"""API-használat és becsült költség hívástípusonként.

Egy sor = egy sikeres Anthropic API-hívás: idő (UTC), hívástípus, modell, tokenek, becsült
költség (USD), válaszidő. Promptszöveget NEM tartalmaz. Csak hozzáfűz; a hibás sort kihagyja.
Hely: %APPDATA%\\PromptBuddy\\usage\\ÉÉÉÉ-HH.jsonl (a hónap is UTC szerint).

Összesítés parancssorból:  python usage.py [napok]   (alapból az utolsó 30 nap)
"""

from __future__ import annotations

import json
import sys
import threading
import time
from collections import defaultdict

import config

USAGE_DIR = config.CFG_DIR / "usage"

# USD / millió token (bemenet, kimenet). Listaárak a Claude API skill 2026-10-06-i táblázata
# szerint; árváltozáskor itt kell frissíteni. Ismeretlen modellnél a költség None (a tokenek
# akkor is naplózódnak).
PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.0, 5.0),
}
CACHE_WRITE = 1.25      # a gyorsítótárba írt bemenet a bemeneti ár ennyiszerese
CACHE_READ = 0.10       # a gyorsítótárból olvasott bemenet a bemeneti ár ennyiszerese
# ahol ettől eltér (Claude API skill, 2026-11-03): az Opus 5.5 és a Sonnet 5.5 olcsóbban olvas
CACHE_READ_BY_MODEL = {
    "claude-opus-5-5": 0.05,
    "claude-sonnet-5-5": 0.05,
}

KINDS = ("score", "questions", "autofix", "rewrite", "complete", "answer", "keywords")

_lock = threading.Lock()


def _lookup(table: dict, model: str):
    """A modellhez tartozó érték; a dátumos azonosítót (pl. claude-haiku-4-5-20251001) is felismeri."""
    for key, value in table.items():
        if model == key or model.startswith(key + "-"):
            return value
    return None


def price_of(model: str) -> tuple[float, float] | None:
    """A modell ára; a dátumos azonosítót (pl. claude-haiku-4-5-20251001) is felismeri."""
    return _lookup(PRICES, model)


def cost_usd(model: str, inp: int, out: int, cache_write: int = 0, cache_read: int = 0) -> float | None:
    price = price_of(model)
    if price is None:
        return None
    pin, pout = price
    read = _lookup(CACHE_READ_BY_MODEL, model) or CACHE_READ
    return (inp * pin + cache_write * pin * CACHE_WRITE + cache_read * pin * read
            + out * pout) / 1_000_000


def _int(v) -> int:
    return v if isinstance(v, int) else 0


def record(kind: str, model: str, usage, latency_ms: int, stop_reason: str = "") -> None:
    """Egy hívás naplózása. Soha nem dob kivételt: a napló hibája nem állíthatja meg a hívót."""
    try:
        inp = _int(getattr(usage, "input_tokens", 0))
        out = _int(getattr(usage, "output_tokens", 0))
        cw = _int(getattr(usage, "cache_creation_input_tokens", 0))
        cr = _int(getattr(usage, "cache_read_input_tokens", 0))
        cost = cost_usd(model, inp, out, cw, cr)
        row = {"t_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": kind,
               "model": model, "in": inp, "out": out, "cache_write": cw, "cache_read": cr,
               "cost_usd": None if cost is None else round(cost, 6), "ms": int(latency_ms),
               "stop": stop_reason}
        with _lock:
            USAGE_DIR.mkdir(parents=True, exist_ok=True)
            path = USAGE_DIR / f"{time.strftime('%Y-%m', time.gmtime())}.jsonl"
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def read_all() -> list[dict]:
    rows: list[dict] = []
    if not USAGE_DIR.exists():
        return rows
    for path in sorted(USAGE_DIR.glob("*.jsonl")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line in text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("kind"), str):
                rows.append(row)
    return rows


def summary(days: int | None = 30, now: float | None = None) -> dict:
    """-> {"kinds": {hívástípus: {...}}, "total": {...}, "days": days}.
    Típusonként: calls, in, out, cache_write, cache_read, cost_usd, unpriced (ár nélküli hívás),
    avg_ms, models (modell -> hívásszám)."""
    cutoff = None
    if days is not None:
        cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((now or time.time()) - days * 86400))
    kinds: dict[str, dict] = defaultdict(lambda: {"calls": 0, "in": 0, "out": 0, "cache_write": 0,
                                                  "cache_read": 0, "cost_usd": 0.0, "unpriced": 0,
                                                  "ms": 0, "models": defaultdict(int)})
    for r in read_all():
        if cutoff and str(r.get("t_utc", "")) < cutoff:
            continue
        k = kinds[r["kind"]]
        k["calls"] += 1
        for f in ("in", "out", "cache_write", "cache_read", "ms"):
            k[f] += _int(r.get(f))
        if isinstance(r.get("cost_usd"), (int, float)):
            k["cost_usd"] += r["cost_usd"]
        else:
            k["unpriced"] += 1
        k["models"][str(r.get("model", "?"))] += 1
    total = {"calls": 0, "in": 0, "out": 0, "cost_usd": 0.0, "unpriced": 0}
    out = {}
    for name, k in kinds.items():
        k["avg_ms"] = round(k.pop("ms") / k["calls"]) if k["calls"] else 0
        k["models"] = dict(k["models"])
        out[name] = k
        for f in total:
            total[f] += k[f]
    order = {n: i for i, n in enumerate(KINDS)}
    return {"kinds": dict(sorted(out.items(), key=lambda kv: (order.get(kv[0], 99), kv[0]))),
            "total": total, "days": days}


def format_summary(s: dict) -> str:
    """Szöveges táblázat a parancssorhoz (angolul, mint a többi fejlesztői kimenet)."""
    head = f"API usage, last {s['days']} days (UTC)" if s["days"] else "API usage, all time (UTC)"
    lines = [head, f"{'kind':<10} {'calls':>6} {'in tok':>9} {'out tok':>8} {'USD':>9} {'avg ms':>7}  models"]
    for name, k in s["kinds"].items():
        models = ", ".join(f"{m} ×{n}" for m, n in k["models"].items())
        usd = f"{k['cost_usd']:.4f}" + ("*" if k["unpriced"] else "")
        lines.append(f"{name:<10} {k['calls']:>6} {k['in']:>9} {k['out']:>8} {usd:>9} {k['avg_ms']:>7}  {models}")
    t = s["total"]
    lines.append(f"{'total':<10} {t['calls']:>6} {t['in']:>9} {t['out']:>8} {t['cost_usd']:>9.4f}")
    if t["unpriced"]:
        lines.append(f"* {t['unpriced']} call(s) with a model missing from usage.PRICES: not in the USD sum")
    return "\n".join(lines)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    print(format_summary(summary(n if n > 0 else None)))
