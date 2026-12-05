"""Gemini API helper (free tier friendly): text + image prompts, model fallback, multiple keys.
Adapted from the Viral to Legend pipeline."""
import json
import re
import time

import requests

from . import config

BASE = "https://generativelanguage.googleapis.com/v1beta"
_MODELS = None


def gemini_keys():
    """GEMINI_API_KEY plus optional GEMINI_API_KEY_2/_3 (separate free projects = separate quotas)."""
    import os
    keys = [os.environ.get(n, "").strip() for n in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")]
    keys = [k for k in keys if k]
    if not keys:
        raise SystemExit("Missing secret/env: GEMINI_API_KEY")
    return keys


_key = {"i": 0}


def _headers():
    keys = gemini_keys()
    return {"x-goog-api-key": keys[_key["i"] % len(keys)], "Content-Type": "application/json"}


def _next_key():
    """Switch to the next key after a quota error; False when every key has been tried for this call."""
    if len(gemini_keys()) < 2:
        return False
    _key["i"] += 1
    print(f"  [gemini] quota hit, switching to key #{_key['i'] % len(gemini_keys()) + 1}")
    return True


def _candidate_models():
    """Newest Pro/Flash text models first; falls back automatically on quota errors."""
    global _MODELS
    if _MODELS:
        return _MODELS
    forced = config.env("GEMINI_MODEL", required=False)
    r = requests.get(f"{BASE}/models", headers=_headers(), params={"pageSize": 200}, timeout=60)
    r.raise_for_status()
    scored = []
    bad = ("lite", "image", "tts", "live", "audio", "embedding", "computer", "robotics", "native", "learnlm", "nano")
    for m in r.json().get("models", []):
        name = m["name"].split("/")[-1]
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        mm = re.match(r"gemini-(\d+(?:\.\d+)?)-(pro|flash)", name)
        if not mm or any(b in name for b in bad):
            continue
        version = float(mm.group(1))
        stable = 0 if ("preview" in name or "exp" in name) else 1
        tier = 1 if mm.group(2) == "pro" else 0
        scored.append(((version, tier, stable), name))
    scored.sort(reverse=True)
    names = [n for _, n in scored]
    _MODELS = ([forced] if forced else []) + [n for n in names if n != forced]
    if not _MODELS:
        raise SystemExit("No Gemini text model available for this key")
    print("Gemini models (in order):", _MODELS[:6])
    return _MODELS


def _call(model, body, quick):
    """One model, current key, with retries. Returns (text, sources) or (None, last_error, quota_hit)."""
    last = None
    for attempt in range(1 if quick else 3):
        try:
            r = requests.post(f"{BASE}/models/{model}:generateContent", headers=_headers(), json=body, timeout=480)
        except requests.RequestException as e:
            last = f"{model}: network/timeout {e}"
            print("  [gemini]", last[:200])
            time.sleep(10)
            continue
        if r.status_code == 200:
            data = r.json()
            cands = data.get("candidates") or []
            if not cands:
                return None, f"{model}: empty response {data}", False
            parts = cands[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            if not text:
                return None, f"{model}: no text ({cands[0].get('finishReason')})", False
            sources = []
            for ch in cands[0].get("groundingMetadata", {}).get("groundingChunks", []) or []:
                web = ch.get("web") or {}
                if web.get("title"):
                    sources.append(web["title"])
            print(f"  [gemini] {model} ok ({len(text)} chars)")
            return (text, sorted(set(sources))), None, False
        last = f"{model}: HTTP {r.status_code} {r.text[:600]}"
        if r.status_code == 429 and ("RESOURCE_EXHAUSTED" in r.text or "limit: 0" in r.text):
            return None, last, True  # quota for this key: try the next key, do not burn retries
        if r.status_code in (500, 503) and attempt < 2:
            time.sleep(30 * (attempt + 1))
            continue
        break
    return None, last, False


def generate(prompt, search=False, json_mode=False, temperature=0.8, quick=False, images=()):
    """images: list of (jpeg_bytes, label) shown to the model before the prompt text.
    Uses Gemini when GEMINI_API_KEY is set, otherwise OpenAI (OPENAI_API_KEY)."""
    import base64
    import os
    if not os.environ.get("GEMINI_API_KEY", "").strip() and os.environ.get("OPENAI_API_KEY", "").strip():
        return _openai(prompt, json_mode, temperature, images), None
    parts = []
    for data, label in images:
        parts.append({"text": label})
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(data).decode()}})
    parts.append({"text": prompt})
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 32768},
    }
    if search:
        body["tools"] = [{"google_search": {}}]
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    last = None
    models = _candidate_models()[:2] if quick else _candidate_models()
    for model in models:
        for _ in range(len(gemini_keys())):
            res, last, quota = _call(model, body, quick)
            if res:
                return res
            if not (quota and _next_key()):
                break
        print("  [gemini] fallback:", (last or "")[:300])
    raise RuntimeError(f"All Gemini models failed. Last error: {last}")


OPENAI_MODELS = ["gpt-5-mini", "gpt-4.1-mini", "gpt-4o-mini"]


def _openai(prompt, json_mode, temperature, images):
    """OpenAI fallback (paid per use, small cost with mini models). Model can be forced with OPENAI_MODEL."""
    import base64
    import os
    key = os.environ["OPENAI_API_KEY"].strip()
    content = []
    for data, label in images:
        content.append({"type": "text", "text": label})
        content.append({"type": "image_url", "image_url": {
            "url": "data:image/jpeg;base64," + base64.b64encode(data).decode(), "detail": "low"}})
    content.append({"type": "text", "text": prompt})
    forced = os.environ.get("OPENAI_MODEL", "").strip()
    last = None
    for model in ([forced] if forced else OPENAI_MODELS):
        body = {"model": model, "messages": [{"role": "user", "content": content}]}
        if not model.startswith("gpt-5"):
            body["temperature"] = temperature
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        for attempt in range(4):
            r = requests.post("https://api.openai.com/v1/chat/completions", json=body, timeout=300,
                              headers={"Authorization": f"Bearer {key}"})
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
            last = f"{model}: {r.status_code} {r.text[:300]}"
            if r.status_code in (429, 500, 502, 503) and "insufficient_quota" not in r.text:
                time.sleep(10 * (attempt + 1))
                continue
            break
        if "insufficient_quota" in (last or ""):
            raise RuntimeError("OpenAI account has no credit left (insufficient_quota). Add billing credit "
                               "or add a free GEMINI_API_KEY secret.")
        print("  [openai] fallback:", last)
    raise RuntimeError(f"OpenAI failed. Last error: {last}")


def parse_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start = text.find("{")
    end = text.rfind("}")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        print("  JSON needed repair:", str(e)[:80])
        from json_repair import repair_json
        fixed = repair_json(text[start:] if start >= 0 else text, return_objects=True)
        if not isinstance(fixed, dict) or not fixed:
            raise
        return fixed
