"""The "lights" widget: a light show that follows the music (party mode). Each style draws one box."""
import colorsys
import dataclasses
import math
import random

from PIL import Image, ImageDraw

import beat

STYLES = ("spectrum", "wave", "pulse", "sparkles", "fire", "rainbow")
COLORS = ("cover", "rainbow", "custom")


def hex_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def scale(rgb, f):
    f = min(max(f, 0.0), 1.0)
    return tuple(round(c * f) for c in rgb)


def colors(options, palette, now, speed):
    """A function: position 0-1 across the box -> colour. Rainbow when there is no cover (nothing playing)."""
    if options.get("colors") == "custom" and options.get("from") and options.get("to"):
        palette = [hex_rgb(options["from"]), hex_rgb(options["to"])]
    elif options.get("colors") == "rainbow" or not palette:
        turn = now * 0.05 * speed
        return lambda t: tuple(round(c * 255) for c in colorsys.hsv_to_rgb((t * 0.8 + turn) % 1, 1, 1))

    def along(t):
        t = min(max(t, 0.0), 1.0) * (len(palette) - 1)
        i = min(int(t), len(palette) - 2)
        a, b, k = palette[i], palette[i + 1], t - i
        return tuple(round(x + (y - x) * k) for x, y in zip(a, b))
    return along if len(palette) > 1 else (lambda t: palette[0])


def draw(options, music, w, h, now, palette):
    """One frame of the light show in a w x h box. options: style, colors (cover/rainbow/custom + from/to),
    speed 25-200 %, strength 0-100 %, mirror. palette: the cover's colours, None when nothing plays."""
    style = options.get("style", "spectrum")
    speed = options.get("speed", 100) / 100
    k = options.get("strength", 70) / 100
    mirror = options.get("mirror", False)
    if style == "rainbow" and options.get("colors", "cover") == "cover":
        palette = None  # a sweep through one cover's few similar colours looked like a flat wall: real rainbow
    color = colors(options, palette, now, speed)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    since_flash = now - music.flash_at if music.flash_at else 99.0
    burst = max(0.0, 1 - since_flash / 0.4)  # 1 right on a gated beat, gone 0.4 s later
    half = (w + 1) // 2 if mirror else w

    def columns(heights):  # one bar per value, across `half` (and mirrored onto the other side)
        n = len(heights)
        for i, value in enumerate(heights):
            x0, x1 = i * half // n, (i + 1) * half // n - 1
            top = h - round(value * h)
            if value <= 0 or top >= h or x1 < x0:
                continue
            rgb = color(i / max(n - 1, 1))
            if mirror:
                d.rectangle((half - 1 - x1, top, half - 1 - x0, h - 1), fill=rgb)
                d.rectangle((w - half + x0, top, w - half + x1, h - 1), fill=rgb)
            else:
                d.rectangle((x0, top, x1, h - 1), fill=rgb)

    if style == "spectrum":
        columns([min(b * k * 1.2, 1.0) for b in music.bands])
    elif style == "fire":  # flames rising with the bass, flickering
        n = max(half // 2, 1)
        flicker = random.Random(int(now * 6 * min(speed, 1.0)))  # at most 6 changes a second
        bass = (music.bands[0] + music.bands[1]) / 2
        columns([min((0.15 + bass * k) * (0.6 + 0.6 * flicker.random()), 1.0) if music.level > 0.02 else 0 for _ in range(n)])
    elif style == "wave":  # a line swinging with the loudness
        amp = music.level * k * (h / 2 - 1)
        step = now * 3 * speed
        points = []
        for x in range(w):
            u = abs(x - (w - 1) / 2) / max(w / 2, 1) if mirror else x / max(w - 1, 1)
            points.append((x, h / 2 + amp * math.sin(u * 6.28 * 1.5 - step)))
        d.line(points, fill=color(0.5) if amp >= 0.5 else scale(color(0.5), 0.25), width=1 if h < 16 else 2)
    elif style == "pulse":  # the box glows on each beat, a ring flying out
        glow = max(burst * k, music.level * k * 0.3)
        if glow > 0.01:
            d.rectangle((0, 0, w - 1, h - 1), fill=scale(color(0.5), glow * 0.35))  # dark enough for text on top
            ring = round((1 - burst) * min(w, h) / 2)
            if burst > 0:
                d.rectangle((ring, ring, w - 1 - ring, h - 1 - ring), outline=scale(color(0.0), burst))
    elif style == "sparkles":  # dots born on each beat, fading
        seed = random.Random(int(music.flash_at * 1000))
        count = round(w * h * 0.06 * k)
        for _ in range(count):
            x, y = seed.randrange(w), seed.randrange(h)
            if burst > 0:
                img.putpixel((x, y), scale(color(x / max(w - 1, 1)), burst))
        twinkle = random.Random(int(now * 4 * min(speed, 1.0)))
        for _ in range(round(w * h * 0.02 * music.level * k)):
            x, y = twinkle.randrange(w), twinkle.randrange(h)
            img.putpixel((x, y), scale(color(x / max(w - 1, 1)), 0.5))
    elif style == "rainbow":  # colours sweeping across, brighter with the music
        glow = 0.6 + 0.4 * min(burst * k, 1.0)  # brighter only on gated beats: following every hit was a strobe
        for x in range(w):
            u = abs(x - (w - 1) / 2) / max(w / 2, 1) if mirror else x / max(w - 1, 1)
            d.line((x, 0, x, h - 1), fill=scale(color((u + now * 0.1 * speed) % 1), glow))
    return img


def self_check():
    import time
    loud = beat.Music(0.9, (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3), 100.0, 100.0, 120.0)
    quiet = beat.Music(0.2, (0.2,) * 8, 100.0, 100.0, 120.0)
    lit = lambda img: sum(1 for p in img.get_flattened_data() if p != (0, 0, 0))
    total = lambda img: sum(sum(p) for p in img.get_flattened_data())
    for style in STYLES:
        for music in (beat.CALM, loud):
            img = draw({"style": style}, music, 40, 16, 100.05, None)
            assert img.size == (40, 16) and img.mode == "RGB", style
    assert lit(draw({"style": "spectrum"}, beat.CALM, 40, 16, 100.0, None)) == 0  # no music: no bars
    assert lit(draw({"style": "rainbow"}, beat.CALM, 40, 16, 100.0, None)) > 0    # a calm show still glows
    assert lit(draw({"style": "spectrum"}, loud, 40, 16, 100.0, None)) > lit(draw({"style": "spectrum"}, quiet, 40, 16, 100.0, None))
    assert total(draw({"style": "pulse"}, loud, 40, 16, 100.02, None)) > total(draw({"style": "pulse"}, loud, 40, 16, 100.42, None))
    red = draw({"style": "spectrum", "colors": "custom", "from": "#ff0000", "to": "#ff0000"}, loud, 40, 16, 100.0, None)
    assert all(g == 0 and b == 0 for r, g, b in red.get_flattened_data())  # custom colours only
    cover = draw({"style": "spectrum"}, loud, 40, 16, 100.0, [(0, 0, 255), (0, 0, 200), (0, 0, 150)])
    assert all(r == 0 and g == 0 for r, g, b in cover.get_flattened_data())  # the cover's colours
    mirrored = draw({"style": "spectrum", "mirror": True}, loud, 40, 16, 100.0, None)
    assert mirrored.tobytes() == mirrored.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()
    # speed: every style on a whole 128x32 board, well inside one frame (1/30 s) on the old laptop
    for style in STYLES:
        began = time.perf_counter()
        for _ in range(10):
            draw({"style": style, "mirror": True}, loud, 128, 32, 100.1, None)
        spent = (time.perf_counter() - began) / 10
        assert spent < 0.008, (style, spent)
    # no ungated flicker: the rainbow's brightness does not follow every loud hit, fire changes at most 6 times a second
    hit, calm_level = dataclasses.replace(loud, flash_at=0.0), dataclasses.replace(loud, level=0.1, flash_at=0.0)
    assert draw({"style": "rainbow"}, hit, 40, 16, 100.0, None).tobytes() == draw({"style": "rainbow"}, calm_level, 40, 16, 100.0, None).tobytes()
    fire = {"style": "fire", "speed": 200, "colors": "custom", "from": "#ff4000", "to": "#ffd000"}
    assert draw(fire, loud, 40, 16, 100.01, None).tobytes() == draw(fire, loud, 40, 16, 100.15, None).tobytes()
