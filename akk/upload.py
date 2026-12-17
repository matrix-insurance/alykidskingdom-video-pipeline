"""Upload to YouTube through Zernio (same service as the other channels) as a scheduled video.
A plain YouTube API key cannot upload; Zernio holds the channel login instead."""
import os
import time

import requests

from . import config

API = "https://zernio.com/api/v1"


def _h(json_body=True):
    h = {"Authorization": f"Bearer {config.env('ZERNIO_API_KEY')}"}
    if json_body:
        h["Content-Type"] = "application/json"
    return h


def list_accounts():
    r = requests.get(f"{API}/accounts", headers=_h(), timeout=60)
    r.raise_for_status()
    data = r.json()
    accounts = data.get("accounts", data) if isinstance(data, dict) else data
    for a in accounts:
        print(f"  zernio account: {a.get('platform')} | {a.get('displayName') or a.get('username') or a.get('name')} "
              f"| id={a.get('_id') or a.get('id')}")
    return accounts


def youtube_account_id():
    accounts = list_accounts()
    yt = [a for a in accounts if a.get("platform") == "youtube"]
    ids = {a.get("_id") or a.get("id") for a in yt}
    forced = config.env("ZERNIO_YOUTUBE_ACCOUNT_ID", required=False)
    if forced and forced in ids:
        return forced
    if forced:
        print(f"  ZERNIO_YOUTUBE_ACCOUNT_ID {forced} is not in this API key's accounts; matching by channel name")
    if not yt:
        raise SystemExit("No YouTube channel is connected to the Zernio account of this ZERNIO_API_KEY.")
    for a in yt:
        name = (a.get("displayName") or a.get("username") or a.get("name") or "").lower()
        if any(h in name for h in config.CHANNEL_HINTS):
            return a.get("_id") or a.get("id")
    names = [a.get("displayName") or a.get("username") for a in yt]
    raise SystemExit(f"No 'Aly Kids Kingdom' YouTube channel in this Zernio account (found: {names}). "
                     "Connect @alykidskingdom in Zernio or set the ZERNIO_YOUTUBE_ACCOUNT_ID variable.")


def _put(path, content_type):
    r = requests.post(f"{API}/media/presign", headers=_h(),
                      json={"filename": os.path.basename(path), "contentType": content_type}, timeout=60)
    r.raise_for_status()
    pre = r.json()
    with open(path, "rb") as f:
        up = requests.put(pre["uploadUrl"], data=f, headers={"Content-Type": content_type}, timeout=3600)
    up.raise_for_status()
    return pre["publicUrl"]


def upload(video, thumb, title, description, tags, scheduled_for=None, category="20", made_for_kids=None):
    account = youtube_account_id()
    print("Uploading media to Zernio")
    video_url = _put(video, "video/mp4")
    thumb_url = _put(thumb, "image/jpeg")
    body = {
        "content": description[:5000],
        "tags": _tags(tags),
        "mediaItems": [{"type": "video", "url": video_url, "thumbnail": thumb_url}],
        "platforms": [{
            "platform": "youtube",
            "accountId": account,
            "platformSpecificData": {
                "title": title[:100],
                "visibility": os.environ.get("YT_VISIBILITY", "private"),
                "categoryId": category,  # 20 Gaming, 1 Film & Animation
                "madeForKids": config.MADE_FOR_KIDS if made_for_kids is None else bool(made_for_kids),  # a film can override the channel default
                "containsSyntheticMedia": False,  # code-made animation (clearly not real footage); only the narration voice is synthetic
            },
        }],
    }
    if scheduled_for:  # uploaded early as private, YouTube releases it publicly at this time
        body["scheduledFor"] = scheduled_for
        body["timezone"] = "America/New_York"
        body["platforms"][0]["platformSpecificData"]["visibility"] = "public"
    else:
        body["publishNow"] = True
        body["platforms"][0]["platformSpecificData"]["visibility"] = os.environ.get("YT_VISIBILITY", "public")
    r = requests.post(f"{API}/posts", headers=_h(), json=body, timeout=120)
    if r.status_code >= 300:
        raise RuntimeError(f"Zernio post failed: {r.status_code} {r.text[:500]}")
    post = r.json().get("post", r.json())
    post_id = post.get("_id") or post.get("id")
    print("Zernio post:", post_id)
    url = None
    for _ in range(6 if scheduled_for else 45):  # wait for YouTube processing
        time.sleep(20)
        try:
            g = requests.get(f"{API}/posts/{post_id}", headers=_h(), timeout=60)
        except requests.RequestException as e:  # the post exists already; a status check must never fail the run
            print("  status check error (ignored):", str(e)[:120])
            continue
        if g.status_code != 200:
            continue
        p = g.json().get("post", g.json())
        plats = p.get("platforms", [])
        url = next((x.get("platformPostUrl") for x in plats if x.get("platformPostUrl")), None)
        status = p.get("status")
        errs = [x.get("errorMessage") or x.get("error") for x in plats if x.get("status") == "failed"]
        if url or status in ("failed", "error") or any(errs):
            if errs and not url:
                raise RuntimeError(f"YouTube upload failed: {errs}")
            break
    return post_id, url


def _tags(tags):
    out, total = [], 0
    for t in tags:
        t = t.strip()[:100]
        if t and total + len(t) <= 480:
            out.append(t)
            total += len(t)
    return out
