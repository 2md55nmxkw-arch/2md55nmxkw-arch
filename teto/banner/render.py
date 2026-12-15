"""Animated README banner: keyed Teto loop between floating interaction cards.
One set of frames per mood or season and GitHub theme:

    banner-teto       everyday                banner-teto-light
    banner-teto-hungry     no glow, pale Teto      banner-teto-hungry-light
    banner-teto-happy      sparkles, just fed      banner-teto-happy-light
    banner-teto-birthday   confetti (April 1)      banner-teto-birthday-light
    banner-teto-snow       snow (December)         banner-teto-snow-light
    banner-teto-sakura     petals (end of March)   banner-teto-sakura-light

and <out_dir>/social/social.png: a 1280x640 preview for the profile
(Settings -> Social preview; GitHub has no API for uploading them).

usage: python teto/banner/render.py <looped_frames_dir> <out_dir>      -> <out_dir>/<name>/b000.png ...
       python teto/banner/render.py <looped_frames_dir> <out_dir> 30   -> only frame 30 (to check a change quickly)
Every motion is periodic with the loop length, so the WebP loops seamlessly.
Each theme's banner sits on that theme's canvas colour and its lower edge dissolves into it.
(Transparent frames would melt into any theme, but every frame then has to be stored whole and
the file grows from ~2 MB to ~6 MB.)
"""
import glob
import io
import json
import math
import os
import pathlib
import sys

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
TETO = HERE.parent
sys.path.insert(0, str(TETO))
from lib import THEMES  # noqa: E402

SRC_DIR, OUT_DIR = sys.argv[1], sys.argv[2]
ONLY = int(sys.argv[3]) if len(sys.argv) > 3 else None
W, H, S = 1500, 500, 2
CW, CH = W * S, H * S
files = sorted(glob.glob(os.path.join(SRC_DIR, "*.png")))
T = len(files)

# what differs between the two themes; text and language colours come from lib.THEMES
LOOK = {
    "dark": {"card": (21, 27, 35, 235), "edge": (48, 54, 61, 255), "glow": (150, 24, 48), "glow_a": 0.42,
             "shadow": (0, 0, 0), "shadow_a": 0.45, "glare": True},
    "light": {"card": (255, 255, 255, 245), "edge": (209, 217, 224, 255), "glow": (229, 57, 74), "glow_a": 0.26,
              "shadow": (110, 20, 36), "shadow_a": 0.3, "glare": False},
}
# what differs between the moods: how much of the glow is left, how much colour Teto keeps, what is in the air
MOODS = {
    "": {"glow": 1.0, "colour": 1.0, "air": None},
    "hungry": {"glow": 0.25, "colour": 0.78, "air": None},
    "happy": {"glow": 1.45, "colour": 1.08, "air": "sparkles"},
    "birthday": {"glow": 1.25, "colour": 1.0, "air": "confetti"},
    "snow": {"glow": 0.85, "colour": 1.0, "air": "snow"},
    "sakura": {"glow": 1.0, "colour": 1.0, "air": "sakura"},
}


# ---------------- fonts (woff2 -> in-memory ttf for PIL) ----------------
def pil_font(fname):
    f = TTFont(str(TETO / "fonts" / fname))
    f.flavor = None
    buf = io.BytesIO()
    f.save(buf)
    return buf.getvalue()


_FB = {w: pil_font(f"mona-sans-latin-{w}-normal.woff2") for w in (400, 500, 600)}
_FB["stencil"] = pil_font("big-shoulders-stencil-display-latin-700-normal.woff2")
_FB["mono"] = pil_font("geist-mono-latin-400-normal.woff2")


def font(weight, size):
    return ImageFont.truetype(io.BytesIO(_FB[weight]), int(size * S))


def rgb(hex_):
    return tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))


# ---------------- data ----------------
cfg = json.loads((TETO / "config.json").read_text())
# Banners outlive a daily refresh. Keep them independent of repository data.
CARDS = {
    "Feed Teto": ("One baguette, please!", "Feed her a baguette"),
    "Ask Teto": ("Catch up on the latest activity.", "What's new?"),
    "Poke": ("Still here!", "Poke"),
    "0401": ("April 1", "Birthday"),
    "Baguette": ("Fresh from the oven", "Feed"),
    "Encore": ("One more song?", "Sing"),
}
# (x, y, scale, blur, opacity, amplitude, phase)
FOCUS = [(0, 104, 1.5, 0, 1.0, 7, 0.0), (1050, 172, 1.5, 0, 1.0, 7, 0.5)]
BACK = [(286, 14, 0.9, 5, 0.6, 5, 0.25), (1000, 336, 0.9, 5, 0.6, 5, 0.75), (1030, 22, 0.8, 7, 0.5, 4, 0.1), (236, 318, 0.8, 7, 0.5, 4, 0.6)]
front, behind = list(CARDS)[:2], list(CARDS)[2:]
LAYOUT = sorted(zip(behind, BACK), key=lambda c: -c[1][3]) + list(zip(front, FOCUS))


def star(dr, cx, cy, r, fill):
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    dr.polygon(pts, fill=fill)


def card(name, sc, th, look):
    text, label = CARDS[name]
    title, ink = rgb(th["fg"]) + (255,), rgb(th["fgMuted"]) + (255,)
    dot = rgb(th["ramp"][0]) + (255,)
    cw, ch = int(300 * sc * S), int(96 * sc * S)
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle([0, 0, cw - 1, ch - 1], int(12 * sc * S), fill=look["card"], outline=look["edge"], width=S)
    pad = int(16 * sc * S)
    for f, y, line, fill in ((font(600, 19 * sc), pad - int(2 * sc * S), name, title), (font(400, 13 * sc), pad + int(27 * sc * S), text, ink)):
        if dr.textlength(line, font=f) > cw - 2 * pad:
            while line and dr.textlength(line + "…", font=f) > cw - 2 * pad:
                line = line[:-1]
            line = line.rstrip() + "…"
        dr.text((pad, y), line, font=f, fill=fill)
    y = ch - pad - int(13 * sc * S)
    rr = int(5 * sc * S)
    dr.ellipse([pad, y + rr // 2, pad + 2 * rr, y + rr // 2 + 2 * rr], fill=dot)
    f = font(500, 12 * sc)
    dr.text((pad + 3 * rr, y - int(sc * S)), label, font=f, fill=ink)
    star(dr, cw - pad - int(6 * sc * S), y + int(7 * sc * S), int(5.5 * sc * S), ink)
    return im


def soften(im, radius):
    """Blur with premultiplied alpha and room to spread, so soft edges don't pick up a dark fringe."""
    m = int(radius * 3)
    big = Image.new("RGBA", (im.width + 2 * m, im.height + 2 * m), (0, 0, 0, 0))
    big.paste(im, (m, m))
    return big.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA"), m


# ---------------- static layers ----------------
yy, xx = np.mgrid[0:CH, 0:CW].astype(np.float32)


def layer(alpha, colour):
    """A flat colour with per-pixel alpha."""
    o = np.zeros((CH, CW, 4), np.uint8)
    o[..., :3] = colour
    o[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    return Image.fromarray(o, "RGBA")


# red glow behind Teto, strongest at the bottom centre
d = np.sqrt(((xx - CW / 2) / (1350 * S / 2)) ** 2 + ((yy - 475 * S) / (900 * S / 2)) ** 2)
GLOW = np.clip(1 - d, 0, 1)
# grain keeps the glow from banding; it fades out with the glow, so the image edges stay exactly canvas-coloured
GRAIN = np.random.default_rng(1).normal(0, 1.6, GLOW.shape).astype(np.float32) * np.clip(GLOW * 6, 0, 1)
# everything dissolves into the canvas towards the bottom edge, where the README text starts (and over the top few pixels)
KEEP = ((1 - np.clip((yy - 330 * S) / (170 * S), 0, 1) ** 1.3) * np.clip(yy / (14 * S), 0, 1))[..., None]
# the glass glare dies out before the image edges
EDGE = np.clip((1 - np.sqrt(((xx - CW / 2) / (CW / 2)) ** 2 + ((yy - CH / 2) / (CH / 2)) ** 2)) / 0.35, 0, 1)


def glare(offset):
    u = xx * 0.55 - yy - CW * offset
    a = np.exp(-((u - CW * 0.18) / (CW * 0.06)) ** 2) * 0.02 + np.exp(-((u - CW * 0.27) / (CW * 0.015)) ** 2) * 0.035
    return layer(a * EDGE, (255, 255, 255))


# ---------------- things in the air ----------------
# Confetti on her birthday (red and white paper, the colours of a celebration in Japan), snow in
# December, cherry petals around the end of March, sparkles for a day after a baguette.
# Every piece falls a whole number of times per loop and sways, spins and twinkles a whole number
# of times, so the loop has no seam.
rng = np.random.default_rng(401)
SPAN = CH + 80 * S


def scatter(n):
    return [{"x": rng.uniform(0, CW), "y": rng.uniform(0, SPAN), "size": rng.uniform(0, 1), "falls": int(rng.integers(1, 3)),
             "sway": rng.uniform(8, 26) * S, "sways": int(rng.integers(1, 4)), "spins": int(rng.integers(1, 4)) * int(rng.choice([-1, 1])),
             "flips": int(rng.integers(2, 5)), "ph": rng.uniform(0, 1, 3), "tone": int(rng.integers(0, 5)), "front": i % 5 < 2}
            for i in range(n)]


AIR = {"confetti": scatter(84), "snow": scatter(120), "sakura": scatter(48), "sparkles": scatter(40)}
for p in AIR["sparkles"]:  # sparkles don't fall: they sit in a ring around Teto and blink
    a, d = 2 * math.pi * p["ph"][0], 0.55 + 0.45 * p["size"]
    p["x"], p["y"] = CW / 2 + 330 * S * d * math.cos(a), 215 * S + 205 * S * d * math.sin(a)


def tones(kind, th):
    light = th["canvas"] == "#FFFFFF"
    if kind == "snow":
        return [(168, 180, 194)] if light else [(240, 246, 252)]
    if kind == "sakura":
        return [(240, 150, 170), (232, 120, 146), (246, 182, 196)] if light else [(255, 183, 197), (249, 160, 180), (255, 209, 220)]
    if kind == "sparkles":
        return [rgb(th["teto"]), rgb(th["ramp"][1]), rgb(th["ramp"][2])] if light else [rgb(th["fg"]), rgb(th["ramp"][0]), (255, 214, 220)]
    return [rgb(c) for c in (th["ramp"][0], th["ramp"][1], th["ramp"][2], th["ramp"][3] if light else th["fg"], th["teto"])]


def turned(x, y, pts, a):
    ca, sa = math.cos(a), math.sin(a)
    return [(x + dx * ca - dy * sa, y + dx * sa + dy * ca) for dx, dy in pts]


def air(kind, phase, th, front):
    """One layer of the pieces: the ones in front of Teto, or the smaller, softer ones behind her."""
    cols = tones(kind, th)
    im = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    f = phase / (2 * math.pi)
    for p in AIR[kind]:
        if p["front"] != front:
            continue
        fill = cols[p["tone"] % len(cols)] + (235 if front else 150,)
        near = 1.0 if front else 0.7
        x = p["x"] + p["sway"] * math.sin(2 * math.pi * (p["sways"] * f + p["ph"][0]))
        y = (p["y"] + p["falls"] * SPAN * f) % SPAN - 40 * S
        a = 2 * math.pi * (p["spins"] * f + p["ph"][1])
        tumble = 0.25 + 0.75 * abs(math.cos(2 * math.pi * (p["flips"] * f + p["ph"][2])))  # seen edge-on now and then
        if kind == "confetti":
            w = (12 + 10 * p["size"]) * S * near
            h = w * 0.5 * tumble
            dr.polygon(turned(x, y, ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)), a), fill=fill)
        elif kind == "snow":
            r = (1.6 + 2.6 * p["size"]) * S * near
            y = (p["y"] + SPAN * f) % SPAN - 40 * S  # snow takes its time: once down per loop
            x = p["x"] + 0.5 * p["sway"] * math.sin(2 * math.pi * (p["sways"] * f + p["ph"][0]))
            dr.ellipse([x - r, y - r, x + r, y + r], fill=fill)
        elif kind == "sakura":
            w = (11 + 8 * p["size"]) * S * near
            h = w * 0.62 * tumble
            oval = [(w / 2 * math.cos(t), h / 2 * math.sin(t) * (1 - 0.35 * math.cos(t))) for t in (2 * math.pi * k / 14 for k in range(14))]
            dr.polygon(turned(x + p["sway"] * math.sin(2 * math.pi * (f + p["ph"][2])), y, oval, a), fill=fill)
        else:  # sparkles: a four-pointed star that swells and vanishes
            blink = max(0.0, math.sin(2 * math.pi * (p["sways"] * f + p["ph"][1]))) ** 1.5
            r = (6 + 9 * p["size"]) * S * near * blink
            if r > 0.6 * S:
                star4 = [((r if k % 2 == 0 else r * 0.2) * math.cos(math.pi * k / 4), (r if k % 2 == 0 else r * 0.2) * math.sin(math.pi * k / 4)) for k in range(8)]
                dr.polygon(turned(p["x"], p["y"], star4, 0), fill=fill)
    return im if front else im.filter(ImageFilter.GaussianBlur(1.2 * S))


# ---------------- scenes ----------------
scenes = {}
for theme, look in LOOK.items():
    sprites = []
    for name, (x, y, sc, blur, op, amp, ph) in LAYOUT:
        c, m = card(name, sc, THEMES[theme], look), 0
        if blur:
            c, m = soften(c, blur * S)
        if op < 1:
            c.putalpha(c.getchannel("A").point(lambda v, op=op: int(v * op)))
        sprites.append((c, x, y, m, amp, ph, blur > 0))
    canvas = np.array(rgb(THEMES[theme]["canvas"]), np.float32)
    for mood, feel in MOODS.items():
        a = np.clip(GLOW * look["glow_a"] * feel["glow"], 0, 1)
        bg = canvas + a[..., None] * (np.array(look["glow"], np.float32) - canvas) + GRAIN[..., None] * min(1.0, feel["glow"])
        background = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        name = "banner-teto" + (f"-{mood}" if mood else "") + ("-light" if theme == "light" else "")
        scenes[name] = (theme, look, feel, canvas, background, sprites)
        os.makedirs(os.path.join(OUT_DIR, name), exist_ok=True)

# ---------------- character ----------------
BG = np.array([2, 173, 72], np.float32)  # screen green of the source video
TARGET_H = (H - 26) * S


def key(path, height=TARGET_H):
    a = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    gness = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
    alpha = np.clip((92 - gness) / 92, 0, 1)
    alpha[alpha < 0.08] = 0
    al = alpha[..., None]
    fg = np.clip((a - (1 - al) * BG) / np.maximum(al, 1e-3), 0, 255)  # un-mix the green
    fg[..., 1] = np.minimum(fg[..., 1], np.maximum(fg[..., 0], fg[..., 2]))  # despill
    im = Image.fromarray(np.dstack([fg, alpha * 255]).astype(np.uint8), "RGBA")
    im.putalpha(im.getchannel("A").filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(0.8)))
    k = height / im.height
    return im.convert("RGBa").resize((round(im.width * k), height), Image.LANCZOS).convert("RGBA")


def toned(im, colour):
    """The character with less colour in her (hungry), or a little more (happy)."""
    out = ImageEnhance.Color(im.convert("RGB")).enhance(colour).convert("RGBA")
    out.putalpha(im.getchannel("A"))
    return out


# ---------------- social preview cards ----------------
SW, SH = 1280, 640  # the size GitHub asks for; text stays 80px clear of the edges


def spaced(dr, x, y, text, f, fill, tracking):
    """PIL has no letter-spacing: draw the label a character at a time."""
    for c in text:
        dr.text((x, y), c, font=f, fill=fill)
        x += dr.textlength(c, font=f) + tracking * S
    return x


def wrapped(dr, text, f, max_w, max_lines):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if cur and dr.textlength(trial, font=f) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    lines.append(cur)
    if len(lines) > max_lines:
        last = " ".join(lines[max_lines - 1:])
        while last and dr.textlength(last + "…", font=f) > max_w:
            last = last[:-1]
        lines = lines[:max_lines - 1] + [last.rstrip() + "…"]
    return lines


def social(path, label, title, text):
    """A profile preview without repository data or statistics."""
    th, look = THEMES["dark"], LOOK["dark"]
    canvas = np.array(rgb(th["canvas"]), np.float32)
    sy, sx = np.mgrid[0:SH * S, 0:SW * S].astype(np.float32)
    g = np.clip(1 - np.sqrt(((sx - 940 * S) / (700 * S)) ** 2 + ((sy - 640 * S) / (620 * S)) ** 2), 0, 1)
    grain = np.random.default_rng(1).normal(0, 1.4, g.shape).astype(np.float32) * np.clip(g * 6, 0, 1)
    bg = canvas + (g * 0.5)[..., None] * (np.array(look["glow"], np.float32) - canvas) + grain[..., None]
    im = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    teto = key(path, 610 * S)
    tx, ty = 940 * S - teto.width // 2, SH * S - teto.height + 24 * S
    soft = teto.getchannel("A").resize((teto.width // 4, teto.height // 4)).filter(ImageFilter.GaussianBlur(9)).resize(teto.size)
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 255), (tx, ty), soft.point(lambda v: int(v * 0.45)))
    im = Image.alpha_composite(im, shadow)
    im.alpha_composite(teto, (tx, ty))

    dr = ImageDraw.Draw(im)
    fg, ink, red = rgb(th["fg"]) + (255,), rgb(th["fgMuted"]) + (255,), rgb(th["teto"]) + (255,)
    x0, room = 80 * S, 520 * S  # the text column ends where Teto's hands begin
    spaced(dr, x0, 95 * S, label, font(600, 16), ink, 2.6)
    size = 76
    while size > 44 and dr.textlength(title, font=font(600, size)) > room:
        size -= 2
    dr.text((x0, 148 * S), wrapped(dr, title, font(600, size), room, 1)[0], font=font(600, size), fill=fg)
    y = (148 + size + 30) * S
    for line in wrapped(dr, text, font(400, 30), room, 3):
        dr.text((x0, y), line, font=font(400, 30), fill=ink)
        y += 42 * S
    spaced(dr, x0, 528 * S, "0401", font("stencil", 52), red, 3)
    im.convert("RGB").resize((SW, SH), Image.LANCZOS).save(os.path.join(OUT_DIR, "social", "social.png"), optimize=True)


if ONLY is None or ONLY == 30:
    os.makedirs(os.path.join(OUT_DIR, "social"), exist_ok=True)
    owner = cfg.get("name") or cfg["owner"]
    about = cfg["intro"].split(". ", 1)[-1]  # the intro without its "This is ..." opening
    social(files[30], "GITHUB PROFILE", owner, about)

for t, path in enumerate(files):
    if ONLY is not None and t != ONLY:
        continue
    phase = 2 * math.pi * t / T
    ch = key(path)
    looks = {c: (ch if c == 1.0 else toned(ch, c)) for c in {feel["colour"] for feel in MOODS.values()}}
    x0, y0 = (CW - ch.width) // 2, CH - ch.height
    small = ch.getchannel("A").resize((ch.width // 4, ch.height // 4)).filter(ImageFilter.GaussianBlur(9)).resize(ch.size)
    shine = glare(0.015 * math.sin(phase))
    for name, (theme, look, feel, canvas, background, sprites) in scenes.items():
        frame = background.copy()

        def place(in_focus):
            for c, x, y, m, amp, ph, drifts in sprites:
                if drifts == in_focus:
                    continue
                dx = amp * 0.6 * math.sin(phase + 2 * math.pi * ph) if drifts else 0  # the cards in focus stay on their edge
                dy = amp * math.sin(2 * phase + 2 * math.pi * ph)
                frame.alpha_composite(c, (max(0, round((x + dx) * S) - m), max(0, round((y + dy) * S) - m)))

        if feel["air"]:
            frame.alpha_composite(air(feel["air"], phase, THEMES[theme], front=False))
        place(in_focus=False)
        shadow = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
        shadow.paste(look["shadow"] + (255,), (x0, y0), small.point(lambda v, a=look["shadow_a"]: int(v * a)))
        frame = Image.alpha_composite(frame, shadow)
        frame.alpha_composite(looks[feel["colour"]], (x0, y0))
        if feel["air"]:
            frame.alpha_composite(air(feel["air"], phase, THEMES[theme], front=True))
        place(in_focus=True)  # last, so nothing in the air lands on the text you can read
        if look["glare"]:
            frame = Image.alpha_composite(frame, shine)
        px = canvas + (np.asarray(frame)[..., :3].astype(np.float32) - canvas) * KEEP
        out = Image.fromarray(np.clip(px + 0.5, 0, 255).astype(np.uint8), "RGB").resize((W, H), Image.LANCZOS)
        out.save(os.path.join(OUT_DIR, name, f"b{t:03d}.png"))
    if t % 20 == 0:
        print("frame", t, "/", T, flush=True)
print("done", T if ONLY is None else 1, "frames each for", ", ".join(scenes))
