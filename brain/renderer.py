"""Draws the whole board picture for a mode: every widget at its place, in list order."""
import copy
import dataclasses
from datetime import datetime

from PIL import Image, ImageFilter

import now_playing
import party
import settings
from widgets import Context, draw, pick_font


def render_frame(s, mode, ctx):
    ctx = dataclasses.replace(ctx, music=party.gated(mode, ctx.music))  # flash at 0: no beat bursts anywhere
    p = party.options(mode)
    if p and p["text_beat"]:
        ctx = dataclasses.replace(ctx, shift=ctx.music.flashes)  # "auto" text colours step along on each beat
    picture = Image.new("RGB", settings.board_size(s))
    over_lights = False
    for widget in mode["widgets"]:
        img = draw(widget, ctx)
        if over_lights and widget["type"] != "lights":  # text over a light show: its dark box stays see-through,
            mask = img.convert("L").point(lambda v: 255 if v else 0)  # with a thin dark outline so it stays readable
            picture.paste((0, 0, 0), (widget["x"], widget["y"]), mask.filter(ImageFilter.MaxFilter(3)))
            picture.paste(img, (widget["x"], widget["y"]), mask)
        else:
            picture.paste(img, (widget["x"], widget["y"]))
        over_lights = over_lights or widget["type"] == "lights"
    return party.apply(picture, mode, ctx.music, ctx.now.timestamp())


def self_check():
    song = {"artist": "Taylor Swift", "title": "The Fate of Ophelia", "album": "",
            "lyrics": now_playing.parse_lrc("[00:01.00] I heard you calling\n[00:05.00] on the megaphone"),
            "cover": Image.new("RGB", (32, 32), (200, 50, 50))}
    music = copy.deepcopy(settings.DEFAULTS["modes"][1])
    for w in music["widgets"]:
        if w["type"] == "lyrics":
            w["options"]["style"] = "plain"  # now_playing.render draws lyrics without the sung fill
    ctx = Context(now=datetime(2026, 12, 2, 12, 0), song=song, song_seconds=0, weather=None, stocks={}, sample=False)
    for t in (0.5, 1.2, 3.0, 5.3):  # includes moments in the middle of a slide
        ctx = dataclasses.replace(ctx, song_seconds=t)
        assert render_frame(settings.DEFAULTS, music, ctx).tobytes() == now_playing.render(song, t).tobytes(), t
    he = dict(song, artist="עומר אדם", title="שני משוגעים", cover=None, lyrics=[])
    assert render_frame(settings.DEFAULTS, music, dataclasses.replace(ctx, song=he)).size == (128, 32)
    normal = settings.DEFAULTS["modes"][0]
    pic = render_frame(settings.DEFAULTS, normal, dataclasses.replace(ctx, song=None, weather=21.4))
    assert pic.getbbox() is not None  # something is lit
    assert pick_font(10).height == 10 and pick_font(40).height == 13 and pick_font(3).height == 8
    # every widget's colour can be chosen
    red = lambda pic: any(p == (255, 0, 0) for p in pic.get_flattened_data())
    for kind, extra in (("title", {}), ("artist", {}), ("lyrics", {}), ("title", {"with_artist": True, "artist_color": "#ff0000", "color": "#ffffff"})):
        one = {"id": "c", "kind": "extra", "brightness": 60, "widgets": [settings.widget("w", kind, 0, 0, 64, 32, **({"color": "#ff0000"} | extra))]}
        assert red(render_frame(settings.DEFAULTS, one, dataclasses.replace(ctx, song_seconds=3.0))), (kind, extra)
    stock_red = {"id": "c", "kind": "extra", "brightness": 60, "widgets": [settings.widget("s", "stock", 0, 0, 64, 32, symbol="AMD", color="#ff0000")]}
    assert red(render_frame(settings.DEFAULTS, stock_red, dataclasses.replace(ctx, stocks={"AMD": (100.0, 1.0)})))
    # stock: never a cut number; the layout that fits the box (symbol, price, daily change)
    from widgets import stock_rows
    quote = (168.42, 1.234)
    assert stock_rows("RKLB", quote, 32, 32) == ["RKLB", "168.42", "+1.2%"]
    assert stock_rows("RKLB", quote, 128, 10) == ["RKLB 168.42 +1.2%"]
    assert stock_rows("RKLB", quote, 64, 16) == ["RKLB", "168.42 +1.2%"]
    assert stock_rows("RKLB", quote, 32, 16) == ["RKLB", "+1.2%"]
    assert stock_rows("RKLB", (1234.5, -0.04), 30, 8) == ["-0.0%"]
    assert stock_rows("RKLB", None, 32, 32) == ["RKLB", "--"]
    from widgets import FONTS
    dot = Image.new("RGB", (5, 8))
    FONTS[0].draw(dot, (0, 0), ".", (255, 255, 255))
    assert sum(p != (0, 0, 0) for p in dot.get_flattened_data()) == 1  # a decimal point, not a little "+"
    # title + artist in low boxes must not crash (review #1)
    for h in (8, 12, 16, 20, 23):
        low = {"id": "c", "kind": "extra", "brightness": 60, "widgets": [settings.widget("t", "title", 0, 0, 30, h, with_artist=True)]}
        render_frame(settings.DEFAULTS, low, ctx)
    # every widget type on a bigger board, with and without data
    big = settings.scale(settings.DEFAULTS, {"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 2})
    every = {"id": "all", "kind": "extra", "brightness": 60, "widgets": [
        settings.widget(t, t, 0, 0, 64, 20, symbol="AAPL") for t in settings.WIDGET_TYPES]}
    for c in (ctx, dataclasses.replace(ctx, song=None, sample=True, stocks={"AAPL": (190.5, -1.25)}, weather=-3.0),
              dataclasses.replace(ctx, song=None)):
        assert render_frame(big, every, c).size == (128, 64)
    # party: text over a lights background keeps the lights where the text is dark
    import beat
    rainbow = settings.widget("l", "lights", 0, 0, 128, 32, style="rainbow")
    clock = settings.widget("c", "clock", 0, 0, 128, 32)
    show = {"id": "p", "kind": "extra", "brightness": 60, "widgets": [rainbow, clock]}
    under = render_frame(settings.DEFAULTS, {**show, "widgets": [rainbow]}, ctx)
    both = render_frame(settings.DEFAULTS, show, ctx)
    assert both.getpixel((0, 0)) == under.getpixel((0, 0)) != (0, 0, 0)        # the corner: lights, not a black box
    assert both.tobytes() != under.tobytes()                                     # and the clock on top
    # the mode's party effects run on the finished frame; flash 0 (the Board screen's off switch) stops beat bursts
    loud = beat.Music(0.8, (0.6,) * 8, ctx.now.timestamp() - 0.02, ctx.now.timestamp() - 0.02, 120.0, 3)
    beat_ctx = dataclasses.replace(ctx, music=loud)
    flashing = {**show, "party": {"flash": 80}}
    assert sum(sum(p) for p in render_frame(settings.DEFAULTS, flashing, beat_ctx).get_flattened_data()) > \
        sum(sum(p) for p in render_frame(settings.DEFAULTS, show, beat_ctx).get_flattened_data())
    pulse = {**show, "widgets": [settings.widget("l", "lights", 0, 0, 128, 32, style="pulse")]}
    calm_pulse = render_frame(settings.DEFAULTS, {**pulse, "party": {"flash": 0}}, beat_ctx)
    assert calm_pulse.tobytes() == render_frame(settings.DEFAULTS, {**pulse, "party": {"flash": 0}},
                                                 dataclasses.replace(beat_ctx, music=dataclasses.replace(loud, flash_at=0.0, flashes=0))).tobytes()
    # text on the beat: auto colours move one cover colour along on each gated beat
    lyric = {"id": "t", "kind": "extra", "brightness": 60, "party": {"flash": 0, "text_beat": True},
             "widgets": [settings.widget("y", "lyrics", 0, 0, 128, 32, color="auto", style="plain")]}
    one = render_frame(settings.DEFAULTS, lyric, dataclasses.replace(ctx, song_seconds=3.0, music=dataclasses.replace(loud, flashes=1)))
    two = render_frame(settings.DEFAULTS, lyric, dataclasses.replace(ctx, song_seconds=3.0, music=dataclasses.replace(loud, flashes=2)))
    assert one.tobytes() == two.tobytes()  # flash at 0: no beat colour changes either
    lyric["party"]["flash"] = 40
    one = render_frame(settings.DEFAULTS, lyric, dataclasses.replace(ctx, song_seconds=3.0, music=dataclasses.replace(loud, flashes=1, flash_at=1.0)))
    two = render_frame(settings.DEFAULTS, lyric, dataclasses.replace(ctx, song_seconds=3.0, music=dataclasses.replace(loud, flashes=2, flash_at=1.0)))
    assert one.tobytes() != two.tobytes()
    # text over the lights keeps a thin dark outline, so it stays readable when the flash is its own colour
    yellow = settings.widget("l", "lights", 0, 0, 128, 32, style="colors", colors="custom", strength=100, **{"from": "#ffff00", "to": "#ffff00"})
    word = settings.widget("c", "clock", 0, 0, 128, 32, color="#ffff00")
    framed = render_frame(settings.DEFAULTS, {"id": "o", "kind": "extra", "brightness": 60, "widgets": [yellow, word]}, ctx)
    text_only = draw(word, ctx)
    edge = [(x, y) for x in range(1, 127) for y in range(1, 31) if text_only.getpixel((x, y)) == (0, 0, 0)
            and any(text_only.getpixel((x + dx, y + dy)) != (0, 0, 0) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
    assert edge and all(framed.getpixel(p) == (0, 0, 0) for p in edge)  # right around the letters: dark
    assert framed.getpixel((0, 0)) != (0, 0, 0)                              # away from them: the lights
