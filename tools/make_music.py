"""Generates original, royalty-free, upbeat kids-gaming music beds (no copyright issues).
Run once: python tools/make_music.py  (files go to assets/music/)."""
import subprocess
import numpy as np

SR = 44100
rng = np.random.default_rng(11)


def note(m):
    return 440 * 2 ** ((m - 69) / 12)


def tone(f, dur, kind="square", decay=6.0, vol=0.2):
    n = int(dur * SR)
    t = np.arange(n) / SR
    ph = 2 * np.pi * f * t
    if kind == "square":
        w = np.sign(np.sin(ph)) * 0.6 + np.sin(ph) * 0.4
    elif kind == "tri":
        w = 2 / np.pi * np.arcsin(np.sin(ph))
    else:
        w = np.sin(ph)
    return w * np.exp(-t * decay) * vol


def kick(vol=0.55):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    f = 120 * np.exp(-t * 18) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14) * vol


def hat(vol=0.08):
    n = int(0.06 * SR)
    return rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 60) * vol


def snare(vol=0.22):
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    return (rng.standard_normal(n) * 0.7 + np.sin(2 * np.pi * 190 * t) * 0.5) * np.exp(-t * 22) * vol


def add(buf, x, at):
    s = int(at * SR)
    e = min(len(buf), s + len(x))
    if s < len(buf):
        buf[s:e] += x[:e - s]


def track(name, root, prog, bpm, bars, melody_scale, seed):
    r = np.random.default_rng(seed)
    beat = 60 / bpm
    total = bars * 4 * beat
    buf = np.zeros(int((total + 1) * SR))
    for b in range(bars):
        chord = prog[b % len(prog)]
        t0 = b * 4 * beat
        for k in range(4):
            add(buf, kick(), t0 + k * beat) if k in (0, 2) else add(buf, snare(), t0 + k * beat)
            add(buf, hat(), t0 + k * beat + beat / 2)
        for k in range(8):  # bouncy bass
            m = root - 12 + chord[0] + (12 if k % 2 else 0)
            add(buf, tone(note(m), beat / 2, "tri", 5, 0.32), t0 + k * beat / 2)
        for k in range(4):  # chord stabs
            for c in chord:
                add(buf, tone(note(root + c), beat * 0.4, "square", 9, 0.045), t0 + k * beat + beat / 2)
        motif = r.choice(melody_scale, 8)
        for k in range(8):  # playful lead
            if r.random() < 0.75:
                add(buf, tone(note(root + 12 + motif[k]), beat * 0.45, "square", 7, 0.07), t0 + k * beat / 2)
    buf = buf[:int(total * SR)]
    f = int(1.5 * SR)
    buf[:f] *= np.linspace(0, 1, f)
    buf[-f:] *= np.linspace(1, 0, f)
    buf = buf / (np.max(np.abs(buf)) + 1e-9) * 0.85
    st = np.stack([buf, np.roll(buf, int(0.008 * SR))], 1)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-c:a", "libmp3lame", "-b:a", "128k", name], input=(st * 32767).astype(np.int16).tobytes(),
                   check=True)


MAJ = [0, 2, 4, 7, 9, 12]
track("assets/music/akk_bounce_1.mp3", 60, [[0, 4, 7], [7, 11, 14], [9, 12, 16], [5, 9, 12]], 118, 48, MAJ, 1)
track("assets/music/akk_bounce_2.mp3", 62, [[0, 4, 7], [5, 9, 12], [7, 11, 14], [5, 9, 12]], 124, 52, MAJ, 2)
track("assets/music/akk_bounce_3.mp3", 65, [[0, 4, 7], [9, 12, 16], [5, 9, 12], [7, 11, 14]], 112, 44, MAJ, 3)
track("assets/music/akk_bounce_4.mp3", 57, [[0, 4, 7], [-3, 0, 4], [5, 9, 12], [7, 11, 14]], 128, 56, MAJ, 4)
