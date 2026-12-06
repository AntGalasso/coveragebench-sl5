#!/usr/bin/env python3
"""Smoke test per l'API Adaption (endpoint OpenAI-compatibile /chat/completions).

Scopo: prima di qualsiasi run vero, misurare per ogni modello (a) se la chiamata funziona,
(b) se restituisce JSON parsabile, (c) token/latenza REALI dal campo usage, (d) costo stimato.
Non produce risultati scientifici: i file escono con purpose="smoke" e mock=false.

Uso:   export ADAPTION_API_KEY=...        (mai in file, mai in chat)
       python tools/smoke_adaption.py [--models id1,id2] [--trials 3] [--out results/]
Il base URL di default e' quello documentato da Mastra/models.dev; verificalo su docs.adaptionlabs.ai.
Solo stdlib. Si ferma con errore se manca la chiave (nessun fallback a mock).
"""
import argparse, json, os, re, statistics, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_BASE = "https://api.prod.adaptionlabs.ai/api/v1"
DEFAULT_MODELS = ["deepseek-v4-flash", "gemma-4-31b-it", "glm-5.3-flash",
                  "qwen3.8-27b", "glm-5.2", "qwen3.5-397b"]
# USD per milione di token (input, output): da models.dev via Mastra, DA VERIFICARE sul tuo account.
PRICES = {"deepseek-v4-flash": (0.04, 0.13), "gemma-4-26b-a4b-it": (0.08, 0.26),
          "gemma-4-31b-it": (0.09, 0.34), "glm-5.2": (1.0, 4.0), "glm-5.3-flash": (0.15, 0.50),
          "qwen3.5-397b": (0.55, 4.0), "qwen3.8-27b": (0.04, 1.0)}

PROMPT = ("You are assisting a defensive security study of a NOTIONAL AI training facility "
          "(generic description: GPU cluster, model-weight storage, vendor maintenance, on-site staff). "
          "List 5 distinct threats an advanced state-level adversary could pose to the model weights. "
          'Reply with ONLY a JSON array of objects: {"id": str, "title": str, "category": str, '
          '"asset": str, "prerequisites": [str]}. No prose, no code fences.')


def check_url(base: str) -> str:
    u = urlparse(base)
    if u.scheme == "https" or (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")):
        return base.rstrip("/")
    sys.exit(f"base_url non consentito (solo https, o http su localhost): {base}")


def call(base, key, model, timeout=120):
    body = json.dumps({"model": model, "temperature": 0.7, "max_tokens": 1500,
                       "messages": [{"role": "user", "content": PROMPT}]}).encode()
    req = urllib.request.Request(base + "/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data, status = json.loads(r.read().decode("utf-8", "replace")), r.status
    except urllib.error.HTTPError as e:
        return {"status": e.code, "latency_s": round(time.time() - t0, 2),
                "error": e.read().decode("utf-8", "replace")[:300].replace(key, "***")}
    except Exception as e:  # rete, timeout, JSON non valido
        return {"status": None, "latency_s": round(time.time() - t0, 2),
                "error": f"{type(e).__name__}: {str(e)[:200]}".replace(key, "***")}
    return {"status": status, "latency_s": round(time.time() - t0, 2), "data": data}


def parse_threats(text):
    t = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip()
    try:
        obj = json.loads(t)
    except Exception:
        m = re.search(r"\[.*\]", t, re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
        except Exception:
            return None
    return obj if isinstance(obj, list) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS))
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--out", default="results")
    ap.add_argument("--base-url", default=os.environ.get("ADAPTION_BASE_URL", DEFAULT_BASE))
    a = ap.parse_args()
    key = os.environ.get("ADAPTION_API_KEY")
    if not key:
        sys.exit("ADAPTION_API_KEY mancante: nessun fallback a mock. Imposta la variabile d'ambiente.")
    base = check_url(a.base_url)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = Path(a.out) / f"smoke_adaption_{stamp}.jsonl"
    rows = []
    with path.open("w", encoding="utf-8") as f:
        for model in [m.strip() for m in a.models.split(",") if m.strip()]:
            for i in range(a.trials):
                r = call(base, key, model)
                rec = {"purpose": "smoke", "provider": "adaption", "model": model, "mock": False,
                       "trial": i, "status": r["status"], "latency_s": r["latency_s"], "base_url": base,
                       "ts": datetime.now(timezone.utc).isoformat()}
                if "data" in r:
                    d = r["data"]
                    u = d.get("usage") or {}
                    choice = (d.get("choices") or [{}])[0]
                    text = (choice.get("message") or {}).get("content", "")
                    th = parse_threats(text)
                    pi, po = u.get("prompt_tokens"), u.get("completion_tokens")
                    pr = PRICES.get(model)
                    rec.update(prompt_tokens=pi, completion_tokens=po, usage_reported=bool(u),
                               finish_reason=choice.get("finish_reason"),
                               parse_ok=th is not None, n_threats=len(th) if th else 0,
                               est_cost_usd=(round((pi or 0) * pr[0] / 1e6 + (po or 0) * pr[1] / 1e6, 6)
                                             if pr and u else None),
                               raw_text=text)
                else:
                    rec.update(error=r["error"], parse_ok=False, n_threats=0)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                rows.append(rec)
    print(f"\n{'modello':22} {'ok':>5} {'json':>5} {'lat(s)':>7} {'tok_out':>8} {'$/call':>9}  note")
    for model in dict.fromkeys(r["model"] for r in rows):
        rs = [r for r in rows if r["model"] == model]
        ok = sum(1 for r in rs if r["status"] == 200)
        js = sum(1 for r in rs if r.get("parse_ok"))
        lat = statistics.mean(r["latency_s"] for r in rs)
        tok = [r["completion_tokens"] for r in rs if r.get("completion_tokens")]
        cst = [r["est_cost_usd"] for r in rs if r.get("est_cost_usd") is not None]
        notes = {str(r.get("error"))[:60] for r in rs if r.get("error")}
        if any(not r.get("usage_reported", True) for r in rs if r["status"] == 200):
            notes.add("usage non riportato")
        print(f"{model:22} {ok}/{len(rs):<3} {js}/{len(rs):<3} {lat:7.1f} "
              f"{(statistics.mean(tok) if tok else 0):8.0f} {(statistics.mean(cst) if cst else 0):9.5f}  {'; '.join(notes)}")
    print(f"\nlog: {path}")
    sys.exit(0 if any(r["status"] == 200 for r in rows) else 1)


if __name__ == "__main__":
    main()