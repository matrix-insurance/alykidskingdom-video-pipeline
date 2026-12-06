"""More satisfying ASMR formats, all drawn in code:

  wash  - Power Wash: a water jet cleans a dirty picture row by row (hiss + reveal)
  cut   - Soap Cutting: a knife slices thin layers off a colorful soap/sand block (crunchy ASMR)
  sort  - Ball Sort: colored balls hop between tubes until every tube is one color (pop + sparkle)
"""
import math
import random
from pathlib import Path

import numpy as np
import pygame

from . import marble
from .asmr import ARENA, FPS, SR, THEMES, Notes, Stage, _mux, _rainbow

PASTELS = [(255, 179, 186), (255, 223, 186), (255, 255, 186), (186, 255, 201), (186, 225, 255), (220, 190, 255),
           (255, 200, 240), (190, 255, 245)]
BRIGHT = [(235, 64, 64), (52, 120, 246), (46, 194, 96), (250, 204, 21), (155, 89, 230), (249, 128, 30),
          (244, 114, 182), (34, 211, 238), (163, 230, 53)]


def _noise(n, seed, smooth=1):
    x = np.random.default_rng(seed).standard_normal(n).astype(np.float32)
    if smooth > 1:
        x = np.convolve(x, np.ones(smooth, np.float32) / smooth, mode="same") * math.sqrt(smooth)
    return x


# ------------------------------------------------------------------ 1. Power Wash

def _clean_picture(rng, size):
    s = pygame.Surface((size, size))
    kind = rng.choice(["tiles", "rainbow", "mosaic", "stars"])
    if kind == "tiles":
        n = rng.choice([6, 8])
        c = size / n
        cols = rng.sample(BRIGHT, 3)
        for y in range(n):
            for x in range(n):
                pygame.draw.rect(s, cols[(x + y) % 3], (x * c, y * c, c + 1, c + 1))
                pygame.draw.rect(s, (255, 255, 255), (x * c, y * c, c + 1, c + 1), 6)
                pygame.draw.circle(s, (255, 255, 255), (x * c + c / 2, y * c + c / 2), c * 0.18)
    elif kind == "rainbow":
        s.fill((140, 210, 255))
        for k in range(7):
            pygame.draw.circle(s, _rainbow(k / 7), (size / 2, size * 0.95), size * (0.62 - k * 0.055))
        pygame.draw.circle(s, (140, 210, 255), (size / 2, size * 0.95), size * 0.24)
        for cx in (0.22, 0.78):
            for dx, dy, r in ((-60, 0, 70), (0, -30, 90), (70, 0, 70)):
                pygame.draw.circle(s, (255, 255, 255), (size * cx + dx, size * 0.85 + dy), r)
        pygame.draw.circle(s, (255, 214, 10), (size * 0.82, size * 0.16), 90)
    elif kind == "mosaic":
        for y in range(0, size, 60):
            for x in range(0, size, 60):
                pygame.draw.rect(s, rng.choice(BRIGHT), (x, y, 60, 60))
                pygame.draw.rect(s, (240, 240, 240), (x, y, 60, 60), 4)
    else:
        s.fill((25, 30, 90))
        for _ in range(26):
            x, y, r = rng.uniform(60, size - 60), rng.uniform(60, size - 60), rng.uniform(28, 70)
            col = rng.choice(BRIGHT)
            pts = [(x + math.cos(a) * (r if i % 2 == 0 else r * 0.45), y + math.sin(a) * (r if i % 2 == 0 else r * 0.45))
                   for i, a in enumerate(np.linspace(-math.pi / 2, 1.5 * math.pi, 11)[:-1])]
            pygame.draw.polygon(s, col, pts)
    return s


def power_wash(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    title = rng.choice(["SATISFYING POWER WASH", "WATCH IT GET CLEAN!", "SO DIRTY... SO CLEAN!"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "ASMR CLEANING", rng.choice(THEMES))
    snd = marble.Sound(max_seconds + 4)
    S = 540  # work at half size, scale up when drawing
    clean = pygame.surfarray.array3d(_clean_picture(rng, S)).astype(np.float32).transpose(1, 0, 2)  # [y, x]
    nz = np.random.default_rng(seed).random((S // 6 + 1, S // 6 + 1)).repeat(6, 0).repeat(6, 1)[:S, :S]
    fine = np.random.default_rng(seed + 1).random((S, S))
    dirt_col = np.array(rng.choice([(92, 70, 45), (70, 66, 52), (60, 82, 50)]), np.float32)
    dirt = dirt_col[None, None, :] * (0.65 + 0.35 * nz[..., None]) * (0.85 + 0.3 * fine[..., None])
    alpha = np.clip(0.88 + 0.12 * nz + 0.05 * fine, 0, 1).astype(np.float32)
    total_dirt = alpha.sum()
    row_h = 36
    rows = list(range(row_h // 2, S, row_h))
    target = max_seconds - 10
    speed = len(rows) * S / target
    yy, xx = np.mgrid[0:S, 0:S]
    pos = [0.0, float(rows[0])]
    row_i, direction = 0, 1
    hiss_env = np.zeros(int(SR * (max_seconds + 4)), np.float32)
    drops = []
    dt = 1 / FPS
    t, end_t = 0.0, None
    thumb = work / f"{Path(out).stem}_thumb.png"
    small = pygame.Surface((S, S))
    while True:
        removed = 0.0
        if end_t is None and t > 0.8:
            for _ in range(3):
                pos[0] += direction * speed * dt / 3
                if pos[0] > S or pos[0] < 0:
                    row_i += 1
                    direction *= -1
                    pos[0] = min(max(pos[0], 0), S)
                    if row_i >= len(rows):
                        break
                    pos[1] = rows[row_i]
                x0, y0 = int(pos[0]), int(pos[1])
                r = 30
                a0, a1 = max(0, y0 - r), min(S, y0 + r)
                b0, b1 = max(0, x0 - r), min(S, x0 + r)
                if a1 > a0 and b1 > b0:
                    d2 = (yy[a0:a1, b0:b1] - y0) ** 2 + (xx[a0:a1, b0:b1] - x0) ** 2
                    k = np.clip(1 - d2 / r ** 2, 0, 1) ** 0.6 * 0.55
                    before = alpha[a0:a1, b0:b1].sum()
                    alpha[a0:a1, b0:b1] *= (1 - k)
                    removed += before - alpha[a0:a1, b0:b1].sum()
            if row_i >= len(rows) or alpha.sum() / total_dirt < 0.004:
                alpha *= 0
                end_t = t + 3.0
                snd.add(marble._chime([784, 988, 1175, 1568], step=0.1), t, 0.55)
        a = int(t * SR)
        hiss_env[a:a + int(SR * dt) + 1] = (0.10 if end_t is None and t > 0.8 else 0) + min(0.25, removed / 900)
        for _ in range(6 if end_t is None and t > 0.8 else 0):
            drops.append([pos[0], pos[1], rng.uniform(-160, 160), rng.uniform(-260, -60), 0.6])
        img = clean * (1 - alpha[..., None]) + dirt * alpha[..., None]
        pygame.surfarray.blit_array(small, img.transpose(1, 0, 2).astype(np.uint8))
        A = st.arena
        A.blit(pygame.transform.scale(small, (ARENA, ARENA)), (0, 0))
        for d in drops:
            d[0] += d[2] * dt
            d[1] += d[3] * dt
            d[3] += 700 * dt
            d[4] -= dt
            if d[4] > 0:
                pygame.draw.circle(A, (200, 235, 255), (d[0] * 2, d[1] * 2), 4)
        drops[:] = [d for d in drops if d[4] > 0]
        if end_t is None:
            nx, ny = pos[0] * 2, pos[1] * 2
            pygame.draw.circle(A, (230, 245, 255), (nx, ny), 58, 6)
            pygame.draw.line(A, (60, 60, 70), (nx, ny), (nx + 160, ARENA + 40), 22)
            pygame.draw.line(A, (255, 214, 10), (nx, ny), (nx + 40, ny + 230), 26)
        pct = int(100 * (1 - alpha.sum() / total_dirt))
        st.frame(hud=[(f"CLEAN: {pct}%", (56, 182, 255))], banner="SPARKLING!" if end_t else None,
                 banner_color=(56, 182, 255), thumb=thumb if 35 < pct < 60 else None)
        t += dt
        if (end_t and t >= end_t) or t >= max_seconds + 3:
            break
    st.close()
    n = len(hiss_env)
    hiss = _noise(n, seed, 3) * 0.6 + _noise(n, seed + 5, 1) * 0.25
    env = np.convolve(hiss_env, np.ones(2400, np.float32) / 2400, mode="same")
    snd.buf[:n] += (hiss * env)[:len(snd.buf)]
    if not thumb.exists():
        pygame.image.save(st.screen, str(thumb))
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": "picture is clean"}


# ------------------------------------------------------------------ 2. Soap Cutting

def _block_texture(rng, w, h):
    s = pygame.Surface((w, h))
    kind = rng.choice(["layers", "dots", "rainbow", "glitter"])
    cols = rng.sample(PASTELS, 5)
    if kind == "layers":
        y = 0
        while y < h:
            lh = rng.randint(30, 70)
            pygame.draw.rect(s, rng.choice(cols), (0, y, w, lh))
            y += lh
    elif kind == "dots":
        s.fill(cols[0])
        for _ in range(140):
            pygame.draw.circle(s, rng.choice(cols[1:]), (rng.uniform(0, w), rng.uniform(0, h)), rng.uniform(8, 22))
    elif kind == "rainbow":
        for x in range(w):
            pygame.draw.line(s, _rainbow(x / w * 0.85), (x, 0), (x, h))
        for y in range(0, h, 4):
            pygame.draw.line(s, (255, 255, 255), (0, y), (w, y), 1) if y % 40 == 0 else None
    else:
        s.fill(cols[0])
        for _ in range(900):
            c = rng.choice([(255, 255, 255), (255, 230, 120), cols[2]])
            s.set_at((rng.randrange(w), rng.randrange(h)), c)
            pygame.draw.circle(s, c, (rng.uniform(0, w), rng.uniform(0, h)), 2)
    return s, kind


def soap_cutting(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    title = rng.choice(["SATISFYING SOAP CUTTING", "CRUNCHY CUTTING ASMR", "SLICE BY SLICE"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "ASMR CUTTING", rng.choice(THEMES))
    snd = marble.Sound(max_seconds + 4)
    bw, bh = 640, 460
    tex, kind = _block_texture(rng, bw, bh)
    bx, by = (ARENA - bw) / 2 - 60, (ARENA - bh) / 2 + 40
    slice_w = rng.choice([12, 14, 16])
    cut_time = 1.05
    n_slices = int(min(bw // slice_w - 6, (max_seconds - 5) / cut_time))
    crunch = []
    for k in range(4):
        n = int(SR * 0.025)
        tt = np.arange(n) / SR
        crunch.append((_noise(n, seed + k) * np.exp(-tt * 140)).astype(np.float32))
    thud_t = np.arange(int(SR * 0.25)) / SR
    thud = (np.sin(2 * np.pi * 120 * thud_t) * np.exp(-thud_t * 25) + _noise(len(thud_t), 9) * 0.2 * np.exp(-thud_t * 60))
    thud = thud.astype(np.float32)
    right = bw  # current right edge (texture coordinates)
    falling = []  # [surface, x, y, angle, vx, vy, va]
    dt = 1 / FPS
    t, cut, end_t = 0.0, 0, None
    thumb = work / f"{Path(out).stem}_thumb.png"
    table_y = by + bh
    while True:
        phase = (t - 0.8) / cut_time if t > 0.8 else -1
        k = int(phase) if phase >= 0 else -1
        frac = phase - k if phase >= 0 else 0
        if end_t is None and k >= cut and cut < n_slices:
            # finish the previous slice: it falls
            x_cut = right - slice_w
            piece = pygame.Surface((slice_w, bh), pygame.SRCALPHA)
            piece.blit(tex, (0, 0), (x_cut, 0, slice_w, bh))
            pygame.draw.rect(piece, (255, 255, 255, 160), (0, 0, slice_w, bh), 1)
            falling.append([piece, bx + x_cut, by, 0.0, rng.uniform(60, 140), -rng.uniform(40, 120), rng.uniform(70, 150)])
            right = x_cut
            cut += 1
            snd.add(thud, t, 0.5)
            if cut >= n_slices:
                end_t = t + 2.5
                snd.add(marble._chime([659, 784, 988, 1318]), t + 0.3, 0.45)
        knife_y = None
        if end_t is None and k >= 0:
            down = min(1, frac / 0.75)
            knife_y = by - 140 + (bh + 140) * down
            if 0.0 < down < 1 and rng.random() < 0.85:
                snd.add(crunch[rng.randrange(4)], t + rng.uniform(0, dt), rng.uniform(0.25, 0.5))
        A = st.arena
        A.fill((0, 0, 0))
        A.blit(st.bg, (0, 0), (st.apos[0], st.apos[1], ARENA, ARENA))
        tray_x = bx + bw + 30
        pygame.draw.rect(A, (240, 228, 210), (0, table_y, bx + bw + 6, 40))
        pygame.draw.rect(A, (200, 185, 160), (0, table_y, bx + bw + 6, 8))
        pygame.draw.rect(A, (255, 255, 255), (tray_x - 20, ARENA - 150, ARENA - tray_x + 10, 130), 6, border_radius=20)
        if right > 0:
            A.blit(tex, (bx, by), (0, 0, right, bh))
            pygame.draw.rect(A, (255, 255, 255), (bx, by, right, bh), 3)
        for f in falling:
            surf = f[0]
            f[1] += f[4] * dt
            f[5] += 1400 * dt
            f[2] += f[5] * dt
            f[3] += f[6] * dt
            rot = pygame.transform.rotate(surf, -f[3])
            A.blit(rot, rot.get_rect(center=(f[1] + slice_w / 2, f[2] + bh / 2)))
        falling[:] = [f for f in falling if f[2] < ARENA + 300]
        if knife_y is not None:
            kx = bx + right - slice_w
            pygame.draw.polygon(A, (215, 222, 230), [(kx, knife_y), (kx + 10, knife_y), (kx + 10, knife_y - 260),
                                                    (kx - 40, knife_y - 260), (kx - 40, knife_y - 40)])
            pygame.draw.line(A, (255, 255, 255), (kx, knife_y), (kx, knife_y - 250), 3)
            pygame.draw.rect(A, (60, 40, 30), (kx - 46, knife_y - 400, 60, 150), border_radius=12)
        st.frame(hud=[(f"SLICES: {cut}", (255, 179, 186))], banner="SO SATISFYING!" if end_t else None,
                 banner_color=(255, 214, 10), thumb=thumb if cut == 6 else None)
        t += dt
        if (end_t and t >= end_t) or t >= max_seconds + 3:
            break
    st.close()
    if not thumb.exists():
        pygame.image.save(st.screen, str(thumb))
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": f"{cut} slices of {kind} soap"}


# ------------------------------------------------------------------ 3. Ball Sort

def ball_sort(out, work, seed, vertical=True, max_seconds=58):
    rng = random.Random(seed)
    ncol = rng.choice([5, 6, 7])
    cap = 4
    tubes = [[c] * cap for c in range(ncol)] + [[], []]
    colors = rng.sample(BRIGHT, ncol)
    # scramble by playing legal moves backwards; the reverse list is a real solution
    sol = []
    for _ in range(4000):
        src = rng.randrange(len(tubes))
        if not tubes[src]:
            continue
        ball = tubes[src][-1]
        rest = tubes[src][:-1]
        if rest and rest[-1] != ball:
            continue
        dst = rng.randrange(len(tubes))
        if dst == src or len(tubes[dst]) >= cap:
            continue
        tubes[src].pop()
        tubes[dst].append(ball)
        sol.append((dst, src))
        if len(sol) >= 70:
            break
    sol.reverse()
    title = rng.choice(["SATISFYING BALL SORT", "SORT ALL THE COLORS!", "BALL SORT ASMR"])
    st = Stage(work / f"{Path(out).stem}_v.mp4", vertical, title, "WATCH IT SORT", rng.choice(THEMES))
    snd = marble.Sound(max_seconds + 4)
    notes = Notes(seed)
    n = len(tubes)
    tw, gap = 92, (ARENA - 92 * min(n, 9)) / (min(n, 9) + 1)
    rows = 1 if n <= 9 else 2
    per_row = math.ceil(n / rows)
    gap = (ARENA - tw * per_row) / (per_row + 1)
    br = 36
    th = cap * (2 * br + 6) + 30

    def tube_xy(i):
        r, c = divmod(i, per_row)
        x = gap + c * (tw + gap)
        y = (ARENA - rows * th - (rows - 1) * 120) / 2 + 60 + r * (th + 120)
        return x, y

    move_t = min(0.62, (max_seconds - 6) / max(1, len(sol)))
    dt = 1 / FPS
    t, mi, end_t = 0.0, 0, None
    moving = None
    sparkles = []
    thumb = work / f"{Path(out).stem}_thumb.png"
    done = set()
    while True:
        if end_t is None and t > 1.0 and moving is None:
            if mi < len(sol):
                a, b = sol[mi]
                moving = [a, b, tubes[a].pop(), t]
                mi += 1
            else:
                end_t = t + 3.0
                snd.add(marble._chime([523, 659, 784, 1046, 1318], step=0.09), t, 0.6)
        A = st.arena
        A.fill((0, 0, 0))
        A.blit(st.bg, (0, 0), (st.apos[0], st.apos[1], ARENA, ARENA))
        for i, tb in enumerate(tubes):
            x, y = tube_xy(i)
            full = len(tb) == cap and len(set(tb)) == 1
            pygame.draw.rect(A, (255, 255, 255) if not full else (255, 214, 10), (x, y, tw, th), 5,
                             border_bottom_left_radius=40, border_bottom_right_radius=40)
            for j, c in enumerate(tb):
                cx, cy = x + tw / 2, y + th - 14 - br - j * (2 * br + 6)
                pygame.draw.circle(A, colors[c], (cx, cy), br)
                pygame.draw.circle(A, (255, 255, 255), (cx - 11, cy - 11), 9)
            if full and i not in done:
                done.add(i)
                snd.add(marble._chime([1046, 1318, 1568], step=0.06, dur=0.8), t, 0.35)
                for _ in range(40):
                    ang = rng.uniform(0, 2 * math.pi)
                    sparkles.append([x + tw / 2, y + th / 2, math.cos(ang) * 300, math.sin(ang) * 300, 0.8])
        if moving:
            a, b, c, t0 = moving
            p = min(1, (t - t0) / move_t)
            xa, ya = tube_xy(a)
            xb, yb = tube_xy(b)
            sx, sy = xa + tw / 2, ya + th - 14 - br - len(tubes[a]) * (2 * br + 6)
            ex, ey = xb + tw / 2, yb + th - 14 - br - len(tubes[b]) * (2 * br + 6)
            top = min(ya, yb) - 70
            if p < 0.3:
                q = p / 0.3
                cx, cy = sx, sy + (top - sy) * q
            elif p < 0.7:
                q = (p - 0.3) / 0.4
                cx, cy = sx + (ex - sx) * q, top - math.sin(q * math.pi) * 40
            else:
                q = (p - 0.7) / 0.3
                cx, cy = ex, top + (ey - top) * q
            pygame.draw.circle(A, colors[c], (cx, cy), br)
            pygame.draw.circle(A, (255, 255, 255), (cx - 11, cy - 11), 9)
            if p >= 1:
                tubes[b].append(c)
                moving = None
                snd.add(notes.next(), t, 0.4)
        for s_ in sparkles:
            s_[0] += s_[2] * dt
            s_[1] += s_[3] * dt
            s_[4] -= dt
            if s_[4] > 0:
                pygame.draw.circle(A, (255, 240, 150), (s_[0], s_[1]), 5)
        sparkles[:] = [s_ for s_ in sparkles if s_[4] > 0]
        st.frame(hud=[(f"SORTED: {len(done)}/{ncol}", (255, 214, 10))], banner="ALL SORTED!" if end_t else None,
                 banner_color=(46, 220, 120), thumb=thumb if t > 1.2 else None)
        t += dt
        if (end_t and t >= end_t) or t >= max_seconds + 3:
            break
    st.close()
    _mux(work / f"{Path(out).stem}_v.mp4", snd, t, out)
    return {"length": t, "thumb": thumb, "summary": f"{ncol} colors sorted in {len(sol)} moves"}


FORMATS = {"wash": power_wash, "cut": soap_cutting, "sort": ball_sort}
