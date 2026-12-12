"""Breaking / smashing ASMR with real 2D physics (pymunk), all made in code:

  stairs  - glass bottles, jars and bulbs tumble down a long staircase (clink, clink...) and shatter at the bottom
  press   - a hydraulic press slowly crushes glass balls, jelly cubes, soda cans, wooden blocks and clay
  domino  - a long colourful domino chain falls step by step down stairs and ramps (clack clack clack)
"""
import math
import random
from pathlib import Path

import numpy as np
import pygame
import pymunk

from . import marble
from .asmr import ARENA, FPS, SR, Stage, _mux

GLASS = [(120, 200, 140), (110, 170, 230), (230, 140, 90), (200, 120, 220), (150, 220, 230), (240, 200, 90)]
LIQ = [(255, 120, 60), (90, 200, 255), (160, 230, 80), (255, 90, 150), (180, 120, 255)]


# ------------------------------------------------------------------ sounds

def _glass_tink(seed, base=2600):
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * 0.35)) / SR
    s = np.zeros_like(t)
    for k, mult in enumerate((1.0, 2.32, 3.87, 5.4)):
        f = base * mult * (1 + rng.uniform(-0.04, 0.04))
        s += np.sin(2 * np.pi * f * t) * np.exp(-t * (14 + k * 10)) / (k + 1)
    s += rng.standard_normal(len(t)) * 0.2 * np.exp(-t * 300)
    return (s * 0.6).astype(np.float32)


def _shatter(seed):
    rng = np.random.default_rng(seed)
    n = int(SR * 1.4)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    hp = noise - np.convolve(noise, np.ones(6) / 6, mode="same")
    s = hp * np.exp(-t * 7) * 0.9
    for _ in range(40):  # falling shards
        a = int(rng.uniform(0.02, 1.1) * SR)
        tk = _glass_tink(int(rng.integers(1 << 30)), rng.uniform(2200, 5200))
        s[a:a + len(tk)] += tk[:n - a] * rng.uniform(0.15, 0.5) * np.exp(-a / SR * 2)
    return s.astype(np.float32)


def _thud(freq=90, dur=0.25, vol=0.6):
    t = np.arange(int(SR * dur)) / SR
    s = np.sin(2 * np.pi * freq * t * (1 - t * 0.6)) * np.exp(-t * 18) + \
        np.random.default_rng(2).standard_normal(len(t)) * 0.2 * np.exp(-t * 60)
    return (s * vol).astype(np.float32)


def _clack(seed):
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * 0.08)) / SR
    f = rng.uniform(1300, 2100)
    s = np.sin(2 * np.pi * f * t) * np.exp(-t * 90) + rng.standard_normal(len(t)) * 0.5 * np.exp(-t * 300)
    return (s * 0.5).astype(np.float32)


def _crunch(dur, seed):
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    s = np.zeros(n, np.float32)
    for _ in range(int(dur * 70)):
        a = int(rng.uniform(0, dur) * SR)
        m = int(SR * rng.uniform(0.004, 0.02))
        g = rng.standard_normal(m) * np.exp(-np.arange(m) / m * 4) * rng.uniform(0.1, 0.6)
        s[a:a + m] += g[:n - a]
    return s


def _squish(dur, seed):
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    x = rng.standard_normal(n)
    lp = np.convolve(x, np.ones(80) / 80, mode="same") * 6
    env = np.sin(np.linspace(0, np.pi, n)) ** 0.5
    wob = 0.6 + 0.4 * np.sin(np.linspace(0, 40, n))
    return (lp * env * wob * 0.5).astype(np.float32)


def _hum(dur):
    t = np.arange(int(SR * dur)) / SR
    s = 0.12 * np.sin(2 * np.pi * 55 * t) + 0.06 * np.sin(2 * np.pi * 110 * t) + 0.03 * np.sin(2 * np.pi * 165 * t)
    return (s * np.minimum(1, t / 0.3) * np.minimum(1, (dur - t) / 0.3)).astype(np.float32)


def _add(buf, sample, t, gain):
    a = int(t * SR)
    if 0 <= a < len(buf):
        b = min(len(buf), a + len(sample))
        buf[a:b] += sample[:b - a] * gain


# ------------------------------------------------------------------ geometry helpers

def _cut(poly, rng, pieces):
    """Split a convex polygon into roughly `pieces` convex fragments with random straight cuts."""
    out = [poly]
    while len(out) < pieces:
        out.sort(key=lambda p: -_area(p))
        p = out.pop(0)
        cx = sum(x for x, _ in p) / len(p) + rng.uniform(-6, 6)
        cy = sum(y for _, y in p) / len(p) + rng.uniform(-6, 6)
        a = rng.uniform(0, math.pi)
        nx, ny = math.cos(a), math.sin(a)
        left, right = [], []
        for i in range(len(p)):
            p1, p2 = p[i], p[(i + 1) % len(p)]
            d1 = (p1[0] - cx) * nx + (p1[1] - cy) * ny
            d2 = (p2[0] - cx) * nx + (p2[1] - cy) * ny
            (left if d1 >= 0 else right).append(p1)
            if (d1 >= 0) != (d2 >= 0):
                k = d1 / (d1 - d2)
                q = (p1[0] + (p2[0] - p1[0]) * k, p1[1] + (p2[1] - p1[1]) * k)
                left.append(q)
                right.append(q)
        for part in (left, right):
            if len(part) >= 3 and _area(part) > 12:
                out.append(part)
        if len(out) > pieces * 2:
            break
    return out


def _area(p):
    return abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))) / 2


def _ellipse_poly(w, h, n=12, y0=0):
    return [(math.cos(a) * w / 2, y0 + math.sin(a) * h / 2) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def _glass_draw(surf, pts, col, alpha=150):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0 = int(min(xs)) - 4, int(min(ys)) - 4
    w, h = int(max(xs)) - x0 + 8, int(max(ys)) - y0 + 8
    if w <= 1 or h <= 1 or w > 4000 or h > 4000:
        return
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    loc = [(x - x0, y - y0) for x, y in pts]
    pygame.draw.polygon(s, (*col, alpha), loc)
    pygame.draw.polygon(s, (255, 255, 255, 200), loc, 3)
    surf.blit(s, (x0, y0))


# ------------------------------------------------------------------ 1. Bottles down the stairs

def _bottle_shapes(kind):
    """Convex parts (local coords, y down) for one breakable object."""
    if kind == "bottle":
        return [[(-34, -40), (34, -40), (34, 90), (-34, 90)], [(-14, -105), (14, -105), (24, -40), (-24, -40)]]
    if kind == "jar":
        return [[(-50, -55), (50, -55), (50, 60), (-50, 60)], [(-40, -72), (40, -72), (40, -55), (-40, -55)]]
    if kind == "bulb":
        return [_ellipse_poly(110, 110, 14, -20), [(-22, 30), (22, 30), (18, 70), (-18, 70)]]
    if kind == "vase":
        return [[(-46, -10), (46, -10), (30, 80), (-30, 80)], [(-20, -80), (20, -80), (46, -10), (-46, -10)]]
    return [_ellipse_poly(100, 100, 14)]  # glass ball


def bottle_stairs(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    title = rng.choice(["GLASS DOWN THE STAIRS", "WILL IT BREAK?", "STAIRS VS GLASS"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "SATISFYING ASMR", rng.choice(
        [((40, 38, 52), (90, 80, 96)), ((30, 44, 60), (80, 104, 120)), ((52, 40, 34), (120, 96, 80))]))
    snd = marble.Sound(max_seconds + 4)
    space = pymunk.Space()
    space.gravity = (0, 1500)
    space.iterations = 25
    # staircase going down to the right; world units are arena pixels before camera
    step_w, step_h = rng.choice([(130, 75), (140, 80), (120, 70)])
    n_steps = rng.randint(14, 20)
    pts = [(-400, 0)]
    for i in range(n_steps):
        x = i * step_w
        y = i * step_h
        pts += [(x, y), (x, y + step_h)]
    end_x, end_y = n_steps * step_w, n_steps * step_h
    floor_y = end_y + rng.choice([500, 650, 800])
    pts += [(end_x, end_y), (end_x + 60, end_y), (end_x + 60, floor_y)]
    for a, b in zip(pts, pts[1:]):
        sg = pymunk.Segment(space.static_body, a, b, 4)
        sg.elasticity, sg.friction, sg.collision_type = 0.5, 0.3, 2
        space.add(sg)
    flo = pymunk.Segment(space.static_body, (end_x - 200, floor_y), (end_x + 2600, floor_y), 6)
    flo.elasticity, flo.friction, flo.collision_type = 0.2, 0.9, 3
    space.add(flo)
    wall = pymunk.Segment(space.static_body, (end_x + 1500, floor_y - 900), (end_x + 1500, floor_y), 6)
    space.add(wall)
    kinds = ["bottle", "jar", "bulb", "vase", "ball"]
    order = [rng.choice(kinds) for _ in range(6)]
    objs, shards, drops, puddles = [], [], [], []
    tinks = [_glass_tink(seed + k, 2400 + k * 350) for k in range(6)]
    shatter_snd = _shatter(seed)
    state = {"t": 0.0, "next": 0, "spawn_t": 0.6, "broken": 0}

    def spawn():
        kind = order[state["next"] % len(order)]
        state["next"] += 1
        body = pymunk.Body()
        body.position = (-250, -160)
        shapes = []
        for part in _bottle_shapes(kind):
            sh = pymunk.Poly(body, part)
            sh.mass, sh.elasticity, sh.friction, sh.collision_type = 1.0, 0.5, 0.3, 1
            shapes.append(sh)
        space.add(body, *shapes)
        body.velocity = (rng.uniform(180, 320), -rng.uniform(50, 200))
        body.angular_velocity = rng.uniform(-6, 6)
        objs.append({"born": state["t"], "kind": kind, "body": body, "shapes": shapes, "col": rng.choice(GLASS), "liq": rng.choice(LIQ),
                     "hits": 0, "alive": True})

    def on_hit(arb, sp, data):
        imp = arb.total_impulse.length
        s1, s2 = arb.shapes
        ob = next((o for o in objs if o["alive"] and (s1 in o["shapes"] or s2 in o["shapes"])), None)
        if ob is None or imp < 120:
            return
        floor = s1.collision_type == 3 or s2.collision_type == 3
        _add(snd.buf, tinks[ob["hits"] % len(tinks)], state["t"], min(0.6, 0.12 + imp / 3000))
        ob["hits"] += 1
        if (floor and imp > 300) or (imp > 1500 and ob["hits"] > 6):
            ob["break"] = True

    for ct in (2, 3):
        space.on_collision(1, ct, post_solve=on_hit)

    def shatter(ob):
        ob["alive"] = False
        b = ob["body"]
        space.remove(b, *ob["shapes"])
        _add(snd.buf, shatter_snd, state["t"], 0.75)
        state["broken"] += 1
        for part in _bottle_shapes(ob["kind"]):
            for frag in _cut(part, rng, rng.randint(5, 8)):
                cx = sum(x for x, _ in frag) / len(frag)
                cy = sum(y for _, y in frag) / len(frag)
                loc = [(x - cx, y - cy) for x, y in frag]
                fb = pymunk.Body()
                fb.position = b.local_to_world((cx, cy))
                fb.angle = b.angle
                fs = pymunk.Poly(fb, loc)
                fs.mass, fs.elasticity, fs.friction, fs.collision_type = 0.15, 0.3, 0.8, 4
                space.add(fb, fs)
                ang = rng.uniform(-math.pi, 0)
                spd = rng.uniform(150, 700)
                fb.velocity = (b.velocity.x * 0.3 + math.cos(ang) * spd, math.sin(ang) * spd)
                fb.angular_velocity = rng.uniform(-14, 14)
                shards.append({"b": fb, "s": fs, "col": ob["col"]})
        if ob["kind"] in ("bottle", "jar", "vase"):
            p = b.position
            for _ in range(70):
                a = rng.uniform(-math.pi, 0)
                v = rng.uniform(150, 650)
                drops.append([p.x, p.y, math.cos(a) * v, math.sin(a) * v, ob["liq"]])
            puddles.append({"x": p.x, "y": floor_y, "r": 0.0, "max": rng.uniform(140, 220), "col": ob["liq"]})
        _add(snd.buf, _thud(70, 0.3, 0.5), state["t"], 0.6)

    dt = 1 / FPS
    t, end_t = 0.0, None
    thumb = work / f"{Path(out).stem}_thumb.png"
    cam = [0.0, 0.0]
    A = st.arena
    while True:
        state["t"] = t
        if t >= state["spawn_t"] and state["next"] < len(order) and end_t is None:
            alive = [o for o in objs if o["alive"]]
            if not alive:
                spawn()
                state["spawn_t"] = t + 0.4
        for _ in range(4):
            space.step(dt / 4)
        for ob in objs:  # keep things tumbling: a glass object never rests on a step
            if ob["alive"] and ob["body"].position.x < end_x and ob["body"].velocity.length < 90:
                ob["slow"] = ob.get("slow", 0) + dt
                if ob["slow"] > 0.4:
                    ob["body"].velocity = (rng.uniform(260, 360), -rng.uniform(260, 380))
                    ob["body"].angular_velocity = rng.uniform(-8, 8)
                    ob["slow"] = 0
            elif ob["alive"]:
                ob["slow"] = 0
            if ob["alive"] and state["t"] - ob["born"] > 10:
                ob["break"] = True
        for ob in objs:
            if ob["alive"] and ob.get("break"):
                shatter(ob)
            elif ob["alive"] and ob["body"].position.y > floor_y - 30 and abs(ob["body"].velocity.y) < 40 and \
                    ob["body"].position.x > end_x:
                ob["break"] = True  # landed softly: still breaks (it's glass)
        if state["next"] >= len(order) and all(not o["alive"] for o in objs) and end_t is None:
            end_t = t + 2.5
        if t > max_seconds - 3 and end_t is None:
            end_t = t + 2.5
        # camera follows the live object (or the last break)
        live = [o for o in objs if o["alive"]]
        target = live[0]["body"].position if live else (end_x + 300, floor_y - 300)
        cam[0] += (target[0] - cam[0]) * 0.1
        cam[1] += (target[1] - cam[1]) * 0.1
        ox, oy = ARENA / 2 - cam[0], ARENA / 2 - cam[1] + 80
        A.fill((0, 0, 0))
        A.blit(st.bg, (0, 0), (st.apos[0], st.apos[1], ARENA, ARENA))
        # stairs (filled) + floor
        poly = [(x + ox, y + oy) for x, y in pts] + [(end_x + 60 + ox, floor_y + 400 + oy), (-400 + ox, floor_y + 400 + oy)]
        pygame.draw.polygon(A, (185, 160, 130), poly)
        for i in range(n_steps):
            x, y = i * step_w + ox, i * step_h + oy
            pygame.draw.rect(A, (215, 190, 155), (x, y, step_w, 14))
            pygame.draw.line(A, (120, 95, 75), (x, y), (x + step_w, y), 3)
        pygame.draw.rect(A, (90, 90, 100), (end_x - 200 + ox, floor_y + oy, 3000, 500))
        pygame.draw.line(A, (140, 140, 150), (end_x - 200 + ox, floor_y + oy), (end_x + 2800 + ox, floor_y + oy), 4)
        for pd in puddles:
            pd["r"] = min(pd["max"], pd["r"] + 120 * dt)
            pygame.draw.ellipse(A, pd["col"], (pd["x"] - pd["r"] + ox, pd["y"] - 10 + oy, pd["r"] * 2, 22))
        for d in drops:
            d[0] += d[2] * dt
            d[1] += d[3] * dt
            d[3] += 1500 * dt
            if d[1] > floor_y:
                d[1], d[3], d[2] = floor_y, 0, 0
            pygame.draw.circle(A, d[4], (d[0] + ox, d[1] + oy - 3), 5)
        for sh in shards:
            wpts = [sh["b"].local_to_world(v) for v in sh["s"].get_vertices()]
            _glass_draw(A, [(x + ox, y + oy) for x, y in wpts], sh["col"], 170)
        for ob in objs:
            if not ob["alive"]:
                continue
            for k, shp in enumerate(ob["shapes"]):
                wpts = [ob["body"].local_to_world(v) for v in shp.get_vertices()]
                _glass_draw(A, [(x + ox, y + oy) for x, y in wpts], ob["col"], 140)
            if ob["kind"] in ("bottle", "jar", "vase"):
                c = ob["body"].local_to_world((0, 40))
                pygame.draw.circle(A, ob["liq"], (c.x + ox, c.y + oy), 22)
            c = ob["body"].local_to_world((-14, -10))
            pygame.draw.line(A, (255, 255, 255), (c.x + ox, c.y + oy),
                             (ob["body"].local_to_world((-14, 50)).x + ox, ob["body"].local_to_world((-14, 50)).y + oy), 5)
        st.frame(hud=[(f"BROKEN: {state['broken']}/{len(order)}", (255, 214, 10))],
                 banner="SMASHED!" if end_t else None, banner_color=(255, 214, 10),
                 thumb=thumb if state["broken"] == 1 and t > 3 else None)
        t += dt
        if (end_t and t >= end_t) or t >= max_seconds + 2:
            break
    st.close()
    if not thumb.exists():
        pygame.image.save(st.screen, str(thumb))
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": f"{state['broken']} glass things broken"}


# ------------------------------------------------------------------ 2. Hydraulic press

PRESS_ITEMS = ["glass", "jelly", "can", "wood", "clay", "glass", "jelly", "crayons"]


def hydraulic_press(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    title = rng.choice(["HYDRAULIC PRESS VS...", "PRESS IT!", "SO SATISFYING CRUSH"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "SATISFYING ASMR", ((30, 30, 36), (70, 70, 84)))
    snd = marble.Sound(max_seconds + 4)
    items = rng.sample(PRESS_ITEMS, 6)
    per = (max_seconds - 2) / len(items)
    anvil_y = ARENA * 0.72
    glass_snd = _shatter(seed)
    dt = 1 / FPS
    t = 0.0
    thumb = work / f"{Path(out).stem}_thumb.png"
    A = st.arena
    frags = []
    for k, it in enumerate(items):  # pre-plan sounds per item
        t0 = 1.0 + k * per
        _add(snd.buf, _hum(per * 0.7), t0 + 0.2, 0.9)
        contact = t0 + per * 0.38
        if it == "glass":
            _add(snd.buf, _crunch(0.4, seed + k), contact, 0.5)
            _add(snd.buf, glass_snd, contact + 0.45, 0.8)
        elif it == "jelly":
            _add(snd.buf, _squish(per * 0.35, seed + k), contact, 0.9)
        elif it == "can":
            _add(snd.buf, _crunch(per * 0.3, seed + k), contact, 0.8)
        elif it == "wood":
            _add(snd.buf, _crunch(0.5, seed + k), contact, 0.5)
            _add(snd.buf, _thud(140, 0.3, 0.8), contact + 0.6, 0.8)
        elif it == "crayons":
            for j in range(6):
                _add(snd.buf, _clack(seed + j), contact + j * 0.12, 0.7)
            _add(snd.buf, _crunch(0.6, seed + k), contact, 0.6)
        else:
            _add(snd.buf, _squish(per * 0.35, seed + k + 9), contact, 0.6)
        _add(snd.buf, _thud(60, 0.35, 0.5), t0 + per * 0.66, 0.6)
    cols = {"glass": rng.choice(GLASS), "jelly": rng.choice(LIQ), "can": rng.choice([(220, 40, 40), (40, 120, 220), (40, 170, 90)]),
            "wood": (190, 140, 90), "clay": rng.choice([(255, 140, 160), (140, 200, 255), (255, 200, 90)]),
            "crayons": None}
    while t < max_seconds:
        k = min(len(items) - 1, int(max(0, t - 1.0) // per))
        it = items[k]
        if frags and frags[0].get("k") != k:
            frags[:] = []
        u = max(0.0, (t - 1.0 - k * per) / per)  # 0..1 for this item
        # press height: comes down (0..0.38), squeezes (0.38..0.62), goes up (0.66..)
        if u < 0.38:
            pz = u / 0.38 * 0.8
        elif u < 0.62:
            pz = 0.8 + (u - 0.38) / 0.24 * 0.2
        else:
            pz = max(0, 1 - (u - 0.62) / 0.3)
        A.fill((0, 0, 0))
        A.blit(st.bg, (0, 0), (st.apos[0], st.apos[1], ARENA, ARENA))
        obj_h0 = 220
        top_contact = anvil_y - obj_h0
        plate_y = 60 + (top_contact + 18 - 60) * min(1, pz / 0.8) if pz <= 0.8 else top_contact + (pz - 0.8) / 0.2 * (obj_h0 - 40)
        squeeze = max(0.0, (plate_y - top_contact) / obj_h0)  # 0 → 0.82
        cx = ARENA / 2
        if it == "glass":
            if squeeze < 0.08:
                pygame.draw.circle(A, cols[it], (cx, anvil_y - obj_h0 / 2), obj_h0 / 2)
                pygame.draw.circle(A, (255, 255, 255), (cx - 40, anvil_y - obj_h0 * 0.7), 22)
            else:
                if not frags or frags[0].get("k") != k:
                    frags[:] = []
                    for frag in _cut(_ellipse_poly(obj_h0, obj_h0, 16), rng, 18):
                        fx = sum(x for x, _ in frag) / len(frag)
                        fy = sum(y for _, y in frag) / len(frag)
                        frags.append({"k": k, "p": [(x - fx, y - fy) for x, y in frag], "x": cx + fx, "y": anvil_y - obj_h0 / 2 + fy,
                                      "vx": fx * rng.uniform(4, 9), "vy": -rng.uniform(100, 500), "a": 0, "va": rng.uniform(-8, 8)})
        elif it in ("jelly", "clay"):
            h = obj_h0 * (1 - squeeze * (0.85 if it == "jelly" else 0.7))
            w = obj_h0 * obj_h0 / max(h, 30) * (1 + 0.04 * math.sin(t * 30) * (it == "jelly"))
            rect = pygame.Rect(0, 0, w, h)
            rect.midbottom = (cx, anvil_y)
            if it == "jelly":
                s = pygame.Surface((int(w) + 2, int(h) + 2), pygame.SRCALPHA)
                pygame.draw.rect(s, (*cols[it], 190), (0, 0, w, h), border_radius=int(min(w, h) * 0.25))
                A.blit(s, rect.topleft)
                pygame.draw.ellipse(A, (255, 255, 255), (rect.x + w * 0.15, rect.y + h * 0.12, w * 0.2, h * 0.12))
            else:
                pygame.draw.ellipse(A, cols[it], rect)
        elif it == "can":
            h = obj_h0 * (1 - squeeze * 0.85)
            w = 130 + squeeze * 60
            folds = int(squeeze * 10)
            left = [(cx - w / 2 + (12 if i % 2 else 0) * (i <= folds * 2), anvil_y - h * i / 12) for i in range(13)]
            right = [(cx + w / 2 - (12 if i % 2 else 0) * (i <= folds * 2), anvil_y - h * i / 12) for i in range(12, -1, -1)]
            pygame.draw.polygon(A, cols[it], left + right)
            pygame.draw.polygon(A, (230, 230, 235), left + right, 4)
        elif it == "wood":
            if squeeze < 0.12:
                pygame.draw.rect(A, cols[it], (cx - 110, anvil_y - obj_h0, 220, obj_h0))
                for j in range(5):
                    pygame.draw.line(A, (150, 105, 65), (cx - 110, anvil_y - obj_h0 + 30 + j * 40), (cx + 110, anvil_y - obj_h0 + 40 + j * 40), 3)
            else:
                sp = min(1, (squeeze - 0.12) * 3)
                for sgn in (-1, 1):
                    r = pygame.Surface((110, obj_h0), pygame.SRCALPHA)
                    r.fill((*cols[it], 255))
                    r = pygame.transform.rotate(r, -sgn * 70 * sp)
                    A.blit(r, r.get_rect(midbottom=(cx + sgn * (55 + 90 * sp), anvil_y)))
        elif it == "crayons":
            cc = [(235, 64, 64), (52, 120, 246), (46, 194, 96), (250, 204, 21), (155, 89, 230), (249, 128, 30)]
            for j, c in enumerate(cc):
                x = cx - 150 + j * 60
                if squeeze < 0.1:
                    pygame.draw.rect(A, c, (x - 20, anvil_y - obj_h0, 40, obj_h0), border_radius=10)
                else:
                    hh = obj_h0 * (1 - squeeze)
                    pygame.draw.rect(A, c, (x - 20, anvil_y - hh, 40, hh), border_radius=8)
                    for q in range(4):
                        pygame.draw.circle(A, c, (x + (q - 1.5) * 18 * (1 + squeeze), anvil_y - 8 - (q % 2) * 10), 12)
        for f in frags:
            f["x"] += f["vx"] * dt
            f["y"] += f["vy"] * dt
            f["vy"] += 1500 * dt
            f["a"] += f["va"] * dt
            if f["y"] > anvil_y - 6:
                f["y"], f["vy"], f["vx"], f["va"] = anvil_y - 6, 0, f["vx"] * 0.9, 0
            ca, sa = math.cos(f["a"]), math.sin(f["a"])
            _glass_draw(A, [(f["x"] + x * ca - y * sa, f["y"] + x * sa + y * ca) for x, y in f["p"]], cols["glass"], 170)
        if it != "glass":
            frags[:] = []
        # press + anvil
        pygame.draw.rect(A, (120, 125, 135), (cx - 300, anvil_y, 600, ARENA - anvil_y))
        pygame.draw.rect(A, (160, 165, 175), (cx - 300, anvil_y, 600, 20))
        pygame.draw.rect(A, (90, 95, 105), (cx - 40, -10, 80, plate_y - 30))
        pygame.draw.rect(A, (200, 60, 50), (cx - 260, plate_y - 40, 520, 40))
        pygame.draw.rect(A, (240, 240, 240), (cx - 260, plate_y - 40, 520, 40), 4)
        label = items[k].upper() if items[k] != "crayons" else "CRAYONS"
        st.frame(hud=[(label, (255, 214, 10))], thumb=thumb if it == "jelly" and 0.45 < u < 0.55 else None)
        t += dt
    st.close()
    if not thumb.exists():
        pygame.image.save(st.screen, str(thumb))
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": "pressed: " + ", ".join(items)}


# ------------------------------------------------------------------ 3. Domino chain

def domino_chain(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    title = rng.choice(["DOMINO CHAIN ASMR", "WATCH THEM ALL FALL", "SATISFYING DOMINOES"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "CLACK CLACK CLACK", rng.choice(
        [((20, 24, 40), (50, 56, 90)), ((26, 40, 30), (60, 100, 70)), ((44, 26, 40), (100, 60, 90))]))
    snd = marble.Sound(max_seconds + 4)
    space = pymunk.Space()
    space.gravity = (0, 1800)
    space.iterations = 30
    dw, dh = 22, 120
    gap = rng.choice([62, 70, 76])
    palette = rng.choice([[(235, 64, 64), (250, 204, 21), (46, 194, 96), (52, 120, 246), (155, 89, 230)],
                          [(255, 255, 255), (30, 30, 30)], [(255, 105, 180), (129, 212, 250), (255, 241, 118)]])
    # ground: flat runs and steps going down, built left to right
    ground, x, y = [], 0.0, 0.0
    dominos = []
    k = 0
    segs = rng.randint(12, 16)
    for sidx in range(segs):
        run = rng.randint(14, 22)
        for i in range(run):
            body = pymunk.Body()
            body.position = (x + i * gap + 60, y - dh / 2)
            sh = pymunk.Poly.create_box(body, (dw, dh))
            sh.mass, sh.friction, sh.elasticity, sh.collision_type = 1.0, 0.6, 0.05, 1
            space.add(body, sh)
            dominos.append({"b": body, "s": sh, "c": palette[k % len(palette)], "fell": False})
            k += 1
        x2 = x + run * gap
        ground.append(((x - 40, y), (x2 + 30, y)))
        if sidx < segs - 1:
            drop = rng.choice([0, 30, 45])
            if drop:
                ground.append(((x2 + 30, y), (x2 + 30, y + drop)))
            y += drop
        x = x2
    for a, b in ground:
        sg = pymunk.Segment(space.static_body, a, b, 3)
        sg.friction, sg.collision_type = 0.9, 2
        space.add(sg)
    bell_x = x + 40
    clacks = [_clack(seed + i) for i in range(8)]
    state = {"t": 0.0, "fallen": 0}

    def on_hit(arb, sp, data):
        imp = arb.total_impulse.length
        if imp > 40:
            _add(snd.buf, clacks[int(imp) % 8], state["t"], min(0.5, 0.1 + imp / 1500))

    space.on_collision(1, 1, post_solve=on_hit)
    space.on_collision(1, 2, post_solve=on_hit)
    dt = 1 / FPS
    t, end_t = 0.0, None
    thumb = work / f"{Path(out).stem}_thumb.png"
    cam = [0.0, 0.0]
    A = st.arena
    pushed = False
    while True:
        state["t"] = t
        if t > 1.2 and not pushed:
            dominos[0]["b"].apply_impulse_at_local_point((260, 0), (0, -dh / 2 + 5))
            pushed = True
        for _ in range(6):
            space.step(dt / 6)
        front = 0
        for i, d in enumerate(dominos):
            if not d["fell"] and abs(d["b"].angle) > 0.5:
                d["fell"] = True
                state["fallen"] += 1
            if d["fell"]:
                front = i
        if state["fallen"] == len(dominos) and end_t is None:
            end_t = t + 2.5
            snd.add(marble._chime([523, 659, 784, 1046, 1318]), t, 0.6)
        if t > max_seconds - 3 and end_t is None:
            end_t = t + 2.5
        target = dominos[min(len(dominos) - 1, front + 2)]["b"].position
        cam[0] += (target.x - cam[0]) * 0.08
        cam[1] += (target.y - cam[1]) * 0.08
        ox, oy = ARENA / 2 - cam[0] - 80, ARENA / 2 - cam[1] + 100
        A.fill((0, 0, 0))
        A.blit(st.bg, (0, 0), (st.apos[0], st.apos[1], ARENA, ARENA))
        for a, b in ground:
            pygame.draw.line(A, (230, 230, 230), (a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy), 8)
            if a[1] == b[1]:
                pygame.draw.rect(A, (60, 60, 72), (a[0] + ox, a[1] + oy + 4, b[0] - a[0], 900))
        for d in dominos:
            wpts = [(d["b"].local_to_world(v).x + ox, d["b"].local_to_world(v).y + oy) for v in d["s"].get_vertices()]
            if -100 < wpts[0][0] < ARENA + 100:
                pygame.draw.polygon(A, d["c"], wpts)
                pygame.draw.polygon(A, (255, 255, 255), wpts, 2)
        pygame.draw.circle(A, (255, 214, 10), (bell_x + ox, y - 80 + oy), 40)
        st.frame(hud=[(f"FALLEN: {state['fallen']}/{len(dominos)}", (255, 214, 10))],
                 banner="ALL DOWN!" if end_t else None, thumb=thumb if 0.4 < state["fallen"] / len(dominos) < 0.5 else None)
        t += dt
        if (end_t and t >= end_t) or t >= max_seconds + 2:
            break
    st.close()
    if not thumb.exists():
        pygame.image.save(st.screen, str(thumb))
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": f"{state['fallen']} dominoes"}


FORMATS = {"stairs": bottle_stairs, "press": hydraulic_press, "domino": domino_chain}
