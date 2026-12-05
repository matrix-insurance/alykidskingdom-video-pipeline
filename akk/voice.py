"""Commentary voice. Default: edge-tts (free, no quota) cheerful voice. Optional: Gemini TTS (TTS_ENGINE=gemini),
which falls back to edge-tts on any error."""
import asyncio
import base64
import os
import subprocess
import time

import requests

from . import config

TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-lite-tts"]
BASE = "https://generativelanguage.googleapis.com/v1beta"
NOTES = ("Style: a cheerful, warm kids' YouTube gaming narrator, big smile in the voice, playful and excited but "
         "clear and friendly, never shouting, never scary. Read ONLY this line, word for word:\n")


def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "default=nw=1:nk=1", str(path)]))


def _edge(text, out_wav):
    import edge_tts
    mp3 = out_wav.with_suffix(".mp3")
    last = None
    for attempt in range(5):
        try:
            asyncio.run(edge_tts.Communicate(text, config.VOICE, rate=config.VOICE_RATE,
                                             pitch=config.VOICE_PITCH).save(str(mp3)))
            if duration(mp3) > 0.5:
                break
        except Exception as e:
            last = e
            print("  edge-tts retry", attempt, str(e)[:120])
            time.sleep(3 + attempt * 4)
    else:
        raise RuntimeError(f"edge-tts failed: {last}")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", "48000", "-ac", "2", str(out_wav)], check=True)


def _gemini(text, out_wav):
    from .gemini import gemini_keys
    keys = gemini_keys()
    body = {"contents": [{"parts": [{"text": NOTES + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": config.GEMINI_VOICE}}}}}
    for key in keys:
        for model in TTS_MODELS:
            r = requests.post(f"{BASE}/models/{model}:generateContent", json=body, timeout=200,
                              headers={"x-goog-api-key": key, "Content-Type": "application/json"})
            if r.status_code != 200:
                continue
            try:
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
            except (KeyError, IndexError):
                continue
            mt = part.get("mimeType", "")
            rate = int(mt.split("rate=")[1].split(";")[0]) if "rate=" in mt else 24000
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "-",
                            "-ar", "48000", "-ac", "2", str(out_wav)], input=base64.b64decode(part["data"]), check=True)
            wps = len(text.split()) / max(0.1, duration(out_wav))
            if 1.4 <= wps <= 4.5:  # the model read the line, not the notes
                return
    raise RuntimeError("gemini tts unavailable")


def _silent(text, out_wav):
    """DRYRUN only: silence of a natural length, so renders can be tested offline."""
    secs = max(1.0, len(text.split()) / 2.6)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=520:sample_rate=48000",
                    "-af", "volume=0.05", "-t", f"{secs:.2f}", "-ac", "2", str(out_wav)], check=True)


def speak(text, out_wav):
    """Writes out_wav, returns its duration in seconds."""
    if out_wav.exists() and duration(out_wav) > 0.3:
        return duration(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    engine = os.environ.get("TTS_ENGINE", "edge")
    if engine == "silent":
        _silent(text, out_wav)
    elif engine == "gemini":
        try:
            _gemini(text, out_wav)
        except Exception as e:
            print("  gemini voice failed, using edge-tts:", str(e)[:120])
            _edge(text, out_wav)
    else:
        _edge(text, out_wav)
    return duration(out_wav)
