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
5. **Upload:** Zernio ke zariye YouTube par scheduled, **Made for Kids** aur Gaming category ke saath.

## Roz ka schedule
| Kab | Kya |
|---|---|
| Rozana 7:00 PM Pakistan | 2 long + 3 Shorts bante hain aur Zernio mein schedule hote hain |
| Agle din (US Eastern) | Shorts: 8 AM, 1 PM, 7 PM. Long: 10 AM, 4 PM (Pakistan: 6 PM, 11 PM, 5 AM / 8 PM, 2 AM) |

Har video ke public hone se pehle kam az kam ~12 ghante review ke liye hain.

## Review
- `output/<date>/*.md`: title, release time, description (credits ke saath), clip by clip commentary aur source link.
- Video download: Actions > run > **Artifacts** > `videos` (14 din).
- Pasand nahi? Release se pehle Zernio dashboard (Scheduled posts) se delete kar dein.

## Secrets (Settings > Secrets and variables > Actions > New repository secret)
| Secret | Zaroori? | Kahan se |
|---|---|---|
| `YOUTUBE_API_KEY` | Haan | Google Cloud Console > YouTube Data API v3 enable > Credentials > API key. **Sirf footage dhoondne** ke liye. |
| `GEMINI_API_KEY` | Haan | aistudio.google.com > Get API key (naye project mein, taake baqi channels ka free quota alag rahe) |
| `ZERNIO_API_KEY` | Haan | Zernio dashboard > API keys. Zernio mein **@alykidskingdom** channel connect hona chahiye. |
| `GEMINI_API_KEY_2` | Nahi | doosre Google project ki key, quota khatam ho to kaam aati hai |
| `YTDLP_COOKIES` | Agar zaroorat pare | Agar log mein "Sign in to confirm you're not a bot" aaye: ek **alag/khaali** Google account se YouTube cookies (Netscape cookies.txt) export kar ke yahan paste karein. Apna main account use na karein. |

OpenAI key aur Twitch key ki **zaroorat nahi**. YouTube API key se upload nahi hota (us ke liye channel login chahiye), is liye upload Zernio karta hai, jaise aapke baqi channels mein.

Optional **Variables** (Variables tab): `SHORTS_PER_DAY` (3), `LONGS_PER_DAY` (2), `LONG_MINUTES` (15),
`VOICE` (edge-tts voice), `TTS_ENGINE` (`edge` ya `gemini`), `GAME_AUDIO_VOLUME` (0.0 = game ki asli awaaz band),
`MADE_FOR_KIDS` (true), `ZERNIO_YOUTUBE_ACCOUNT_ID`.

## Manual chalana
- Actions > **Aly Kids Kingdom** > Run workflow > cmd: `DAILY`, `SHORT`, `LONG`, `POOL` (nayi footage dhoondo), `STATS`.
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
