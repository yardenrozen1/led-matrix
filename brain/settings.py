"""The brain's settings: panels, city and modes with their widgets, kept in settings.json.

Saved atomically; the version before each save is kept as settings.prev.json (the site's "undo").
"""
import copy
import json
import os
import re
import shutil
from pathlib import Path

PATH = Path(__file__).parent / "settings.json"
WIDGET_TYPES = ("clock", "date", "weather", "stock", "cover", "title", "artist", "lyrics", "lights", "text")
PANEL_SIZES = (16, 32, 64, 128)


def widget(id, type, x, y, w, h, **options):
    return {"id": id, "type": type, "x": x, "y": y, "w": w, "h": h, "options": options}


# Reproduces what the panels show today: the board's clock, and the music screen of now_playing.render
DEFAULTS = {
    "version": 1,
    "panels": {"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1},
    "city": {"name": "", "lat": 0.0, "lon": 0.0},  # no city until one is picked on the site
    "timezone": {"name": "UTC", "posix": "UTC0"},   # posix: what the board's own clock uses
    "pin_hash": None,                                # set on the site to require a PIN for changes
    "recognition": "shazam_audd",  # who recognises songs: see RECOGNITION
    "after_music": "previous",  # when a song that interrupted a manual mode ends: "previous" (that mode) or "auto"
    "modes": [
        {"id": "normal", "name": "Normal", "kind": "normal", "brightness": 60, "music_interrupts": True, "widgets": [
            widget("clock", "clock", 0, 0, 128, 18),
            widget("date", "date", 0, 20, 128, 12),
        ]},
        {"id": "music", "name": "Music", "kind": "music", "brightness": 60, "music_interrupts": True, "widgets": [
            widget("cover", "cover", 0, 0, 32, 32),
            widget("title", "title", 34, 0, 30, 32, with_artist=True),  # title + artist stacked, like info_panel
            widget("lyrics", "lyrics", 64, 0, 64, 32),
        ]},
    ],
}
AFTER_MUSIC = ("previous", "auto")
RECOGNITION = ("shazam_audd", "shazam", "audd")  # AudD when Shazam is busy / Shazam only / AudD only
ISRAEL_TZ = {"name": "Asia/Jerusalem", "posix": "IST-2IDT,M3.4.4/26,M10.5.0"}  # what files from before this field had


def board_size(s):
    p = s["panels"]
    return p["panel_w"] * p["cols"], p["panel_h"] * p["rows"]


def has_city(s):
    return bool(s["city"].get("name"))


def normalize(s):
    """A copy with fields added after a settings file was written filled with their defaults."""
    s = copy.deepcopy(s)
    if isinstance(s, dict):
        s.setdefault("after_music", DEFAULTS["after_music"])
        s.setdefault("recognition", DEFAULTS["recognition"])
        s.setdefault("timezone", dict(ISRAEL_TZ))
        s.setdefault("pin_hash", None)
        for m in s.get("modes", []) if isinstance(s.get("modes"), list) else []:
            if isinstance(m, dict):
                m.setdefault("music_interrupts", True)
    return s


HEX = re.compile(r"#[0-9a-fA-F]{6}")


def lights_ok(o):
    """The party lights widget's options (see lights.py); every one has a default."""
    import lights
    number = lambda key, low, high, default: isinstance(o.get(key, default), (int, float)) and low <= o.get(key, default) <= high
    return (o.get("style", "spectrum") in lights.STYLES and o.get("colors", "cover") in lights.COLORS
            and number("speed", 25, 200, 100) and number("strength", 0, 100, 70) and isinstance(o.get("mirror", False), bool)
            and (o.get("colors") != "custom" or all(isinstance(o.get(k), str) and HEX.fullmatch(o[k]) for k in ("from", "to"))))


def text_ok(o):
    """Options every text widget may have: the font choice (unknown names fall back to the pixel fonts), the free
    text (short: it is drawn 30 times a second) and the sung-lyrics speed."""
    return (isinstance(o.get("font", ""), str) and len(o.get("font", "")) <= 40
            and isinstance(o.get("text", ""), str) and len(o.get("text", "")) <= 200
            and isinstance(o.get("fill_speed", 50), (int, float)) and 0 <= o.get("fill_speed", 50) <= 100)


def party_ok(p):
    """A mode's party effects (see party.py); every one has a default."""
    import party
    if not isinstance(p, dict):
        return False
    number = lambda key: isinstance(p.get(key, 0), (int, float)) and 0 <= p.get(key, 0) <= 100
    return (number("flash") and number("pulse") and p.get("color_cycle", "off") in party.CYCLES
            and isinstance(p.get("text_beat", False), bool))


def validate(s):
    """Problems as codes the site translates ({"code": ..., plus details}); empty list = the settings are fine."""
    errors = []
    try:
        p = s["panels"]
        if p["panel_w"] not in PANEL_SIZES or p["panel_h"] not in PANEL_SIZES:
            errors.append({"code": "panel_size"})
        if not 1 <= p["cols"] * p["rows"] <= 16 or p["cols"] < 1 or p["rows"] < 1:
            errors.append({"code": "panel_count"})
        width, height = board_size(s)
        lat, lon = s["city"]["lat"], s["city"]["lon"]
        if not all(isinstance(v, (int, float)) for v in (lat, lon)) or not (-90 < lat < 90 and -180 < lon < 180):
            errors.append({"code": "bad_city"})
        if s["after_music"] not in AFTER_MUSIC:
            errors.append({"code": "bad_after_music"})
        if s["recognition"] not in RECOGNITION:
            errors.append({"code": "bad_recognition"})
        posix = s["timezone"]["posix"]
        if not isinstance(posix, str) or not posix or len(posix) > 47 or not (posix.isascii() and posix.isprintable()):
            errors.append({"code": "bad_timezone"})
        if s["pin_hash"] is not None and not isinstance(s["pin_hash"], str):
            errors.append({"code": "bad_pin_hash"})
        kinds = [m["kind"] for m in s["modes"]]
        if kinds.count("normal") != 1 or kinds.count("music") != 1:
            errors.append({"code": "need_normal_and_music"})
        ids = [m["id"] for m in s["modes"]]
        if len(set(ids)) != len(ids):
            errors.append({"code": "duplicate_mode"})
        for m in s["modes"]:
            name = m.get("name") or m["id"]
            if m["kind"] not in ("normal", "music", "scheduled", "extra"):
                errors.append({"code": "unknown_kind", "mode": name})
            if not 0 <= m["brightness"] <= 255:
                errors.append({"code": "brightness_range", "mode": name})
            if not isinstance(m["music_interrupts"], bool):
                errors.append({"code": "bad_music_interrupts", "mode": name})
            if m["kind"] == "scheduled":
                if not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", m.get(k, "")) for k in ("start", "end")):
                    errors.append({"code": "bad_time", "mode": name})
                if not m.get("days") or not all(d in range(7) for d in m["days"]):
                    errors.append({"code": "no_days", "mode": name})
            if "party" in m and not party_ok(m["party"]):
                errors.append({"code": "bad_party", "mode": name})
            widget_ids = [w["id"] for w in m["widgets"]]
            if len(set(widget_ids)) != len(widget_ids):
                errors.append({"code": "duplicate_widget", "mode": name})
            for w in m["widgets"]:
                if not isinstance(w.get("options"), dict):
                    errors.append({"code": "widget_no_options", "mode": name})
                if w["type"] not in WIDGET_TYPES:
                    errors.append({"code": "unknown_widget", "mode": name, "type": w["type"]})
                if w["type"] == "lights" and isinstance(w.get("options"), dict) and not lights_ok(w["options"]):
                    errors.append({"code": "bad_lights", "mode": name})
                if isinstance(w.get("options"), dict) and not text_ok(w["options"]):
                    errors.append({"code": "bad_text", "mode": name})
                if w["w"] < 4 or w["h"] < 4:
                    errors.append({"code": "widget_too_small", "mode": name})
                if w["x"] < 0 or w["y"] < 0 or w["x"] + w["w"] > width or w["y"] + w["h"] > height:
                    errors.append({"code": "widget_out_of_bounds", "mode": name})
    except (KeyError, TypeError) as missing:
        errors.append({"code": "missing", "field": str(missing)})
    return errors


def load(path=PATH):
    """The saved settings (older files get the newer fields' defaults); defaults if missing;
    a broken file is kept as settings.bad.json."""
    path = Path(path)
    if not path.exists():
        return copy.deepcopy(DEFAULTS)
    try:
        s = normalize(json.loads(path.read_text(encoding="utf-8")))
        if not validate(s):
            return s
    except (ValueError, OSError):
        pass
    os.replace(path, path.with_name("settings.bad.json"))
    return copy.deepcopy(DEFAULTS)


def save(s, path=PATH):
    """Writes to a temp file and swaps it in, so a power cut never leaves half a file."""
    path = Path(path)
    if path.exists():
        shutil.copyfile(path, path.with_name("settings.prev.json"))
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temp, path)


def scale(s, new_panels):
    """New settings for other panels: every widget keeps its place, stretched by the same ratio."""
    new = copy.deepcopy(s)
    old_w, old_h = board_size(s)
    new["panels"] = dict(new_panels)
    width, height = board_size(new)
    for m in new["modes"]:
        for w in m["widgets"]:
            w["w"] = min(max(round(w["w"] * width / old_w), 4), width)
            w["h"] = min(max(round(w["h"] * height / old_h), 4), height)
            w["x"] = min(max(round(w["x"] * width / old_w), 0), width - w["w"])
            w["y"] = min(max(round(w["y"] * height / old_h), 0), height - w["h"])
    return new


def self_check():
    import copy
    import tempfile
    from pathlib import Path

    assert validate(DEFAULTS) == []
    assert board_size(DEFAULTS) == (128, 32)
    bad = copy.deepcopy(DEFAULTS)
    bad["modes"][0]["widgets"][0]["x"] = 120  # the 128-wide clock now sticks out
    assert validate(bad)
    big = scale(DEFAULTS, {"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 2})
    assert board_size(big) == (128, 64) and validate(big) == []
    cover = next(w for w in big["modes"][1]["widgets"] if w["type"] == "cover")
    assert (cover["x"], cover["y"], cover["w"], cover["h"]) == (0, 0, 32, 64)
    small = scale(DEFAULTS, {"panel_w": 64, "panel_h": 32, "cols": 1, "rows": 1})
    assert validate(small) == []
    assert board_size(DEFAULTS) == (128, 32)  # scale did not change the original

    no_city = copy.deepcopy(DEFAULTS)
    no_city["city"]["lat"] = None
    assert validate(no_city)
    far = copy.deepcopy(DEFAULTS)
    far["city"]["lon"] = 500
    assert validate(far)
    no_options = copy.deepcopy(DEFAULTS)
    del no_options["modes"][0]["widgets"][0]["options"]
    assert validate(no_options)

    # timezone, city and PIN: new installs get UTC and no city; older files keep Israel time
    assert DEFAULTS["timezone"] == {"name": "UTC", "posix": "UTC0"} and DEFAULTS["pin_hash"] is None
    assert not has_city(DEFAULTS) and DEFAULTS["city"]["name"] == ""
    older = copy.deepcopy(DEFAULTS)
    del older["timezone"]
    del older["pin_hash"]
    assert normalize(older)["timezone"] == ISRAEL_TZ and normalize(older)["pin_hash"] is None
    long_tz = copy.deepcopy(DEFAULTS)
    long_tz["timezone"]["posix"] = "X" * 60
    assert validate(long_tz) == [{"code": "bad_timezone"}]
    long_tz["timezone"]["posix"] = "UTC0" + chr(0)
    assert validate(long_tz) == [{"code": "bad_timezone"}]  # a NUL or control character would cut the string on the board
    with_city = copy.deepcopy(DEFAULTS)
    with_city["city"] = {"name": "London", "lat": 51.5, "lon": -0.13}
    assert has_city(with_city) and validate(with_city) == []
    # new fields, English defaults, errors as codes the site translates
    assert DEFAULTS["after_music"] == "previous" and all(m["music_interrupts"] is True for m in DEFAULTS["modes"])
    assert [m["name"] for m in DEFAULTS["modes"]] == ["Normal", "Music"]
    old = copy.deepcopy(DEFAULTS)
    del old["after_music"]
    del old["modes"][0]["music_interrupts"]
    assert normalize(old)["after_music"] == "previous" and normalize(old)["modes"][0]["music_interrupts"] is True
    assert "after_music" not in old  # normalize returns a copy
    bad = copy.deepcopy(DEFAULTS)
    bad["modes"][0]["widgets"][0]["x"] = 120
    assert {"code": "widget_out_of_bounds", "mode": "Normal"} in validate(bad)
    bad = copy.deepcopy(DEFAULTS)
    bad["after_music"] = "never"
    assert [e["code"] for e in validate(bad)] == ["bad_after_music"]
    # the party lights widget: its options are checked
    def with_lights(**options):
        s = copy.deepcopy(DEFAULTS)
        s["modes"][0]["widgets"].append(widget("l", "lights", 0, 0, 128, 32, **options))
        return [e["code"] for e in validate(s)]
    assert with_lights(style="fire", colors="custom", speed=150, strength=40, mirror=True, **{"from": "#ff0000", "to": "#00ff00"}) == []
    assert with_lights() == []  # everything has a default
    for wrong in ({"text": "x" * 201}, {"text": 5}, {"font": 3}, {"fill_speed": 101}, {"fill_speed": "fast"}):
        with_text = copy.deepcopy(DEFAULTS)
        with_text["modes"][0]["widgets"].append(widget("t", "text", 0, 0, 40, 16, **wrong))
        assert [e["code"] for e in validate(with_text)] == ["bad_text"], wrong
    ok = copy.deepcopy(DEFAULTS)
    ok["modes"][0]["widgets"].append(widget("t", "text", 0, 0, 40, 16, text="שלום", font="arial", color="#ff0000"))
    assert validate(ok) == []
    no_options = copy.deepcopy(DEFAULTS)
    no_options["modes"][0]["widgets"].append({"id": "l", "type": "lights", "x": 0, "y": 0, "w": 8, "h": 8, "options": ["x"]})
    assert "widget_no_options" in [e["code"] for e in validate(no_options)]  # an error, not a crash
    for wrong in ({"style": "disco"}, {"speed": 300}, {"strength": -1}, {"colors": "custom"}, {"colors": "custom", "from": "red", "to": "#00ff00"}):
        assert with_lights(**wrong) == ["bad_lights"], wrong
    # a mode's party effects are checked; a mode without them is fine
    def with_party(party):
        s = copy.deepcopy(DEFAULTS)
        s["modes"][0]["party"] = party
        return [e["code"] for e in validate(s)]
    assert with_party({"flash": 40, "pulse": 20, "color_cycle": "beat", "text_beat": True}) == [] and with_party({}) == []
    for wrong in ({"flash": 120}, {"pulse": -5}, {"color_cycle": "fast"}, {"text_beat": "yes"}, "loud"):
        assert with_party(wrong) == ["bad_party"], wrong
    assert DEFAULTS["recognition"] == "shazam_audd" and normalize(old)["recognition"] == "shazam_audd"
    bad["after_music"], bad["recognition"] = "auto", "x"
    assert [e["code"] for e in validate(bad)] == ["bad_recognition"]
    bad = copy.deepcopy(DEFAULTS)
    bad["modes"][1]["music_interrupts"] = "yes"
    assert validate(bad) == [{"code": "bad_music_interrupts", "mode": "Music"}]

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "settings.json"
        path.write_text(json.dumps(old), encoding="utf-8")  # a file from before these fields existed
        loaded = load(path)
        assert loaded["after_music"] == "previous" and loaded["modes"][0]["music_interrupts"] is True
        assert not (Path(folder) / "settings.bad.json").exists()
        path.unlink()
        assert load(path) == DEFAULTS  # missing file
        save(DEFAULTS, path)
        assert load(path) == DEFAULTS
        second = copy.deepcopy(DEFAULTS)
        second["city"]["name"] = "חיפה"
        save(second, path)
        assert load(path)["city"]["name"] == "חיפה"
        assert load(Path(folder) / "settings.prev.json") == DEFAULTS
        path.write_text("{not json", encoding="utf-8")
        assert load(path) == DEFAULTS and (Path(folder) / "settings.bad.json").exists()
