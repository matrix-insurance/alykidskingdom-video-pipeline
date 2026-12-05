"""Gemini looks at frames of every clip: drops anything not right for kids, then writes the commentary for
what is actually on screen, plus the title, description, tags and thumbnail text."""
import json
import subprocess

from . import config
from .gemini import generate, parse_json

BATCH = 8

CLIP_PROMPT = """You are the voice of "Aly Kids Kingdom" ({handle}), a YouTube channel where a cheerful narrator
reacts to {game} gameplay for kids aged 6-12. Above are 3 frames (start, middle, end) from each of {n} clips.

For EACH clip decide:
- keep: false if ANY frame shows: blood, gore, scary/horror monsters or jump-scare maps, weapons used on players in a
  realistic way, rude or adult words/signs/usernames/chat, a real person's face or webcam, personal info, a menu,
  loading screen, black/blank screen, heavy blur, a different game than {game}, or nothing happening. Otherwise true.
- scene: 6-12 words describing what is really visible (for the editor's notes).
- hype: 1-10, how fun/exciting the moment looks for a kid.
- line: commentary spoken over this clip, {words_lo}-{words_hi} words. {style}
  Rules: simple happy American English, short sentences, speak about what is VISIBLE in these frames only
  (blocks, builds, jumps, mobs, colors, obstacles, coins, pets...). Excited, kind, never mean, never scary.
  No made-up facts about the player, no names of real people, no "I played this", no asking kids for personal
  info, no telling them to buy anything, no emojis, no brand slogans. Vary the openings; do not start every line
  with "Wow". Use the game's real words correctly ({game_words}).

Return JSON only: {{"clips": [{{"n": 1, "keep": true, "scene": "...", "hype": 7, "line": "..."}}, ...]}}
with exactly {n} items in the same order."""

STYLE_LONG = ("Clips run one after another in a long compilation, so connect naturally "
              "(\"Next up...\", \"Now look at this...\") now and then.")
STYLE_SHORT = ("This is a fast YouTube Short. Every line must be punchy. Clip 1's line is the HOOK: a question or "
               "\"wait for it\" moment that makes kids keep watching.")

GAME_WORDS = {
    "minecraft": "Creeper, Enderman, Steve, Nether, redstone, diamond pickaxe, crafting table, village, mob, biome",
    "roblox": "obby, checkpoint, avatar, tycoon, Robux (never offer them), simulator, lobby, badge, spawn",
}


def frames(clip, out_dir, seconds):
    out_dir.mkdir(parents=True, exist_ok=True)
    imgs = []
    for k, frac in enumerate((0.15, 0.5, 0.85)):
        p = out_dir / f"{clip.stem}_{k}.jpg"
        if not p.exists():
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{seconds * frac:.2f}", "-i", str(clip),
                            "-frames:v", "1", "-vf", "scale=448:-2", "-q:v", "5", str(p)], check=True)
        imgs.append(p)
    return imgs


def review_clips(items, game, mode, work):
    """items: list of dicts with 'clip' (Path) and 'seconds'. Adds keep/scene/hype/line to each."""
    secs = items[0]["seconds"] if items else 10
    lo = max(6, int(secs * config.WORDS_PER_SECOND * 0.55))
    hi = max(lo + 4, int(secs * config.WORDS_PER_SECOND * 0.85))
    for b in range(0, len(items), BATCH):
        batch = items[b:b + BATCH]
        images = []
        for n, it in enumerate(batch, 1):
            for k, p in enumerate(frames(it["clip"], work / "frames", it["seconds"])):
                images.append((p.read_bytes(), f"Clip {n}, frame {k + 1}:"))
        prompt = CLIP_PROMPT.format(handle=config.CHANNEL_HANDLE, game=config.GAMES[game]["label"], n=len(batch),
                                    words_lo=lo, words_hi=hi,
                                    style=STYLE_SHORT if mode == "short" else STYLE_LONG,
                                    game_words=GAME_WORDS.get(game, ""))
        try:
            text, _ = generate(prompt, json_mode=True, temperature=0.9, images=images)
            res = parse_json(text).get("clips", [])
        except Exception as e:
            print("  !! clip review failed, dropping this batch:", str(e)[:200])
            res = []
        for n, it in enumerate(batch, 1):
            r = next((x for x in res if int(x.get("n", 0)) == n), None)
            if not r:
                it.update(keep=False, scene="no review", hype=0, line="")
                continue
            line = " ".join(str(r.get("line", "")).split())
            it.update(keep=bool(r.get("keep")) and len(line.split()) >= 4, scene=str(r.get("scene", ""))[:120],
                      hype=int(r.get("hype") or 0), line=line)
        print(f"  reviewed clips {b + 1}-{b + len(batch)}: kept {sum(1 for i in batch if i['keep'])}")
    return items


PACKAGE_PROMPT = """You package videos for "Aly Kids Kingdom" ({handle}), a kids' {game} gameplay channel with a cheerful
narrator. Audience: kids 6-12 in the USA and worldwide (videos are marked Made for Kids).
Format: {fmt}. Clip-by-clip notes of what happens:
{scenes}

Write JSON only:
{{"title": "...",              // under 70 characters, exciting, honest, includes "{game}"; Shorts end with " #shorts"
  "thumb_text": "...",         // 2-4 BIG words for the thumbnail, no emojis
  "description": "...",        // 2 short friendly paragraphs about what happens, then 3-6 hashtags. No links.
  "tags": ["..."],             // 12-18 search tags
  "intro": "...",              // {intro_note}
  "outro": "..."}}             // {outro_note}
Rules: no clickbait lies, nothing scary, no real people, no "free Robux", no promises the video doesn't keep."""


def package(game, mode, kept, minutes):
    scenes = "\n".join(f"{i + 1}. {c['scene']}" for i, c in enumerate(kept))
    if mode == "short":
        fmt = "YouTube Short, under 60 seconds"
        intro_note = "empty string"
        outro_note = "empty string"
    else:
        fmt = f"{minutes:.0f}-minute gameplay compilation with commentary"
        intro_note = "12-22 spoken words welcoming kids to Aly Kids Kingdom and teasing what's coming"
        outro_note = "14-24 spoken words: thank you for watching, ask a fun question, invite to the next adventure"
    prompt = PACKAGE_PROMPT.format(handle=config.CHANNEL_HANDLE, game=config.GAMES[game]["label"], fmt=fmt,
                                   scenes=scenes, intro_note=intro_note, outro_note=outro_note)
    try:
        text, _ = generate(prompt, json_mode=True, temperature=0.8)
        p = parse_json(text)
    except Exception as e:
        print("  !! package failed, using defaults:", str(e)[:200])
        p = {}
    label = config.GAMES[game]["label"]
    p.setdefault("title", f"{label} Fun Moments for Kids!" + (" #shorts" if mode == "short" else ""))
    p.setdefault("thumb_text", "SO MUCH FUN!")
    p.setdefault("description", f"Fun {label} gameplay moments with Aly Kids Kingdom!")
    p.setdefault("tags", [label, f"{label} for kids", "gameplay", "kids gaming", "Aly Kids Kingdom"])
    p.setdefault("intro", "" if mode == "short" else f"Hi friends, welcome to Aly Kids Kingdom! Get ready for awesome {label} moments!")
    p.setdefault("outro", "" if mode == "short" else "Thanks for watching, friends! Which moment was your favorite? See you on the next adventure!")
    p["title"] = p["title"].strip()[:100]
    if mode == "short" and "#shorts" not in p["title"].lower():
        p["title"] = (p["title"][:91] + " #shorts")
    return p


def credits_block(segments):
    seen, lines = set(), []
    for s in segments:
        if s["id"] in seen:
            continue
        seen.add(s["id"])
        if s["id"].startswith("inbox:"):
            if s.get("channel"):
                lines.append(f"- {s['channel']} ({s['license']})")
            continue
        lines.append(f"- \"{s['title']}\" by {s['channel']}: {s['url']} (CC BY)")
    if not lines:
        return ""
    return ("Gameplay footage credits (used under Creative Commons Attribution, thank you!):\n" + "\n".join(lines) +
            "\nCommentary, editing and music: Aly Kids Kingdom.")


def dump(path, data):
    path.write_text(json.dumps(data, indent=1, default=str))
