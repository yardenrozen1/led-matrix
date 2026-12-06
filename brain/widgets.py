"""Each widget draws itself into a picture the size of its box."""
import colorsys
from dataclasses import dataclass
from datetime import datetime

from PIL import Image

import beat
import lights
import now_playing as np
from pixelfont import PixelFont

FONTS = [PixelFont(np.HERE / "fonts" / f"{name}.bdf") for name in ("5x8", "6x10", "6x12", "6x13")]  # short to tall
# 5x8 draws "." as a 3x3 cross, which reads as "+" in prices: one pixel on the baseline instead
_advance, _w, _h, _dx, _dy, _rows = FONTS[0].glyphs["."]
FONTS[0].glyphs["."] = (_advance, _w, _h, _dx, _dy, [0] * (_h - 2) + [0x20 << 24, 0])
SAMPLE_SONG = {  # shown in the editor while nothing plays
    "artist": "Artist Name", "title": "Song Title", "album": "",
    "cover": Image.merge("RGB", [Image.linear_gradient("L"), Image.linear_gradient("L").rotate(90),
                                 Image.radial_gradient("L")]).resize((32, 32)),  # colourful: shows the cover colours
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
    music: beat.Music = beat.CALM  # what the microphone hears: the party lights follow it
    shift: int = 0             # party "text on the beat": "auto" colours move this many cover colours along


SLOTS = {"lyrics": 0, "title": 1, "artist": 2, "sung": 3}  # which of the cover's colours each takes: lyrics the strongest
_palettes = {}  # id(cover) -> (cover, its palette): worked out once per song, not once per frame


def cover_palette(cover):
    """4 colours from the cover, strongest first (the 4th: sung karaoke lyrics): frequent, saturated and bright colours win, each different
    enough from the ones before; brightened for the LEDs. A cover without strong colours gives its best greys."""
    if id(cover) in _palettes and _palettes[id(cover)][0] is cover:
        return _palettes[id(cover)][1]
    small = cover.convert("RGB").quantize(colors=16)
    rgb = small.getpalette()
    found = []
    for count, i in small.getcolors():
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb[3 * i:3 * i + 3]))
        found.append((count ** 0.5 * (0.1 + s) ** 1.5 * (0.3 + v), h, s, v))  # a small vivid patch beats a big grey one
    found.sort(reverse=True)

    def differs(a, b):
        if a[2] > 0.25 and b[2] > 0.25:  # two real colours: by hue
            return min(abs(a[1] - b[1]), 1 - abs(a[1] - b[1])) >= 0.1
        return abs(a[3] - b[3]) >= 0.2 or abs(a[2] - b[2]) >= 0.25  # greys: by brightness
    picked = []
    for one in found:
        if len(picked) < 4 and all(differs(one, p) for p in picked):
            picked.append(one)
    for one in found:  # not 3 different colours: then ones that differ in brightness, then anything
        if len(picked) < 4 and one not in picked and all(abs(one[3] - p[3]) >= 0.2 for p in picked):
            picked.append(one)
    picked += [one for one in found if one not in picked][:4 - len(picked)]
    while len(picked) < 4:  # a one-colour cover: darker shades of it
        _, h, s, v = picked[-1]
        picked.append((0, h, s, max(v - 0.3, 0)))
    palette = [tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, 0.6 + 0.4 * v)) for _, h, s, v in picked]
    if len(_palettes) > 50:
        _palettes.clear()
    _palettes[id(cover)] = (cover, palette)
    return palette


def color(widget, default, key="color", song=None, shift=0):
    """The widget's colour: its own, "auto" = its slot of the playing song's cover colours, else the default."""
    value = widget["options"].get(key)
    if value == "auto":
        cover = song and song.get("cover")
        if cover is None:
            return default
        slot = {"artist_color": "artist", "sung_color": "sung"}.get(key, widget["type"])
        return cover_palette(cover)[(SLOTS[slot] + shift) % 3 if SLOTS[slot] < 3 else SLOTS[slot]]
    if not value:
        return default
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


KARAOKE_SUNG = (80, 200, 255)  # the sung part in karaoke style, unless chosen


def lyric_colors(widget, song, shift=0):
    """(colour of the line, colour of its sung part or None): "apple" (default) lights a dim line in its colour,
    "karaoke" paints the sung part in a second colour, "plain" does not fill."""
    base = color(widget, np.LYRIC_COLOR, song=song, shift=shift)
    style = widget["options"].get("style", "apple")
    if style == "plain":
        return base, None
    if style == "karaoke":
        if widget["options"].get("sung_color") == "auto" and song and song.get("cover") is not None:
            return base, next(c for c in cover_palette(song["cover"]) if c != base)  # the strongest one that differs
        return base, color(widget, KARAOKE_SUNG, "sung_color", song)
    return tuple(round(c * 0.3) for c in base), base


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
    if kind == "lights":
        palette = cover_palette(song["cover"])[:3] if song and song.get("cover") is not None else None
        return lights.draw(widget["options"], ctx.music, w, h, ctx.now.timestamp(), palette)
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
                                   title_color=color(widget, np.TITLE_COLOR, song=song, shift=ctx.shift),
                                   artist_color=color(widget, np.ARTIST_COLOR, "artist_color", song, ctx.shift))
    if kind == "artist":
        return np.title_and_artist(song, w, h, with_title=False, artist_color=color(widget, np.ARTIST_COLOR, song=song, shift=ctx.shift))
    if kind == "lyrics":
        return np.lyrics_panel(song, seconds, w, h, *lyric_colors(widget, song, ctx.shift))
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


def self_check():
    import colorsys
    hue = lambda rgb: colorsys.rgb_to_hsv(*(c / 255 for c in rgb))[0]
    # a cover mostly red, some green, a little blue: lyrics get the strongest (red), then title, then artist
    cover = Image.new("RGB", (32, 32), (200, 20, 20))
    cover.paste((20, 180, 40), (0, 0, 32, 10))
    cover.paste((30, 40, 210), (0, 0, 8, 8))
    lyrics, title, artist = cover_palette(cover)[:3]
    assert lyrics[0] > 200 and lyrics[1] < 80, lyrics                       # red, brightened for the LEDs
    assert title[1] > title[0] and artist[2] > artist[0], (title, artist)    # green, then blue
    assert len({lyrics, title, artist}) == 3
    # a cover with no strong colour still gives 3 different colours (greys), not the manual ones
    grey = Image.linear_gradient("L").resize((32, 32)).convert("RGB")
    assert len(set(cover_palette(grey))) == 4
    assert len(cover_palette(Image.new("RGB", (32, 32), (90, 90, 90)))) == 4  # one flat colour: no crash
    # "auto" takes the widget's slot from the playing song's cover; without a cover, the manual default
    song = {"cover": cover}
    auto = lambda kind, key="color": color({"type": kind, "options": {key: "auto"}}, (1, 2, 3), key, song)
    assert auto("lyrics") == lyrics and auto("title") == title and auto("artist") == artist
    assert auto("title", "artist_color") == artist  # the artist line inside a title widget
    assert color({"type": "lyrics", "options": {"color": "auto"}}, (1, 2, 3), "color", {"cover": None}) == (1, 2, 3)
    assert color({"type": "lyrics", "options": {"color": "#ff0000"}}, (1, 2, 3), "color", song) == (255, 0, 0)
    assert len(set(cover_palette(SAMPLE_SONG["cover"]))) == 4  # the editor's sample cover shows the effect
    # sung lyrics style: "apple" (default) = dim, then lit in the colour; "karaoke" = two colours; "plain" = as before
    assert lyric_colors({"type": "lyrics", "options": {"color": "#c86464"}}, None) == ((60, 30, 30), (200, 100, 100))
    assert lyric_colors({"type": "lyrics", "options": {"color": "#c86464", "style": "plain"}}, None) == ((200, 100, 100), None)
    karaoke = {"type": "lyrics", "options": {"color": "#ffffff", "style": "karaoke", "sung_color": "#00ff00"}}
    assert lyric_colors(karaoke, None) == ((255, 255, 255), (0, 255, 0))
    karaoke["options"].update(color="auto", sung_color="auto")  # both from the cover: the strongest, then the 4th
    assert lyric_colors(karaoke, song) == (cover_palette(cover)[0], cover_palette(cover)[1])  # never the same colour twice
    karaoke["options"]["color"] = "#ffffff"
    assert lyric_colors(karaoke, song) == ((255, 255, 255), cover_palette(cover)[0])  # the strongest cover colour
