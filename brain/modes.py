"""Which mode the panels show now: a manual pick, else a scheduled mode, else normal; a song interrupts modes that allow it."""
import copy
from datetime import datetime, timedelta


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_window(mode, now):
    """True if now is inside the mode's hours; a window whose end is not after its start crosses midnight."""
    start, end, t = minutes(mode["start"]), minutes(mode["end"]), now.hour * 60 + now.minute
    if start < end:
        return now.weekday() in mode["days"] and start <= t < end
    if t >= start:  # evening part: the window started today
        return now.weekday() in mode["days"]
    return t < end and (now - timedelta(days=1)).weekday() in mode["days"]  # morning part: started yesterday


def song_key(playing):
    """(artist, title) of the song showing now, None when nothing plays."""
    return (playing["song"]["artist"], playing["song"]["title"]) if playing else None


def active_mode(s, now, song, manual, manual_song):
    """song: song_key of what plays now; manual_song: what played when the manual mode was picked.
    A manual pick wins over the song already playing; a different song interrupts any mode whose
    music_interrupts is on."""
    by_id = {m["id"]: m for m in s["modes"]}
    music = next(m for m in s["modes"] if m["kind"] == "music")
    if manual in by_id:
        chosen = by_id[manual]
        return music if song and song != manual_song and chosen.get("music_interrupts", True) else chosen
    base = next((m for m in s["modes"] if m["kind"] == "scheduled" and in_window(m, now)), None)
    base = base or next(m for m in s["modes"] if m["kind"] == "normal")
    return music if song and base.get("music_interrupts", True) else base


def next_manual(after_music, manual, was_interrupting, interrupting, song):
    """The manual mode after this frame: with after_music "auto", a manual mode that a song interrupted
    ends with that song; otherwise it stays."""
    if after_music == "auto" and was_interrupting and not interrupting and song is None:
        return None
    return manual


def self_check():
    import settings

    s = copy.deepcopy(settings.DEFAULTS)
    s["modes"].append({"id": "night", "name": "Night", "kind": "scheduled", "days": [0, 1, 2, 3, 4, 5, 6],
                       "start": "23:00", "end": "07:00", "brightness": 10, "music_interrupts": True, "widgets": []})
    at = lambda h, m=0: datetime(2026, 12, 2, h, m)
    A, B = ("X", "a"), ("Y", "b")
    assert active_mode(s, at(2), None, None, None)["id"] == "night"
    assert active_mode(s, at(23), None, None, None)["id"] == "night"
    assert active_mode(s, at(7), None, None, None)["id"] == "normal"
    assert active_mode(s, at(12), None, None, None)["id"] == "normal"
    assert active_mode(s, at(12), None, "deleted-id", None)["id"] == "normal"
    assert active_mode(s, at(2), A, None, None)["id"] == "music"        # a song interrupts the schedule by default
    assert active_mode(s, at(12), A, "normal", A)["id"] == "normal"     # picked while A played: A does not interrupt
    assert active_mode(s, at(12), B, "normal", A)["id"] == "music"      # a new song does
    assert active_mode(s, at(12), None, "music", None)["id"] == "music"  # Music picked by hand with no song
    quiet = copy.deepcopy(s)
    quiet["modes"][-1]["music_interrupts"] = False
    assert active_mode(quiet, at(2), A, None, None)["id"] == "night"    # switch off: the schedule stays
    quiet["modes"][0]["music_interrupts"] = False
    assert active_mode(quiet, at(12), B, "normal", None)["id"] == "normal"
    assert song_key({"song": {"artist": "X", "title": "a"}, "zero": 0}) == A and song_key(None) is None
    # when the song that interrupted a manual mode ends
    assert next_manual("auto", "night", True, False, None) is None
    assert next_manual("previous", "night", True, False, None) == "night"
    assert next_manual("auto", "night", False, False, None) == "night"  # the song never showed over it
    assert next_manual("auto", "night", True, True, A) == "night"       # still playing
    # days = the day the window starts: Wednesday-only night is still on at 02:00 Thursday, not Wednesday
    s["modes"][-1]["days"] = [2]  # 2026-12-02 is a Wednesday
    assert active_mode(s, datetime(2026, 12, 3, 2), None, None, None)["id"] == "night"
    assert active_mode(s, datetime(2026, 12, 2, 2), None, None, None)["id"] == "normal"
