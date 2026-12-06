"""The "lights" widget: a light show that follows the music (party mode). Each style draws one box.

Everything that lights up on a beat follows the gated beat (music.flash_at / music.flashes: at most 3 a second,
none at all when the mode's flash strength is 0); the rest moves smoothly with the music."""
import colorsys
import dataclasses
import math
import random

from PIL import Image, ImageDraw

import beat

STYLES = ("flash", "colors", "ripple", "chase", "split", "spectrum", "wave", "fire", "sparkles", "rainbow", "pulse")
COLORS = ("cover", "rainbow", "custom")
RAINBOW = [tuple(round(c * 255) for c in colorsys.hsv_to_rgb(i / 6, 1, 1)) for i in range(6)]
FADE = 0.12  # seconds: how fast a beat's light dies away (about a quarter of a second to dark)


def hex_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def scale(rgb, f):
    f = min(max(f, 0.0), 1.0)
    return tuple(round(c * f) for c in rgb)


def beat_colors(options, palette):
    """The colours the beats step through: the cover's, my two, or the rainbow (also when nothing plays)."""
    if options.get("colors") == "custom" and options.get("from") and options.get("to"):
        return [hex_rgb(options["from"]), hex_rgb(options["to"])]
    if options.get("colors") == "rainbow" or not palette:
        return RAINBOW
    return list(palette)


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
    style = options.get("style", "flash")
    speed = options.get("speed", 100) / 100
    k = options.get("strength", 70) / 100
    mirror = options.get("mirror", False)
    if style == "rainbow" and options.get("colors", "cover") == "cover":
        palette = None  # a sweep through one cover's few similar colours looked like a flat wall: real rainbow
    color = colors(options, palette, now, speed)
    steps = beat_colors(options, palette)
    now_color = steps[music.flashes % len(steps)]  # the colour of the current beat
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    since = now - music.flash_at if music.flash_at else 99.0
    glow = math.exp(-since / (FADE / speed)) if since >= 0 else 0.0  # 1 on a gated beat, dark a quarter second later
    burst = max(0.0, 1 - since / 0.4)
    half = (w + 1) // 2 if mirror else w

    if style == "flash":  # the whole box lights up on each beat in the next colour, and dies away
        if glow > 0.01:
            d.rectangle((0, 0, w - 1, h - 1), fill=scale(now_color, glow * k))
    elif style == "colors":  # the whole box in one colour, a new one on each beat
        d.rectangle((0, 0, w - 1, h - 1), fill=scale(now_color, (0.35 + 0.65 * glow) * k))
    elif style == "ripple":  # a ring flying out from the middle on each beat
        if glow > 0.01:
            reach = math.hypot(w, h) / 2
            r = (1 - math.exp(-since * 6 * speed)) * reach
            cx, cy = (w - 1) / 2, (h - 1) / 2
            ring = max(2, round(min(w, h) / 6))
            d.ellipse((cx - r - ring, cy - r - ring, cx + r + ring, cy + r + ring), fill=scale(now_color, glow * k))
            if r > ring:
                d.ellipse((cx - r + ring, cy - r + ring, cx + r - ring, cy + r - ring), fill=scale(now_color, glow * k * 0.15))
    elif style == "chase":  # bands lighting one after another, one step per beat
        n = 8 if w >= 64 else 4
        for i in range(n):
            x0, x1 = i * w // n, (i + 1) * w // n - 1
            on = i == music.flashes % n
            d.rectangle((x0 + 1, 0, x1 - 1, h - 1), fill=scale(steps[i % len(steps)], k * (0.9 * glow + 0.1 if on else 0.08)))
    elif style == "split":  # the two halves take turns on the beat
        left = music.flashes % 2 == 0
        x0, x1 = (0, w // 2 - 1) if left else (w // 2, w - 1)
        d.rectangle((0, 0, w - 1, h - 1), fill=scale(now_color, 0.06 * k))
        if glow > 0.01:
            d.rectangle((x0, 0, x1, h - 1), fill=scale(now_color, glow * k))
    elif style == "spectrum":  # thin bars with gaps, brighter at the top
        bar = 3 if half >= 32 else 2
        n = max(half // (bar + 1), 2)
        for i in range(n):
            pos = i / (n - 1) * 7  # between the 8 bands
            lo_band, f = int(min(pos, 6)), pos - int(min(pos, 6))
            value = min((music.bands[lo_band] * (1 - f) + music.bands[lo_band + 1] * f) * k * 1.2, 1.0)
            height = round(value * h)
            if height <= 0:
                continue
            rgb = color(i / (n - 1))
            spots = [(half - 1 - i * (bar + 1) - bar + 1, half - 1 - i * (bar + 1)), (w - half + i * (bar + 1), w - half + i * (bar + 1) + bar - 1)] \
                if mirror else [(i * (bar + 1), i * (bar + 1) + bar - 1)]
            for x0, x1 in spots:
                d.rectangle((x0, h - height, x1, h - 1), fill=scale(rgb, 0.55))
                d.rectangle((x0, h - height, x1, h - height + max(height // 3, 0)), fill=rgb)
                d.line((x0, h - height, x1, h - height), fill=tuple(min(255, round(c * 1.4)) for c in rgb))
    elif style == "fire":  # smooth flames rising with the music, hotter at the bottom
        bass = (music.bands[0] + music.bands[1] + music.bands[2]) / 3
        hot = steps if options.get("colors") in ("custom", "rainbow") or palette else [(255, 40, 0), (255, 140, 0), (255, 230, 80)]
        for x in range(w):
            u = abs(x - (w - 1) / 2) if mirror else x
            wave_ = 0.5 + 0.25 * math.sin(u * 0.55 + now * 4 * speed) + 0.25 * math.sin(u * 1.7 - now * 6.5 * speed)
            height = round(h * min(1.0, (0.12 + 0.88 * max(bass, music.level * 0.5) * k) * (0.45 + 0.55 * wave_)))
            if height <= 0 or music.level < 0.02:
                continue
            third = max(height // 3, 1)
            d.line((x, h - 1, x, h - third), fill=hot[0])
            d.line((x, h - third, x, h - 2 * third), fill=hot[1 % len(hot)])
            d.line((x, h - 2 * third, x, h - height), fill=hot[-1])
    elif style == "wave":  # a line swinging with the loudness
        amp = music.level * k * (h / 2 - 1)
        step = now * 3 * speed
        points = []
        for x in range(w):
            u = abs(x - (w - 1) / 2) / max(w / 2, 1) if mirror else x / max(w - 1, 1)
            points.append((x, h / 2 + amp * math.sin(u * 6.28 * 1.5 - step)))
        d.line(points, fill=color(0.5) if amp >= 0.5 else scale(color(0.5), 0.25), width=1 if h < 16 else 2)
    elif style == "pulse":  # the box glows on each beat, a ring flying out
        level = max(burst * k, music.level * k * 0.3)
        if level > 0.01:
            d.rectangle((0, 0, w - 1, h - 1), fill=scale(color(0.5), level * 0.35))  # dark enough for text on top
            ring = round((1 - burst) * min(w, h) / 2)
            if burst > 0:
                d.rectangle((ring, ring, w - 1 - ring, h - 1 - ring), outline=scale(color(0.0), burst))
    elif style == "sparkles":  # a few glowing stars born on each beat, fading
        if glow > 0.01:
            seed = random.Random(int(music.flash_at * 1000))
            for _ in range(max(3, round(w * h / 90 * k))):
                x, y = seed.randrange(1, max(w - 1, 2)), seed.randrange(1, max(h - 1, 2))
                rgb = steps[seed.randrange(len(steps))]
                d.point([(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)], fill=scale(rgb, glow * 0.45))
                d.point((x, y), fill=scale(tuple(min(255, c + 60) for c in rgb), glow))
    elif style == "rainbow":  # colours sweeping across, brighter on the beat
        level = 0.6 + 0.4 * min(burst * k, 1.0)  # brighter only on gated beats: following every hit was a strobe
        for x in range(w):
            u = abs(x - (w - 1) / 2) / max(w / 2, 1) if mirror else x / max(w - 1, 1)
            d.line((x, 0, x, h - 1), fill=scale(color((u + now * 0.1 * speed) % 1), level))
    return img


def self_check():
    import time
    loud = beat.Music(0.9, (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3), 100.0, 100.0, 120.0, 4)
    quiet = beat.Music(0.2, (0.2,) * 8, 100.0, 100.0, 120.0, 4)
    lit = lambda img: sum(1 for p in img.get_flattened_data() if p != (0, 0, 0))
    total = lambda img: sum(sum(p) for p in img.get_flattened_data())
    for style in STYLES:
        for music in (beat.CALM, loud):
            img = draw({"style": style}, music, 40, 16, 100.05, None)
            assert img.size == (40, 16) and img.mode == "RGB", style
    # flash, the main style: the whole box on the beat, dark a quarter second later, the next colour on the next beat
    on, later = draw({}, loud, 40, 16, 100.01, None), draw({}, loud, 40, 16, 100.4, None)
    assert lit(on) == 40 * 16 and total(on) > 20 * total(later) + 1, (total(on), total(later))
    assert draw({}, dataclasses.replace(loud, flash_at=0.0), 40, 16, 100.01, None).getbbox() is None  # no gated beat: dark
    cover = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    assert draw({}, loud, 4, 4, 100.0, cover).getpixel((0, 0)) != draw({}, dataclasses.replace(loud, flashes=5), 4, 4, 100.0, cover).getpixel((0, 0))
    # every style that lights on a beat stays dark (or still) without gated beats: flash strength 0 really means none
    no_beats = dataclasses.replace(loud, flash_at=0.0, flashes=0)
    for style in ("flash", "ripple", "sparkles"):
        assert draw({"style": style}, no_beats, 40, 16, 100.01, cover).getbbox() is None, style
    for style in ("colors", "chase", "split"):  # steady, not flashing
        assert draw({"style": style}, no_beats, 40, 16, 100.01, cover).tobytes() == draw({"style": style}, no_beats, 40, 16, 103.7, cover).tobytes(), style
    # chase and split step with each gated beat
    assert draw({"style": "chase"}, loud, 40, 16, 100.01, cover).tobytes() != draw({"style": "chase"}, dataclasses.replace(loud, flashes=5), 40, 16, 100.01, cover).tobytes()
    left = draw({"style": "split"}, loud, 40, 16, 100.01, cover)
    assert sum(left.getpixel((2, 2))) > sum(left.getpixel((37, 2)))
    # spectrum: louder lights more; no music no bars; custom and cover colours only; mirror is symmetric
    assert lit(draw({"style": "spectrum"}, beat.CALM, 40, 16, 100.0, None)) == 0
    assert lit(draw({"style": "spectrum"}, loud, 40, 16, 100.0, None)) > lit(draw({"style": "spectrum"}, quiet, 40, 16, 100.0, None))
    red = draw({"style": "spectrum", "colors": "custom", "from": "#ff0000", "to": "#ff0000"}, loud, 40, 16, 100.0, None)
    assert all(b == 0 and g == b for r, g, b in red.get_flattened_data())
    blue = draw({"style": "spectrum"}, loud, 40, 16, 100.0, [(0, 0, 255), (0, 0, 200), (0, 0, 150)])
    assert all(r == g for r, g, b in blue.get_flattened_data())
    mirrored = draw({"style": "spectrum", "mirror": True}, loud, 40, 16, 100.0, None)
    assert mirrored.tobytes() == mirrored.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()
    # fire moves smoothly (no random flicker): from one frame to the next only a little changes
    fire = {"style": "fire", "colors": "custom", "from": "#ff4000", "to": "#ffd000"}
    a, b = draw(fire, loud, 64, 32, 100.0, None), draw(fire, loud, 64, 32, 100.0 + 1 / 30, None)
    changed = sum(1 for p, q in zip(a.get_flattened_data(), b.get_flattened_data()) if p != q)
    assert 0 < changed < 0.2 * lit(a), (changed, lit(a))
    assert lit(draw({"style": "rainbow"}, beat.CALM, 40, 16, 100.0, None)) > 0    # a calm show still glows
    hit, calm_level = dataclasses.replace(loud, flash_at=0.0), dataclasses.replace(loud, level=0.1, flash_at=0.0)
    assert draw({"style": "rainbow"}, hit, 40, 16, 100.0, None).tobytes() == draw({"style": "rainbow"}, calm_level, 40, 16, 100.0, None).tobytes()
    # speed: every style on a whole 128x32 board, well inside one frame (1/30 s) on the old laptop
    for style in STYLES:
        began = time.perf_counter()
        for _ in range(10):
            draw({"style": style, "mirror": True}, loud, 128, 32, 100.1, None)
        spent = (time.perf_counter() - began) / 10
        assert spent < 0.008, (style, spent)
