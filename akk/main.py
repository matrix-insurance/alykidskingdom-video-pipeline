"""Aly Kids Kingdom daily pipeline.

  python -m akk.main --cmd DAILY            3 Shorts + 2 long compilations (default schedule)
  python -m akk.main --cmd SHORT --game roblox
  python -m akk.main --cmd LONG  --game minecraft
  python -m akk.main --cmd POOL             search for new Creative Commons gameplay
  python -m akk.main --cmd STATS            how much unused footage is left
  python -m akk.main --cmd CHANNEL          check the YouTube login is Aly Kids Kingdom
  python -m akk.main --cmd MSHORT / MLONG    one marble race Short / one marble tournament
  python -m akk.main --cmd DRYRUN           offline render test with generated footage (no APIs)
"""
import argparse
import math
import os
import random
import re
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import config, render, review, sources, thumbs, voice

ET = ZoneInfo("America/New_York")
PKT = ZoneInfo("Asia/Karachi")
DRY = os.environ.get("DRYRUN") == "1"


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50]


def release_slots(day_offset=1):
    """Next free release day (US Eastern). A day already used by an earlier run is skipped, so a late or repeated
    run never puts two videos on the same slot."""
    import json
    ledger = config.POOL / "release_days.json"
    try:
        used = set(json.loads(ledger.read_text()))
    except Exception:
        used = set()
    day = (datetime.now(ET) + timedelta(days=day_offset)).date()
    while day.isoformat() in used:
        day += timedelta(days=1)
    if os.environ.get("UPLOAD", "true").lower() == "true":
        used.add(day.isoformat())
        ledger.write_text(json.dumps(sorted(used)[-60:]))
    mk = lambda h: datetime(day.year, day.month, day.day, h, 0, tzinfo=ET)
    return [mk(h) for h in config.SHORT_SLOTS_ET], [mk(h) for h in config.LONG_SLOTS_ET]


# ---------------------------------------------------------------- one video

def make_video(game, mode, work_root, release=None, upload=False):
    vertical = mode == "short"
    secs = config.CLIP_SECONDS_SHORT if vertical else config.CLIP_SECONDS_LONG
    if vertical:
        need = max(3, round(config.SHORT_SECONDS / secs))
        fetch_n = need + 4
    else:
        need = math.ceil(config.LONG_MINUTES * 60 / (secs + 1.2))
        fetch_n = int(need * 1.45) + 2
    stamp = datetime.now(PKT).strftime("%Y-%m-%d")
    name = f"{stamp}-{mode}-{game}-{datetime.now(PKT).strftime('%H%M%S')}"
    work = work_root / name
    work.mkdir(parents=True, exist_ok=True)
    print(f"\n=== {mode.upper()} | {config.GAMES[game]['label']} | need {need} moments ===")

    segs = sources.pick_segments(game, fetch_n, secs + (0.0 if vertical else 1.0))
    if not segs:
        raise RuntimeError(f"No {game} footage in the pool. Run POOL first (or add clips to footage/inbox).")
    if not DRY:
        ok = sources.recheck_license({s["id"] for s in segs})
        segs = [s for s in segs if s["id"] in ok]
    with ThreadPoolExecutor(4 if "ok" in sources._CLIENT else 1) as ex:
        paths = list(ex.map(lambda s: sources.fetch(s, work / "clips"), segs))
    items = [{**s, "clip": p, "seconds": secs} for s, p in zip(segs, paths) if p]
    sources.mark_used(segs)  # downloaded or not, do not try the same part again tomorrow
    print(f"  downloaded {len(items)}/{len(segs)} clips")
    if len(items) < (need if vertical else max(6, need // 2)):
        raise RuntimeError(f"Only {len(items)} clips downloaded; not enough for a {mode}.")

    if DRY:
        for i, it in enumerate(items):
            it.update(keep=True, scene=f"test scene {i + 1}", hype=random.randint(3, 9),
                      line="Look at this super cool jump over the lava, friends! Can you believe it?")
    else:
        review.review_clips(items, game, mode, work)
    kept = [it for it in items if it.get("keep")]
    rejected = len(items) - len(kept)
    print(f"  kept {len(kept)} clips, rejected {rejected} (not kid-safe / boring / wrong game)")
    if vertical:
        if len(kept) < 3:
            raise RuntimeError("Fewer than 3 usable clips for the Short.")
        kept = sorted(kept, key=lambda c: -c["hype"])[:need]
    else:
        if len(kept) < max(6, int(need * 0.6)):
            raise RuntimeError(f"Only {len(kept)} usable clips; a compilation needs at least {int(need * 0.6)}.")
        kept = kept[:need]
        best = sorted(range(len(kept)), key=lambda i: -kept[i]["hype"])[:2]
        first, last = kept[best[0]], kept[best[1]] if len(best) > 1 else None
        middle = [c for c in kept if c is not first and c is not last]
        kept = [first] + middle + ([last] if last else [])

    if DRY:
        pkg = {"title": f"{config.GAMES[game]['label']} Test Video" + (" #shorts" if vertical else ""),
               "thumb_text": "EPIC FUN!", "description": "Test.", "tags": ["test"],
               "intro": "" if vertical else "Hi friends, welcome to Aly Kids Kingdom!",
               "outro": "" if vertical else "Thanks for watching! See you next time!"}
    else:
        pkg = review.package(game, mode, kept, config.LONG_MINUTES)

    # voice + segments
    vdir, sdir = work / "voice", work / "seg"
    sdir.mkdir(exist_ok=True)
    seg_files = []
    hero = kept[0]
    hero_frame = work / "hero.jpg"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{hero['seconds'] * 0.5:.2f}", "-i", str(hero["clip"]),
                    "-frames:v", "1", "-q:v", "2", str(hero_frame)], check=True)
    if not vertical and pkg.get("intro"):
        wav = vdir / "intro.wav"
        voice.speak(pkg["intro"], wav)
        png = thumbs.card(hero_frame, pkg["thumb_text"], "Aly Kids Kingdom", game, work / "intro.png", (config.W, config.H))
        seg_files.append(sdir / "000_intro.mp4")
        render.card_segment(png, wav, seg_files[-1], min_dur=4)
    top = pkg["thumb_text"] if vertical else ""
    for i, c in enumerate(kept, 1):
        wav = vdir / f"c{i:03d}.wav"
        voice.speak(c["line"], wav)
        out = sdir / f"{i:03d}.mp4"
        render.segment(c["clip"], wav, c["line"], c["seconds"], out, vertical, top_text=top)
        seg_files.append(out)
        if i % 10 == 0:
            print(f"  rendered {i}/{len(kept)}")
    if not vertical and pkg.get("outro"):
        wav = vdir / "outro.wav"
        voice.speak(pkg["outro"], wav)
        png = thumbs.card(hero_frame, "SEE YOU NEXT TIME!", "Subscribe to Aly Kids Kingdom", game, work / "outro.png",
                          (config.W, config.H))
        seg_files.append(sdir / "999_outro.mp4")
        render.card_segment(png, wav, seg_files[-1], min_dur=5)

    final = work / f"{slug(pkg['title'])}.mp4"
    length = render.join(seg_files, final, work, max_seconds=59.0 if vertical else None, seed=hash(name) % 1000)
    thumb = work / "thumbnail.jpg"
    thumbs.thumbnail(hero_frame, pkg["thumb_text"], game, thumb,
                     size=(config.SW, config.SH) if vertical else (1280, 720))
    credit = review.credits_block(kept)
    description = (pkg["description"].strip() + "\n\n" + credit).strip()
    print(f"  FINAL {final.name}: {length / 60:.1f} min")

    result = {"mode": mode, "game": game, "title": pkg["title"], "length_sec": round(length, 1),
              "release_et": release.isoformat() if release else None, "file": final.name,
              "clips": [{k: c[k] for k in ("id", "start", "end", "channel", "url", "scene", "line", "hype")}
                        for c in kept]}
    if upload and not DRY:
        when = release.strftime("%Y-%m-%dT%H:%M") if release else None
        if os.environ.get("UPLOADER", "youtube") == "zernio":
            from . import upload as up
        else:
            from . import youtube as up
        post_id, url = up.upload(str(final), str(thumb), pkg["title"], description, pkg.get("tags", []),
                                 scheduled_for=when)
        result.update(upload_id=post_id, youtube_url=url)
    write_review(result, pkg, description, work)
    return result


def write_review(result, pkg, description, work):
    out = config.OUTPUT / datetime.now(PKT).strftime("%Y-%m-%d")
    out.mkdir(parents=True, exist_ok=True)
    rel = result["release_et"]
    rel_txt = "not scheduled (upload off)"
    if rel:
        r = datetime.fromisoformat(rel)
        rel_txt = f"{r.strftime('%a %d %b, %I:%M %p')} US Eastern = {r.astimezone(PKT).strftime('%a %I:%M %p')} Pakistan"
    lines = [f"# {result['title']}", "",
             f"- Type: {result['mode']} | Game: {(config.GAMES.get(result['game']) or {'label': str(result['game']).title()})['label']} | Length: "
             f"{result['length_sec'] / 60:.1f} min",
             f"- Goes public: {rel_txt}",
             f"- YouTube: {result.get('youtube_url') or 'not uploaded'}",
             f"- Video download: GitHub > Actions > this run > Artifacts > videos (file `{result['file']}`)", "",
             "## Thumbnail text", pkg["thumb_text"], "", "## Description", "```", description, "```", "",
             "## Tags", ", ".join(pkg.get("tags", [])), "", "## Commentary, clip by clip"]
    if pkg.get("intro"):
        lines.append(f"- INTRO: {pkg['intro']}")
    for i, c in enumerate(result["clips"], 1):
        lines.append(f"{i}. ({c['scene']}) {c['line']}  \n   source: {c['url'] or c['id']} @ {int(c['start'])}s")
    if pkg.get("outro"):
        lines.append(f"- OUTRO: {pkg['outro']}")
    path = out / f"{slug(result['title'])}-{result['mode']}.md"
    path.write_text("\n".join(lines) + "\n")
    render.save_meta(work / "result.json", result)
    print("  review file:", path)


# ---------------------------------------------------------------- daily plan

def ensure_pool():
    stats = sources.pool_stats()
    print("Footage pool:", stats)
    low = [g for g, s in stats.items() if s["unused_hours"] < 4]
    if low:
        print("Pool low for", low, "- searching for more Creative Commons gameplay")
        try:
            sources.refresh_pool(low)
        except SystemExit as e:
            print("  pool refresh skipped:", e)
        print("Footage pool now:", sources.pool_stats())


def marble_daily(upload):
    from . import marble_videos as mv
    shorts_at, longs_at = release_slots(1)
    day = datetime.now(PKT).toordinal()
    fmts = mv.ALL_FORMATS[:]
    random.Random(day).shuffle(fmts)
    fmts = [f for f in fmts if f != "marble"][:config.SHORTS_PER_DAY] if day % 3 else fmts[:config.SHORTS_PER_DAY]
    if os.environ.get("STORY_SHORTS", "0") == "1":  # crayon story Shorts: off unless STORY_SHORTS=1
        fmts = ["story"] + fmts[:max(0, config.SHORTS_PER_DAY - 1)]
    # gameplay first, then always one smashing/breaking ASMR, then a different format each day
    smash_pick = random.Random(day).choice(mv.NEW_FORMATS)
    rest = [f for f in fmts if f != smash_pick]
    fmts = ["obby", smash_pick] + rest[:max(0, config.SHORTS_PER_DAY - 2)]
    plan = [("long", None, longs_at[i % len(longs_at)]) for i in range(config.LONGS_PER_DAY)] + \
           [("short", fmts[i % len(fmts)], shorts_at[i % len(shorts_at)]) for i in range(config.SHORTS_PER_DAY)]
    done, failed = [], []
    for kind, fmt, when in plan:
        try:
            if kind == "long":
                first_long = not any(r["mode"] == "long" for r in done)
                done.append(mv.make_obby(config.WORK, when, upload, vertical=False) if first_long
                            else mv.make_mix_long(config.WORK, when, upload))
            else:
                done.append(mv.make_format_short(fmt, config.WORK, when, upload))
        except Exception as e:
            traceback.print_exc()
            failed.append(f"{kind}: {str(e)[:200]}")
    print("\n===== SUMMARY =====")
    for r in done:
        print(f"OK   {r['mode']:5} {r['length_sec'] / 60:5.1f} min  {r['title']}  -> {r.get('youtube_url') or r['release_et']}")
    for f in failed:
        print("FAIL", f)
    if not done:
        raise SystemExit("No video was made today.")


def daily(upload):
    if config.CONTENT == "marble":
        return marble_daily(upload)
    ensure_pool()
    shorts_at, longs_at = release_slots(1)
    games = list(config.GAMES)
    day = datetime.now(PKT).toordinal()
    plan = []
    for i in range(config.LONGS_PER_DAY):
        plan.append(("long", games[(day + i) % len(games)], longs_at[i % len(longs_at)]))
    for i in range(config.SHORTS_PER_DAY):
        plan.append(("short", games[(day + i + 1) % len(games)], shorts_at[i % len(shorts_at)]))
    done, failed = [], []
    for mode, game, when in plan:
        try:
            done.append(make_video(game, mode, config.WORK, when, upload))
        except Exception as e:
            traceback.print_exc()
            other = [g for g in games if g != game]
            print(f"  !! {mode} {game} failed ({str(e)[:160]}); trying {other[0]} instead")
            try:
                done.append(make_video(other[0], mode, config.WORK, when, upload))
            except Exception as e2:
                traceback.print_exc()
                failed.append(f"{mode} ({game}/{other[0]}): {str(e2)[:200]}")
    print("\n===== SUMMARY =====")
    for r in done:
        print(f"OK   {r['mode']:5} {r['length_sec'] / 60:5.1f} min  {r['title']}  -> {r.get('youtube_url') or r['release_et']}")
    for f in failed:
        print("FAIL", f)
    if not done:
        raise SystemExit("No video was made today.")


# ---------------------------------------------------------------- offline test

def dryrun():
    """Make fake gameplay clips and render 1 Short + 1 short compilation with silent voice."""
    os.environ["TTS_ENGINE"] = "silent"
    src = config.WORK / "dry_src.mp4"
    src.parent.mkdir(parents=True, exist_ok=True)
    if not src.exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                        "-f", "lavfi", "-i", "sine=frequency=330", "-t", "600", "-c:v", "libx264", "-preset",
                        "ultrafast", "-c:a", "aac", str(src)], check=True)
    sources.inbox_sources = lambda: {"inbox:dry": {"game": "minecraft", "title": "dry", "channel": "Test",
                                                   "license": "test", "url": "", "duration": 600.0, "path": str(src)}}
    sources.CANDIDATES = config.WORK / "dry_candidates.json"
    sources.USED = config.WORK / "dry_used.json"
    config.LONG_MINUTES = 1.5
    config.OUTPUT = config.WORK / "dry_output"
    make_video("minecraft", "short", config.WORK)
    make_video("minecraft", "long", config.WORK)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cmd", default="DAILY")
    ap.add_argument("--game", default="")
    a = ap.parse_args()
    cmd = (a.cmd or "DAILY").strip().upper()
    upload = (os.environ.get("UPLOAD", "true").lower() == "true" and os.environ.get("UPLOADER", "youtube") != "none")
    game = a.game.strip().lower() if cmd != "BATCH" else a.game
    game = game or random.choice(list(config.GAMES))
    if cmd == "DAILY":
        daily(upload)
    elif cmd in ("SHORT", "LONG"):
        ensure_pool()
        shorts_at, longs_at = release_slots(1)
        when = (shorts_at if cmd == "SHORT" else longs_at)[0]
        make_video(game, cmd.lower(), config.WORK, when, upload)
    elif cmd == "BATCH":  # --game "obby@2026-12-06T11:00;wash@2026-12-06T15:00" (US Eastern release times)
        from . import marble_videos as mv
        ok, bad = [], []
        for item in [x for x in a.game.split(";") if "@" in x]:
            fmt, when = item.strip().split("@")
            rel = datetime.strptime(when, "%Y-%m-%dT%H:%M").replace(tzinfo=ET)
            try:
                r = mv.make_obby(config.WORK, rel, upload, vertical=False) if fmt == "obbylong" else \
                    mv.make_format_short(fmt, config.WORK, rel, upload)
                ok.append(f"{fmt} -> {r['title']} ({when} ET) {r.get('youtube_url') or ''}")
            except Exception as e:
                traceback.print_exc()
                bad.append(f"{fmt}: {str(e)[:200]}")
        print("\n===== BATCH SUMMARY =====")
        for x in ok:
            print("OK  ", x)
        for x in bad:
            print("FAIL", x)
    elif cmd in ("RING", "GROW", "BATTLE", "WASH", "CUT", "SORT", "STAIRS", "PRESS", "DOMINO", "STORY", "OBBY",
                 "OBBYLONG", "MIXLONG"):
        from . import marble_videos as mv
        shorts_at, longs_at = release_slots(1)
        if cmd == "OBBYLONG":
            mv.make_obby(config.WORK, longs_at[0], upload, vertical=False)
        elif cmd == "MIXLONG":
            mv.make_mix_long(config.WORK, longs_at[0], upload)
        else:
            mv.make_format_short(cmd.lower(), config.WORK, shorts_at[0], upload)
    elif cmd in ("MSHORT", "MLONG", "MARBLE"):
        from . import marble_videos as mv
        shorts_at, longs_at = release_slots(1)
        if cmd == "MARBLE":
            marble_daily(upload)
        elif cmd == "MSHORT":
            mv.make_short(config.WORK, shorts_at[0], upload)
        else:
            mv.make_long(config.WORK, longs_at[0], upload)
    elif cmd == "POOL":
        sources.refresh_pool([game] if a.game else None)
        print(sources.pool_stats())
    elif cmd == "STATS":
        print(sources.pool_stats())
        if os.environ.get("YT_REFRESH_TOKEN"):
            from . import youtube
            youtube.channel()
    elif cmd == "CHANNEL":  # check which channel the YouTube login points to
        from . import youtube
        youtube.channel()
    elif cmd == "DRYRUN":
        dryrun()
    elif cmd == "MANUAL":  # --game <folder in manual/>: upload a finished film (video.mp4, thumb.jpg, meta.json) and publish it now
        import json
        from . import upload as zu
        d = config.ROOT / "manual" / a.game.strip()
        meta = json.loads((d / "meta.json").read_text())
        video = d / "video.mp4"
        if not video.exists():  # GitHub refuses files over 100 MB, so a long film is committed in parts
            parts = sorted(d.glob("video.mp4.part*"))
            if not parts:
                raise SystemExit(f"No video.mp4 or video.mp4.part* in {d}")
            video = config.ROOT / "work" / f"manual-{d.name}.mp4"
            video.parent.mkdir(parents=True, exist_ok=True)
            with open(video, "wb") as out:
                for p in parts:
                    out.write(p.read_bytes())
            print("Joined", len(parts), "parts:", video.stat().st_size, "bytes")
            want = meta.get("video_bytes")
            if want and video.stat().st_size != want:
                raise SystemExit(f"Joined video is {video.stat().st_size} bytes, expected {want}")
        post_id, url = zu.upload(str(video), str(d / "thumb.jpg"), meta["title"], meta["description"],
                                 meta.get("tags", []), None, meta.get("category", "1"), meta.get("madeForKids"))
        print("MANUAL upload:", meta["title"], "| zernio post", post_id, "|", url or "(YouTube still processing)")
    else:
        raise SystemExit(f"Unknown command {cmd}")


if __name__ == "__main__":
    main()
