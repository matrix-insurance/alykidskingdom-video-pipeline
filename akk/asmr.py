"""Viral 'satisfying' ASMR formats kids watch, all generated in code (no footage, no copyright):

  ring   - Ring Escape: a ball bounces inside spinning rings and breaks out through the gaps
  grow   - Growing Ball: the ball grows a little on every bounce until it fills the circle (with rainbow trail)
  battle - Color Battle: team balls bounce around and paint the board, which color wins?

Every bounce plays a soft musical bell note, so the whole video is a calm melody (ASMR).
The scene is drawn in a 1080x1080 square that sits in a 9:16 Short or a 16:9 long video.
"""
import colorsys
import math
import random
import subprocess
from pathlib import Path

import numpy as np
import pygame

from . import config, marble

SR = marble.SR
FPS = 60
ARENA = 1080

PENTA = [0, 2, 4, 7, 9]


def _note_freq(i, base=523.25):
    octave, step = divmod(i, len(PENTA))
    return base * 2 ** ((PENTA[step] + 12 * octave) / 12)


def _bell(freq, dur=0.9):
    t = np.arange(int(SR * dur)) / SR
    s = (np.sin(2 * np.pi * freq * t) * np.exp(-t * 4.5) + 0.35 * np.sin(2 * np.pi * freq * 2.01 * t) * np.exp(-t * 7)
         + 0.12 * np.sin(2 * np.pi * freq * 3.98 * t) * np.exp(-t * 12))
    s *= np.minimum(1, t / 0.004)
    return s.astype(np.float32)


class Notes:
    """Cached bell notes walking up and down a pentatonic scale (always sounds pleasant)."""

    def __init__(self, seed, base=None):
        rng = random.Random(seed)
        self.base = base or rng.choice([392.0, 440.0, 493.88, 523.25])
        self.cache = {}
        self.i = 0
        self.dir = 1
        self.span = rng.choice([8, 10, 12])

    def next(self):
        self.i += self.dir
        if self.i >= self.span or self.i <= 0:
            self.dir *= -1
        k = max(0, self.i)
        if k not in self.cache:
            self.cache[k] = _bell(_note_freq(k, self.base))
        return self.cache[k]


def _sweep(f0=300, f1=1800, dur=0.35):
    t = np.arange(int(SR * dur)) / SR
    f = f0 + (f1 - f0) * (t / dur) ** 0.7
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6)
    s += np.random.default_rng(1).standard_normal(len(t)) * 0.15 * np.exp(-t * 18)
    return s.astype(np.float32)


def _rainbow(k):
    r, g, b = colorsys.hsv_to_rgb(k % 1.0, 0.75, 1.0)
    return int(r * 255), int(g * 255), int(b * 255)


class Stage:
    """Frame layout + ffmpeg writer. Draw scene into self.arena (1080x1080), then call frame()."""

    def __init__(self, out_v, vertical, title, subtitle, theme):
        pygame.init()
        self.vertical = vertical
        self.W, self.H = (config.SW, config.SH) if vertical else (config.W, config.H)
        self.arena = pygame.Surface((ARENA, ARENA))
        size = self.W - 20 if vertical else self.H - 40
        self.asize = size
        self.apos = ((self.W - size) // 2, (self.H - size) // 2 + (40 if vertical else 0))
        self.bg = marble._gradient(self.W, self.H, theme[0], theme[1])
        self.title, self.subtitle = title, subtitle
        s = self.W / 1080 if vertical else 1.0
        self.f_title = marble._font(int(84 * s) if vertical else 66)
        self.f_sub = marble._font(int(44 * s) if vertical else 40)
        self.f_big = marble._font(int(150 * s) if vertical else 130)
        self.f_hud = marble._font(int(60 * s) if vertical else 54)
        if not vertical:  # side panel is narrow: shrink the title until it fits
            size_t = 66
            while size_t > 30 and marble._font(size_t).size(title)[0] > self.apos[0] - 30:
                size_t -= 4
            self.f_title = marble._font(size_t)
        self.screen = pygame.Surface((self.W, self.H))
        self.ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                                    f"{self.W}x{self.H}", "-r", str(FPS if vertical else FPS // 2), "-i", "-", "-c:v", "libx264", "-preset",
                                    "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                                    str(out_v)], stdin=subprocess.PIPE)
        self.thumb_saved = None

    def frame(self, hud=(), banner=None, banner_color=(255, 214, 10), thumb=None):
        self.n = getattr(self, "n", 0) + 1
        if not self.vertical and self.n % 2:
            return
        sc = self.screen
        sc.blit(self.bg, (0, 0))
        sc.blit(pygame.transform.smoothscale(self.arena, (self.asize, self.asize)), self.apos)
        if self.vertical:
            marble._center_text(sc, self.f_title, self.title, (self.W // 2, 150), (255, 214, 10))
            if self.subtitle:
                marble._center_text(sc, self.f_sub, self.subtitle, (self.W // 2, 235), (255, 255, 255))
            f = self.f_hud if len(hud) < 3 else self.f_sub
            for k, (txt, col) in enumerate(hud):
                marble._center_text(sc, f, txt, (int(self.W * (k + 0.5) / len(hud)), self.H - 230), col)
        else:
            side = self.apos[0]
            marble._center_text(sc, self.f_title, self.title, (side // 2, 120), (255, 214, 10))
            if self.subtitle:
                marble._center_text(sc, self.f_sub, self.subtitle, (side // 2, 200), (255, 255, 255))
            for k, (txt, col) in enumerate(hud):
                marble._center_text(sc, self.f_hud, txt, (self.W - side // 2, 300 + k * 110), col)
        if banner:
            marble._center_text(sc, self.f_big, banner, (self.W // 2, self.H // 2), banner_color)
        if thumb and not self.thumb_saved:
            pygame.image.save(sc, str(thumb))
            self.thumb_saved = thumb
        self.ff.stdin.write(pygame.image.tostring(sc, "RGB"))

    def close(self):
        self.ff.stdin.close()
        self.ff.wait()


def _mux(video, snd, length, out):
    wav = Path(out).with_suffix(".wav")
    snd.buf = snd.buf[:int(SR * (length + 0.1))]
    snd.save(wav, ambience=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
    Path(video).unlink(missing_ok=True)
    wav.unlink(missing_ok=True)


THEMES = [((14, 16, 38), (40, 24, 74)), ((8, 30, 46), (18, 70, 92)), ((30, 12, 40), (86, 30, 70)),
          ((6, 6, 10), (30, 30, 46))]


# ------------------------------------------------------------------ 1. Ring Escape

def ring_escape(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    n_rings = rng.randint(8, 12)
    balls_n = rng.choice([1, 1, 2, 3])
    title = rng.choice(["CAN IT ESCAPE?", "ESCAPE THE RINGS!", "WILL IT GET OUT?"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, f"{n_rings} RINGS", rng.choice(THEMES))
    snd = marble.Sound(max_seconds + 4)
    notes = Notes(seed)
    C = ARENA / 2
    r_in, r_out = 140, 515
    rings = []
    for k in range(n_rings):
        r = r_in + (r_out - r_in) * k / max(1, n_rings - 1)
        rings.append({"r": r, "ang": rng.uniform(0, 2 * math.pi), "gap": math.radians(rng.uniform(50, 66)),
                      "spd": rng.uniform(0.6, 1.4) * (1 if k % 2 else -1), "alive": True,
                      "color": _rainbow(k / n_rings)})
    colors = [(255, 255, 255), (255, 214, 10), (56, 182, 255)]
    balls = [{"p": np.array([C + rng.uniform(-20, 20), C - 20.0]), "v": np.array([rng.uniform(-260, 260), -120.0]),
              "r": 16.0, "c": colors[i], "out": False} for i in range(balls_n)]
    particles = []
    g = 780.0
    dt = 1 / FPS
    t, end_t, broken = 0.0, None, 0
    sweep = _sweep()
    thumb = work / f"{Path(out).stem}_thumb.png"
    while True:
        # rings speed up the gaps a little over time so every video finishes in time
        urgency = 1 + max(0, t - 12) / 14
        for ring in rings:
            ring["ang"] = (ring["ang"] + ring["spd"] * dt * urgency) % (2 * math.pi)
        for _ in range(4):
            h = dt / 4
            for b in balls:
                if b["out"]:
                    continue
                b["v"][1] += g * h
                b["p"] += b["v"] * h
                d = b["p"] - C
                dist = float(np.hypot(*d))
                ring = next((r for r in rings if r["alive"] and r["r"] > dist - 2), None)
                if ring is None:
                    if dist > r_out + 60:
                        b["out"] = True
                    continue
                if dist + b["r"] >= ring["r"]:
                    a = (math.atan2(d[1], d[0]) - ring["ang"]) % (2 * math.pi)
                    gap = ring["gap"] * (1 + 0.5 * (urgency - 1))
                    if a < gap:  # through the gap: ring breaks
                        ring["alive"] = False
                        broken += 1
                        snd.add(sweep, t, 0.45)
                        for _k in range(60):
                            ang = rng.uniform(0, 2 * math.pi)
                            pr = ring["r"]
                            particles.append([C + math.cos(ang) * pr, C + math.sin(ang) * pr,
                                              math.cos(ang) * rng.uniform(80, 420), math.sin(ang) * rng.uniform(80, 420),
                                              1.0, ring["color"]])
                    else:
                        n = d / dist
                        vn = float(np.dot(b["v"], n))
                        if vn > 0:
                            b["v"] -= 2 * vn * n
                            b["v"] *= 1.0
                            sp = float(np.hypot(*b["v"]))
                            if sp < 520:  # keep it lively
                                b["v"] *= 520 / max(sp, 1)
                            b["p"] = C + n * (ring["r"] - b["r"] - 0.5)
                            snd.add(notes.next(), t, 0.42, key=("b", id(b)), gap=0.04)
        # draw
        A = st.arena
        A.fill((0, 0, 0))
        A.set_colorkey(None)
        for ring in rings:
            if not ring["alive"]:
                continue
            gap = ring["gap"] * (1 + 0.5 * (urgency - 1))
            start, stop = ring["ang"] + gap, ring["ang"] + 2 * math.pi
            rect = pygame.Rect(C - ring["r"], C - ring["r"], 2 * ring["r"], 2 * ring["r"])
            pygame.draw.arc(A, ring["color"], rect, -stop, -start, 9)
        for p in particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 400 * dt
            p[4] -= dt * 0.9
            if p[4] > 0:
                col = tuple(int(c * p[4]) for c in p[5])
                pygame.draw.circle(A, col, (p[0], p[1]), 4)
        particles[:] = [p for p in particles if p[4] > 0]
        for b in balls:
            if not b["out"]:
                pygame.draw.circle(A, b["c"], b["p"], b["r"])
                pygame.draw.circle(A, (255, 255, 255), b["p"] - 5, 5)
        all_out = all(b["out"] for b in balls) or broken == n_rings
        if all_out and end_t is None:
            end_t = t + 2.5
            snd.add(marble._chime([784, 988, 1175, 1568]), t, 0.5)
        st.frame(hud=[(f"RINGS LEFT: {n_rings - broken}", (255, 255, 255))],
                 banner="ESCAPED!" if end_t else None, banner_color=(46, 220, 120),
                 thumb=thumb if t > 6 else None)
        t += dt
        if (end_t and t >= end_t) or t >= max_seconds:
            break
    st.close()
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": f"{broken} of {n_rings} rings broken"}


# ------------------------------------------------------------------ 2. Growing Ball

def growing_ball(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    title = rng.choice(["IT GROWS EVERY BOUNCE!", "BIGGER EVERY BOUNCE", "HOW BIG CAN IT GET?"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "SATISFYING ASMR", rng.choice(THEMES))
    snd = marble.Sound(max_seconds + 4)
    notes = Notes(seed)
    C = ARENA / 2
    R = 500.0
    b_p = np.array([C + rng.uniform(-80, 80), C - 200.0])
    b_v = np.array([rng.uniform(-350, 350), 0.0])
    br = 16.0
    grow = rng.uniform(1.042, 1.05)
    trail = pygame.Surface((ARENA, ARENA))
    trail.fill((0, 0, 0))
    fade = pygame.Surface((ARENA, ARENA))
    fade.fill((0, 0, 0))
    fade.set_alpha(10)
    g = 900.0
    dt = 1 / FPS
    t, end_t, bounces, hue = 0.0, None, 0, rng.random()
    thumb = work / f"{Path(out).stem}_thumb.png"
    while True:
        urge = 1 + max(0, t - 38) / 8
        for _ in range(4):
            h = dt / 4
            if end_t:
                break
            b_v[1] += g * h
            b_p += b_v * h
            d = b_p - C
            dist = float(np.hypot(*d))
            if dist + br >= R:
                n = d / dist
                vn = float(np.dot(b_v, n))
                if vn > 0:
                    b_v -= 2 * vn * n
                    sp = float(np.hypot(*b_v))
                    if sp < 600:
                        b_v *= 600 / max(sp, 1)
                    br = min(R, br * grow + 1.2 + 4 * (urge - 1))
                    b_p = C + n * (R - br - 0.5)
                    bounces += 1
                    hue += 0.035
                    snd.add(notes.next(), t, 0.45, key="b", gap=0.03)
                    if br >= R - 8:
                        end_t = t + 2.8
                        snd.add(marble._chime([523, 659, 784, 1046, 1318], step=0.09), t, 0.6)
        trail.blit(fade, (0, 0))
        col = _rainbow(hue)
        pygame.draw.circle(trail, col, b_p, br)
        pygame.draw.circle(trail, (255, 255, 255), b_p, br, 3)
        A = st.arena
        A.blit(trail, (0, 0))
        pygame.draw.circle(A, (255, 255, 255), (C, C), R + 6, 6)
        pct = int(100 * br / R)
        st.frame(hud=[(f"SIZE: {pct}%", (255, 214, 10)), (f"BOUNCES: {bounces}", (255, 255, 255))],
                 banner="FULL!" if end_t else None, banner_color=(255, 214, 10),
                 thumb=thumb if pct > 45 else None)
        t += dt
        if (end_t and t >= end_t) or t >= max_seconds:
            break
    st.close()
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": f"{bounces} bounces"}


# ------------------------------------------------------------------ 3. Color Battle

TEAMS = [("RED", (235, 64, 64)), ("BLUE", (52, 120, 246)), ("GREEN", (46, 194, 96)), ("YELLOW", (250, 204, 21)),
         ("PURPLE", (155, 89, 230)), ("ORANGE", (249, 128, 30)), ("PINK", (244, 114, 182)), ("CYAN", (34, 211, 238))]


def color_battle(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    nteams = rng.choice([2, 2, 4])
    teams = rng.sample(TEAMS, nteams)
    title = f"{teams[0][0]} VS {teams[1][0]}" if nteams == 2 else "4 COLOR BATTLE"
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "WHICH COLOR WINS?", rng.choice(THEMES))
    snd = marble.Sound(max_seconds + 4)
    N = 30
    cell = ARENA / N
    grid = np.zeros((N, N), int)
    if nteams == 2:
        grid[:, N // 2:] = 1
    else:
        grid[:N // 2, N // 2:] = 1
        grid[N // 2:, :N // 2] = 2
        grid[N // 2:, N // 2:] = 3
    tick = [marble._tink(f, 0.12, 0.05) for f in (1500, 1900, 2300, 2700)]
    balls = []
    for k in list(range(nteams)) * (2 if nteams == 2 else 1):
        ys, xs = np.where(grid == k)
        i = rng.randrange(len(ys))
        ang = rng.uniform(0, 2 * math.pi)
        balls.append({"team": k, "p": np.array([(xs[i] + 0.5) * cell, (ys[i] + 0.5) * cell]),
                      "v": np.array([math.cos(ang), math.sin(ang)]) * 640, "r": cell * 1.05})
    dt = 1 / FPS
    t, end_t = 0.0, None
    thumb = work / f"{Path(out).stem}_thumb.png"
    while True:
        for _ in range(4):
            h = dt / 4
            for b in balls:
                for axis in (0, 1):
                    b["p"][axis] += b["v"][axis] * h
                    lo, hi = b["r"], ARENA - b["r"]
                    if b["p"][axis] < lo or b["p"][axis] > hi:
                        b["p"][axis] = min(max(b["p"][axis], lo), hi)
                        b["v"][axis] *= -1
                        continue
                    # probe the cell in front of the ball on this axis
                    edge = b["p"].copy()
                    edge[axis] += math.copysign(b["r"], b["v"][axis])
                    cx, cy = int(edge[0] // cell), int(edge[1] // cell)
                    if 0 <= cx < N and 0 <= cy < N and grid[cy, cx] != b["team"]:
                        grid[cy, cx] = b["team"]
                        b["v"][axis] *= -1
                        b["p"][axis] -= b["v"][axis] * h * -1
                        b["v"] += np.array([rng.uniform(-8, 8), rng.uniform(-8, 8)])
                        sp = float(np.hypot(*b["v"]))
                        b["v"] *= 640 / sp
                        snd.add(tick[b["team"] % 4], t, 0.28, key=("t", b["team"]), gap=0.035)
        A = st.arena
        for y in range(N):
            for x in range(N):
                pygame.draw.rect(A, teams[grid[y, x]][1], (x * cell, y * cell, cell + 1, cell + 1))
        for x in range(N + 1):
            pygame.draw.line(A, (0, 0, 0), (x * cell, 0), (x * cell, ARENA), 1)
            pygame.draw.line(A, (0, 0, 0), (0, x * cell), (ARENA, x * cell), 1)
        for b in balls:
            # a ball is painted in a contrasting color: the team color it is NOT standing on
            pygame.draw.circle(A, (20, 16, 40), b["p"], b["r"] + 5)
            pygame.draw.circle(A, (255, 255, 255), b["p"], b["r"] + 2)
            pygame.draw.circle(A, teams[b["team"]][1], b["p"], b["r"] - 4)
            pygame.draw.circle(A, (255, 255, 255), b["p"] - b["r"] * 0.3, b["r"] * 0.22)
        counts = [(grid == k).sum() for k in range(nteams)]
        hud = [(f"{teams[k][0]} {int(100 * counts[k] / N / N)}%", teams[k][1]) for k in range(min(2, nteams))]
        if nteams == 4:
            hud = [(f"{teams[k][0][:3]} {int(100 * counts[k] / N / N)}%", teams[k][1]) for k in range(4)]
        lead = int(np.argmax(counts))
        if t >= max_seconds - 4 and end_t is None:
            end_t = t + 3.5
            snd.add(marble._chime([659, 784, 988, 1318]), t, 0.55)
        st.frame(hud=hud if st.vertical or nteams == 2 else hud, banner=f"{teams[lead][0]} WINS!" if end_t else None,
                 banner_color=teams[lead][1], thumb=thumb if t > 12 else None)
        t += dt
        if end_t and t >= end_t:
            break
    st.close()
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": f"{teams[lead][0]} wins", "winner": teams[lead][0]}


FORMATS = {"ring": ring_escape, "grow": growing_ball, "battle": color_battle}


def _more():
    from . import asmr2, smash
    FORMATS.update(asmr2.FORMATS)
    FORMATS.update(smash.FORMATS)


_more()
