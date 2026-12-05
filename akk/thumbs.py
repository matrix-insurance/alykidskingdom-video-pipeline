"""Thumbnails and title/outro cards: a real frame from the video, big bubbly text, channel badge."""
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import config

YELLOW = (255, 214, 10)
PINK = (255, 79, 154)
SKY = (56, 182, 255)
WHITE = (255, 255, 255)
INK = (20, 16, 40)


def _font(size):
    return ImageFont.truetype(config.first_existing(config.HEAD_FONT_CANDIDATES), size)


def _fit(draw, text, max_w, start, min_size=40):
    size = start
    while size > min_size:
        f = _font(size)
        if draw.textbbox((0, 0), text, font=f)[2] <= max_w:
            return f
        size -= 4
    return _font(min_size)


def _wrap(draw, text, max_w, size):
    words, lines, cur = text.upper().split(), [], ""
    f = _font(size)
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textbbox((0, 0), t, font=f)[2] <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:3]


def _outlined(draw, xy, text, font, fill, stroke=10, anchor="mm"):
    x, y = xy
    draw.text((x + 6, y + 8), text, font=font, fill=(0, 0, 0), anchor=anchor, stroke_width=stroke,
              stroke_fill=(0, 0, 0))
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=INK)


def _badge(img, game):
    d = ImageDraw.Draw(img)
    W, H = img.size
    s = W / 1280
    label, color = (config.GAMES[game]["label"], config.GAMES[game]["color"]) if game in config.GAMES \
        else config.BADGES[game]
    label = label.upper()
    f = _font(int(44 * s))
    tw = d.textbbox((0, 0), label, font=f)[2]
    x0, y0 = int(28 * s), int(26 * s)
    d.rounded_rectangle([x0, y0, x0 + tw + int(44 * s), y0 + int(74 * s)], radius=int(20 * s),
                        fill=color, outline=WHITE, width=max(3, int(5 * s)))
    d.text((x0 + int(22 * s), y0 + int(37 * s)), label, font=f, fill=WHITE, anchor="lm", stroke_width=max(2, int(3 * s)),
           stroke_fill=INK)
    brand = "ALY KIDS KINGDOM"
    fb = _font(int(30 * s))
    bw = d.textbbox((0, 0), brand, font=fb)[2]
    bx = W - bw - int(48 * s)
    d.rounded_rectangle([bx - int(18 * s), y0, W - int(28 * s), y0 + int(60 * s)], radius=int(18 * s), fill=PINK,
                        outline=WHITE, width=max(2, int(4 * s)))
    d.text((bx, y0 + int(30 * s)), brand, font=fb, fill=WHITE, anchor="lm", stroke_width=2, stroke_fill=INK)


def thumbnail(frame_path, text, game, out, size=(1280, 720)):
    img = Image.open(frame_path).convert("RGB")
    img = _cover(img, size)
    img = ImageEnhance.Color(img).enhance(1.45)
    img = ImageEnhance.Contrast(img).enhance(1.15)
    img = ImageEnhance.Brightness(img).enhance(1.05)
    d = ImageDraw.Draw(img)
    W, H = size
    s = W / 1280
    big = int(150 * s) if W >= H else int(130 * s)
    lines = _wrap(d, text, int(W * 0.9), big)
    f = _fit(d, max(lines, key=len), int(W * 0.92), big)
    colors = [YELLOW, WHITE, SKY]
    lh = int(f.size * 1.05)
    y = H - int(40 * s) - lh * len(lines) + lh // 2 if W >= H else int(H * 0.72)
    for i, line in enumerate(lines):
        _outlined(d, (W // 2, y + i * lh), line, f, colors[i % len(colors)], stroke=max(6, int(12 * s)))
    _badge(img, game)
    img.save(out, "JPEG", quality=92)
    return out


def card(frame_path, big, small, game, out, size):
    """Intro/outro card for long videos (blurred gameplay background)."""
    img = _cover(Image.open(frame_path).convert("RGB"), size).filter(ImageFilter.GaussianBlur(18))
    img = ImageEnhance.Brightness(img).enhance(0.75)
    d = ImageDraw.Draw(img)
    W, H = size
    s = W / 1280
    lines = _wrap(d, big, int(W * 0.86), int(120 * s))
    f = _fit(d, max(lines, key=len), int(W * 0.88), int(120 * s))
    lh = int(f.size * 1.1)
    y0 = H // 2 - lh * (len(lines) - 1) // 2 - int(30 * s)
    for i, line in enumerate(lines):
        _outlined(d, (W // 2, y0 + i * lh), line, f, [YELLOW, WHITE, SKY][i % 3], stroke=max(6, int(10 * s)))
    if small:
        fs = _font(int(52 * s))
        _outlined(d, (W // 2, y0 + len(lines) * lh + int(30 * s)), small.upper(), fs, PINK, stroke=max(4, int(6 * s)))
    _badge(img, game)
    img.save(out, "PNG")
    return out


def _cover(img, size):
    W, H = size
    r = max(W / img.width, H / img.height)
    img = img.resize((max(W, int(img.width * r + 0.5)), max(H, int(img.height * r + 0.5))), Image.LANCZOS)
    x, y = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((x, y, x + W, y + H))
