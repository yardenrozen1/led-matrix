"""Each widget draws itself into a picture the size of its box."""
from dataclasses import dataclass
from datetime import datetime

from PIL import Image

import now_playing as np
from pixelfont import PixelFont

FONTS = [PixelFont(np.HERE / "fonts" / f"{name}.bdf") for name in ("5x8", "6x10", "6x12", "6x13")]  # short to tall
# 5x8 draws "." as a 3x3 cross, which reads as "+" in prices: one pixel on the baseline instead
_advance, _w, _h, _dx, _dy, _rows = FONTS[0].glyphs["."]
FONTS[0].glyphs["."] = (_advance, _w, _h, _dx, _dy, [0] * (_h - 2) + [0x20 << 24, 0])
SAMPLE_SONG = {  # shown in the editor while nothing plays
    "artist": "Artist Name", "title": "Song Title", "album": "",
    "cover": Image.radial_gradient("L").resize((32, 32)).convert("RGB"),
    "lyrics": [(0.0, "The lyrics appear here, line by line")],
}


@dataclass
class Context:
    now: datetime
    song: dict | None          # the fetch_song dict, None when nothing plays
    song_seconds: float
    weather: float | None      # degrees C
    stocks: dict               # symbol -> (price, change %)
    sample: bool = False       # editor preview: music widgets show SAMPLE_SONG when nothing plays


def color(widget, default, key="color"):
    value = widget["options"].get(key)
    if not value:
        return default
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def pick_font(h, rows=1):
    """The tallest font with rows rows fitting in h pixels; the smallest if none fits."""
    fitting = [f for f in FONTS if rows * f.height <= h]
    return fitting[-1] if fitting else FONTS[0]


def big_text(text, w, h, rgb):
    """One centred line, as large as fits: the tallest font, then doubled/tripled pixels if there is room."""
    best = None
    for font in FONTS:
        length = font.textlength(text)
        for k in range(1, 9):
            if length * k <= w and font.height * k <= h and (best is None or font.height * k > best[1].height * best[0]):
                best = (k, font)
    box = Image.new("RGB", (w, h))
    if best is None:  # does not fit even in the smallest font: cut it
        font = FONTS[0]
        rows = np.fit(text, w, font, 1)
        np.draw_rows(box, rows, (h - font.height) // 2, font.height, font, rgb)
        return box
    k, font = best
    line = Image.new("RGB", (font.textlength(text), font.height))
    font.draw(line, (0, 0), text, rgb)
    line = line.resize((line.width * k, line.height * k), Image.NEAREST)
    box.paste(line, ((w - line.width) // 2, (h - line.height) // 2))
    return box


def degrees(value):
    return f"{round(value)}°C" if value is not None else "--"


def draw(widget, ctx):
    w, h, kind = widget["w"], widget["h"], widget["type"]
    song = ctx.song or (SAMPLE_SONG if ctx.sample else None)
    seconds = ctx.song_seconds if ctx.song else 1.0
    if kind == "clock":
        text = ctx.now.strftime("%H:%M:%S" if widget["options"].get("seconds") else "%H:%M")
        return big_text(text, w, h, color(widget, (255, 255, 255)))
    if kind == "date":
        text = ctx.now.strftime("%d/%m")
        if ctx.weather is not None and FONTS[0].textlength(text + " " + degrees(ctx.weather)) <= w:
            text += " " + degrees(ctx.weather)
        return big_text(text, w, h, color(widget, (0, 160, 255)))
    if kind == "weather":
        return big_text(degrees(ctx.weather), w, h, color(widget, (255, 210, 80)))
    if kind == "stock":
        return stock(widget, ctx, w, h)
    if song is None:  # music widgets with nothing playing
        return Image.new("RGB", (w, h))
    if kind == "cover":
        box = Image.new("RGB", (w, h))
        if song["cover"]:
            side = min(w, h)
            cover = song["cover"] if song["cover"].size == (side, side) else song["cover"].resize((side, side), Image.LANCZOS)
            box.paste(cover, ((w - side) // 2, (h - side) // 2))
        return box
    if kind == "title":
        return np.title_and_artist(song, w, h, with_artist=widget["options"].get("with_artist", False),
                                   title_color=color(widget, np.TITLE_COLOR), artist_color=color(widget, np.ARTIST_COLOR, "artist_color"))
    if kind == "artist":
        return np.title_and_artist(song, w, h, with_title=False, artist_color=color(widget, np.ARTIST_COLOR))
    if kind == "lyrics":
        return np.lyrics_panel(song, seconds, w, h, color(widget, np.LYRIC_COLOR))
    raise ValueError(f"unknown widget {kind}")


def stock_rows(symbol, quote, w, h):
    """The most complete layout that fits whole in the box, so a number is never cut:
    symbol, price in dollars, change since yesterday's close. The change is the last thing dropped."""
    if quote is None:
        options = [[symbol, "--"], [f"{symbol} --"], ["--"]]
    else:
        price, change = quote
        p, c = (f"{price:.2f}" if price < 1000 else f"{price:.0f}"), f"{change:+.1f}%"
        options = [[f"{symbol} {p} {c}"], [symbol, f"{p} {c}"], [symbol, p, c], [symbol, c], [f"{symbol} {c}"], [c]]
    small = FONTS[0]
    for rows in options:
        if len(rows) * small.height <= h and all(small.textlength(r) <= w for r in rows):
            return rows
    return options[-1]


def stock(widget, ctx, w, h):
    """Symbol in its colour, price and change in green (up) or red (down), one item per row when there is room."""
    symbol = widget["options"].get("symbol", "").upper()
    quote = ctx.stocks.get(symbol)
    trend = (160, 160, 160) if quote is None else (0, 220, 90) if quote[1] >= 0 else (255, 60, 60)
    rows = stock_rows(symbol, quote, w, h)
    box = Image.new("RGB", (w, h))
    for i, row in enumerate(rows):
        top, bottom = h * i // len(rows), h * (i + 1) // len(rows)
        rgb = color(widget, (255, 255, 255)) if row == symbol else trend
        box.paste(big_text(row, w, bottom - top, rgb), (0, top))
    return box
