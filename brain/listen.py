"""Listens to the room all the time and keeps state.playing up to date (used by brain.py)."""
import asyncio
import os
import statistics
import time

from shazamio.exceptions import RateLimited

import now_playing
import recognize

MISSES_TO_STOP = 2  # failed listens in a row while a song shows = it stopped (fallback when the room is not silent)
RESYNC = 1.5        # correct the lyrics' timing only if they are off by more than this many seconds
VERBOSE = bool(os.environ.get("LISTEN_LOG"))  # LISTEN_LOG=1 prints every listen, for finding problems
CLIP = 12           # seconds of sound sent to Shazam: what its own apps send (with 5 s, 4 of 96 clips were recognized)
ASK_IDLE = 7        # seconds between questions while nothing shows; Shazam answers 429 (too many) at 3 s and hints 7 s
ASK_PLAYING = 15    # seconds between questions while a song shows (fewer questions: Shazam limits us); silence asks at once
ASK_TIMEOUT = 10    # a question not answered by then is dropped (shazamio silently retries 429s for minutes)
BUSY_WAIT = 30      # after a refusal wait this long, doubling with each refusal in a row (asking on keeps the limit on)
BUSY_WAIT_MAX = 300
QUIET_LEVEL = 0.2   # loudness (0-100) below this is silence when the song's own loudness is unknown
QUIET_SHARE = 0.5   # while a song shows, silence = under half of how loud the song sounded (measured room/music: 0.43)
QUIET_SECONDS = 3   # this long silent while a song shows: ask Shazam at once whether the song still plays
CONFIRM_GAP = 3     # at most one such check every this many seconds (a quiet part of a song stays quiet a while)
SILENCE_TRUST = 8   # this long silent = the music stopped, even when Shazam is too busy to confirm
BUSY_ERRORS = (TimeoutError, recognize.ShazamBusy, RateLimited)  # Shazam says: too many questions
_songs = {}         # (artist, title) -> fetched song, so a song heard again shows without downloading


def decide(playing, found, misses):
    """What to do after one listen. Returns (action, misses): action is 'new', 'resync', 'stop' or 'keep'."""
    if found is None:
        misses += 1
        return ("stop" if playing and misses >= MISSES_TO_STOP else "keep"), misses
    artist, title, position = found
    if not playing or (playing["song"]["artist"], playing["song"]["title"]) != (artist, title):
        return "new", 0
    drift = abs(time.time() - position - playing["zero"])
    return ("resync" if drift > RESYNC else "keep"), 0


def song_loudness(levels):
    """How loud the song sounds here: the middle value, so a cough or a door does not count."""
    return statistics.median(levels) if levels else None


def should_ask(playing, quiet, now, next_ask, last_ask):
    """(ask Shazam now?, is it to confirm that a song stopped?). A silence while a song shows is checked
    at once instead of trusted: a quiet part of a song looked like the end and sent the panels to the clock."""
    if playing and quiet:
        due = now - last_ask >= CONFIRM_GAP
        return due, due
    if quiet:  # nothing to ask about in a silent room (saves questions to Shazam)
        return False, False
    return now >= next_ask, False


def trust_silence(quiet_since, now):
    """True once the room has been silent SILENCE_TRUST seconds (quiet_since = when 3 s of silence was first seen)."""
    return quiet_since is not None and now - quiet_since + QUIET_SECONDS >= SILENCE_TRUST


def busy_wait(refusals):
    """Seconds to wait after this many refusals in a row."""
    return min(BUSY_WAIT * 2 ** (refusals - 1), BUSY_WAIT_MAX)


def is_quiet(levels, loudness=None):
    """True if the last QUIET_SECONDS were silent: their middle value under half the song's loudness
    (with the phone across the room, music measured 0.3-0.6 and room noise 0.04-0.57, so a fixed line fails)."""
    if len(levels) < QUIET_SECONDS * 2:
        return False
    line = QUIET_LEVEL if loudness is None else max(loudness * QUIET_SHARE, 0.05)
    return statistics.median(levels) < line


def fetch(artist, title):
    if (artist, title) not in _songs:
        try:
            _songs[(artist, title)] = now_playing.fetch_song(artist, title)
        except Exception as error:  # cover/lyrics sites down: show the names anyway, try again next time
            print("could not fetch cover/lyrics:", error)
            return {"artist": artist, "title": title, "album": "", "cover": None, "lyrics": []}
        if len(_songs) > 100:
            _songs.pop(next(iter(_songs)))
    return _songs[(artist, title)]


def listen_forever(state):
    """Runs in the background: the microphone records all the time; the newest seconds go to Shazam
    every few seconds, and silence ends a song at once. Updates state.playing (what the panels show)."""
    mic, misses, next_ask, last_ask, loudness, refusals, quiet_since = None, 0, 0.0, 0.0, None, 0, None
    while True:
        time.sleep(0.25)
        try:
            if mic is None or mic.stalled():
                if mic is not None:
                    print("microphone stopped: opening it again")
                mic = recognize.Microphone()
                time.sleep(CLIP)
                continue
            quiet = is_quiet(mic.levels(QUIET_SECONDS), loudness if state.playing else None)
            quiet_since = (quiet_since or time.time()) if quiet else None
            if state.playing and trust_silence(quiet_since, time.time()):
                print(f"silence for {SILENCE_TRUST} s: music stopped, back to the clock")
                state.playing, misses, loudness = None, 0, None
                continue
            ask, confirming = should_ask(bool(state.playing), quiet, time.time(), next_ask, last_ask)
            clip = mic.last(CLIP) if ask else None
            if clip is None:
                continue
            last_ask = time.time()
            next_ask = last_ask + (ASK_PLAYING if state.playing else ASK_IDLE)
            try:
                found = asyncio.run(asyncio.wait_for(recognize.identify(*clip), ASK_TIMEOUT))
            except BUSY_ERRORS:
                refusals += 1
                print(f"Shazam is busy (too many questions): waiting {busy_wait(refusals)} s")
                next_ask = last_ask = time.time() + busy_wait(refusals)  # also holds back silence checks
                continue
            refusals = 0
            heard_at = time.time()  # the moment found's position (seconds into the song) refers to
        except Exception as error:  # no internet, Shazam busy, mic unplugged: wait and try again
            print("listen failed:", error)
            time.sleep(5)
            continue
        if VERBOSE:
            level = max(mic.levels(CLIP), default=0)
            print(f"listen: loudness {level:.1f}/100, {'found ' + found[1] if found else 'not recognized'}")
        if confirming and not found:
            print("silence and no song: music stopped, back to the clock")
            state.playing, misses, loudness = None, 0, None
            continue
        if found:
            loudness = song_loudness(mic.levels(CLIP))  # learn how loud this song sounds in this room
        elif state.playing:
            next_ask = time.time() + ASK_IDLE  # one miss: check again sooner, it may have stopped
        action, misses = decide(state.playing, found, misses)
        if action == "new":
            artist, title, position = found
            print(f"now playing: {title} - {artist}, second {position:.0f}")
            song = fetch(artist, title)
            print(f"  cover: {'yes' if song['cover'] else 'no'}, synced lyric lines: {len(song['lyrics'])}")
            state.playing = {"song": song, "zero": heard_at - position}  # fetching took time; zero stays right
            next_ask = time.time() + ASK_PLAYING
        elif action == "resync":
            print(f"  timing corrected to second {found[2]:.0f}")
            state.playing = {"song": state.playing["song"], "zero": heard_at - found[2]}
        elif action == "stop":
            print("music stopped, back to the clock")
            state.playing, loudness = None, None


def self_check():
    song = {"artist": "A", "title": "T"}
    now = time.time()
    assert decide(None, None, 0) == ("keep", 1)
    assert decide(None, ("A", "T", 10), 5) == ("new", 0)
    on = {"song": song, "zero": now - 10}
    assert decide(on, ("A", "T", 10.5), 0)[0] == "keep"
    assert decide(on, ("A", "T", 20), 0)[0] == "resync"
    assert decide(on, ("B", "T", 10), 0)[0] == "new"
    assert decide(on, None, MISSES_TO_STOP - 1) == ("stop", MISSES_TO_STOP)
    from shazamio.exceptions import RateLimited
    assert issubclass(RateLimited, BUSY_ERRORS) and issubclass(recognize.ShazamBusy, BUSY_ERRORS)  # wait 30 s, not 5
    assert [busy_wait(n) for n in (1, 2, 3, 4, 5, 9)] == [30, 60, 120, 240, 300, 300]  # longer each refusal
    # when to ask Shazam: (ask now?, is it to confirm a silence?)
    assert should_ask(playing=False, quiet=True, now=100, next_ask=0, last_ask=0) == (False, False)  # silent room
    assert should_ask(playing=False, quiet=False, now=100, next_ask=99, last_ask=92) == (True, False)
    assert should_ask(playing=False, quiet=False, now=100, next_ask=105, last_ask=98) == (False, False)
    assert should_ask(playing=True, quiet=True, now=100, next_ask=105, last_ask=96) == (True, True)  # silence: check now
    assert should_ask(playing=True, quiet=True, now=100, next_ask=105, last_ask=99) == (False, False)  # just asked
    assert should_ask(playing=True, quiet=False, now=100, next_ask=105, last_ask=96) == (False, False)
    # silence long enough is trusted without Shazam (it was busy and the song stayed 30-40 s after it stopped)
    assert not trust_silence(quiet_since=None, now=100)
    assert not trust_silence(quiet_since=97, now=100)  # 3 s of silence measured + 3 s more = 6 s
    assert trust_silence(quiet_since=95, now=100)      # 3 + 5 = 8 s
    from shazamio.api import WINDOW_SECONDS
    assert CLIP == WINDOW_SECONDS  # the clip length Shazam's own apps send (5 s: 4 of 96 clips recognized)
    assert recognize.Microphone(stream=False).chunks.maxlen >= CLIP * 2  # the microphone keeps a whole clip
    assert is_quiet([0.1] * (QUIET_SECONDS * 2))
    assert not is_quiet([0.1] * (QUIET_SECONDS * 2 - 1))  # not 3 seconds of sound yet
    assert not is_quiet([0.3] * 4 + [4.0] * 2)  # music still playing
    # measured 2026-12-02 with the phone across the room: music and room noise are close
    music = [0.29, 0.62, 0.41, 0.34, 0.29, 0.45]
    room = [0.21, 0.57, 0.09, 0.11, 0.26, 0.04]
    loudness = song_loudness(music)
    assert is_quiet(room, loudness) and not is_quiet(music, loudness)
    assert is_quiet([1.0] * 6, song_loudness([4.0] * 10)) and not is_quiet([3.0] * 6, song_loudness([4.0] * 10))
