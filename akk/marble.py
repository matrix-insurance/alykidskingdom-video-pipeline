"""Original marble race videos with ASMR sounds (no downloaded footage, no copyright issues).

Every race is a new random course: peg fields, zig-zag ramps, funnels, spinners and bumpers. The camera follows
the leader, a live ranking sits on top, and every hit makes a soft glassy ASMR "tink". All sound is generated here.
"""
import math
import os
import random
import subprocess
import wave
from pathlib import Path

import numpy as np

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402
import pymunk  # noqa: E402

from . import config  # noqa: E402

SR = 48000
FPS = 60          # physics + video frame rate (smooth motion is the point of these videos)
WORLD_W = 1080
R = 24            # marble radius

MARBLES = [
    ("RED", (235, 64, 64)), ("BLUE", (52, 120, 246)), ("GREEN", (46, 194, 96)), ("YELLOW", (250, 204, 21)),
    ("PURPLE", (155, 89, 230)), ("ORANGE", (249, 128, 30)), ("PINK", (244, 114, 182)), ("CYAN", (34, 211, 238)),
    ("WHITE", (240, 240, 245)), ("BLACK", (45, 45, 55)), ("LIME", (163, 230, 53)), ("BROWN", (150, 95, 55)),
]
THEMES = [  # background top, bottom, track color, peg color
    ((24, 26, 52), (58, 40, 96), (255, 255, 255), (255, 214, 10)),
    ((10, 40, 60), (14, 90, 110), (230, 250, 255), (255, 120, 170)),
    ((40, 20, 50), (110, 40, 80), (255, 240, 220), (120, 220, 255)),
    ((12, 50, 30), (30, 110, 70), (255, 255, 230), (255, 160, 60)),
]

CT_MARBLE, CT_STATIC, CT_SPIN = 1, 2, 3


# ------------------------------------------------------------------ sounds (synthesised, ASMR style)

def _tink(freq, dur=0.18, noise=0.15):
    t = np.arange(int(SR * dur)) / SR
    env = np.exp(-t * 38)
    s = (np.sin(2 * np.pi * freq * t) + 0.45 * np.sin(2 * np.pi * freq * 2.76 * t) * np.exp(-t * 60)
         + 0.25 * np.sin(2 * np.pi * freq * 5.4 * t) * np.exp(-t * 90))
    s += np.random.default_rng(int(freq)).standard_normal(len(t)) * noise * np.exp(-t * 300)
    return (s * env).astype(np.float32)


def _clack(freq=900):
    t = np.arange(int(SR * 0.09)) / SR
    s = np.sin(2 * np.pi * freq * t) * np.exp(-t * 70) + np.random.default_rng(3).standard_normal(len(t)) * 0.4 * np.exp(-t * 400)
    return s.astype(np.float32)


def _chime(freqs, step=0.11, dur=1.4):
    out = np.zeros(int(SR * (dur + step * len(freqs))), np.float32)
    for i, f in enumerate(freqs):
        t = np.arange(int(SR * dur)) / SR
        s = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2 * t)) * np.exp(-t * 3.2)
        a = int(i * step * SR)
        out[a:a + len(s)] += s.astype(np.float32) * 0.5
    return out


class Sound:
    def __init__(self, seconds):
        self.buf = np.zeros(int(SR * (seconds + 3)), np.float32)
        self.pan = np.zeros_like(self.buf)  # -1 left .. 1 right, mixed later per sample
        self.tinks = [_tink(f) for f in (1800, 2100, 2400, 2700, 3000, 3300, 3700, 4100)]
        self.clacks = [_clack(f) for f in (700, 850, 1000)]
        self.last = {}

    def add(self, sample, t, gain, key=None, gap=0.025):
        if key is not None:
            if t - self.last.get(key, -9) < gap:
                return
            self.last[key] = t
        a = int(t * SR)
        b = min(len(self.buf), a + len(sample))
        if a < len(self.buf):
            self.buf[a:b] += sample[:b - a] * gain

    def save(self, path, ambience=True):
        x = self.buf
        if ambience:  # very soft "room" bed so silence never feels dead
            n = np.random.default_rng(7).standard_normal(len(x)).astype(np.float32)
            n = np.convolve(n, np.ones(60) / 60, mode="same") * 0.012
            x = x + n
        # gentle compression + limiter
        x = np.tanh(x * 1.2) * 0.8
        st = np.stack([x, np.roll(x, 90) * 0.96], 1)
        pcm = (st * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------ course

class Course:
    def __init__(self, rng, theme):
        self.rng, self.theme = rng, theme
        self.space = pymunk.Space()
        self.space.gravity = (0, 980)
        self.space.iterations = 20
        self.statics, self.pegs, self.spinners, self.bumpers = [], [], [], []
        self.y = 260  # build cursor
        self.gate = None

    def seg(self, a, b, r=7, kind="track", elastic=0.55):
        s = pymunk.Segment(self.space.static_body, a, b, r)
        s.elasticity, s.friction, s.collision_type = elastic, 0.35, CT_STATIC
        self.space.add(s)
        self.statics.append((s, kind))
        return s

    def peg(self, x, y, r=11):
        c = pymunk.Circle(self.space.static_body, r, (x, y))
        c.elasticity, c.friction, c.collision_type = 0.75, 0.2, CT_STATIC
        self.space.add(c)
        self.pegs.append(c)

    def start_box(self, n):
        top = 120
        self.seg((40, top), (40, self.y + 40), kind="wall")
        self.seg((WORLD_W - 40, top), (WORLD_W - 40, self.y + 40), kind="wall")
        self.gate = self.seg((40, self.y), (WORLD_W - 40, self.y), r=8, kind="gate")
        self.y += 60

    def walls(self, y0, y1):
        self.seg((14, y0), (14, y1), r=14, kind="wall")
        self.seg((WORLD_W - 14, y0), (WORLD_W - 14, y1), r=14, kind="wall")

    def plinko(self, rows):
        gap = self.rng.choice([92, 100, 110])
        for r in range(rows):
            off = gap / 2 if r % 2 else 0
            x = 60 + off
            while x < WORLD_W - 50:
                self.peg(x, self.y)
                x += gap
            self.y += 86
        self.y += 40

    def zigzag(self, n):
        drop = self.rng.choice([150, 180, 210])
        for i in range(n):
            if i % 2 == 0:
                self.seg((20, self.y), (WORLD_W - 150, self.y + drop))
            else:
                self.seg((WORLD_W - 20, self.y), (150, self.y + drop))
            self.y += drop + 120
        self.y += 20

    def funnel(self):
        gap = self.rng.choice([70, 80, 95])
        h = 300
        self.seg((20, self.y), (WORLD_W / 2 - gap / 2, self.y + h))
        self.seg((WORLD_W - 20, self.y), (WORLD_W / 2 + gap / 2, self.y + h))
        self.y += h + 140

    def add_spinners(self, count):
        xs = np.linspace(WORLD_W / (count + 1), WORLD_W - WORLD_W / (count + 1), count)
        for i, x in enumerate(xs):
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = (float(x), self.y + 90)
            body.angular_velocity = (1.6 + self.rng.random() * 1.2) * (1 if i % 2 else -1)
            L = min(150, WORLD_W / (count + 1) * 0.85)
            arms = []
            for k in range(2):
                ang = k * math.pi / 2
                a = (math.cos(ang) * L, math.sin(ang) * L)
                s = pymunk.Segment(body, (-a[0], -a[1]), a, 8)
                s.elasticity, s.friction, s.collision_type = 0.6, 0.3, CT_SPIN
                arms.append(s)
            self.space.add(body, *arms)
            self.spinners.append((body, arms, L))
        self.y += 300

    def add_bumpers(self, count):
        for _ in range(count):
            x = self.rng.uniform(150, WORLD_W - 150)
            c = pymunk.Circle(self.space.static_body, 34, (x, self.y + self.rng.uniform(0, 160)))
            c.elasticity, c.friction, c.collision_type = 1.15, 0.1, CT_STATIC
            self.space.add(c)
            self.bumpers.append(c)
        self.y += 320

    def stairs(self):
        step_w, step_h = 160, 70
        x, left = 20, self.rng.random() < 0.5
        for i in range(6):
            xx = x + i * step_w if left else WORLD_W - 20 - (i + 1) * step_w
            self.seg((xx, self.y), (xx + step_w, self.y + 30))
            self.y += step_h
        self.y += 140

    def build(self, sections, n_marbles):
        self.start_box(n_marbles)
        y0 = self.y - 100
        makers = [lambda: self.plinko(self.rng.randint(5, 8)), lambda: self.zigzag(self.rng.randint(3, 5)),
                  self.funnel, lambda: self.add_spinners(self.rng.randint(2, 3)), lambda: self.add_bumpers(self.rng.randint(3, 5)),
                  self.stairs]
        last = None
        for _ in range(sections):
            m = self.rng.randrange(len(makers))
            if m == last:
                m = (m + 1) % len(makers)
            makers[m]()
            last = m
        self.funnel()
        self.finish_y = self.y + 120
        self.walls(y0, self.finish_y + 600)
        self.seg((14, self.finish_y + 560), (WORLD_W - 14, self.finish_y + 560), r=10, kind="floor", elastic=0.2)
        return self


# ------------------------------------------------------------------ race

def _font(size):
    return pygame.font.Font(config.first_existing(config.HEAD_FONT_CANDIDATES), size)


def _gradient(w, h, top, bottom):
    surf = pygame.Surface((w, h))
    for y in range(h):
        k = y / max(1, h - 1)
        pygame.draw.line(surf, [int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)], (0, y), (w, y))
    return surf


def _marble_sprite(color, r):
    size = r * 2 + 4
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    c = (size // 2, size // 2)
    pygame.draw.circle(s, (0, 0, 0, 90), (c[0] + 2, c[1] + 3), r)
    pygame.draw.circle(s, color, c, r)
    dark = tuple(int(v * 0.65) for v in color)
    pygame.draw.circle(s, dark, c, r, 3)
    for k in range(6):  # soft glossy highlight
        rr = int(r * (0.55 - k * 0.07))
        a = 40 + k * 25
        pygame.draw.circle(s, (255, 255, 255, a), (c[0] - r // 3, c[1] - r // 3), max(2, rr))
    return s


def race(out_mp4, work, seed, vertical=True, n_marbles=8, sections=None, title="WHICH MARBLE WINS?",
         subtitle="", max_seconds=58, round_label="", names=None):
    """Simulates and renders one race. Returns dict with order, winner, length, thumbnail frame path."""
    rng = random.Random(seed)
    W, H = (config.SW, config.SH) if vertical else (config.W, config.H)
    theme = rng.choice(THEMES)
    sections = sections or (rng.randint(10, 12) if vertical else rng.randint(12, 15))
    course = Course(rng, theme).build(sections, n_marbles)
    space = course.space
    picks = [m for m in MARBLES if m[0] in names] if names else rng.sample(MARBLES, n_marbles)
    n_marbles = len(picks)

    marbles = []
    for i, (name, color) in enumerate(picks):
        body = pymunk.Body(1, pymunk.moment_for_circle(1, 0, R))
        body.position = (90 + (i % 8) * ((WORLD_W - 180) / 7) + rng.uniform(-6, 6), 160 + (i // 8) * 55)
        shape = pymunk.Circle(body, R)
        shape.elasticity, shape.friction, shape.collision_type = 0.6, 0.3, CT_MARBLE
        space.add(body, shape)
        marbles.append({"name": name, "color": color, "body": body, "shape": shape, "done": None,
                        "sprite": _marble_sprite(color, R), "still": 0.0})

    est = max_seconds + 6
    snd = Sound(est + 10)
    t_now = [0.0]
    by_shape = {m["shape"]: i for i, m in enumerate(marbles)}

    def on_hit(arbiter, space_, data):
        imp = arbiter.total_impulse.length
        if imp < 60:
            return
        a, b = arbiter.shapes
        gain = min(0.55, 0.05 + imp / 2600)
        if a.collision_type == CT_MARBLE and b.collision_type == CT_MARBLE:
            snd.add(snd.clacks[by_shape.get(a, 0) % 3], t_now[0], gain * 0.8, key=("mm", by_shape.get(a)), gap=0.06)
        else:
            idx = by_shape.get(a, by_shape.get(b, 0))
            snd.add(snd.tinks[(idx + int(imp) // 400) % len(snd.tinks)], t_now[0], gain, key=("h", idx), gap=0.05)

    for ct in (CT_STATIC, CT_SPIN, CT_MARBLE):
        space.on_collision(CT_MARBLE, ct, post_solve=on_hit) if hasattr(space, "on_collision") else \
            setattr(space.add_collision_handler(CT_MARBLE, ct), "post_solve", on_hit)

    # ---------------- rendering setup
    pygame.init()
    screen = pygame.Surface((W, H))
    scale = W / WORLD_W if vertical else 0.72
    view_w = WORLD_W * scale
    off_x = (W - view_w) / 2
    view_h_world = H / scale
    bg = _gradient(W, H, theme[0], theme[1])
    f_title, f_small, f_big, f_rank = _font(int(78 * W / 1080)), _font(int(40 * W / 1080)), _font(int(170 * W / 1080)), _font(int(34 * W / 1080))
    if not vertical:
        f_title, f_small, f_big, f_rank = _font(64), _font(36), _font(150), _font(40)
    sprites = {i: pygame.transform.smoothscale(m["sprite"], (int(m["sprite"].get_width() * scale),) * 2)
               for i, m in enumerate(marbles)}

    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                           "-pix_fmt", "yuv420p", "-r", "30", str(work / f"{Path(out_mp4).stem}_v.mp4")],
                          stdin=subprocess.PIPE)
    cam_y = 0.0
    order = []
    gate_open_t = 3.0
    countdown_beep = _tink(1200, 0.25, 0)
    for k in range(3):
        snd.add(countdown_beep, k * 1.0, 0.35)
    snd.add(_chime([880, 1320]), gate_open_t, 0.5)
    t, frame, end_t = 0.0, 0, None
    thumb_frame = work / f"{Path(out_mp4).stem}_thumb.png"
    dt = 1.0 / FPS
    while True:
        t_now[0] = t
        if course.gate is not None and t >= gate_open_t:
            space.remove(course.gate)
            course.statics = [s for s in course.statics if s[0] is not course.gate]
            course.gate = None
        for _ in range(3):
            space.step(dt / 3)
        # finish + anti-stuck
        for i, m in enumerate(marbles):
            b = m["body"]
            if m["done"] is None and b.position.y > course.finish_y:
                m["done"] = t
                order.append(i)
                snd.add(_chime([1046, 1318, 1568] if len(order) == 1 else [784, 988]), t, 0.55 if len(order) == 1 else 0.3)
            if m["done"] is None and t > gate_open_t + 1:
                m["still"] = m["still"] + dt if b.velocity.length < 25 else 0
                if m["still"] > 1.5:
                    b.apply_impulse_at_local_point((rng.uniform(-250, 250), -380))
                    m["still"] = 0
            if b.position.y < 0 or b.position.x < 0 or b.position.x > WORLD_W:  # safety
                b.position = (WORLD_W / 2, max(200, b.position.y))
        racing = [m for m in marbles if m["done"] is None]
        if end_t is None and (not racing or t > max_seconds - 4.5):
            end_t = t + (4.0 if not racing else 0)
            if racing:  # time is up: rank the rest by how far they got
                for i in sorted([i for i, m in enumerate(marbles) if m["done"] is None],
                                key=lambda i: -marbles[i]["body"].position.y):
                    order.append(i)
                    marbles[i]["done"] = t
                end_t = t + 4.0
        if len(order) == 1 and end_t is None:
            end_t = min(max_seconds, t + 4.5)  # show winner, then end even if others still rolling
        # camera follows the leader
        lead_y = max((m["body"].position.y for m in marbles if m["done"] is None), default=course.finish_y)
        if order and not racing:
            lead_y = course.finish_y
        target = min(max(0.0, lead_y - view_h_world * 0.42), course.finish_y + 600 - view_h_world)
        cam_y += (target - cam_y) * (0.12 if t > 0.1 else 1)

        # ---------------- draw
        screen.blit(bg, (0, 0))
        tc, pc = theme[2], theme[3]
        X = lambda x: off_x + x * scale
        Y = lambda y: (y - cam_y) * scale
        # finish line (checker)
        fy = Y(course.finish_y)
        if -20 < fy < H + 20:
            sq = int(24 * scale)
            for k in range(int(view_w // sq) + 1):
                for row in range(2):
                    col = (255, 255, 255) if (k + row) % 2 else (20, 20, 20)
                    pygame.draw.rect(screen, col, (off_x + k * sq, fy + row * sq, sq, sq))
        for s, kind in course.statics:
            a, b = s.a, s.b
            if max(a.y, b.y) < cam_y - 50 or min(a.y, b.y) > cam_y + view_h_world + 50:
                continue
            col = (255, 120, 120) if kind == "gate" else tc
            pygame.draw.line(screen, col, (X(a.x), Y(a.y)), (X(b.x), Y(b.y)), max(3, int(s.radius * 2 * scale)))
            for p in (a, b):
                pygame.draw.circle(screen, col, (X(p.x), Y(p.y)), max(2, int(s.radius * scale)))
        for c in course.pegs:
            p = c.offset
            if cam_y - 30 < p.y < cam_y + view_h_world + 30:
                pygame.draw.circle(screen, pc, (X(p.x), Y(p.y)), int(c.radius * scale))
                pygame.draw.circle(screen, (255, 255, 255), (X(p.x) - 3, Y(p.y) - 3), max(1, int(c.radius * scale * 0.35)))
        for c in course.bumpers:
            p = c.offset
            if cam_y - 60 < p.y < cam_y + view_h_world + 60:
                pygame.draw.circle(screen, (255, 79, 154), (X(p.x), Y(p.y)), int(c.radius * scale))
                pygame.draw.circle(screen, (255, 255, 255), (X(p.x), Y(p.y)), int(c.radius * scale), 4)
        for body, arms, L in course.spinners:
            if cam_y - L < body.position.y < cam_y + view_h_world + L:
                for s in arms:
                    a = body.local_to_world(s.a)
                    b = body.local_to_world(s.b)
                    pygame.draw.line(screen, (56, 182, 255), (X(a.x), Y(a.y)), (X(b.x), Y(b.y)), max(4, int(16 * scale)))
                pygame.draw.circle(screen, (255, 255, 255), (X(body.position.x), Y(body.position.y)), int(14 * scale))
        for i, m in enumerate(marbles):
            p = m["body"].position
            sp = sprites[i]
            screen.blit(sp, (X(p.x) - sp.get_width() / 2, Y(p.y) - sp.get_height() / 2))
        # HUD
        _hud(screen, W, H, vertical, f_title, f_small, f_rank, title, subtitle, round_label, marbles, order, off_x)
        if t < gate_open_t:
            n = 3 - int(t)
            _center_text(screen, f_big, str(n), (W // 2, int(H * 0.45)), (255, 214, 10))
        elif t < gate_open_t + 0.8:
            _center_text(screen, f_big, "GO!", (W // 2, int(H * 0.45)), (46, 220, 120))
        if order and end_t is not None and t > (marbles[order[0]]["done"] or 0):
            w = marbles[order[0]]
            _center_text(screen, f_big, f"{w['name']} WINS!", (W // 2, int(H * 0.40)), w["color"])
        if not thumb_frame.exists() and t >= gate_open_t + 7:
            pygame.image.save(screen, str(thumb_frame))
        ff.stdin.write(pygame.image.tostring(screen, "RGB"))
        frame += 1
        t += dt
        if end_t is not None and t >= end_t:
            break
        if t > max_seconds + 2:
            break
    ff.stdin.close()
    ff.wait()
    length = t
    wav = work / f"{Path(out_mp4).stem}.wav"
    snd.buf = snd.buf[:int(SR * (length + 0.2))]
    snd.save(wav)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(work / f"{Path(out_mp4).stem}_v.mp4"), "-i", str(wav),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                    str(out_mp4)], check=True)
    (work / f"{Path(out_mp4).stem}_v.mp4").unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    return {"order": [marbles[i]["name"] for i in order], "winner": marbles[order[0]]["name"] if order else None,
            "length": round(length, 1), "thumb": thumb_frame, "names": [m["name"] for m in marbles]}


def _center_text(screen, font, text, center, color):
    for dx, dy in ((5, 7),):
        sh = font.render(text, True, (0, 0, 0))
        screen.blit(sh, sh.get_rect(center=(center[0] + dx, center[1] + dy)))
    outline = font.render(text, True, (20, 16, 40))
    for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4), (-3, -3), (3, 3), (-3, 3), (3, -3)):
        screen.blit(outline, outline.get_rect(center=(center[0] + ox, center[1] + oy)))
    s = font.render(text, True, color)
    screen.blit(s, s.get_rect(center=center))


def _hud(screen, W, H, vertical, f_title, f_small, f_rank, title, subtitle, round_label, marbles, order, off_x):
    if vertical:
        _center_text(screen, f_title, title, (W // 2, 120), (255, 214, 10))
        if subtitle:
            _center_text(screen, f_small, subtitle, (W // 2, 200), (255, 255, 255))
        # ranking strip at the bottom
        live = order + sorted([i for i, m in enumerate(marbles) if m["done"] is None],
                              key=lambda i: -marbles[i]["body"].position.y)
        n = len(live)
        w = (W - 80) / n
        y = H - 150
        panel = pygame.Surface((W - 40, 120), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 120))
        screen.blit(panel, (20, y - 20))
        for k, i in enumerate(live):
            cx = 40 + w * k + w / 2
            pygame.draw.circle(screen, marbles[i]["color"], (cx, y + 22), 22)
            pygame.draw.circle(screen, (255, 255, 255), (cx, y + 22), 22, 3)
            lab = f_rank.render(str(k + 1), True, (255, 255, 255))
            screen.blit(lab, lab.get_rect(center=(cx, y + 72)))
    else:
        side = off_x
        _center_text(screen, f_title, title, (int(side / 2), 90), (255, 214, 10))
        if round_label:
            _center_text(screen, f_small, round_label, (int(side / 2), 170), (255, 255, 255))
        live = order + sorted([i for i, m in enumerate(marbles) if m["done"] is None],
                              key=lambda i: -marbles[i]["body"].position.y)
        x0 = W - side + 40
        _center_text(screen, f_small, "LIVE RANKING", (int(W - side / 2), 90), (255, 255, 255))
        for k, i in enumerate(live[:12]):
            y = 160 + k * 66
            pygame.draw.circle(screen, marbles[i]["color"], (x0 + 60, y), 22)
            pygame.draw.circle(screen, (255, 255, 255), (x0 + 60, y), 22, 3)
            lab = f_rank.render(f"{k + 1}.  {marbles[i]['name']}", True, (255, 255, 255))
            screen.blit(lab, (x0 + 100, y - lab.get_height() // 2))
