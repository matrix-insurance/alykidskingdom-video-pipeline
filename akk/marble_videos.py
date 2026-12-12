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
               "Epic Marble Race Championship | {n} Races", "Relaxing Marble Races with ASMR Sounds ({n} Races)",
               "Marble Race League: Pick Your Champion! | {n} Races"]
TAGS = ["marble race", "marble run", "marble race asmr", "satisfying video", "asmr", "marble racing",
        "which marble wins", "guess the winner", "relaxing video", "algodoo style", "marble run asmr"]
POINTS = [10, 8, 6, 5, 4, 3, 2, 1]


def _desc(kind, extra=""):
    base = ("Pick your favorite marble color and cheer for it! A satisfying marble race with relaxing ASMR "
            "sounds on a brand new course with pegs, spinners, funnels and bumpers.")
    if kind == "long":
        base = ("A full marble race tournament! Pick one color and follow it through every race. Points after each "
                "race decide the champion at the end. Relaxing ASMR marble sounds all the way.")
    return (f"{base}\n\n{extra}\nWhich color did you pick? Tell us in the comments!\n\n"
            "Every race and sound is made by Aly Kids Kingdom.\n\n"
            "#marblerace #satisfying #asmr #marblerun #oddlysatisfying").strip()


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


FORMAT_TAGS = {
    "obby": ["obby", "obby game", "parkour", "lava obby", "obby gameplay", "gameplay", "obby challenge",
             "parkour game", "platformer", "lava parkour"],
    "story": ["bedtime story", "bedtime stories for kids", "kids story", "story time", "read aloud", "picture book",
              "crayon drawing", "animated story", "stories for toddlers", "Aly Kids Kingdom"],
    "asmr": ["satisfying video", "oddly satisfying", "asmr", "asmr animation", "relaxing video", "satisfying animation",
             "oddly satisfying video", "calm video", "satisfying sounds"],
}


def _finish(kind, title, desc, video, thumb, length, release, upload, info):
    from .main import write_review
    fmt = info.get("format", "marble")
    tags = TAGS if fmt == "marble" else FORMAT_TAGS.get(fmt, FORMAT_TAGS["asmr"])
    result = {"mode": kind, "game": fmt, "title": title, "length_sec": round(length, 1),
              "release_et": release.isoformat() if release else None, "file": video.name, "clips": [], **info}
    if upload:
        when = release.strftime("%Y-%m-%dT%H:%M") if release else None
        if os.environ.get("UPLOADER", "youtube") == "zernio":
            from . import upload as up
        else:
            from . import youtube as up
        vid, url = up.upload(str(video), str(thumb), title, desc, tags, scheduled_for=when)
        result.update(upload_id=vid, youtube_url=url)
    pkg = {"thumb_text": "", "tags": tags}
    write_review(result, pkg, desc, video.parent)
    print(f"  FINAL {kind}: {title} | {length / 60:.1f} min")
    return result


# ------------------------------------------------------------------ other viral ASMR formats

FORMAT_META = {
    "ring": {"titles": ["Can the Ball Escape the Rings? Satisfying ASMR", "Ball Escapes Spinning Rings! ASMR",
                        "Will It Escape? Satisfying Ring Escape"], "thumb": ["CAN IT ESCAPE?", "ESCAPE!"],
             "desc": "A bouncing ball tries to escape spinning rainbow rings! Every bounce plays a calm bell note."},
    "grow": {"titles": ["The Ball Grows Every Bounce! Satisfying ASMR", "Bigger Every Bounce! Relaxing ASMR",
                        "How Big Can It Get? Satisfying Bounce"], "thumb": ["HOW BIG?", "IT GROWS!"],
             "desc": "A little ball grows bigger every time it bounces, until it fills the whole circle!"},
    "battle": {"titles": ["Which Color Wins? Color Battle ASMR", "Color Battle: Pick Your Team!",
                          "Satisfying Color Battle, Who Wins?"], "thumb": ["WHO WINS?", "PICK A COLOR!"],
               "desc": "Colors battle to paint the board. Pick a team and cheer! Soft ASMR ticks on every hit."},
}
FORMAT_META.update({
    "wash": {"titles": ["Satisfying Power Wash ASMR, So Dirty to So Clean!", "Watch It Get Clean! Power Wash ASMR",
                        "Oddly Satisfying Cleaning ASMR"], "thumb": ["SO DIRTY!", "SO CLEAN!"],
             "desc": "A water jet cleans a very dirty picture row by row. Relaxing water ASMR sounds."},
    "cut": {"titles": ["Satisfying Soap Cutting ASMR", "Crunchy Soap Cutting, So Relaxing!",
                       "Slice by Slice: Satisfying Cutting ASMR"], "thumb": ["CRUNCHY!", "SLICE!"],
            "desc": "Thin slices cut from a colorful soap block. Crunchy, relaxing cutting ASMR."},
    "sort": {"titles": ["Satisfying Ball Sort Puzzle ASMR", "Sort All the Colors! Ball Sort",
                        "Ball Sort Puzzle Solved, So Satisfying"], "thumb": ["SORT IT!", "SO SATISFYING"],
             "desc": "Colorful balls hop from tube to tube until every tube has one color. Soft pop sounds."},
})
FORMAT_META.update({
    "stairs": {"titles": ["Glass Bottles Falling Down the Stairs ASMR", "Will It Break? Glass vs Stairs",
                          "Glass Jars Down the Stairs, So Satisfying!"], "thumb": ["WILL IT BREAK?", "SMASH!"],
               "desc": "Glass bottles, jars, bulbs and vases tumble down a long staircase, clink by clink, and shatter "
                       "at the bottom. Real physics, real glass ASMR sounds."},
    "press": {"titles": ["Hydraulic Press vs Glass, Jelly and Cans ASMR", "Satisfying Hydraulic Press Crushing",
                         "What Happens Under a Hydraulic Press?"], "thumb": ["CRUSH!", "PRESS IT!"],
              "desc": "A hydraulic press slowly crushes glass balls, jelly cubes, soda cans, wooden blocks, clay and "
                      "crayons. Crunchy, squishy, smashing ASMR."},
    "domino": {"titles": ["Satisfying Domino Chain ASMR", "Watch Every Domino Fall!", "Long Domino Run, Clack Clack Clack"],
               "thumb": ["ALL FALL!", "DOMINOES!"],
               "desc": "A long colourful domino chain falls step by step. Relaxing wooden clack ASMR."},
})
ALL_FORMATS = ["stairs", "press", "domino", "ring", "grow", "battle", "wash", "cut", "sort", "marble"]
NEW_FORMATS = ["stairs", "press", "domino"]


def make_story_short(work_root, release=None, upload=False, seed=None):
    """Crayon Picture Book bedtime story (Lemo-Opuscar crayon style), narrated."""
    from . import storybook
    seed = seed if seed is not None else random.randrange(10**9)
    stamp = datetime.now(PKT).strftime("%Y-%m-%d-%H%M%S")
    work = work_root / f"{stamp}-story-short"
    print(f"\n=== STORYBOOK SHORT | seed {seed} ===")
    res = storybook.make(work, seed, vertical=True, pages=5)
    out = work / "storybook.mp4"
    thumb = work / "thumbnail.jpg"
    thumbs.thumbnail(res["thumb"], "STORY TIME!", "story", thumb, size=(config.SW, config.SH))
    story = res["story"]
    title = f"{res['title']} | Bedtime Story for Kids #shorts"
    text = "\n".join(l["text"] for p in story["pages"] for l in p["lines"])
    desc = (f"{res['title']}: a gentle picture-book story drawn live in crayon, read aloud for little ones.\n\n{text}"
            "\n\nStory, drawings and music by Aly Kids Kingdom.\n\n#bedtimestory #kidsstory #storytime #shorts")
    return _finish("short", title, desc, out, thumb, res["length"], release, upload, {"format": "story", "seed": seed})


OBBY_TITLES = ["Can {n} Beat This Lava Obby?", "Lava Obby Challenge! Can We Win?", "Hardest Obby Ever? Let's Try!",
               "Don't Fall in the Lava! Obby Run", "Obby Parkour Challenge with {n}!"]
OBBY_LONG = ["{s} Stage Obby Challenge! Lava, Candy, Ice and Space Worlds", "Can {n} Beat {s} Obby Stages? Full Run",
             "Giant Obby Adventure: {s} Stages of Parkour Fun!"]


def make_obby(work_root, release=None, upload=False, seed=None, vertical=True):
    from . import obby
    seed = seed if seed is not None else random.randrange(10**9)
    rng = random.Random(seed)
    stamp = datetime.now(PKT).strftime("%Y-%m-%d-%H%M%S")
    kind = "short" if vertical else "long"
    work = work_root / f"{stamp}-obby-{kind}"
    print(f"\n=== OBBY {kind.upper()} | seed {seed} ===")
    out = work / f"obby-{kind}.mp4"
    res = obby.make(out, work, seed, vertical, minutes=None if vertical else config.LONG_MINUTES)
    thumb = work / "thumbnail.jpg"
    thumbs.thumbnail(res["thumb"], rng.choice(["DON'T FALL!", "CAN WE WIN?", "LAVA OBBY!"]), "obby", thumb,
                     size=(config.SW, config.SH) if vertical else (1280, 720))
    n = res["name"].title()
    title = (rng.choice(OBBY_TITLES).format(n=n) + " #shorts") if vertical else rng.choice(OBBY_LONG).format(n=n, s=res["stages"])
    desc = (f"{n} runs, jumps and bounces through a floating block obby over hot lava! Trampolines, moving platforms, "
            f"swinging hammers and checkpoints. {res['stages']} stages and {res['deaths']} oopsies. Which part was your "
            "favorite?\n\nEvery level, character, sound and song is made by Aly Kids Kingdom.\n\n"
            "#obby #parkour #gaming #gameplay" + (" #shorts" if vertical else ""))
    return _finish(kind, title, desc, out, thumb, res["length"], release, upload, {"format": "obby", "seed": seed})


def make_format_short(fmt, work_root, release=None, upload=False, seed=None):
    if fmt == "obby":
        return make_obby(work_root, release, upload, seed, True)
    if fmt == "story":
        return make_story_short(work_root, release, upload, seed)
    if fmt == "marble":
        return make_short(work_root, release, upload, seed)
    from . import asmr
    seed = seed if seed is not None else random.randrange(10**9)
    rng = random.Random(seed)
    stamp = datetime.now(PKT).strftime("%Y-%m-%d-%H%M%S")
    work = work_root / f"{stamp}-{fmt}-short"
    work.mkdir(parents=True, exist_ok=True)
    print(f"\n=== {fmt.upper()} SHORT | seed {seed} ===")
    out = work / f"{fmt}-short.mp4"
    res = asmr.FORMATS[fmt](out, work, seed, True, 58)
    meta = FORMAT_META[fmt]
    thumb = work / "thumbnail.jpg"
    thumbs.thumbnail(res["thumb"], rng.choice(meta["thumb"]), "asmr", thumb, size=(config.SW, config.SH))
    title = rng.choice(meta["titles"]) + " #shorts"
    desc = (f"{meta['desc']}\n\nResult: {res['summary']}.\nMade by Aly Kids Kingdom, every animation and sound is "
            "our own.\n\n#satisfying #asmr #oddlysatisfying #relaxing #shorts")
    return _finish("short", title, desc, out, thumb, res["length"], release, upload, {"format": fmt, "seed": seed})


def make_mix_long(work_root, release=None, upload=False, seed=None):
    """15+ minute 16:9 compilation that mixes every format (ring, grow, battle, marble race)."""
    from . import asmr
    seed = seed if seed is not None else random.randrange(10**9)
    rng = random.Random(seed)
    stamp = datetime.now(PKT).strftime("%Y-%m-%d-%H%M%S")
    work = work_root / f"{stamp}-asmr-long"
    work.mkdir(parents=True, exist_ok=True)
    target = config.LONG_MINUTES * 60
    print(f"\n=== ASMR COMPILATION | seed {seed} | target {target / 60:.0f} min ===")
    order = []
    while len(order) < 40:
        batch = ALL_FORMATS[:]
        rng.shuffle(batch)
        order += batch
    parts, total, thumb_src = [], 0.0, None
    for k, fmt in enumerate(order, 1):
        p = work / f"part_{k:02d}.mp4"
        sd = rng.randrange(10**9)
        if fmt == "marble":
            res = marble.race(p, work, sd, vertical=False, title="MARBLE RACE", round_label="WHO WINS?",
                              n_marbles=10, max_seconds=80)
        else:
            res = asmr.FORMATS[fmt](p, work, sd, False, 70)
        thumb_src = thumb_src or res["thumb"]
        parts.append(p)
        total += res["length"]
        print(f"  part {k}: {fmt} ({res['length']:.0f}s) | total {total / 60:.1f} min")
        if total >= target:
            break
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    out = work / "satisfying-asmr-compilation.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True)
    for p in parts:
        p.unlink(missing_ok=True)
    length = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                            "-of", "default=nw=1:nk=1", str(out)]))
    thumb = work / "thumbnail.jpg"
    thumbs.thumbnail(thumb_src, rng.choice(["SO SATISFYING!", "RELAX AND WATCH", "WHO WINS?"]), "asmr", thumb)
    title = rng.choice(["Most Satisfying ASMR Videos | {m} Minutes", "Relaxing Satisfying Animations | ASMR {m} Min",
                        "Satisfying Cleaning, Cutting and Sorting ASMR | {m} Minutes"]).format(m=int(length // 60))
    desc = ("Relax and watch! Power washing, soap cutting, ball sort, balls escaping spinning rings, a ball that grows "
            "every bounce, color battles and marble races, all with calm ASMR sounds.\n\nMade by Aly Kids Kingdom, every animation and sound is our own."
            "\n\n#satisfying #asmr #oddlysatisfying #relaxing #marblerace")
    return _finish("long", title, desc, out, thumb, length, release, upload, {"parts": len(parts), "seed": seed})
