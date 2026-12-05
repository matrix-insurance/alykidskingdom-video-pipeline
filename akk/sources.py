"""Gameplay footage that we are allowed to reuse.

1. YouTube videos that their creators published under Creative Commons (CC BY). Found with the YouTube Data API
   (videoLicense=creativeCommon) and re-checked one by one (status.license == "creativeCommon") before use.
   Every creator used in a video is credited in its description.
2. Your own or licensed clips in footage/inbox/ (listed in footage/inbox/credits.csv).

Standard-license YouTube videos and Twitch VODs are never used: reusing them needs the creator's permission.
"""
import csv
import json
import os
import random
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import config

API = "https://www.googleapis.com/youtube/v3"
CANDIDATES = config.POOL / "candidates.json"
USED = config.POOL / "used.json"
BLOCKED = config.POOL / "blocked_channels.txt"

# Titles that suggest content we do not want on a kids channel
BAD_TITLE = re.compile(
    r"horror|scary|creepy|jump ?scare|\bblood|\bgore\b|nsfw|18\+|kill(ing)? (my|the)|murder|dead body|drunk|"
    r"\bdoors\b|backrooms|rake|siren head|huggy|poppy playtime|rainbow friends|exe\b|cursed|prank|"
    r"girlfriend|boyfriend|\bkiss|dating|\btroll(ing)?\b|\brage\b|swear|\bcuss|\br\.i\.p\b|hacker|\bhack(s|ed)?\b|"
    r"free robux|giveaway|#shorts|\blive\b|livestream|stream highlights|podcast|reaction",
    re.I)


def _load(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, sort_keys=True))


def _iso_seconds(iso):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _blocked():
    try:
        return {l.strip() for l in BLOCKED.read_text().splitlines() if l.strip() and not l.startswith("#")}
    except FileNotFoundError:
        return set()


# ---------------------------------------------------------------- YouTube Creative Commons search

def refresh_pool(games=None, per_query=50):
    """Search Creative Commons gameplay and add verified videos to pool/candidates.json.
    Costs ~100 API units per search; the free daily quota is 10,000."""
    key = config.env("YOUTUBE_API_KEY")
    pool = _load(CANDIDATES, {})
    blocked = _blocked()
    added = 0
    for game in games or config.GAMES:
        queries = list(config.GAMES[game]["queries"])
        random.shuffle(queries)
        for q in queries[:3]:
            for duration in ("medium", "long"):  # 4-20 min and 20+ min videos
                params = {"part": "snippet", "q": q, "type": "video", "videoLicense": "creativeCommon",
                          "videoDuration": duration, "maxResults": per_query, "safeSearch": "strict",
                          "relevanceLanguage": "en", "order": random.choice(["relevance", "viewCount", "date"]),
                          "key": key}
                r = requests.get(f"{API}/search", params=params, timeout=60)
                if r.status_code != 200:
                    print("  youtube search failed:", r.status_code, r.text[:300])
                    if r.status_code == 403:
                        return added
                    continue
                ids = [it["id"]["videoId"] for it in r.json().get("items", []) if it.get("id", {}).get("videoId")]
                ids = [i for i in ids if i not in pool]
                added += _verify(ids, game, pool, key, blocked)
                time.sleep(0.5)
    _save(CANDIDATES, pool)
    print(f"Pool: +{added} new Creative Commons videos, {len(pool)} total")
    return added


def _verify(ids, game, pool, key, blocked):
    added = 0
    for i in range(0, len(ids), 50):
        r = requests.get(f"{API}/videos", params={"part": "snippet,status,contentDetails", "id": ",".join(ids[i:i + 50]),
                                                   "key": key}, timeout=60)
        if r.status_code != 200:
            print("  youtube videos.list failed:", r.status_code, r.text[:200])
            continue
        for v in r.json().get("items", []):
            sn, st, cd = v["snippet"], v["status"], v["contentDetails"]
            dur = _iso_seconds(cd.get("duration"))
            text = f"{sn.get('title', '')} {' '.join(sn.get('tags', [])[:15])}"
            why = None
            if st.get("license") != "creativeCommon":
                why = "not CC"
            elif sn.get("liveBroadcastContent", "none") != "none":
                why = "live"
            elif dur < 240:
                why = "too short"
            elif sn.get("channelId") in blocked:
                why = "blocked channel"
            elif BAD_TITLE.search(text):
                why = "title not kid-safe"
            elif config.GAMES[game]["label"].lower() not in text.lower():
                why = "different game"
            elif st.get("privacyStatus") != "public":
                why = "not public"
            if why:
                continue
            pool[v["id"]] = {
                "game": game, "title": sn.get("title", "")[:150], "channel": sn.get("channelTitle", ""),
                "channelId": sn.get("channelId", ""), "duration": dur, "license": "Creative Commons Attribution (CC BY)",
                "url": f"https://www.youtube.com/watch?v={v['id']}",
                "channelUrl": f"https://www.youtube.com/channel/{sn.get('channelId', '')}",
                "verified": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            }
            added += 1
    return added


def recheck_license(video_ids):
    """Right before use: drop any video whose creator switched it away from Creative Commons."""
    key = config.env("YOUTUBE_API_KEY", required=False)
    if not key:
        return set(video_ids)
    ok = set()
    yt = [v for v in video_ids if not v.startswith("inbox:")]
    for i in range(0, len(yt), 50):
        r = requests.get(f"{API}/videos", params={"part": "status", "id": ",".join(yt[i:i + 50]), "key": key}, timeout=60)
        if r.status_code != 200:
            return set(video_ids)  # cannot check right now; pool entries were verified when added
        for v in r.json().get("items", []):
            if v["status"].get("license") == "creativeCommon" and v["status"].get("privacyStatus") == "public":
                ok.add(v["id"])
    gone = set(yt) - ok
    if gone:
        pool = _load(CANDIDATES, {})
        for g in gone:
            pool.pop(g, None)
            print("  removed from pool (no longer CC/public):", g)
        _save(CANDIDATES, pool)
    return ok | {v for v in video_ids if v.startswith("inbox:")}


# ---------------------------------------------------------------- inbox (own / licensed clips)

def inbox_sources():
    """footage/inbox/credits.csv rows: file,game,credit,license"""
    out = {}
    path = config.INBOX / "credits.csv"
    if not path.exists():
        return out
    for row in csv.DictReader(path.open()):
        f = config.INBOX / (row.get("file") or "").strip()
        game = (row.get("game") or "").strip().lower()
        if not f.exists() or game not in config.GAMES:
            continue
        out[f"inbox:{f.name}"] = {"game": game, "title": f.name, "channel": (row.get("credit") or "").strip(),
                                  "license": (row.get("license") or "own footage").strip(), "url": "",
                                  "duration": _probe(f), "path": str(f)}
    return out


def _probe(path):
    try:
        return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "default=nw=1:nk=1", str(path)]))
    except Exception:
        return 0.0


# ---------------------------------------------------------------- picking moments

def pick_segments(game, count, seconds, rng=None):
    """Spread `count` moments of `seconds` over as many different videos as possible, never repeating a
    part of a video that an earlier upload already used."""
    rng = rng or random.Random()
    pool = {k: v for k, v in {**_load(CANDIDATES, {}), **inbox_sources()}.items() if v["game"] == game}
    used = _load(USED, {})
    if not pool:
        return []
    vids = list(pool)
    rng.shuffle(vids)
    vids.sort(key=lambda v: sum(e - s for s, e in used.get(v, [])) / max(1, pool[v]["duration"]))
    per_video_cap = max(2, -(-count // max(1, len(vids))) + 1)
    out, taken = [], {}
    rounds = 0
    while len(out) < count and rounds < 12:
        rounds += 1
        progress = False
        for vid in vids:
            if len(out) >= count:
                break
            if taken.get(vid, 0) >= per_video_cap:
                continue
            d = pool[vid]["duration"]
            lo, hi = max(12.0, d * 0.07), d * 0.92 - seconds
            if hi <= lo:
                continue
            busy = used.get(vid, []) + [(s, e) for v2, s, e in ((o["id"], o["start"], o["end"]) for o in out) if v2 == vid]
            for _ in range(12):
                s = round(rng.uniform(lo, hi), 1)
                e = s + seconds
                if all(e + 4 < bs or s > be + 4 for bs, be in busy):
                    out.append({"id": vid, "start": s, "end": e, **{k: pool[vid][k] for k in
                                ("game", "title", "channel", "license", "url")}, "path": pool[vid].get("path")})
                    taken[vid] = taken.get(vid, 0) + 1
                    progress = True
                    break
        if not progress:
            break
    rng.shuffle(out)
    return out


def mark_used(segments):
    used = _load(USED, {})
    for s in segments:
        used.setdefault(s["id"], []).append([s["start"], s["end"]])
    _save(USED, used)


def pool_stats():
    pool = {**_load(CANDIDATES, {}), **inbox_sources()}
    used = _load(USED, {})
    out = {}
    for g in config.GAMES:
        vids = [v for v in pool.values() if v["game"] == g]
        total = sum(v["duration"] for v in vids)
        spent = sum(e - s for k, v in pool.items() if v["game"] == g for s, e in used.get(k, []))
        out[g] = {"videos": len(vids), "hours": round(total / 3600, 1), "unused_hours": round((total - spent) / 3600, 1)}
    return out


# ---------------------------------------------------------------- download

def _cookies():
    raw = os.environ.get("YTDLP_COOKIES", "").strip()
    if not raw:
        return []
    p = config.WORK / "cookies.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(raw if raw.endswith("\n") else raw + "\n")
    return ["--cookies", str(p)]


_CLIENT = {}


def fetch(seg, out_dir):
    """Download only the needed part of the source (720p). Returns the clip path or None."""
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{seg['id'].replace(':', '_')}_{int(seg['start'])}.mp4"
    if out.exists() and out.stat().st_size > 50_000:
        return out
    pad = 1.0
    if seg.get("path"):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(seg["start"]), "-i", seg["path"],
                        "-t", str(seg["end"] - seg["start"] + pad), "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "20", "-c:a", "aac", str(out)], check=True)
        return out
    if _CLIENT.get("blocked"):
        return None
    base = ["yt-dlp", "--quiet", "--no-warnings", "--no-playlist", "--retries", "3",
            "-f", "bv*[height<=720]+ba/b[height<=720]/bv*[height<=1080]+ba/bv*+ba/b",
            "--merge-output-format", "mp4", "--remote-components", "ejs:github",
            "--sleep-requests", "1.5", "--sleep-interval", "4", "--max-sleep-interval", "9",
            "--download-sections", f"*{max(0, seg['start'] - pad)}-{seg['end'] + pad}",
            "-o", str(out), *(_cookies())]
    # different YouTube player clients; the first that is not bot-blocked wins and is remembered
    clients = [None, "web_safari", "tv_simply", "tv", "mweb", "web_embedded", "android_vr", "ios"]
    if "ok" in _CLIENT:
        clients.remove(_CLIENT["ok"])
        clients.insert(0, _CLIENT["ok"])
    for client in clients:
        extra = ["--extractor-args", f"youtube:player_client={client}"] if client else []
        r = subprocess.run(base + extra + [seg["url"]], capture_output=True, text=True, timeout=600)
        if r.returncode == 0 and out.exists() and out.stat().st_size > 50_000:
            if _CLIENT.get("ok", "-") != client:
                print(f"  download works with player client: {client or 'default'}")
            _CLIENT["ok"] = client
            _CLIENT["unavail"] = 0
            return out
        err = (r.stderr or r.stdout)[-300:].strip()
        print(f"  download failed ({seg['id']} @{int(seg['start'])}, client {client or 'default'}): {err[:160]}")
        if "isn’t available" in err or "isn't available" in err or "Video unavailable" in err:
            _CLIENT["unavail"] = _CLIENT.get("unavail", 0) + 1
            if _CLIENT["unavail"] >= 3:  # many videos "unavailable" in a row = YouTube rate limit on this login
                print("  !! YouTube is rate-limiting this login; waiting 90 s")
                time.sleep(90)
                _CLIENT["unavail"] = 0
            return None  # other player clients will not help for this video

    if "Sign in to confirm" in err or "not a bot" in err or "cookies for the authentication" in err:
        print("  !! every player client was blocked; YouTube is blocking this runner")
        _CLIENT["blocked"] = True
    return None
