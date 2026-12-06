"""Crayon Picture Book stories (Lemo-Opuscar crayon style) for Aly Kids Kingdom.

story (Gemini, limited to the kit) -> narration (edge-tts) -> timeline content.json -> crayon page rendered in
headless Chrome by the Lemo-Opuscar renderer -> music box lullaby + crayon foley + voice -> final mp4.
"""
import json
import os
import random
import subprocess
from pathlib import Path

import numpy as np

from . import config, marble, voice
from .asmr import _note_freq

ROOT = config.ROOT
PAGE_DIR = ROOT / "lemo" / "storybook"
LIB = Path(os.environ.get("LEMO_LIB", Path.home() / "lemo-opuscar"))
SR = 48000

CHARACTERS = ["bunny", "cat", "puppy", "bear", "duck"]
OBJECTS = ["sun", "moon", "star", "cloud", "tree", "flower", "house", "rainbow", "balloon", "apple", "boat", "cake",
           "butterfly", "mountain"]
SKY_ITEMS = {"sun", "moon", "star", "cloud", "rainbow", "balloon", "butterfly"}
ACTS = ["idle", "happy", "hop", "sad", "sleep", "fly"]

STORY_PROMPT = """Write a short, sweet picture-book story for children aged 3-7, in simple English.
Characters you may use (pick 1-2 as heroes, give them friendly names): {chars}.
Things you may put on the pages: {objs}. Nothing else can appear (no people, no other animals or objects).
Sky per page: day, sunset, night or rain. Ground: grass, sand, snow, water or flowers.
Actions for characters: idle, happy, hop, sad, sleep.
{n} pages. Each page: 1 or 2 short sentences (max 14 words each), gentle, kind, with a small problem solved by
friendship, sharing, trying again or being brave. Last page ends warmly (bedtime or a happy lesson). No scary parts,
no brands, no famous book phrases.

Return JSON only:
{{"title": "...", "pages": [{{"sky": "day", "ground": "grass",
   "props": [{{"k": "bunny", "slot": "center", "act": "happy"}}, {{"k": "sun", "slot": "sky-right"}}],
   "lines": ["...", "..."]}}]}}
slots: left, center, right (on the ground), sky-left, sky-center, sky-right. 1-4 props per page, at most one per slot.
Characters stay on the ground slots. Keep the same hero on every page."""

SLOTS = {"left": (0.24, 0.62), "center": (0.52, 0.62), "right": (0.78, 0.62),
         "sky-left": (0.22, 0.22), "sky-center": (0.5, 0.2), "sky-right": (0.78, 0.22)}


def write_story(rng, pages):
    from .gemini import generate, parse_json
    prompt = STORY_PROMPT.format(chars=", ".join(CHARACTERS), objs=", ".join(OBJECTS), n=pages)
    text, _ = generate(prompt, json_mode=True, temperature=1.0)
    return parse_json(text)


def _clean(story, rng):
    """Keep only what the kit can draw; fix slots and sizes."""
    pages = []
    hero = None
    for p in story.get("pages", []):
        props, used = [], set()
        for pr in p.get("props", [])[:4]:
            k = str(pr.get("k", "")).lower()
            if k not in CHARACTERS and k not in OBJECTS:
                continue
            slot = pr.get("slot", "center")
            if slot not in SLOTS or slot in used:
                free = [s for s in SLOTS if s not in used and ((s.startswith("sky")) == (k in SKY_ITEMS))]
                if not free:
                    continue
                slot = free[0]
            if k in CHARACTERS and slot.startswith("sky"):
                slot = next((s for s in ("center", "left", "right") if s not in used), None)
                if not slot:
                    continue
            used.add(slot)
            hero = hero or (k if k in CHARACTERS else None)
            props.append({"k": k, "slot": slot, "act": pr.get("act", "idle") if pr.get("act") in ACTS else "idle"})
        lines = [" ".join(str(x).split()) for x in p.get("lines", []) if str(x).strip()][:2]
        if props and lines:
            pages.append({"sky": p.get("sky", "day"), "ground": p.get("ground", "grass"), "props": props, "lines": lines})
    return {"title": str(story.get("title", "A Little Story"))[:60], "pages": pages}


def layout(story, rng, vertical=True):
    """Positions + sizes per prop (fractions of the frame)."""
    for p in story["pages"]:
        gy = 0.70 if vertical else 0.74
        p["groundY"] = gy
        for i, pr in enumerate(p["props"]):
            x, y = SLOTS[pr["slot"]]
            k = pr["k"]
            if not vertical:
                x = {0.24: 0.22, 0.52: 0.5, 0.78: 0.78, 0.22: 0.18, 0.5: 0.5}.get(x, x)
            s = 0.8
            if k in CHARACTERS:
                y = gy - 0.02 - (0.09 if vertical else 0.16)
                s = 1.15 if vertical else 0.9
            elif k in ("tree", "house"):
                y, s = gy - (0.11 if vertical else 0.2), 0.95 if vertical else 0.8
            elif k == "mountain":
                y, s = gy - (0.1 if vertical else 0.18), 0.9
            elif k in ("flower", "apple", "cake"):
                y, s = gy - (0.05 if vertical else 0.1), 0.65
            elif k == "boat":
                y, s = gy + 0.02, 0.7
            elif k == "rainbow":
                y, s = (0.3 if vertical else 0.42), 1.2
            elif k in ("star",):
                s = 0.8
            pr.update(x=x, y=y, s=s, seed=rng.randrange(1, 9999), flip=(pr["slot"] == "right" and k in CHARACTERS))
    return story


def _voice_lines(story, work):
    os.environ.setdefault("VOICE", "en-US-AnaNeural")
    lines = []
    for pi, p in enumerate(story["pages"]):
        for li, text in enumerate(p["lines"]):
            wav = work / "voice" / f"p{pi:02d}_{li}.wav"
            dur = voice.speak(text, wav)
            lines.append((pi, li, text, wav, dur))
    return lines


def timeline(story, voiced, rng):
    """Seconds for every page, prop, line and the end card."""
    t = 0.0
    ev = []
    by_page = {}
    for pi, li, text, wav, dur in voiced:
        by_page.setdefault(pi, []).append((text, wav, dur))
    for pi, p in enumerate(story["pages"]):
        p["t0"] = t
        start = t + (2.6 if pi == 0 else 1.2)  # title page: lettering first
        cur = start
        for pr in p["props"]:
            d = 1.2 if pr["k"] in CHARACTERS else 0.9
            pr["t0"], pr["t1"] = cur, cur + d
            ev.append(("draw", cur, d))
            cur += d * 0.7
        lt = start + 0.8
        p["lines"] = []
        for text, wav, dur in by_page.get(pi, []):
            p["lines"].append({"t0": lt, "t1": lt + max(1.8, dur + 0.6), "text": text})
            ev.append(("voice", lt + 0.15, str(wav)))
            lt += dur + 0.55
        p["t1"] = max(cur + 0.6, lt + 0.7)
        ev.append(("page", p["t0"], 0))
        t = p["t1"]
    story["end"] = {"t0": t - 0.5, "text": "The End"}
    story["dur"] = t + 3.0
    ev.append(("end", t, 0))
    return story, ev


def render(project, content, out_mp4, size, fps=24):
    cj = project / "content.json"
    cj.write_text(json.dumps(content))
    env = dict(os.environ)
    cmd = ["node", "core/render/video.mjs", str(project), "--fps", str(fps), "--size", f"{size[0]}x{size[1]}",
           "--workers", os.environ.get("LEMO_WORKERS", "3"), "--out", str(out_mp4)]
    r = subprocess.run(cmd, cwd=LIB, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("lemo render failed: " + (r.stderr or r.stdout)[-1500:])
    return out_mp4


# ------------------------------------------------------------------ sound: music box lullaby + crayon foley

def _music_box(freq, dur=1.6):
    t = np.arange(int(SR * dur)) / SR
    s = (np.sin(2 * np.pi * freq * t) * np.exp(-t * 3.0) + 0.5 * np.sin(2 * np.pi * freq * 3.0 * t) * np.exp(-t * 7)
         + 0.2 * np.sin(2 * np.pi * freq * 4.2 * t) * np.exp(-t * 12))
    return (s * np.minimum(1, t / 0.003)).astype(np.float32)


def lullaby(seconds, seed):
    rng = random.Random(seed)
    buf = np.zeros(int(SR * (seconds + 3)), np.float32)
    beat = 60 / 72
    base = rng.choice([392.0, 440.0, 349.23])
    phrase = [rng.choice([0, 2, 4, 7, 4, 2]) for _ in range(12)]
    t, i = 0.0, 0
    while t < seconds:
        deg = phrase[i % len(phrase)] + (5 if (i // 12) % 2 else 0)
        n = _music_box(_note_freq(deg % 15, base))
        a = int(t * SR)
        buf[a:a + len(n)] += n[:len(buf) - a] * 0.22
        if i % 3 == 0:  # soft bass on the bar
            b = _music_box(base / 2 * (1 if (i // 6) % 2 else 1.335), 2.2) * 0.12
            buf[a:a + len(b)] += b[:len(buf) - a]
        t += beat * (1 if i % 3 else 1.0)
        i += 1
    return buf


def scribble(dur, seed):
    n = int(SR * dur)
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n).astype(np.float32)
    # stick-slip: band-limited noise gated by a fast wobbling envelope (strokes back and forth)
    hp = noise - np.convolve(noise, np.ones(8) / 8, mode="same")
    tt = np.arange(n) / SR
    gate = 0.5 + 0.5 * np.sin(2 * np.pi * (5 + 2 * rng.random()) * tt) ** 2
    env = np.minimum(1, tt / 0.05) * np.minimum(1, (dur - tt) / 0.1)
    return (hp * gate * env * 0.25).astype(np.float32)


def mix(story, ev, out_wav, seed):
    total = story["dur"]
    buf = np.zeros(int(SR * (total + 1)), np.float32)
    music = lullaby(total, seed)[:len(buf)]
    vo = np.zeros_like(buf)
    fx = np.zeros_like(buf)
    for kind, t, arg in ev:
        a = int(t * SR)
        if kind == "voice":
            v = _read_wav(arg)
            vo[a:a + len(v)] += v[:len(vo) - a]
        elif kind == "draw":
            s = scribble(arg, int(t * 1000))
            fx[a:a + len(s)] += s[:len(fx) - a]
        elif kind == "page":
            if t > 0:
                w = scribble(0.35, 99) * 0.8
                fx[a:a + len(w)] += w[:len(fx) - a]
        elif kind == "end":
            c = marble._chime([523, 659, 784, 1046], step=0.18, dur=2.0)
            fx[a:a + len(c)] += c[:len(fx) - a] * 0.35
    # duck music under the voice
    env = np.convolve(np.abs(vo), np.ones(4800) / 4800, mode="same")
    duck = 1 - 0.55 * np.clip(env * 12, 0, 1)
    out = music * duck * 0.9 + vo * 1.3 + fx * 0.7
    out = np.tanh(out * 1.1) * 0.85
    st = np.stack([out, out], 1)
    import wave
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


def _read_wav(path):
    import wave
    with wave.open(str(path)) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    if ch == 2:
        x = x.reshape(-1, 2).mean(1)
    if sr != SR:
        idx = np.arange(0, len(x), sr / SR)
        x = np.interp(idx, np.arange(len(x)), x).astype(np.float32)
    return x


# ------------------------------------------------------------------ one video

def make(work, seed, vertical=True, pages=None, story=None):
    rng = random.Random(seed)
    pages = pages or (5 if vertical else 12)
    work.mkdir(parents=True, exist_ok=True)
    if story is None:
        story = write_story(rng, pages)
    story = _clean(story, rng)
    if len(story["pages"]) < 3:
        raise RuntimeError("story too short after cleaning")
    story = layout(story, rng, vertical)
    voiced = _voice_lines(story, work)
    story, ev = timeline(story, voiced, rng)
    # crayon lines step at 12 fps anyway (style rule), and software WebGL on CI is slow:
    # render 12 fps at 2/3 size, then upscale to full HD and double the frame rate in ffmpeg
    full = (config.SW, config.SH) if vertical else (config.W, config.H)
    k = float(os.environ.get("STORY_SCALE", "0.6667"))
    size = (int(full[0] * k) // 2 * 2, int(full[1] * k) // 2 * 2)
    project = work / "page"
    if project.exists():
        subprocess.run(["rm", "-rf", str(project)])
    subprocess.run(["cp", "-r", str(PAGE_DIR), str(project)], check=True)
    vid = work / "story_v.mp4"
    render(project, story, vid, size, fps=int(os.environ.get("STORY_FPS", "12")))
    wav = work / "story.wav"
    mix(story, ev, wav, seed)
    out = work / "storybook.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(vid), "-i", str(wav),
                    "-vf", f"scale={full[0]}:{full[1]}:flags=lanczos,fps=24", "-c:v", "libx264", "-preset",
                    "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-b:a", "192k", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-shortest", "-movflags", "+faststart",
                    str(out)], check=True)
    thumb_t = story["pages"][0]["t1"] - 0.5
    thumb_png = work / "thumb_src.jpg"
    vid_unlink = vid
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{thumb_t:.2f}", "-i", str(vid), "-frames:v", "1",
                    "-q:v", "2", str(thumb_png)], check=True)
    vid_unlink.unlink(missing_ok=True)
    return {"length": story["dur"], "thumb": thumb_png, "title": story["title"], "story": story,
            "summary": story["title"]}
