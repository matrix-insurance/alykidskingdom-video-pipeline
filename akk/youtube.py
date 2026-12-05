"""Direct upload to YouTube with the official YouTube Data API (no Zernio, no paid service).

Needs 3 secrets from your own Google Cloud project (one-time setup, see README):
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN  (token made while logged in as the Aly Kids Kingdom channel)

Videos go up as private with a publishAt time, so YouTube makes them public by itself at the release slot.
Note: until the Google Cloud project passes YouTube's free API audit, YouTube keeps every API upload private.
"""
import os
import time

import requests

from . import config

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
CHUNK = 32 * 1024 * 1024
_tok = {}


def _token():
    if _tok.get("exp", 0) > time.time() + 60:
        return _tok["access"]
    r = requests.post(TOKEN_URL, data={"client_id": config.env("YT_CLIENT_ID"),
                                       "client_secret": config.env("YT_CLIENT_SECRET"),
                                       "refresh_token": config.env("YT_REFRESH_TOKEN"),
                                       "grant_type": "refresh_token"}, timeout=60)
    if r.status_code != 200:
        raise SystemExit(f"Google login failed ({r.status_code}): {r.text[:300]}\n"
                         "If it says invalid_grant: the refresh token expired. Make sure the OAuth app is "
                         "'In production' (not Testing) and create a new YT_REFRESH_TOKEN (README).")
    j = r.json()
    _tok.update(access=j["access_token"], exp=time.time() + int(j.get("expires_in", 3600)))
    return _tok["access"]


def _h(extra=None):
    h = {"Authorization": f"Bearer {_token()}"}
    h.update(extra or {})
    return h


def channel():
    """The channel this refresh token belongs to. Refuses to continue if it is not Aly Kids Kingdom."""
    r = requests.get(f"{API}/channels", params={"part": "snippet", "mine": "true"}, headers=_h(), timeout=60)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        raise SystemExit("This Google login has no YouTube channel.")
    ch = items[0]
    title = ch["snippet"]["title"]
    print(f"  YouTube channel for this token: {title} (id {ch['id']})")
    forced = config.env("YT_CHANNEL_ID", required=False)
    ok = (ch["id"] == forced) if forced else any(h in title.lower().replace("'", "") for h in config.CHANNEL_HINTS)
    if not ok:
        raise SystemExit(f"The token is for '{title}', not Aly Kids Kingdom. Make the refresh token again and pick "
                         "the Aly Kids Kingdom channel on Google's 'Choose an account or brand account' screen.")
    return ch["id"], title


def upload(video, thumb, title, description, tags, scheduled_for=None):
    """scheduled_for: 'YYYY-MM-DDTHH:MM' in US Eastern, or None to publish right away."""
    channel()
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": config.MADE_FOR_KIDS,
              "embeddable": True, "license": "youtube"}
    if scheduled_for:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        when = datetime.strptime(scheduled_for, "%Y-%m-%dT%H:%M").replace(tzinfo=ZoneInfo("America/New_York"))
        status["publishAt"] = when.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    elif os.environ.get("YT_VISIBILITY", "public") == "public":
        status["privacyStatus"] = "public"
    body = {"snippet": {"title": title[:100], "description": description[:4900], "tags": _tags(tags),
                        "categoryId": "20", "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status}
    size = os.path.getsize(video)
    r = requests.post(f"{UPLOAD}/videos", params={"uploadType": "resumable", "part": "snippet,status"},
                      headers=_h({"Content-Type": "application/json; charset=UTF-8",
                                  "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)}),
                      json=body, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"YouTube upload start failed: {r.status_code} {r.text[:500]}")
    session = r.headers["Location"]
    sent, vid = 0, None
    with open(video, "rb") as f:
        while sent < size:
            f.seek(sent)
            chunk = f.read(CHUNK)
            end = sent + len(chunk) - 1
            for attempt in range(5):
                try:
                    p = requests.put(session, data=chunk, timeout=600,
                                     headers=_h({"Content-Length": str(len(chunk)),
                                                 "Content-Range": f"bytes {sent}-{end}/{size}"}))
                except requests.RequestException as e:
                    print("  upload chunk error, retrying:", str(e)[:120])
                    time.sleep(5 * (attempt + 1))
                    continue
                if p.status_code in (200, 201):
                    vid = p.json()["id"]
                    sent = size
                    break
                if p.status_code == 308:
                    rng = p.headers.get("Range")
                    sent = int(rng.split("-")[1]) + 1 if rng else 0
                    break
                if p.status_code in (500, 502, 503, 504):
                    time.sleep(5 * (attempt + 1))
                    continue
                raise RuntimeError(f"YouTube upload failed: {p.status_code} {p.text[:500]}")
            else:
                raise RuntimeError("YouTube upload failed after retries")
            print(f"  uploaded {min(sent, size) / size:.0%}")
    url = f"https://www.youtube.com/watch?v={vid}"
    print("  YouTube video:", url)
    if thumb:
        with open(thumb, "rb") as f:
            t = requests.post(f"{UPLOAD}/thumbnails/set", params={"videoId": vid},
                              headers=_h({"Content-Type": "image/jpeg"}), data=f.read(), timeout=120)
        if t.status_code != 200:
            print("  thumbnail not set (the channel must be phone-verified for custom thumbnails):",
                  t.status_code, t.text[:200])
    _check_locked(vid)
    return vid, url


def _check_locked(vid):
    r = requests.get(f"{API}/videos", params={"part": "status", "id": vid}, headers=_h(), timeout=60)
    if r.status_code == 200 and r.json().get("items"):
        st = r.json()["items"][0]["status"]
        print(f"  status: {st.get('privacyStatus')} | publishAt: {st.get('publishAt')} | "
              f"madeForKids: {st.get('madeForKids')} | upload: {st.get('uploadStatus')}")
        if st.get("failureReason") or st.get("rejectionReason"):
            print("  !! ", st.get("failureReason") or st.get("rejectionReason"))


def _tags(tags):
    out, total = [], 0
    for t in tags:
        t = str(t).strip().replace("<", "").replace(">", "")[:100]
        if t and total + len(t) + 2 <= 480:
            out.append(t)
            total += len(t) + 2
    return out
