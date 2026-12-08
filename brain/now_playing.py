"""Builds the 128x32 "now playing" picture: album cover, title, artist and the current lyric line.

Preview:  .venv\\Scripts\\python now_playing.py "Queen" "Bohemian Rhapsody" 60
  saves preview.png (one moment) and preview.gif (10 seconds) next to this file.
Panels:   .venv\\Scripts\\python now_playing.py "Queen" "Bohemian Rhapsody" 60 --send ledmatrix.local
  plays the song on the panels in real time, from second 60. Ctrl+C stops it.
"""
import argparse
import array
import io
import json
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from bidi.algorithm import get_display
from PIL import Image, ImageDraw

from board import Board, to_rgb565
from pixelfont import PixelFont

WIDTH, HEIGHT = 128, 32
HERE = Path(__file__).parent

# Public-domain X11 pixel fonts, Hebrew included
LYRIC_FONT = PixelFont(HERE / "fonts" / "6x10.bdf")  # regular spacing: clearest on the panel (font test, option 2)
INFO_FONT = PixelFont(HERE / "fonts" / "5x8.bdf")
COVER = 32  # full-height cover, always shown
TEXT_LEFT = COVER + 2
TEXT_WIDTH = 64 - TEXT_LEFT
SLIDE_SECONDS = 0.5  # how long a slide animation takes
FPS = 30  # pictures per second; with the gaps between packets, 50 did not fit in time
HEADERS = {"User-Agent": "led-matrix-display/0.1"}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=10) as reply:
        return json.load(reply)


def parse_lrc(text):
    """'[01:02.50] words' lines -> sorted list of (seconds, words)."""
    lines = []
    for line in (text or "").splitlines():
        m = re.match(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", line)
        if m:
            lines.append((int(m[1]) * 60 + float(m[2]), m[3].strip()))
    return sorted(lines)


def line_at(lyrics, seconds):
    """For this moment: (words, seconds since the line started, line length, previous words, previous length)."""
    current, started, ends = "", 0.0, 5.0
    previous, previous_length = None, 1.0
    for start, words in lyrics:
        if start > seconds:
            ends = start
            break
        if current or started:
            previous, previous_length = current, start - started
        current, started, ends = words, start, start + 5
    return current, seconds - started, max(ends - started, 1), previous, max(previous_length, 1)


def song_duration(deezer, lrclib):
    """The song's length in seconds (Deezer's, else LRCLIB's), None if neither knows it."""
    for hit in (deezer, lrclib):
        if hit and (hit.get("duration") or 0) > 0:
            return float(hit["duration"])
    return None


def fetch_song(artist, title):
    """Downloads the cover, album name and length (Deezer) and synced lyrics (LRCLIB). Missing parts come back empty."""
    song = {"artist": artist, "title": title, "album": "", "cover": None, "lyrics": [], "duration": None}
    query = urllib.parse.urlencode({"q": f"{artist} {title}", "limit": 1})
    found = get_json(f"https://api.deezer.com/search?{query}").get("data", [])
    lyrics_hit = None
    if found:
        song["album"] = found[0]["album"]["title"]
        with urllib.request.urlopen(found[0]["album"]["cover_small"], timeout=10) as reply:
            song["cover"] = Image.open(io.BytesIO(reply.read())).convert("RGB").resize((COVER, COVER), Image.LANCZOS)
    query = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
    for match in get_json(f"https://lrclib.net/api/search?{query}"):
        if match.get("syncedLyrics"):
            song["lyrics"] = parse_lrc(match["syncedLyrics"])
            lyrics_hit = match
            break
    song["duration"] = song_duration(found[0] if found else None, lyrics_hit)
    return song


def is_hebrew(text):
    return any("֐" <= c <= "׿" for c in text)


def wrap(text, width, font):
    """Splits text into rows that fit width pixels, breaking between words."""
    rows = []
    for word in text.split():
        if rows and font.textlength(rows[-1] + " " + word) <= width:
            rows[-1] += " " + word
            continue
        while font.textlength(word) > width:  # a word longer than the row is split between letters
            cut = max(n for n in range(1, len(word) + 1) if n == 1 or font.textlength(word[:n]) <= width)
            rows.append(word[:cut])
            word = word[cut:]
        rows.append(word)
    return rows


def fit(text, width, font, max_rows):
    """Whole words only, at most max_rows rows. What does not fit is cut and ends with '..'."""
    def cut(row):
        while row and font.textlength(row + "..") > width:
            row = row[:-1]
        return row.rstrip() + ".."

    if max_rows < 1:
        return []
    rows = []
    for word in text.split():
        if rows and font.textlength(rows[-1] + " " + word) <= width:
            rows[-1] += " " + word
        elif len(rows) == max_rows:  # no room for another row
            rows[-1] = cut(rows[-1])
            return rows
        else:
            rows.append(word if font.textlength(word) <= width else cut(word))
    return rows


def draw_rows(image, rows, top, step, font, color):
    """Draws rows under each other; Hebrew rows hug the right edge."""
    for i, row in enumerate(rows):
        hebrew = is_hebrew(row)
        row = get_display(row)  # puts Hebrew letters in right-to-left order
        x = image.width - font.textlength(row) if hebrew else 0
        font.draw(image, (x, top + i * step), row, color)


def ease(t):
    """0..1 -> 0..1, starting and ending slowly, so movement looks smooth."""
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def slide(old, new, progress):
    """Image moving up out of the frame while the next one moves in from below."""
    frame = Image.new("RGB", new.size)
    k = round(ease(progress) * new.height)
    if old is not None:
        frame.paste(old, (0, -k))
    frame.paste(new, (0, new.height - k))
    return frame


def info_panel(song):
    """Left panel: big cover; next to it the title (white) and artist (blue) in small letters. Nothing moves."""
    panel = Image.new("RGB", (64, HEIGHT))
    if song["cover"]:
        panel.paste(song["cover"], (0, (HEIGHT - COVER) // 2))
    panel.paste(title_and_artist(song, TEXT_WIDTH, HEIGHT), (TEXT_LEFT, 0))
    return panel


TITLE_COLOR, ARTIST_COLOR = (255, 255, 255), (120, 180, 255)


def title_and_artist(song, width, height, with_title=True, with_artist=True, title_color=TITLE_COLOR, artist_color=ARTIST_COLOR, font=INFO_FONT):
    """Title (white) over artist (blue), small letters, vertically centred, whole words only."""
    text = Image.new("RGB", (width, height))
    rows = max(height // font.height, 1)
    artist_rows = min(2, rows - 1) if with_title else rows  # short names: up to 2 rows, the title keeps at least 1
    artist = fit(song["artist"], width, font, artist_rows) if with_artist else []
    title = fit(song["title"], width, font, rows - len(artist)) if with_title else []
    top = (height - (len(title) + len(artist)) * font.height) // 2
    draw_rows(text, title, top, font.height, font, title_color)
    draw_rows(text, artist, top + len(title) * font.height, font.height, font, artist_color)
    return text


LYRIC_COLOR = (255, 210, 80)


FILL_PER_CHAR = 0.15  # sung lyrics: the fill takes at most this long a letter (a line before a long pause stays lively)


def sung_share(words, into_line, line_length, per_char=FILL_PER_CHAR):
    """How much of the line is sung, 0-1. Only line start times are known (no word times): the fill is spread
    over the line, done just before the next one."""
    if not words:
        return 1.0
    fill = min(line_length * 0.95, max(len(words), 10) * per_char)  # a short line: as long as 10 letters
    return min(max(into_line / fill, 0.0), 1.0)


def lyric_view(words, into_line, line_length, width=64, height=HEIGHT, color=LYRIC_COLOR, sung_color=None, font=LYRIC_FONT, per_char=FILL_PER_CHAR):
    """The lyrics box for one line; a line longer than the box rolls up smoothly while it is sung.
    With sung_color, the sung part of the line is drawn in it, pixel column by column (Hebrew from the right),
    at most per_char seconds a letter."""
    step = font.height + 1  # distance between lyric rows
    rows = wrap(words or "", width - 1, font)
    tape = Image.new("RGB", (width, max(len(rows) * step, height)))
    draw_rows(tape, rows, 0, step, font, color)
    if sung_color is not None:
        lit = Image.new("RGB", tape.size)
        draw_rows(lit, rows, 0, step, font, sung_color)
        mask = Image.new("L", tape.size)
        lengths = [font.textlength(get_display(row)) for row in rows]
        left = sung_share(words, into_line, line_length, per_char) * sum(lengths)  # pixels of text still to light, row by row
        for i, (row, length) in enumerate(zip(rows, lengths)):
            part = min(max(left, 0), length)
            x0 = width - part if is_hebrew(row) else 0
            mask.paste(255, (int(x0), i * step, int(x0 + part) if not is_hebrew(row) else width, (i + 1) * step))
            left -= length
        tape.paste(lit, mask=mask)
    extra = max(len(rows) * step - (height + 1), 0)  # pixels hidden below the box
    scroll = round(extra * ease((into_line / line_length - 0.15) / 0.65))  # done by 80% of the line
    return tape.crop((0, scroll, width, scroll + height))


def lyrics_panel(song, seconds, width=64, height=HEIGHT, color=LYRIC_COLOR, sung_color=None, font=LYRIC_FONT, per_char=FILL_PER_CHAR):
    """The line being sung; a new line slides up and pushes the old one out."""
    words, into_line, line_length, previous, previous_length = line_at(song["lyrics"], seconds)
    view = lyric_view(words, into_line, line_length, width, height, color, sung_color, font, per_char)
    if into_line < SLIDE_SECONDS and previous is not None:
        old = lyric_view(previous, previous_length, previous_length, width, height, color, sung_color, font, per_char)
        view = slide(old, view, into_line / SLIDE_SECONDS)
    return view


def render(song, seconds):
    """The full 128x32 picture: left panel = cover, song title and artist; right panel = lyrics."""
    picture = Image.new("RGB", (WIDTH, HEIGHT))
    picture.paste(info_panel(song), (0, 0))
    picture.paste(lyrics_panel(song, seconds), (64, 0))
    return picture


def led_preview(picture, scale=8):
    """Draws each pixel as a round LED, so the preview looks like the panel."""
    big = Image.new("RGB", (picture.width * scale, picture.height * scale))
    draw = ImageDraw.Draw(big)
    for y in range(picture.height):
        for x in range(picture.width):
            color = picture.getpixel((x, y))
            if color != (0, 0, 0):
                draw.ellipse((x * scale + 1, y * scale + 1, x * scale + scale - 2, y * scale + scale - 2), fill=color)
    return big


_boards = {}


def send_frame(picture, address):
    """Sends one picture to the board (protocol in board.py)."""
    if address not in _boards:
        _boards[address] = Board(address)
    _boards[address].send_frame(picture)


def self_check():
    # sung lyrics fill: spread over the line, but never slower than FILL_PER_CHAR seconds a letter
    line = "abc" * 10  # 30 letters, line lasts 10 s: filled in 30 * 0.15 = 4.5 s
    assert sung_share(line, 0, 10) == 0 and abs(sung_share(line, 2.25, 10) - 0.5) < 1e-9 and sung_share(line, 5, 10) == 1
    assert abs(sung_share(line, 1, 2) - 1 / 1.9) < 1e-9  # a short line: done just before the next one
    assert sung_share("", 0, 3) == 1
    assert sung_share(line, 2.25, 10, per_char=0.075) == 1 and abs(sung_share(line, 2.25, 10, per_char=0.3) - 0.25) < 1e-9  # the speed slider
    assert sung_share("ab", 0.75, 10, per_char=0.15) == 0.5  # a short line takes as long as 10 letters, at any speed
    red, green = (255, 0, 0), (0, 255, 0)

    def where(img, rgb):
        return [x for x in range(img.width) for y in range(img.height) if img.getpixel((x, y)) == rgb]
    half = lyric_view("HHHH", 0.3, 10, color=red, sung_color=green)  # 4 letters = 0.6 s to fill: half way
    assert where(half, green) and where(half, red) and max(where(half, green)) < min(where(half, red))  # left to right
    hebrew = lyric_view("שששש", 0.3, 10, color=red, sung_color=green)
    assert min(where(hebrew, green)) > max(where(hebrew, red))  # Hebrew fills from the right
    done = lyric_view("HHHH", 10, 10, color=red, sung_color=green)
    assert where(done, green) and not where(done, red)  # a finished line (and the one sliding out) is all lit
    assert not where(lyric_view("HHHH", 0.3, 10, color=red), green)  # without a sung colour: as before
    assert song_duration({"duration": 200}, None) == 200 and song_duration({}, {"duration": 181.5}) == 181.5
    assert song_duration(None, None) is None and song_duration({"duration": 0}, None) is None
    assert to_rgb565(Image.new("RGB", (1, 1), (255, 0, 0))) == b"\x00\xf8"
    lyrics = parse_lrc("[00:01.00] one\n[00:03.50] two\nnot a lyric line\n[01:00.00] three")
    assert lyrics == [(1.0, "one"), (3.5, "two"), (60.0, "three")], lyrics
    assert line_at(lyrics, 0.5) == ("", 0.5, 1.0, None, 1.0), line_at(lyrics, 0.5)
    assert line_at(lyrics, 4.0) == ("two", 0.5, 56.5, "one", 2.5), line_at(lyrics, 4.0)
    assert line_at(lyrics, 99)[0] == "three" and line_at(lyrics, 1.2)[3] is None
    assert ease(0) == 0 and ease(1) == 1 and ease(0.5) == 0.5
    half = slide(Image.new("RGB", (4, 32), (255, 0, 0)), Image.new("RGB", (4, 32), (0, 0, 255)), 0.5)
    assert half.getpixel((0, 0)) == (255, 0, 0) and half.getpixel((0, 31)) == (0, 0, 255)
    assert render({"artist": "א", "title": "Test", "album": "", "cover": None, "lyrics": lyrics}, 2).size == (WIDTH, HEIGHT)
    assert wrap("aa bb cc", 1000, INFO_FONT) == ["aa bb cc"] and wrap("aa bb", INFO_FONT.textlength("aa"), INFO_FONT) == ["aa", "bb"]
    cut = fit("one two three four five six", 30, INFO_FONT, 2)
    assert len(cut) == 2 and cut[-1].endswith("..") and INFO_FONT.textlength(cut[-1]) <= 30, cut
    assert all(INFO_FONT.textlength(r) <= 30 for r in wrap("Bohemian Rhapsody", 30, INFO_FONT))
    rows = fit("Bohemian Rhapsody of the night", 30, INFO_FONT, 2)
    assert len(rows) == 2 and rows[-1].endswith("..") and all(INFO_FONT.textlength(r) <= 30 for r in rows), rows
    assert fit("The Fate of Ophelia", 30, INFO_FONT, 3) == ["The", "Fate", "of.."], fit("The Fate of Ophelia", 30, INFO_FONT, 3)


if __name__ == "__main__":
    self_check()
    args = argparse.ArgumentParser()
    args.add_argument("artist")
    args.add_argument("title")
    args.add_argument("start", nargs="?", type=float, default=30, help="second of the song to start from")
    args.add_argument("--send", metavar="ADDRESS", help="ESP32 address, e.g. ledmatrix.local")
    args = args.parse_args()
    song = fetch_song(args.artist, args.title)
    print(f"cover: {'yes' if song['cover'] else 'no'}, synced lyric lines: {len(song['lyrics'])}")
    if args.send:
        address = socket.gethostbyname(args.send)  # look the name up once, not 10 times a second
        print(f"sending to {address}, Ctrl+C to stop")
        began = time.monotonic()
        frame = 0
        song_ends = (song["lyrics"][-1][0] if song["lyrics"] else 240) + 10  # last lyric line + 10 s
        while args.start + time.monotonic() - began < song_ends:  # then stop, and the panels go back to the clock
            send_frame(render(song, args.start + time.monotonic() - began), address)
            frame += 1
            time.sleep(max(began + frame / FPS - time.monotonic(), 0))  # steady pace, even if a frame was slow
    start = args.start
    led_preview(render(song, start)).save(HERE / "preview.png")
    frames = [led_preview(render(song, start + i / 20), scale=4) for i in range(200)]
    frames[0].save(HERE / "preview.gif", save_all=True, append_images=frames[1:], duration=50, loop=0)
    print("saved preview.png and preview.gif")
