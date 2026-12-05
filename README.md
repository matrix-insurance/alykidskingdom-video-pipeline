# Aly Kids Kingdom: automatic Minecraft + Roblox gameplay videos

@alykidskingdom ke liye roz **3 Shorts (50 sec)** aur **2 long compilations (15-15 min = 30 min)**. Sab GitHub Actions
par chalta hai, aap ko game khelna nahi parta:

1. **Footage:** YouTube par woh Minecraft/Roblox gameplay videos jo creators ne **Creative Commons (CC BY)** license
   ke saath daali hain. YouTube Data API se dhoondi jati hain, har video ka license use se pehle dobara check hota hai,
   aur har creator ka naam + link description mein credit hota hai. Sirf zaroorat wala 15-25 second ka hissa download hota hai.
2. **Kids safety check:** Gemini har clip ke 3 frames dekhta hai. Khoon, darawne maps, webcam par asli chehra, gande
   alfaaz/usernames, menu ya loading screen wale clips nikal diye jate hain.
3. **Commentary:** jo screen par asal mein ho raha hai us par Gemini cheerful English commentary likhta hai, phir
   free edge-tts awaaz (`en-US-AnaNeural`). Bounce wale rangeen captions, original music (`assets/music`, khud banaya hua).
4. **Packaging:** title, description, tags, thumbnail (asli frame + bara text), long videos mein intro/outro card.
5. **Upload:** seedha YouTube Data API se (Zernio nahi), scheduled, **Made for Kids** aur Gaming category ke saath.

## Roz ka schedule
| Kab | Kya |
|---|---|
| Rozana 7:00 PM Pakistan | 2 long + 3 Shorts bante hain aur YouTube Studio mein scheduled (private + publish time) upload hote hain |
| Agle din (US Eastern) | Shorts: 8 AM, 1 PM, 7 PM. Long: 10 AM, 4 PM (Pakistan: 6 PM, 11 PM, 5 AM / 8 PM, 2 AM) |

Har video ke public hone se pehle kam az kam ~12 ghante review ke liye hain.

## Review
- `output/<date>/*.md`: title, release time, description (credits ke saath), clip by clip commentary aur source link.
- Video download: Actions > run > **Artifacts** > `videos` (14 din).
- Pasand nahi? Release se pehle YouTube Studio > Content mein video delete ya edit kar dein.

## Secrets (Settings > Secrets and variables > Actions > New repository secret)
| Secret | Kya hai |
|---|---|
| `YOUTUBE_API_KEY` | Footage dhoondne ke liye API key |
| `GEMINI_API_KEY` ya `OPENAI_API_KEY` | Dono mein se ek kaafi hai. Gemini free hai; OpenAI per use thore paise leta hai (mini model, roz ~ kuch cents). |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET` | Upload ke liye OAuth client (neeche step 2) |
| `YT_REFRESH_TOKEN` | Aly Kids Kingdom channel ka login token (neeche step 3) |
| `YTDLP_COOKIES` | Sirf agar log mein "Sign in to confirm you're not a bot" aaye (alag/khaali Google account ki cookies) |

## YouTube upload setup (ek dafa, ~15 minute)
**1. Google Cloud project:** console.cloud.google.com > naya project "AKK Uploader" > APIs & Services > Library >
**YouTube Data API v3** > Enable. Isi project mein Credentials > Create credentials > API key = `YOUTUBE_API_KEY`.

**2. OAuth consent + client:**
- APIs & Services > **OAuth consent screen** (Google Auth Platform) > External > app name "AKK Uploader", apni email.
- Audience mein **Publish app** dabayein taake status **In production** ho. *Testing* par token 7 din mein expire ho jata hai.
- Clients > Create client > type **Web application** > Authorized redirect URIs mein yeh daalein:
  `https://developers.google.com/oauthplayground`
- Client ID = `YT_CLIENT_ID`, Client secret = `YT_CLIENT_SECRET`.

**3. Refresh token (Aly Kids Kingdom channel ke liye):**
- developers.google.com/oauthplayground kholein > upar right ⚙️ > **Use your own OAuth credentials** tick > Client ID aur secret paste.
- Left mein "Input your own scopes" box mein likhein:
  `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly`
- **Authorize APIs** > apni Google ID chunein > **"Choose an account or brand account"** screen par **Aly Kids Kingdom** chunein.
  "Google hasn't verified this app" aaye to Advanced > Go to AKK Uploader (unsafe) > Continue. Yeh aap ki apni app hai.
- **Exchange authorization code for tokens** > `Refresh token` copy kar ke `YT_REFRESH_TOKEN` secret mein daalein.

**4. Check:** Actions > Run workflow > cmd `CHANNEL`. Log mein `YouTube channel for this token: Aly Kids Kingdom` aana chahiye.
Ghalat channel ho to pipeline upload nahi karegi, step 3 dobara karein.

**5. YouTube API audit (zaroori):** Google ka qanoon hai ke naye, unverified project se API se upload hui har video
**private lock** rehti hai. Is liye project ka free audit form bharein:
https://support.google.com/youtube/contact/yt_api_form (option: audit / compliance). Bata dein ke yeh aap ki apni
channel ke liye internal upload tool hai. Approval mein kuch din se kuch hafte lag sakte hain. Tab tak videos private
upload hongi; inhein Studio se public nahi kiya ja sakta to tab tak Actions > Artifacts se video download kar ke
khud upload karein (title/description `output/` wali REVIEW file mein ready hain), ya Variables mein `UPLOADER` = `none` rakhein.

Optional **Variables**: `SHORTS_PER_DAY` (3), `LONGS_PER_DAY` (2), `LONG_MINUTES` (15), `VOICE`, `TTS_ENGINE`
(`edge`/`gemini`), `GAME_AUDIO_VOLUME` (0.0), `MADE_FOR_KIDS` (true), `YT_CHANNEL_ID` (channel ID se pakka match),
`UPLOADER` (`youtube` / `none` / `zernio`).

Quota: naye project ko roz 100 uploads aur 10,000 units milte hain; humein roz 5 uploads chahiye, kaafi hai.
Custom thumbnail ke liye channel phone-verified hona chahiye (youtube.com/verify).

## Manual chalana
- Actions > **Aly Kids Kingdom** > Run workflow > cmd: `DAILY`, `SHORT`, `LONG`, `POOL` (nayi footage dhoondo), `STATS`, `CHANNEL`.
  Pehli dafa **`POOL`** chalayen, phir **`SHORT`** with upload off, video check karein.
- Ya `triggers/run.txt` ki pehli line mein likh kar commit karein, jaise `SHORT roblox`.
- Ghar par test (koi API nahi): `DRYRUN=1 python -m akk.main --cmd DRYRUN`

## Footage ke qawaid
- Sirf CC BY YouTube videos ya `footage/inbox/` mein aap ki apni/licensed clips (dekhein `footage/README.md`).
- Normal license wali YouTube videos aur Twitch VODs **use nahi hotin**: un ke liye creator ki ijazat chahiye.
- Kisi channel ko kabhi use na karna ho to us ka channel ID `pool/blocked_channels.txt` mein likh dein.
- Ek video ka jo hissa ek dafa use ho gaya, `pool/used.json` usay dobara use nahi hone deta.
- Game ki asli awaaz default band hai, kyun ke us mein creator ki awaaz ya chat ho sakti hai jo hum check nahi kar sakte.

## Zaroori baatein
- **Monetization:** YouTube doosron ki footage ki compilations ko "reused content" samajh kar monetization rok sakta hai,
  chahe license theek ho. Commentary har clip par is liye hai ke video mein apna kaam ho, phir bhi review ke waqt yeh risk hai.
- **Made for Kids:** bachon ke liye channel par yeh lazmi hai. Is se comments band aur ads kam paise wale hote hain.
- **Footage ki kami:** CC gameplay mehdood hai, khaas kar Roblox. Pool kam ho to pipeline khud nayi search karti hai;
  ek game ki footage na mile to doosri game ki video banti hai. `STATS` se baqi footage dekh lein.
- GitHub Actions free minutes: public repo par unlimited, private repo par 2,000 min/mahina (roz ~60-90 min lagenge,
  is liye private repo mein mahina poora nahi chalega).
