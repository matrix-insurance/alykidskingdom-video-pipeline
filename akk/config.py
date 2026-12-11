"""Central settings for the Aly Kids Kingdom gameplay pipeline (@alykidskingdom)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("AKK_WORK", ROOT / "work"))
OUTPUT = ROOT / "output"
POOL = ROOT / "pool"                  # verified Creative Commons source videos + used-segment ledger
INBOX = ROOT / "footage" / "inbox"    # optional: your own / licensed clips (see footage/README.md)
MUSIC_DIR = ROOT / "assets" / "music"

CHANNEL_NAME = "Aly Kids Kingdom"
CHANNEL_HANDLE = "@alykidskingdom"
CHANNEL_HINTS = ("kids kingdom", "kidskingdom", "kingdom")  # only Aly Kids Kingdom; never other "Aly" channels

GAMES = {
    "minecraft": {
        "label": "Minecraft",
        "queries": ["minecraft gameplay no commentary", "minecraft survival gameplay", "minecraft parkour gameplay",
                    "minecraft building gameplay", "minecraft adventure gameplay", "minecraft let's play"],
        "color": "#5fbf3a",
    },
    "roblox": {
        "label": "Roblox",
        "queries": ["roblox gameplay no commentary", "roblox obby gameplay", "roblox gameplay",
                    "roblox tycoon gameplay", "roblox parkour gameplay", "roblox adventure gameplay"],
        "color": "#e2231a",
    },
}

BADGES = {"marble": ("Marble Race", "#38b6ff"), "asmr": ("Satisfying ASMR", "#ff4f9a"), "story": ("Story Time", "#62a24c"), "obby": ("Obby Game", "#ff5252")}
CONTENT = os.environ.get("CONTENT", "marble")  # marble (original, no downloads) or gameplay

# Daily output (change in repo Variables without touching code)
SHORTS_PER_DAY = int(os.environ.get("SHORTS_PER_DAY", "3"))
LONGS_PER_DAY = int(os.environ.get("LONGS_PER_DAY", "2"))
LONG_MINUTES = float(os.environ.get("LONG_MINUTES", "15"))   # 2 x 15 min = 30+ min a day
SHORT_SECONDS = float(os.environ.get("SHORT_SECONDS", "50"))  # always kept under 60 s

CLIP_SECONDS_LONG = 24.0   # each gameplay moment in a compilation
CLIP_SECONDS_SHORT = 12.5  # each moment in a Short (4 moments ~ 50 s)
WORDS_PER_SECOND = 2.5     # commentary budget; leaves room for the game to breathe

# Release times, US Eastern (main audience), next day so the owner has time to review
SHORT_SLOTS_ET = (8, 13, 19)
LONG_SLOTS_ET = (10, 16)

# Original game sound is OFF by default: source videos can contain the creator's voice or chat,
# which we cannot check for kid safety. Set GAME_AUDIO_VOLUME (0.0-0.4) in Variables to keep some.
GAME_AUDIO_VOLUME = float(os.environ.get("GAME_AUDIO_VOLUME", "0.0"))
MUSIC_VOLUME = float(os.environ.get("MUSIC_VOLUME", "0.10"))

# Voice: free edge-tts by default (no quota), Gemini TTS optional (TTS_ENGINE=gemini)
VOICE = os.environ.get("VOICE", "en-US-AnaNeural")      # cheerful young voice
VOICE_RATE = os.environ.get("VOICE_RATE", "+8%")
VOICE_PITCH = os.environ.get("VOICE_PITCH", "+0Hz")
GEMINI_VOICE = os.environ.get("GEMINI_VOICE", "Puck")   # upbeat

# General-audience content (satisfying ASMR, marble races, obby gameplay): NOT "made for kids".
# Made-for-kids videos get almost no Shorts/recommendation reach. Set MADE_FOR_KIDS=true only for kid-directed videos.
MADE_FOR_KIDS = os.environ.get("MADE_FOR_KIDS", "false").lower() == "true"

W, H = 1920, 1080          # long videos
SW, SH = 1080, 1920        # Shorts
FPS = 30

FONTS_DIR = ROOT / "assets" / "fonts"  # Luckiest Guy (Apache 2.0) is committed here
HEAD_FONT_CANDIDATES = [FONTS_DIR / "LuckiestGuy-Regular.ttf",
                        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
HEAD_FONT_NAME = os.environ.get("CAPTION_FONT", "Luckiest Guy")

UA = {"User-Agent": "AlyKidsKingdomBot/1.0 (github.com/matrix-insurance/alykidskingdom-video-pipeline)"}


def first_existing(paths):
    for p in paths:
        if Path(p).exists():
            return str(p)
    raise FileNotFoundError(f"No font found in {paths}")


def env(name, required=True):
    val = os.environ.get(name, "").strip()
    if required and not val:
        raise SystemExit(f"Missing secret/env: {name}")
    return val
