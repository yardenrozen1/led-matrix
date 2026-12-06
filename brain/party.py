"""Party effects on a mode's whole finished frame (mode["party"]): flash on the beat, colour cycle, pulse.
Flashes are made in the pixels only (never by raising the board's brightness), and follow the gated beats
(beat.FLASH_GAP: at most 3 a second). A mode without "party" is untouched."""
import dataclasses
import math

from PIL import Image, ImageEnhance, ImageStat

CYCLES = ("off", "slow", "beat")
DEFAULTS = {"flash": 40, "pulse": 0, "color_cycle": "off", "text_beat": False}


def options(mode):
    """The mode's party settings with their defaults, None for a mode without party effects."""
    return {**DEFAULTS, **mode["party"]} if mode.get("party") else None


def gated(mode, music):
    """The music the widgets see: with flash at 0 (the Board screen's off switch) no beat bursts at all."""
    p = options(mode)
    if p and p["flash"] == 0:
        return dataclasses.replace(music, flash_at=0.0, flashes=0)
    return music


def apply(frame, mode, music, now):
    p = options(mode)
    if not p:
        return frame
    if p["color_cycle"] != "off":
        turn = (now / 60) % 1 if p["color_cycle"] == "slow" else (music.flashes * 0.13) % 1  # a minute a turn / a step a beat
        if turn:
            h, s, v = frame.convert("HSV").split()
            h = h.point(lambda x: (x + round(turn * 256)) % 256)
            frame = Image.merge("HSV", (h, s, v)).convert("RGB")
    if p["pulse"] and music.bpm and music.bpm <= 180:  # a known tempo, at most 3 breaths a second; else still
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * music.phase(now))  # smooth: 0 at both ends of a beat, no jump
        frame = ImageEnhance.Brightness(frame).enhance(1 - p["pulse"] / 100 * 0.6 * breath)
    since = now - music.flash_at if music.flash_at else 99.0
    burst = max(0.0, 1 - since / 0.3)
    if p["flash"] and burst:
        frame = ImageEnhance.Brightness(frame).enhance(1 + p["flash"] / 100 * burst * 1.5)
    return frame


def self_check():
    import beat
    from PIL import ImageDraw
    frame = Image.new("RGB", (64, 32), (0, 0, 0))
    ImageDraw.Draw(frame).rectangle((5, 5, 40, 20), fill=(120, 40, 160))
    music = beat.Music(0.8, (0.5,) * 8, 100.0, 100.0, 120.0, 7)
    mean = lambda img: sum(ImageStat.Stat(img).mean)
    party = {"party": {"flash": 40}}
    assert apply(frame, {}, music, 100.05) is frame                          # no party: untouched
    assert mean(apply(frame, party, music, 100.05)) > mean(frame) * 1.2       # just after a gated beat: a burst
    assert abs(mean(apply(frame, party, music, 100.35)) - mean(frame)) < 0.01  # 0.3 s later: gone
    assert apply(frame, {"party": {"flash": 0}}, music, 100.05).tobytes() == frame.tobytes()
    off = gated({"party": {"flash": 0}}, music)
    assert off.flash_at == 0 and off.flashes == 0 and gated(party, music) is music
    slow = {"party": {"flash": 0, "color_cycle": "slow"}}
    assert apply(frame, slow, music, 60000.0).tobytes() != apply(frame, slow, music, 60030.0).tobytes()  # turns over time
    on_beat = {"party": {"flash": 0, "color_cycle": "beat"}}
    assert apply(frame, on_beat, music, 1.0).tobytes() == apply(frame, on_beat, music, 50.0).tobytes()  # only on beats
    assert apply(frame, on_beat, music, 1.0).tobytes() != apply(frame, on_beat, dataclasses.replace(music, flashes=8), 1.0).tobytes()
    assert apply(frame, {"party": {"flash": 0, "pulse": 0}}, music, 100.2).tobytes() == frame.tobytes()
    assert mean(apply(frame, {"party": {"flash": 0, "pulse": 100}}, music, 100.4)) < mean(frame)  # late in the beat: dimmer
    # breathing: smooth (no jump when a beat starts over), never faster than 3 a second, off without a known tempo
    breathe = {"party": {"flash": 0, "pulse": 100}}
    late, early = apply(frame, breathe, music, 100.0 + 0.4999), apply(frame, breathe, dataclasses.replace(music, beat_at=100.5), 100.5)
    assert abs(mean(late) - mean(early)) < 2, (mean(late), mean(early))  # end of one beat = start of the next
    assert apply(frame, breathe, dataclasses.replace(music, bpm=None), 100.25).tobytes() == frame.tobytes()
    assert apply(frame, breathe, dataclasses.replace(music, bpm=200.0), 100.15).tobytes() == frame.tobytes()  # > 180 bpm: still
