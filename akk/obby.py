"""Obby / parkour gameplay made in code, with live kids' commentary.

An original blocky hero runs through a floating-block obby over lava: gaps, trampolines, moving platforms,
swinging hammers, kill bricks, coins and checkpoints. Sometimes it fails, falls in the lava, respawns at the
checkpoint and tries again, and the commentator reacts to every moment. Shorts (9:16) and long runs (16:9).
"""
import math
import random
import subprocess
from pathlib import Path

import numpy as np
import pygame

from . import config, marble, voice

SR = 48000
FPS = 30
B = 90                       # block size (world px)
RUN = 430.0                  # run speed px/s
G = 2600.0                   # gravity for jump arcs

THEMES = [
    {"name": "LAVA WORLD", "sky": ((86, 170, 255), (190, 230, 255)), "hazard": "lava",
     "blocks": [(255, 87, 87), (255, 193, 7), (76, 175, 80), (33, 150, 243), (156, 39, 176)]},
    {"name": "CANDY WORLD", "sky": ((255, 170, 210), (255, 230, 240)), "hazard": "lava",
     "blocks": [(255, 105, 180), (186, 104, 200), (129, 212, 250), (255, 241, 118), (174, 213, 129)]},
    {"name": "ICE WORLD", "sky": ((120, 190, 240), (225, 245, 255)), "hazard": "water",
     "blocks": [(144, 202, 249), (179, 229, 252), (255, 255, 255), (128, 222, 234), (159, 168, 218)]},
    {"name": "SPACE WORLD", "sky": ((15, 18, 60), (60, 30, 110)), "hazard": "lava",
     "blocks": [(124, 77, 255), (0, 229, 255), (255, 64, 129), (255, 215, 64), (105, 240, 174)]},
    {"name": "JUNGLE WORLD", "sky": ((110, 200, 160), (220, 250, 200)), "hazard": "water",
     "blocks": [(139, 195, 74), (121, 85, 72), (255, 183, 77), (77, 182, 172), (220, 231, 117)]},
]
SHIRTS = [(255, 82, 82), (68, 138, 255), (0, 200, 83), (255, 171, 0), (224, 64, 251), (0, 184, 212)]
NAMES = ["BLOCKY", "ZIPPY", "BOUNCE", "TURBO", "PIXIE", "ROCKY"]


# ------------------------------------------------------------------ sounds

def _tone(freqs, dur, kind="square", vol=0.3, decay=8.0):
    t = np.arange(int(SR * dur)) / SR
    f = np.interp(t, np.linspace(0, dur, len(freqs)), freqs)
    ph = 2 * np.pi * np.cumsum(f) / SR
    w = np.sign(np.sin(ph)) * 0.6 + np.sin(ph) * 0.4 if kind == "square" else np.sin(ph)
    return (w * np.exp(-t * decay) * vol * np.minimum(1, t / 0.004)).astype(np.float32)


SFX = {}


def sfx():
    if SFX:
        return SFX
    rng = np.random.default_rng(3)
    SFX["jump"] = _tone([300, 620], 0.16, vol=0.22, decay=10)
    SFX["land"] = (rng.standard_normal(int(SR * 0.08)) * np.exp(-np.arange(int(SR * 0.08)) / SR * 60) * 0.25).astype(np.float32)
    SFX["coin"] = np.concatenate([_tone([988], 0.07, vol=0.22, decay=4), _tone([1319], 0.22, vol=0.22, decay=9)])
    SFX["boing"] = _tone([180, 520, 260, 400], 0.45, "sine", vol=0.45, decay=4)
    SFX["fall"] = _tone([700, 160], 0.6, vol=0.25, decay=2.5)
    SFX["splash"] = (rng.standard_normal(int(SR * 0.5)) * np.exp(-np.arange(int(SR * 0.5)) / SR * 7) * 0.3).astype(np.float32)
    SFX["poof"] = _tone([500, 900, 1300], 0.25, "sine", vol=0.25, decay=8)
    SFX["check"] = np.concatenate([_tone([523], 0.09, vol=0.2, decay=3), _tone([659], 0.09, vol=0.2, decay=3), _tone([784], 0.3, vol=0.22, decay=5)])
    SFX["whoosh"] = (np.convolve(rng.standard_normal(int(SR * 0.35)), np.ones(30) / 30, "same") * np.hanning(int(SR * 0.35)) * 0.5).astype(np.float32)
    SFX["win"] = marble._chime([523, 659, 784, 1046, 1318, 1568], step=0.09, dur=1.6)
    return SFX


def chiptune(seconds, seed):
    """Original upbeat chiptune: square lead, triangle bass, noise hats. Loops a 16-bar song."""
    rng = random.Random(seed)
    bpm = rng.choice([128, 136, 144])
    beat = 60 / bpm
    root = rng.choice([261.63, 293.66, 329.63])
    scale = [0, 2, 4, 7, 9, 12, 14, 16]
    prog = rng.choice([[0, 5, 3, 4], [0, 3, 4, 3], [0, 4, 5, 3]])
    chord_root = {0: 0, 3: 5, 4: 7, 5: 9}
    motif = [rng.choice(scale) for _ in range(8)]
    motif2 = [rng.choice(scale) for _ in range(8)]
    n = int(SR * (seconds + 2))
    out = np.zeros(n, np.float32)
    t, step = 0.0, 0
    hat = (np.random.default_rng(1).standard_normal(int(SR * 0.04)) * np.exp(-np.arange(int(SR * 0.04)) / SR * 120)).astype(np.float32)
    while t < seconds + 1:
        bar = (step // 8) % 16
        cr = chord_root[prog[(step // 8) % 4]]
        a = int(t * SR)
        m = (motif if bar % 4 < 2 else motif2)[step % 8]
        if rng.random() < 0.85:
            note = _tone([root * 2 ** ((m + (12 if bar >= 8 and bar < 12 else 0)) / 12)], beat * 0.45, vol=0.085, decay=6)
            out[a:a + len(note)] += note[:n - a]
        if step % 2 == 0:
            bn = _tone([root / 2 * 2 ** (cr / 12)], beat * 0.9, "sine", vol=0.22, decay=3)
            out[a:a + len(bn)] += bn[:n - a]
        out[a:a + len(hat)] += hat[:n - a] * (0.12 if step % 2 else 0.06)
        if step % 4 == 0:
            k = _tone([120, 45], 0.15, "sine", vol=0.4, decay=18)
            out[a:a + len(k)] += k[:n - a]
        t += beat / 2
        step += 1
    return out[:int(SR * seconds)]


# ------------------------------------------------------------------ level + scripted run

class Level:
    def __init__(self, rng, stages, theme_every=None):
        self.rng = rng
        self.plats, self.coins, self.checks, self.tramps, self.kills, self.movers, self.hammers = [], [], [], [], [], [], []
        self.moves = []          # (t0, t1, kind, data)
        self.events = []         # (t, kind, info) for sound + commentary
        self.stage_x = []        # x where each stage starts
        self.theme_at = []       # (x, theme_index)
        self.t = 0.0
        self.x, self.y = 0.0, 0.0  # y = top surface of the block the hero stands on (world, +down)
        self.stages = stages
        self.theme_every = theme_every
        self.deaths = 0
        self._plat(-6 * B, 0, 12, "start")
        self.x = 2 * B
        self.build()

    # -- geometry helpers
    def _plat(self, x, y, wblocks, kind="block", color=None):
        p = {"x": x, "y": y, "w": wblocks * B, "kind": kind, "c": color if color is not None else self.rng.randrange(5)}
        self.plats.append(p)
        return p

    def ev(self, kind, **info):
        self.events.append((self.t, kind, info))

    def run_to(self, x1):
        d = abs(x1 - self.x)
        if d < 1:
            return
        dur = d / RUN
        self.moves.append((self.t, self.t + dur, "run", {"x0": self.x, "x1": x1, "y": self.y}))
        self._coins_on_line(self.x, x1, self.y, self.t, dur)
        self.t += dur
        self.x = x1

    def wait(self, dur):
        if dur <= 0:
            return
        self.moves.append((self.t, self.t + dur, "idle", {"x": self.x, "y": self.y}))
        self.t += dur

    def jump_to(self, x1, y1, apex=1.4 * B, sound="jump", fail_y=None):
        """Parabola from (x,y) to (x1,y1) peaking `apex` above the higher end. fail_y: fall short into hazard."""
        top = min(self.y, y1) - apex
        t_up = math.sqrt(2 * (self.y - top) / G)
        t_dn = math.sqrt(2 * ((fail_y if fail_y is not None else y1) - top) / G)
        dur = t_up + t_dn
        xe = x1 if fail_y is None else self.x + (x1 - self.x) * 0.62
        self.moves.append((self.t, self.t + dur, "jump", {"x0": self.x, "y0": self.y, "x1": xe, "top": top, "tu": t_up, "td": t_dn}))
        self.events.append((self.t, sound, {}))
        if fail_y is None:
            self._coin(self.x + (x1 - self.x) * 0.5, top - 30, self.t + t_up)
        self.t += dur
        self.x, self.y = xe, (y1 if fail_y is None else fail_y)
        if fail_y is None:
            self.events.append((self.t, "land", {}))

    def die(self, respawn_x, respawn_y, how="lava"):
        self.deaths += 1
        self.moves.append((self.t, self.t + 0.9, "dead", {"x": self.x, "y": self.y, "how": how}))
        self.ev("fail", how=how, deaths=self.deaths)
        self.t += 0.9
        self.x, self.y = respawn_x, respawn_y
        self.moves.append((self.t, self.t + 0.5, "spawn", {"x": self.x, "y": self.y}))
        self.ev("respawn")
        self.t += 0.5

    def _coin(self, x, y, t):
        self.coins.append({"x": x, "y": y, "t": t})
        self.events.append((t, "coin", {}))

    def _coins_on_line(self, x0, x1, y, t0, dur):
        if abs(x1 - x0) < 2.5 * B:
            return
        n = int(abs(x1 - x0) // (1.2 * B))
        for i in range(1, n):
            cx = x0 + (x1 - x0) * i / n
            if self.rng.random() < 0.5:
                self._coin(cx, y - 70, t0 + dur * i / n)

    # -- obstacle segments (each returns after the hero is safely past it)
    def seg_gap(self, fail):
        gap = self.rng.choice([2, 3, 3, 4]) * B
        dy = self.rng.choice([-1, 0, 0, 1]) * B
        start = self.x
        land = self._plat(self.x + gap + B * 0.5, self.y + dy, self.rng.choice([3, 4]))
        if fail:
            self.jump_to(land["x"] + B * 0.3, land["y"], fail_y=self.y + 6 * B)
            self.die(start, self.y - dy if False else self._standing_y(start))
        self.jump_to(land["x"] + B * 0.6, land["y"])
        self.run_to(land["x"] + land["w"] - B * 0.6)

    def _standing_y(self, x):
        for p in self.plats:
            if p["x"] - 5 <= x <= p["x"] + p["w"] + 5:
                return p["y"]
        return self.y

    def seg_steps(self, fail):
        n = self.rng.randint(3, 5)
        for i in range(n):
            dy = self.rng.choice([-1, 0, 1]) * B * 0.5
            p = self._plat(self.x + 2 * B, self.y + dy, 1)
            self.jump_to(p["x"] + B * 0.5, p["y"], apex=1.1 * B)
        land = self._plat(self.x + 2 * B, self.y, 4)
        self.jump_to(land["x"] + B * 0.6, land["y"])
        self.run_to(land["x"] + land["w"] - B * 0.6)

    def seg_tramp(self, fail):
        pad_x = self.x + B * 0.5
        base = self._plat(self.x - B * 0.5, self.y, 3)
        self.tramps.append({"x": pad_x + B * 0.5, "y": self.y})
        self.run_to(pad_x + B * 0.5)
        hi = self._plat(self.x + 3 * B, self.y - 4 * B, 4)
        self.events.append((self.t, "boing", {}))
        self.ev("tramp")
        self.jump_to(hi["x"] + B * 0.8, hi["y"], apex=1.6 * B, sound="boing")
        self.run_to(hi["x"] + hi["w"] - B * 0.6)
        down = self._plat(self.x + 3 * B, self.y + 2 * B, 4)
        self.jump_to(down["x"] + B * 0.6, down["y"])
        self.run_to(down["x"] + down["w"] - B * 0.6)
        del base

    def seg_kill(self, fail):
        p = self._plat(self.x + B * 0.6, self.y, 7)
        kx = p["x"] + 3 * B
        self.kills.append({"x": kx, "y": p["y"] - B * 0.5, "w": B, "h": B * 0.5})
        self.run_to(kx - B * 1.3)
        if fail:
            self.run_to(kx - B * 0.2)
            self.die(p["x"] + B * 0.6, p["y"], how="zap")
            self.run_to(kx - B * 1.3)
        self.jump_to(kx + B * 2.0, p["y"], apex=1.3 * B)
        self.run_to(p["x"] + p["w"] - B * 0.6)

    def seg_mover(self, fail):
        span = self.rng.choice([4, 5]) * B
        period = self.rng.uniform(2.6, 3.4)
        left_end = self.x + B * 0.9
        mv = {"xa": left_end, "xb": left_end + span, "y": self.y, "w": 2 * B, "P": period, "t0": self.t}
        self.movers.append(mv)
        far = self._plat(mv["xb"] + 2 * B + B * 0.2, self.y, 4)
        # wait until the platform is back at the left end, then hop on, ride, hop off
        k = math.ceil((self.t + 0.3 - mv["t0"]) / period)
        t_on = mv["t0"] + k * period
        self.ev("wait")
        self.wait(t_on - self.t - 0.35)
        self.jump_to(left_end + B, self.y, apex=0.9 * B)
        ride = period / 2
        self.moves.append((self.t, self.t + ride, "ride", {"mv": mv, "off": B, "y": self.y}))
        self.t += ride
        self.x = mv["xb"] + B
        self.jump_to(far["x"] + B * 0.6, far["y"])
        self.run_to(far["x"] + far["w"] - B * 0.6)

    def seg_hammer(self, fail):
        p = self._plat(self.x + B * 0.6, self.y, 7)
        hx = p["x"] + 3.5 * B
        period = self.rng.uniform(1.8, 2.4)
        hm = {"x": hx, "y": p["y"] - 5 * B, "L": 4.2 * B, "P": period, "t0": self.t}
        self.hammers.append(hm)
        self.run_to(hx - 2 * B)
        # the hammer is "away" when sin(phase) is near +-1; cross when it swings out to the right
        def safe_after(t):
            k = math.ceil((t - hm["t0"]) / period - 0.25)
            return hm["t0"] + (k + 0.25) * period
        if fail:
            self.ev("hammer")
            t_hit = safe_after(self.t) + period / 2 - 0.45
            self.wait(max(0, t_hit - self.t - 0.6))
            self.run_to(hx - B * 0.4)
            self.moves.append((self.t, self.t + 0.8, "knock", {"x": self.x, "y": self.y}))
            self.t += 0.8
            self.x, self.y = self.x + 2.5 * B, self.y + 7 * B
            self.die(p["x"] + B * 0.6, p["y"], how="bonk")
            self.run_to(hx - 2 * B)
        t_go = safe_after(self.t + 0.2)
        self.ev("hammer")
        self.wait(t_go - self.t - 0.35)
        self.run_to(p["x"] + p["w"] - B * 0.6)

    def checkpoint(self, n):
        cp = self._plat(self.x + 2 * B, self.y, 5, "check")
        self.jump_to(cp["x"] + B * 0.6, cp["y"])
        self.run_to(cp["x"] + B * 2.5)
        self.checks.append({"x": cp["x"] + B * 2.5, "y": cp["y"], "n": n, "t": self.t})
        self.stage_x.append(self.t)
        self.ev("check", n=n)
        self.run_to(cp["x"] + cp["w"] - B * 0.6)

    def build(self):
        kinds = ["gap", "steps", "tramp", "kill", "mover", "hammer"]
        fails = set(self.rng.sample(range(1, self.stages), max(1, self.stages // 3)))
        self.ev("start")
        theme = 0
        for s in range(1, self.stages + 1):
            if self.theme_every and s > 1 and (s - 1) % self.theme_every == 0:
                theme = (theme + 1) % len(THEMES)
                self.theme_at.append((self.x, theme))
                self.ev("world", name=THEMES[theme]["name"])
            options = [k2 for k2 in kinds if k2 != getattr(self, "_last", None)]
            k = self.rng.choice(options) if s > 1 else "gap"
            self._last = k
            getattr(self, "seg_" + k)(s in fails and k in ("gap", "kill", "hammer"))
            self.checkpoint(s)
        fin = self._plat(self.x + 2 * B, self.y, 8, "finish")
        self.jump_to(fin["x"] + B * 0.6, fin["y"])
        self.run_to(fin["x"] + 4 * B)
        self.finish = {"x": fin["x"] + 4 * B, "y": fin["y"], "t": self.t}
        self.ev("finish")
        self.wait(3.5)
        self.events.sort(key=lambda e: e[0])

    # -- hero state at time t
    def hero(self, t):
        for t0, t1, kind, d in self.moves:
            if t0 <= t < t1:
                u = (t - t0) / (t1 - t0)
                if kind == "run":
                    return d["x0"] + (d["x1"] - d["x0"]) * u, d["y"], "run", (t - t0)
                if kind == "idle":
                    return d["x"], d["y"], "idle", t - t0
                if kind == "jump":
                    tt = t - t0
                    x = d["x0"] + (d["x1"] - d["x0"]) * u
                    if tt < d["tu"]:
                        y = d["y0"] - (d["y0"] - d["top"]) * (1 - (1 - tt / d["tu"]) ** 2)
                    else:
                        y = d["top"] + 0.5 * G * (tt - d["tu"]) ** 2
                    return x, y, "jump", tt
                if kind == "ride":
                    mv = d["mv"]
                    return mover_x(mv, t) + d["off"], d["y"], "idle", t - t0
                if kind == "knock":
                    return d["x"] + 2.5 * B * u, d["y"] - math.sin(u * math.pi) * 2 * B + 7 * B * u * u, "spin", t - t0
                if kind == "dead":
                    return d["x"], d["y"], "dead", t - t0
                if kind == "spawn":
                    return d["x"], d["y"], "spawn", t - t0
        t0, t1, kind, d = self.moves[-1]
        return d.get("x", d.get("x1", 0)), d.get("y", 0), "idle", t - t1


def mover_x(mv, t):
    ph = ((t - mv["t0"]) / mv["P"]) % 1.0
    return mv["xa"] + (mv["xb"] - mv["xa"]) * (0.5 - 0.5 * math.cos(2 * math.pi * ph))


def hammer_angle(hm, t):
    return math.sin(2 * math.pi * (t - hm["t0"]) / hm["P"]) * 1.15


# ------------------------------------------------------------------ commentary

LINES = {
    "start": ["Can {name} beat this obby? Let's go!", "Here we go! Lava obby time!", "Ready, set, parkour!"],
    "fail": ["Oh no! Into the lava!", "Nooo! So close!", "Oops! Let's try that again!", "Whoa, that was tricky!",
             "Aww, almost had it!"],
    "respawn": ["Back to the checkpoint!", "Okay, one more try!", "We never give up!"],
    "tramp": ["Boing! Super jump!", "Trampoline! Up we go!", "Look how high!"],
    "wait": ["Wait for it, wait for it...", "Timing is everything!", "Patience, patience..."],
    "hammer": ["Watch out for the hammer!", "Careful, careful...", "Run, run, run!"],
    "check": ["Checkpoint! Nice!", "Stage clear!", "Yes! We made it!", "Great jumping!"],
    "world": ["Whoa! Welcome to {world}!", "A brand new world! {world}!"],
    "finish": ["We did it! Obby complete!", "Champion! We beat the obby!"],
}


def commentary(level, rng, name, long=False):
    """Pick which events get a spoken line, so lines never overlap. Gemini could rewrite them; templates are safe."""
    plan, busy_until, used = [], -1.0, {}
    for t, kind, info in level.events:
        if kind not in LINES:
            continue
        if kind == "check" and rng.random() < (0.7 if long else 0.45):
            continue
        if kind == "respawn" and rng.random() < 0.5:
            continue
        if t < busy_until and kind not in ("finish", "fail"):
            continue
        pool = LINES[kind]
        i = used.get(kind, rng.randrange(len(pool)))
        used[kind] = i + 1
        text = pool[i % len(pool)].format(name=name.title(), world=info.get("name", "").title())
        tt = max(0.3, t - (0.1 if kind != "fail" else -0.15), busy_until + 0.05)
        plan.append((tt, text))
        busy_until = tt + 0.42 * len(text.split()) + 0.6
    return plan


# ------------------------------------------------------------------ drawing

def _shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def draw_block(s, x, y, w, h, col, depth=18):
    top = _shade(col, 1.25)
    side = _shade(col, 0.7)
    pygame.draw.polygon(s, top, [(x, y), (x + depth, y - depth), (x + w + depth, y - depth), (x + w, y)])
    pygame.draw.polygon(s, side, [(x + w, y), (x + w + depth, y - depth), (x + w + depth, y + h - depth), (x + w, y + h)])
    pygame.draw.rect(s, col, (x, y, w, h))
    for gx in range(int(x + B * 0.5), int(x + w), int(B * 0.5) or 1):
        pygame.draw.line(s, _shade(col, 0.88), (gx, y + 4), (gx, y + h - 4), 2)
    pygame.draw.rect(s, _shade(col, 0.55), (x, y, w, h), 3)


def draw_hero(s, x, y, state, tt, shirt, scale, t, name_font, name):
    """Blocky original hero standing with feet at (x, y)."""
    if state == "dead":
        return
    k = scale
    sq = 1.0
    if state == "jump":
        sq = 1.06
    leg = 34 * k
    swing = math.sin(tt * 18) * (0.6 if state == "run" else 0.0)
    if state == "jump":
        swing = 0.5
    spin = state == "spin"
    pants = (40, 60, 120)
    skin = (255, 214, 170)
    hip = (x, y - leg * sq)
    for sgn in (-1, 1):  # legs
        a = swing * sgn
        fx, fy = hip[0] + math.sin(a) * leg, hip[1] + math.cos(a) * leg
        pygame.draw.line(s, pants, (hip[0] + sgn * 8 * k, hip[1]), (fx + sgn * 8 * k, fy), int(16 * k))
        pygame.draw.rect(s, (30, 30, 40), (fx + sgn * 8 * k - 9 * k, fy - 6 * k, 18 * k, 10 * k))
    body = pygame.Rect(0, 0, 46 * k, 50 * k)
    body.midbottom = (x, hip[1] + 4)
    pygame.draw.rect(s, shirt, body, border_radius=int(6 * k))
    pygame.draw.rect(s, _shade(shirt, 0.6), body, 3, border_radius=int(6 * k))
    for sgn in (-1, 1):  # arms
        a = -swing * sgn * 1.2 + (2.6 * sgn if state == "jump" else 0) * 0.6
        if state in ("idle", "spawn") and t % 4 < 0.6 and sgn > 0:
            a = 2.6 + math.sin(t * 20) * 0.4      # little wave while waiting
        sx0, sy0 = x + sgn * 26 * k, body.top + 8 * k
        ex, ey = sx0 + math.sin(a) * 34 * k * sgn, sy0 + math.cos(a) * 34 * k
        pygame.draw.line(s, shirt, (sx0, sy0), (ex, ey), int(14 * k))
        pygame.draw.circle(s, skin, (ex, ey), int(7 * k))
    hs = 44 * k
    head = pygame.Rect(0, 0, hs, hs)
    head.midbottom = (x, body.top + 2)
    if spin:
        surf = pygame.Surface((hs + 8, hs + 8), pygame.SRCALPHA)
        pygame.draw.rect(surf, skin, (4, 4, hs, hs), border_radius=int(8 * k))
        surf = pygame.transform.rotate(surf, tt * 720)
        s.blit(surf, surf.get_rect(center=head.center))
    else:
        pygame.draw.rect(s, skin, head, border_radius=int(8 * k))
        pygame.draw.rect(s, (200, 150, 110), head, 3, border_radius=int(8 * k))
        blink = (t % 3.1) < 0.12
        for sgn in (-1, 1):
            ex, ey = head.centerx + sgn * 10 * k, head.centery - 3 * k
            if blink:
                pygame.draw.line(s, (40, 30, 30), (ex - 5 * k, ey), (ex + 5 * k, ey), 3)
            else:
                pygame.draw.circle(s, (40, 30, 30), (ex, ey), int(5 * k))
                pygame.draw.circle(s, (255, 255, 255), (ex - 2 * k, ey - 2 * k), max(1, int(2 * k)))
        pygame.draw.arc(s, (120, 40, 40), (head.centerx - 10 * k, head.centery + 2 * k, 20 * k, 12 * k), math.pi, 2 * math.pi, 3)
        pygame.draw.rect(s, _shade(shirt, 0.8), (head.left - 2, head.top - 6 * k, hs + 4, 12 * k), border_radius=4)  # cap
    tag = name_font.render(name, True, (255, 255, 255))
    s.blit(tag, tag.get_rect(midbottom=(x, head.top - 8 * k)))


def render(level, out_v, vertical, seed, name, shirt, title, total):
    pygame.init()
    W, H = (config.SW, config.SH) if vertical else (config.W, config.H)
    zoom = 1.75 if vertical else 1.05
    s = pygame.Surface((W, H))
    rng = random.Random(seed)
    clouds = [(rng.uniform(0, 30000), rng.uniform(-900, -200), rng.uniform(0.5, 1.0)) for _ in range(45)]
    towers = [(rng.uniform(0, 40000), rng.uniform(3, 9), rng.randrange(5)) for _ in range(45)]
    stars = [(rng.uniform(0, W), rng.uniform(0, H * 0.7)) for _ in range(140)]
    f_hud = marble._font(int(56 * (W / 1080 if vertical else 0.9)))
    f_title = marble._font(int(88 * (W / 1080 if vertical else 0.9)))
    f_cap = marble._font(int(64 * (W / 1080 if vertical else 0.85)))
    f_name = marble._font(int(20 * zoom))
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r",
                           str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt",
                           "yuv420p", str(out_v)], stdin=subprocess.PIPE)
    cam = None
    coins_got = 0
    coin_times = sorted(c["t"] for c in level.coins)
    particles = []
    caps = level.captions
    n = int(total * FPS)
    for fi in range(n):
        t = fi / FPS
        hx, hy, state, tt = level.hero(t)
        target = (hx + (W * 0.12 if not vertical else W * 0.08) / zoom, hy - (H * 0.04 if vertical else H * 0.05) / zoom)
        cam = target if cam is None else (cam[0] + (target[0] - cam[0]) * 0.12, cam[1] + (target[1] - cam[1]) * 0.08)
        theme = 0
        for x_at, th in level.theme_at:
            if hx >= x_at:
                theme = th
        T = THEMES[theme]
        X = lambda wx: (wx - cam[0]) * zoom + W / 2
        Y = lambda wy: (wy - cam[1]) * zoom + H / 2
        # sky
        top, bot = T["sky"]
        for yy in range(0, H, 8):
            k = yy / H
            pygame.draw.rect(s, [int(top[i] + (bot[i] - top[i]) * k) for i in range(3)], (0, yy, W, 8))
        if T["name"] == "SPACE WORLD":
            for sx_, sy_ in stars:
                pygame.draw.circle(s, (255, 255, 255), (int((sx_ - cam[0] * 0.05) % W), sy_), 2)
        for tx, th_, c in towers:  # distant block towers (parallax)
            px = (tx - cam[0] * 0.3) % (W + 600) - 300
            col = _shade(T["blocks"][c], 0.55 if T["name"] != "SPACE WORLD" else 0.4)
            col = tuple(int(v * 0.3 + bb * 0.7) for v, bb in zip(col, bot))
            hgt = th_ * 60 * zoom
            pygame.draw.rect(s, col, (px, H * 0.72 - hgt - (cam[1] * 0.1), 70 * zoom, hgt + H))
        for cx, cy, cs in clouds:
            px = (cx - cam[0] * 0.5) % (W + 800) - 400
            py = Y(cy) * 0.5 + H * 0.15
            for dx, dy, r in ((0, 0, 50), (45, -15, 60), (95, 0, 48)):
                pygame.draw.circle(s, (255, 255, 255), (px + dx * cs * zoom, py + dy * cs * zoom), r * cs * zoom)
        # hazard
        hz = Y(level_hazard_y(level))
        hcol = (255, 90, 30) if T["hazard"] == "lava" else (40, 140, 255)
        pts = [(x, hz + math.sin(x / 60 + t * 3) * 10) for x in range(0, W + 40, 40)]
        pygame.draw.polygon(s, hcol, pts + [(W, H), (0, H)])
        pygame.draw.lines(s, _shade(hcol, 1.3) if T["hazard"] == "lava" else (200, 230, 255), False, pts, 6)
        if T["hazard"] == "lava":
            for i in range(10):
                bx = (i * 173 + t * 40) % W
                pygame.draw.circle(s, (255, 200, 60), (bx, hz + 30 + (i * 37) % 80), 8 + (i % 3) * 3)
        # platforms
        for p in level.plats:
            sx0 = X(p["x"])
            if sx0 > W + 50 or sx0 + p["w"] * zoom < -80:
                continue
            col = (255, 255, 255) if p["kind"] in ("check", "start") else (255, 215, 64) if p["kind"] == "finish" \
                else T["blocks"][p["c"] % 5]
            draw_block(s, sx0, Y(p["y"]), p["w"] * zoom, B * zoom, col, int(18 * zoom))
        for mv in level.movers:
            mx = mover_x(mv, t)
            draw_block(s, X(mx), Y(mv["y"]), mv["w"] * zoom, B * 0.5 * zoom, (255, 160, 0), int(14 * zoom))
            pygame.draw.polygon(s, (255, 255, 255), [(X(mx) + 30, Y(mv["y"]) + 22), (X(mx) + 50, Y(mv["y"]) + 12), (X(mx) + 50, Y(mv["y"]) + 32)])
        for tp in level.tramps:
            bounce = 1 + 0.3 * math.sin(t * 12)
            pygame.draw.rect(s, (60, 60, 60), (X(tp["x"]) - 50 * zoom, Y(tp["y"]) - 18 * zoom, 100 * zoom, 18 * zoom))
            pygame.draw.ellipse(s, (0, 230, 118), (X(tp["x"]) - 55 * zoom, Y(tp["y"]) - 30 * zoom * bounce, 110 * zoom, 22 * zoom))
        for kb in level.kills:
            glow = 150 + int(100 * abs(math.sin(t * 6)))
            pygame.draw.rect(s, (255, 30, 60), (X(kb["x"]), Y(kb["y"]), kb["w"] * zoom, kb["h"] * zoom))
            pygame.draw.rect(s, (255, glow, glow), (X(kb["x"]), Y(kb["y"]), kb["w"] * zoom, kb["h"] * zoom), 4)
        for hm in level.hammers:
            a = hammer_angle(hm, t)
            px_, py_ = X(hm["x"]), Y(hm["y"])
            ex_, ey_ = px_ + math.sin(a) * hm["L"] * zoom, py_ + math.cos(a) * hm["L"] * zoom
            pygame.draw.line(s, (90, 90, 100), (px_, py_), (ex_, ey_), int(12 * zoom))
            head = pygame.Surface((int(150 * zoom), int(80 * zoom)), pygame.SRCALPHA)
            head.fill((230, 60, 60))
            pygame.draw.rect(head, (255, 255, 255), head.get_rect(), 5)
            head = pygame.transform.rotate(head, -math.degrees(a))
            s.blit(head, head.get_rect(center=(ex_, ey_)))
            pygame.draw.circle(s, (60, 60, 70), (px_, py_), int(16 * zoom))
        for cp in level.checks:
            up = 1 if t >= cp["t"] else 0
            fx, fy = X(cp["x"]), Y(cp["y"])
            pygame.draw.line(s, (80, 80, 80), (fx, fy), (fx, fy - 150 * zoom), 6)
            pygame.draw.polygon(s, (0, 200, 83) if up else (200, 200, 200),
                                [(fx, fy - 150 * zoom), (fx + 70 * zoom, fy - 128 * zoom), (fx, fy - 106 * zoom)])
        if hasattr(level, "finish"):
            fx, fy = X(level.finish["x"]), Y(level.finish["y"])
            trophy = [(fx - 40, fy - 200), (fx + 40, fy - 200), (fx + 28, fy - 140), (fx - 28, fy - 140)]
            pygame.draw.polygon(s, (255, 215, 0), [(px * 1, py) for px, py in trophy])
            pygame.draw.rect(s, (255, 190, 0), (fx - 12, fy - 140, 24, 60))
            pygame.draw.rect(s, (180, 120, 0), (fx - 40, fy - 85, 80, 20))
        for c in level.coins:
            if t >= c["t"]:
                continue
            cx, cy = X(c["x"]), Y(c["y"])
            if -50 < cx < W + 50:
                wv = abs(math.cos(t * 4 + c["x"])) * 26 * zoom + 4
                pygame.draw.ellipse(s, (255, 200, 0), (cx - wv, cy - 26 * zoom, wv * 2, 52 * zoom))
                pygame.draw.ellipse(s, (255, 240, 120), (cx - wv * 0.5, cy - 18 * zoom, wv, 36 * zoom))
        while coin_times and coin_times[0] <= t:
            coin_times.pop(0)
            coins_got += 1
            particles += [[hx, hy - 120, rng.uniform(-200, 200), rng.uniform(-400, -100), 0.5, (255, 220, 0)] for _ in range(8)]
        # hero + effects
        if state == "dead":
            if tt < 0.05:
                particles += [[hx, hy - 60, rng.uniform(-500, 500), rng.uniform(-700, -100), 0.8, (255, 140, 0)] for _ in range(40)]
        elif state == "spawn":
            if tt < 0.04:
                particles += [[hx, hy - 60, rng.uniform(-300, 300), rng.uniform(-300, 300), 0.5, (255, 255, 255)] for _ in range(30)]
            if int(tt * 12) % 2 == 0:
                draw_hero(s, X(hx), Y(hy), "idle", tt, shirt, zoom, t, f_name, name)
        else:
            draw_hero(s, X(hx), Y(hy), state, tt, shirt, zoom, t, f_name, name)
        if t >= getattr(level, "finish", {"t": 1e9})["t"]:
            if int(t * FPS) % 3 == 0:
                particles += [[cam[0] + rng.uniform(-W / 2, W / 2) / zoom, cam[1] - H / 2 / zoom, rng.uniform(-80, 80),
                               rng.uniform(100, 300), 2.5, rng.choice(SHIRTS)] for _ in range(6)]
        for p in particles:
            p[0] += p[2] / FPS
            p[1] += p[3] / FPS
            p[3] += 900 / FPS
            p[4] -= 1 / FPS
            if p[4] > 0:
                pygame.draw.rect(s, p[5], (X(p[0]), Y(p[1]), 12 * zoom, 12 * zoom))
        particles = [p for p in particles if p[4] > 0][-600:]
        # HUD
        stage = sum(1 for cp in level.checks if t >= cp["t"])
        marble._center_text(s, f_hud, f"STAGE {min(stage + 1, level.stages)}/{level.stages}", (W // 2, 70 if not vertical else 150), (255, 255, 255))
        coin_txt = f_hud.render(f"x {coins_got}", True, (255, 255, 255))
        cx0 = 40 if not vertical else 60
        cyy = 60 if not vertical else 250
        pygame.draw.circle(s, (255, 200, 0), (cx0 + 25, cyy + 30), 24)
        s.blit(coin_txt, (cx0 + 60, cyy))
        fl = f_hud.render(f"FALLS: {sum(1 for e in level.events if e[1] == 'fail' and e[0] <= t)}", True, (255, 120, 120))
        s.blit(fl, fl.get_rect(topright=(W - 40, cyy)))
        if t < 3.2:
            marble._center_text(s, f_title, title, (W // 2, int(H * (0.3 if vertical else 0.22))), (255, 214, 10))
        for c in caps:
            if c[0] <= t < c[1]:
                marble._center_text(s, f_cap, c[2].upper(), (W // 2, int(H * (0.82 if vertical else 0.88))), (255, 255, 255))
        if t >= getattr(level, "finish", {"t": 1e9})["t"]:
            marble._center_text(s, f_title, "OBBY COMPLETE!", (W // 2, int(H * 0.35)), (255, 214, 10))
        ff.stdin.write(pygame.image.tostring(s, "RGB"))
        if fi == int(min(total * 0.4, 14) * FPS):
            pygame.image.save(s, str(Path(out_v).with_name("thumb_src.png")))
    ff.stdin.close()
    ff.wait()


def level_hazard_y(level):
    if not hasattr(level, "_hz"):
        level._hz = max(p["y"] for p in level.plats) + 5 * B
    return level._hz


# ------------------------------------------------------------------ one video

def make(out, work, seed, vertical=True, stages=None, minutes=None):
    rng = random.Random(seed)
    work.mkdir(parents=True, exist_ok=True)
    if stages is None:
        stages = 7 if vertical else 60
    name = rng.choice(NAMES)
    shirt = rng.choice(SHIRTS)
    level = Level(rng, stages, theme_every=None if vertical else 10)
    if minutes and not vertical:  # trim stages to fit the target length
        while level.t > minutes * 60 + 20 and stages > 10:
            stages -= 4
            level = Level(random.Random(seed), stages, theme_every=10)
    if vertical:
        while level.t > 58 and stages > 4:
            stages -= 1
            level = Level(random.Random(seed), stages)
    total = level.t
    plan = commentary(level, rng, name, long=not vertical)
    # voice
    os_voice = __import__("os").environ
    os_voice.setdefault("VOICE", "en-US-AnaNeural")
    os_voice.setdefault("VOICE_RATE", "+12%")
    sound = np.zeros(int(SR * (total + 2)), np.float32)
    caps = []
    vo = np.zeros_like(sound)
    for i, (t, text) in enumerate(plan):
        wav = work / "voice" / f"l{i:03d}.wav"
        dur = voice.speak(text, wav)
        from .storybook import _read_wav
        v = _read_wav(wav)
        a = int(t * SR)
        if a >= len(vo) - SR // 2:
            continue
        v = v[:len(vo) - a]
        vo[a:a + len(v)] += v
        caps.append((t, t + max(1.2, dur + 0.3), text))
    level.captions = caps
    title = "CAN WE BEAT THIS OBBY?" if vertical else "100% OBBY CHALLENGE"
    vid = work / "obby_v.mp4"
    render(level, vid, vertical, seed, name, shirt, title, total)
    fx = sfx()
    for t, kind, info in level.events:
        key = {"jump": "jump", "land": "land", "coin": "coin", "boing": "boing", "fail": "fall", "respawn": "poof",
               "check": "check", "finish": "win", "world": "whoosh"}.get(kind)
        if not key:
            continue
        a = int(t * SR)
        x = fx[key]
        g = 0.5 if kind in ("land", "coin") else 0.8
        sound[a:a + len(x)] += x[:len(sound) - a] * g
        if kind == "fail" and info.get("how") == "lava":
            y = fx["splash"]
            b = a + int(0.35 * SR)
            sound[b:b + len(y)] += y[:len(sound) - b]
    music = chiptune(total + 1, seed)
    music = np.pad(music, (0, max(0, len(sound) - len(music))))[:len(sound)]
    env = np.convolve(np.abs(vo), np.ones(4800) / 4800, mode="same")
    duck = 1 - 0.6 * np.clip(env * 10, 0, 1)
    mixd = music * 0.55 * duck + sound * 0.7 + vo * 1.35
    mixd = np.tanh(mixd * 1.05) * 0.9
    wavp = work / "obby.wav"
    import wave
    with wave.open(str(wavp), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.stack([mixd, mixd], 1) * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(vid), "-i", str(wavp), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
    vid.unlink(missing_ok=True)
    wavp.unlink(missing_ok=True)
    deaths = sum(1 for e in level.events if e[1] == "fail")
    return {"length": total, "thumb": work / "thumb_src.png", "summary": f"{stages} stages, {deaths} falls",
            "name": name, "stages": stages, "deaths": deaths}
