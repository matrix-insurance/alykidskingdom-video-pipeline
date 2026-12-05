"""Daily marble race uploads: Shorts (one race, vertical) and long tournaments (many races + final standings)."""
import os
import random
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

import pygame

from . import config, marble, thumbs

PKT = ZoneInfo("Asia/Karachi")

SHORT_TITLES = ["Which Marble Wins? Pick Your Color!", "Marble Race: Guess the Winner!", "Satisfying Marble Race ASMR",
                "Can {fav} Marble Win This Race?", "Marble Race Challenge: Choose One!", "Who Wins This Marble Race?",
                "Relaxing Marble Race with ASMR Sounds", "Pick a Marble and Watch!"]
SHORT_THUMBS = ["WHO WINS?", "PICK ONE!", "GUESS THE WINNER", "WHICH COLOR?"]
LONG_TITLES = ["Marble Race Tournament: {n} Races, Who Is the Champion?", "Satisfying Marble Race ASMR | {n} Races",
               "Epic Marble Race Championship for Kids | {n} Races", "Relaxing Marble Races with ASMR Sounds ({n} Races)",
               "Marble Race League: Pick Your Champion! | {n} Races"]
TAGS = ["marble race", "marble run", "marble race asmr", "satisfying video", "asmr", "kids", "marble racing",
        "which marble wins", "guess the winner", "relaxing video", "algodoo style", "Aly Kids Kingdom"]
POINTS = [10, 8, 6, 5, 4, 3, 2, 1]


def _desc(kind, extra=""):
    base = ("Pick your favorite marble color and cheer for it! A satisfying marble race with relaxing ASMR "
            "sounds on a brand new course with pegs, spinners, funnels and bumpers.")
    if kind == "long":
        base = ("A full marble race tournament! Pick one color and follow it through every race. Points after each "
                "race decide the champion at the end. Relaxing ASMR marble sounds all the way.")
    return (f"{base}\n\n{extra}\nTell a grown-up which color you picked!\n\n"
            "Every race and sound is made by Aly Kids Kingdom.\n\n"
            "#marblerace #satisfying #asmr #kids #marblerun").strip()


def make_short(work_root, release=None, upload=False, seed=None):
    seed = seed if seed is not None else random.randrange(10**9)
    rng = random.Random(seed)
    stamp = datetime.now(PKT).strftime("%Y-%m-%d-%H%M%S")
    work = work_root / f"{stamp}-marble-short"
    work.mkdir(parents=True, exist_ok=True)
    fav = rng.choice(marble.MARBLES)[0].title()
    title = rng.choice(SHORT_TITLES).format(fav=fav)
    out = work / "marble-race-short.mp4"
    print(f"\n=== MARBLE SHORT | seed {seed} ===")
    res = marble.race(out, work, seed, vertical=True, n_marbles=8, title="WHICH MARBLE WINS?",
                      subtitle="PICK YOUR COLOR!", max_seconds=58)
    thumb = work / "thumbnail.jpg"
    thumbs.thumbnail(res["thumb"], rng.choice(SHORT_THUMBS), "marble", thumb, size=(config.SW, config.SH))
    full_title = f"{title} #shorts"
    desc = _desc("short", f"Winner: {res['winner']}! Did you guess right?")
    return _finish("short", full_title, desc, out, thumb, res["length"], release, upload,
                   {"winner": res["winner"], "order": res["order"], "seed": seed})


def make_long(work_root, release=None, upload=False, seed=None):
    seed = seed if seed is not None else random.randrange(10**9)
    rng = random.Random(seed)
    stamp = datetime.now(PKT).strftime("%Y-%m-%d-%H%M%S")
    work = work_root / f"{stamp}-marble-long"
    work.mkdir(parents=True, exist_ok=True)
    names = [m[0] for m in rng.sample(marble.MARBLES, 10)]
    target = config.LONG_MINUTES * 60
    print(f"\n=== MARBLE TOURNAMENT | seed {seed} | target {target / 60:.0f} min ===")
    parts, total, points, k, thumb_src = [], 0.0, {n: 0 for n in names}, 0, None
    est_races = max(3, round(target / 75))
    while total < target - 20 and k < 40:
        k += 1
        leader = max(points, key=points.get) if k > 1 else ""
        p = work / f"race_{k:02d}.mp4"
        res = marble.race(p, work, rng.randrange(10**9), vertical=False, title="MARBLE CUP",
                          round_label=f"RACE {k} OF {est_races}" if k <= est_races else f"BONUS RACE {k}",
                          names=names, max_seconds=95)
        for pos, n in enumerate(res["order"][:len(POINTS)]):
            points[n] += POINTS[pos]
        thumb_src = thumb_src or res["thumb"]
        parts.append(p)
        total += res["length"]
        print(f"  race {k}: {res['winner']} wins ({res['length']:.0f}s) | total {total / 60:.1f} min | leader {leader}")
        if k >= est_races and total >= target - 20:
            break
    standings = sorted(points.items(), key=lambda kv: -kv[1])
    card = work / "standings.png"
    _standings_card(standings, card)
    parts.append(_card_clip(card, work / "standings.mp4", 9))
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    out = work / "marble-race-tournament.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    "-movflags", "+faststart", str(out)], check=True)
    for p in parts:
        p.unlink(missing_ok=True)
    length = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                            "-of", "default=nw=1:nk=1", str(out)]))
    thumb = work / "thumbnail.jpg"
    thumbs.thumbnail(thumb_src, rng.choice(["WHO IS THE CHAMPION?", "MARBLE CUP!", "PICK YOUR CHAMPION"]),
                     "marble", thumb)
    title = rng.choice(LONG_TITLES).format(n=k)
    chapters = "Champion: " + standings[0][0] + "\nFinal points: " + ", ".join(f"{n} {p}" for n, p in standings)
    return _finish("long", title, _desc("long", chapters), out, thumb, length, release, upload,
                   {"races": k, "standings": standings, "seed": seed})


def _card_clip(png, out, seconds):
    chime = out.with_suffix(".wav")
    snd = marble.Sound(seconds)
    snd.add(marble._chime([523, 659, 784, 1046, 1318], step=0.16, dur=2.5), 0.3, 0.6)
    snd.buf = snd.buf[:int(marble.SR * seconds)]
    snd.save(chime)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(png), "-i", str(chime),
                    "-t", str(seconds), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-r", "30", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], check=True)
    return out


def _standings_card(standings, path):
    pygame.init()
    W, H = config.W, config.H
    s = marble._gradient(W, H, (24, 26, 52), (58, 40, 96))
    marble._center_text(s, marble._font(110), "FINAL STANDINGS", (W // 2, 110), (255, 214, 10))
    colors = dict(marble.MARBLES)
    f = marble._font(54)
    for i, (n, p) in enumerate(standings[:10]):
        col, row = i // 5, i % 5
        x, y = 360 + col * 700, 260 + row * 150
        pygame.draw.circle(s, colors[n], (x, y), 42)
        pygame.draw.circle(s, (255, 255, 255), (x, y), 42, 5)
        txt = f.render(f"{i + 1}. {n}  -  {p} pts", True, (255, 214, 10) if i == 0 else (255, 255, 255))
        s.blit(txt, (x + 70, y - txt.get_height() // 2))
    marble._center_text(s, marble._font(64), f"CHAMPION: {standings[0][0]}!", (W // 2, H - 80), colors[standings[0][0]])
    pygame.image.save(s, str(path))


def _finish(kind, title, desc, video, thumb, length, release, upload, info):
    from .main import write_review
    result = {"mode": kind, "game": "marble", "title": title, "length_sec": round(length, 1),
              "release_et": release.isoformat() if release else None, "file": video.name, "clips": [], **info}
    if upload:
        when = release.strftime("%Y-%m-%dT%H:%M") if release else None
        if os.environ.get("UPLOADER", "youtube") == "zernio":
            from . import upload as up
        else:
            from . import youtube as up
        vid, url = up.upload(str(video), str(thumb), title, desc, TAGS, scheduled_for=when)
        result.update(upload_id=vid, youtube_url=url)
    pkg = {"thumb_text": "", "tags": TAGS}
    write_review(result, pkg, desc, video.parent)
    print(f"  FINAL {kind}: {title} | {length / 60:.1f} min")
    return result
