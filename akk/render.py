"""FFmpeg editing: each moment becomes a segment (gameplay + voice + bouncy captions), segments are joined,
then the background music bed is mixed under everything."""
import json
import random
import subprocess
from pathlib import Path

from . import config
from .voice import duration

ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(config.FPS),
       "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


def _has_audio(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return bool(out.strip())


def _t(sec):
    sec = max(0.0, sec)
    h, m = int(sec // 3600), int(sec % 3600 // 60)
    return f"{h}:{m:02d}:{sec % 60:05.2f}"


def _font_name():
    path = config.first_existing(config.HEAD_FONT_CANDIDATES)
    if "LuckiestGuy" in path:
        return "Luckiest Guy"
    if "Anton" in path:
        return "Anton"
    return "DejaVu Sans"


def _ass(text, start, speak_dur, total, out, vertical, top_text=""):
    """Caption chunks of ~4 words timed over the spoken part. Pop-in animation, kid-friendly colors."""
    W, H = (config.SW, config.SH) if vertical else (config.W, config.H)
    size = 96 if vertical else 76
    margin_v = 470 if vertical else 70
    font = _font_name()
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},&H00FFFFFF,&H000AD6FF,&H00281014,&H96000000,-1,0,0,0,100,100,1,0,1,7,4,2,60,60,{margin_v},1
Style: Top,{font},{92 if vertical else 60},&H000AD6FF,&H00FFFFFF,&H00281014,&H96000000,-1,0,0,0,100,100,1,0,1,8,4,8,50,50,{230 if vertical else 40},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    words = text.split()
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 4 or w[-1:] in ".!?,":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    lines = []
    total_chars = sum(len(" ".join(c)) for c in chunks) or 1
    t = start
    colors = ["&H00FFFFFF", "&H000AD6FF", "&H00FFD638", "&H009A4FFF"]  # white, yellow, sky, pink (BGR)
    for i, c in enumerate(chunks):
        d = speak_dur * len(" ".join(c)) / total_chars
        txt = " ".join(c).upper().replace("{", "(").replace("}", ")")
        pop = r"{\fscx70\fscy70\t(0,120,\fscx108\fscy108)\t(120,200,\fscx100\fscy100)\1c" + colors[i % 4] + "}"
        lines.append(f"Dialogue: 0,{_t(t)},{_t(t + d)},Cap,,0,0,0,,{pop}{txt}")
        t += d
    if top_text:
        lines.append(f"Dialogue: 0,{_t(0)},{_t(total)},Top,,0,0,0,,{top_text.upper()}")
    out.write_text(head + "\n".join(lines) + "\n")
    return out


def _vfilter(vertical, ass):
    fonts = f":fontsdir={config.FONTS_DIR}" if config.FONTS_DIR.exists() else ""
    if vertical:
        return ("[0:v]split[a][b];"
                f"[a]scale={config.SW}:{config.SH}:force_original_aspect_ratio=increase,crop={config.SW}:{config.SH},"
                "boxblur=28:2,eq=brightness=-0.10:saturation=1.3[bg];"
                f"[b]scale=-2:860,crop={config.SW}:860,eq=saturation=1.2[fg];"
                f"[bg][fg]overlay=0:({config.SH}-860)/2-40,setsar=1,fps={config.FPS},ass={ass}{fonts}[v]")
    return (f"[0:v]scale={config.W}:{config.H}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={config.W}:{config.H}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,eq=saturation=1.15,"
            f"fps={config.FPS},ass={ass}{fonts}[v]")


def segment(clip, voice_wav, text, seconds, out, vertical, top_text="", lead=0.35):
    """One gameplay moment with its commentary."""
    avail = duration(clip) - 0.2
    vd = duration(voice_wav) if voice_wav else 0.0
    dur = min(avail, max(seconds, vd + lead + 0.6))
    tempo = 1.0
    if vd and vd + lead + 0.3 > dur:
        tempo = min(1.3, (vd + lead + 0.3) / dur)
    speak = vd / tempo
    ass = _ass(text if voice_wav else "", lead, speak, dur, Path(out).with_suffix(".ass"), vertical, top_text)
    inputs = ["-i", str(clip)]
    amix = []
    if voice_wav:
        inputs += ["-i", str(voice_wav)]
        amix.append(f"[1:a]atempo={tempo:.3f},adelay={int(lead * 1000)}|{int(lead * 1000)},"
                    f"apad,atrim=0:{dur:.3f},volume=1.6[vo]")
    game_vol = config.GAME_AUDIO_VOLUME
    if game_vol > 0 and _has_audio(clip):
        amix.append(f"[0:a]atrim=0:{dur:.3f},asetpts=N/SR/TB,volume={game_vol},apad,atrim=0:{dur:.3f}[ga]")
    if voice_wav and len(amix) == 2:
        amix.append("[vo][ga]amix=inputs=2:duration=first:normalize=0[a]")
    elif voice_wav:
        amix[-1] = amix[-1].replace("[vo]", "[a]")
    elif amix:
        amix[-1] = amix[-1].replace("[ga]", "[a]")
    else:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        amix.append(f"[1:a]atrim=0:{dur:.3f}[a]")
    fc = _vfilter(vertical, ass) + ";" + ";".join(amix)
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-t", f"{dur:.3f}", *ENC, str(out)], check=True)
    return dur


def card_segment(png, voice_wav, out, min_dur=3.0):
    vd = duration(voice_wav) if voice_wav else 0
    dur = max(min_dur, vd + 0.9)
    inputs = ["-loop", "1", "-framerate", str(config.FPS), "-i", str(png)]
    if voice_wav:
        inputs += ["-i", str(voice_wav)]
        af = f"[1:a]adelay=350|350,apad,atrim=0:{dur:.3f},volume=1.6[a]"
    else:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        af = f"[1:a]atrim=0:{dur:.3f}[a]"
    w, h = _image_size(png)
    vf = (f"[0:v]scale={w * 2}:{h * 2},zoompan=z='min(zoom+0.0009,1.08)':d=1:x='iw/2-(iw/zoom/2)':"
          f"y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={config.FPS},setsar=1,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", vf + ";" + af, "-map", "[v]",
                    "-map", "[a]", "-t", f"{dur:.3f}", *ENC, str(out)], check=True)
    return dur


def _image_size(png):
    from PIL import Image
    with Image.open(png) as im:
        return im.size


def music_bed(total, work, seed):
    tracks = sorted(config.MUSIC_DIR.glob("*.mp3"))
    if not tracks:
        return None
    rng = random.Random(seed)
    order, t = [], 0.0
    while t < total + 5:
        rng.shuffle(tracks)
        for tr in tracks:
            order.append(tr)
            t += duration(tr)
    lst = work / "music.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in order))
    return lst


def join(segments, out, work, max_seconds=None, seed=0):
    lst = work / f"{Path(out).stem}_list.txt"
    lst.write_text("".join(f"file '{Path(s).resolve()}'\n" for s in segments))
    joined = work / f"{Path(out).stem}_joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    str(joined)], check=True)
    total = duration(joined)
    if max_seconds:
        total = min(total, max_seconds)
    music = music_bed(total, work, seed)
    if music:
        fc = (f"[1:a]volume={config.MUSIC_VOLUME},atrim=0:{total:.3f},afade=t=in:d=1.5,"
              f"afade=t=out:st={max(0, total - 2.5):.3f}:d=2.5[m];"
              "[0:a][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-f", "concat", "-safe", "0", "-i", str(music),
               "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
               "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)]
    else:
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-c", "copy", "-t", f"{total:.3f}",
               "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    joined.unlink(missing_ok=True)
    return duration(out)


def save_meta(path, data):
    Path(path).write_text(json.dumps(data, indent=1, default=str))
