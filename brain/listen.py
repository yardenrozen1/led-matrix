"""Listens to the room all the time and keeps state.playing up to date (used by brain.py)."""
import asyncio
import os
import statistics
import time

import httpx
from shazamio.exceptions import RateLimited

import beat
import now_playing
import recognize

MISSES_TO_STOP = 2  # failed listens in a row while a song shows = it stopped (fallback when the room is not silent)
RESYNC = 1.5        # correct the lyrics' timing only if they are off by more than this many seconds
VERBOSE = bool(os.environ.get("LISTEN_LOG"))  # LISTEN_LOG=1 prints every listen, for finding problems
CLIP = 12           # seconds of sound sent to Shazam: what its own apps send (with 5 s, 4 of 96 clips were recognized)
ASK_IDLE = 7        # seconds between questions while nothing shows; Shazam answers 429 (too many) at 3 s and hints 7 s
ASK_MIDDLE = 45     # in the middle of a song of known length: asked only to notice a skipped song
ASK_UNKNOWN = 30    # while a song of unknown length shows
END_EARLY = 5       # from this long before a song's expected end, ask every ASK_IDLE for the next song
WAKE_SILENCE = 5    # sound after at least this much silence may be a new song: ask soon
WAKE_DELAY = 5      # ...this many seconds later, so most of the clip is the new song and not the silence
ASK_TIMEOUT = 10    # a question not answered by then is dropped (shazamio silently retries 429s for minutes)
BUSY_WAIT = 30      # after a refusal wait this long, doubling with each refusal in a row (asking on keeps the limit on)
BUSY_WAIT_MAX = 60  # a minute at most: with fewer questions Shazam forgives sooner
QUIET_LEVEL = 0.2   # loudness (0-100) below this is silence when the song's own loudness is unknown
QUIET_SHARE = 0.5   # while a song shows, silence = under half of how loud the song sounded (measured room/music: 0.43)
QUIET_SECONDS = 3   # silence is measured over this many seconds
SILENCE_MIDDLE = 20 # silent this long before a song's expected end = it stopped (a quiet part is shorter)
SILENCE_END = 5     # silent this long after the expected end (or with the length unknown) = it ended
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


def expected_end(playing):
    """time.time() at which the showing song ends, None if its length is unknown."""
    duration = playing and playing["song"].get("duration")
    return playing["zero"] + duration if duration else None


def next_ask_after(playing, now):
    """Seconds until the next question while a song shows: rarely in its middle, often near its end."""
    end = expected_end(playing)
    if end is None:
        return ASK_UNKNOWN
    return min(ASK_MIDDLE, max(end - END_EARLY - now, ASK_IDLE))


def silence_limit(playing, now):
    """Seconds of silence that end the showing song: long in its middle (quiet parts), short once it is over."""
    end = expected_end(playing)
    return SILENCE_MIDDLE if end is not None and now < end - END_EARLY else SILENCE_END


def should_ask(quiet, now, next_ask, busy_until):
    """Ask now? Never in a silent room or while Shazam asked us to wait."""
    return not quiet and now >= busy_until and now >= next_ask


def after_silence(next_ask, quiet_for, now):
    """When to ask once sound returns after `quiet_for` seconds of silence: soon if it was a real silence."""
    return min(next_ask, now + WAKE_DELAY) if quiet_for >= WAKE_SILENCE else next_ask


def trusted_length(song, position):
    """The song, without its length if we are already past it (the length was another version's)."""
    duration = song.get("duration")
    return dict(song, duration=None) if duration and position > duration else song


def trust_silence(quiet_since, now, limit):
    """True once the room has been silent `limit` seconds (quiet_since = when QUIET_SECONDS of silence was first seen)."""
    return quiet_since is not None and now - quiet_since + QUIET_SECONDS >= limit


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


class Backup:
    """Chooses who answers a clip: Shazam (free, limits questions) and/or AudD (few free requests)."""
    REST = 120  # seconds AudD is not asked after it heard no song (a TV, talking): its requests are few

    def __init__(self):
        self.requests, self.rest_until, self.last_error, self.shazam_refused = 0, 0.0, None, False

    def ask(self, clip, mode, has_key, shazam, audd):
        """(artist, title, position) or None; raises one of BUSY_ERRORS when nobody could answer."""
        use_audd = has_key and mode in ("audd", "shazam_audd")
        self.shazam_refused = False
        if use_audd and mode == "audd" and time.time() >= self.rest_until:
            try:
                return self._audd(clip, audd)
            except recognize.AudDFailed:
                pass  # out of requests or a bad key: Shazam answers instead
        try:
            return shazam(clip)
        except BUSY_ERRORS:
            if not use_audd or mode != "shazam_audd" or time.time() < self.rest_until:
                raise
            print("Shazam is busy: asking AudD")
            self.shazam_refused = True
            try:
                return self._audd(clip, audd)
            except recognize.AudDFailed:
                raise recognize.ShazamBusy("and AudD failed")

    def _audd(self, clip, audd):
        self.requests += 1
        try:
            found = audd(clip)
        except (recognize.AudDFailed, httpx.HTTPError, OSError, ValueError, KeyError) as error:  # its error, offline, odd reply
            self.rest_until = time.time() + self.REST  # out of requests or offline: no use asking again right away
            if str(error) != self.last_error:  # said once, not on every question
                print(f"AudD failed: {error!r}")
                self.last_error = str(error)
            raise recognize.AudDFailed(str(error))
        print(f"AudD: {'found ' + found[1] if found else 'no song'} ({self.requests} requests since the brain started)")
        if found is None:
            self.rest_until = time.time() + self.REST
        return found


def fetch(artist, title):
    if (artist, title) not in _songs:
        try:
            _songs[(artist, title)] = now_playing.fetch_song(artist, title)
        except Exception as error:  # cover/lyrics sites down: show the names anyway, try again next time
            print("could not fetch cover/lyrics:", error)
            return {"artist": artist, "title": title, "album": "", "cover": None, "lyrics": [], "duration": None}
        if len(_songs) > 100:
            _songs.pop(next(iter(_songs)))
    return _songs[(artist, title)]


def listen_forever(state):
    """Runs in the background: the microphone records all the time; the newest seconds go to Shazam
    every few seconds, and silence ends a song at once. Updates state.playing (what the panels show)."""
    mic, misses, next_ask, busy_until, loudness, refusals, quiet_since = None, 0, 0.0, 0.0, None, 0, None
    backup = Backup()
    shazam = lambda clip: asyncio.run(asyncio.wait_for(recognize.identify(*clip), ASK_TIMEOUT))
    while True:
        time.sleep(0.25)
        try:
            if mic is None or mic.stalled():
                if mic is not None:
                    print("microphone stopped: opening it again")
                mic = recognize.Microphone(on_block=beat.Tracker(state).feed)  # the party effects hear the beat
                time.sleep(CLIP)
                continue
            now = time.time()
            quiet = is_quiet(mic.levels(QUIET_SECONDS), loudness if state.playing else None)
            if quiet_since is not None and not quiet:  # sound again after a silence: maybe the next song
                next_ask = after_silence(next_ask, now - quiet_since + QUIET_SECONDS, now)
            quiet_since = (quiet_since or now) if quiet else None
            if state.playing and trust_silence(quiet_since, now, silence_limit(state.playing, now)):
                print(f"silence for {silence_limit(state.playing, now):.0f} s: music stopped, back to the clock")
                state.playing, misses, loudness, next_ask = None, 0, None, 0.0
                continue
            if not should_ask(quiet, now, next_ask, busy_until):
                continue
            clip = mic.last(CLIP)
            if clip is None:
                continue
            next_ask = now + (next_ask_after(state.playing, now) if state.playing else ASK_IDLE)
            try:
                key = recognize.audd_key()
                found = backup.ask(clip, state.settings.get("recognition", "shazam_audd"), key is not None, shazam,
                                   lambda c: recognize.identify_audd(*c, key))
            except BUSY_ERRORS:
                refusals += 1
                print(f"Shazam is busy (too many questions): waiting {busy_wait(refusals)} s")
                busy_until = time.time() + busy_wait(refusals)
                continue
            if backup.shazam_refused:  # AudD answered for a busy Shazam: Shazam still gets its rest
                refusals += 1
                busy_until = time.time() + busy_wait(refusals)
            else:
                refusals = 0
            heard_at = time.time()  # the moment found's position (seconds into the song) refers to
        except Exception as error:  # no internet, Shazam busy, mic unplugged: wait and try again
            print("listen failed:", error)
            time.sleep(5)
            continue
        if VERBOSE:
            level = max(mic.levels(CLIP), default=0)
            print(f"listen: loudness {level:.1f}/100, {'found ' + found[1] if found else 'not recognized'}")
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
            state.playing = {"song": trusted_length(song, position), "zero": heard_at - position}  # fetching took time
            next_ask = time.time() + next_ask_after(state.playing, time.time())
        elif action == "resync":
            print(f"  timing corrected to second {found[2]:.0f}")
            state.playing = {"song": trusted_length(state.playing["song"], found[2]), "zero": heard_at - found[2]}
        elif action == "stop":
            print("music stopped, back to the clock")
            state.playing, loudness, next_ask = None, None, 0.0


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
    assert [busy_wait(n) for n in (1, 2, 3, 9)] == [30, 60, 60, 60]  # at most a minute without a song
    # when to ask, by the song's known length (it ends at zero + duration = 1200)
    on = {"song": {"duration": 200}, "zero": 1000}
    unknown = {"song": {"duration": None}, "zero": 1000}
    assert expected_end(on) == 1200 and expected_end(unknown) is None
    assert next_ask_after(on, 1050) == ASK_MIDDLE == 45      # middle of the song: only to catch a skip
    assert next_ask_after(on, 1180) == 15                     # wakes up exactly END_EARLY before the end
    assert next_ask_after(on, 1196) == ASK_IDLE == 7          # the end is near: ask often for the next song
    assert next_ask_after(unknown, 1050) == ASK_UNKNOWN == 30
    assert silence_limit(on, 1050) == SILENCE_MIDDLE == 20    # a quiet part of the song keeps the song
    assert silence_limit(on, 1199) == SILENCE_END == 5        # the song is over: the clock soon
    assert silence_limit(unknown, 1050) == SILENCE_END and silence_limit(None, 1050) == SILENCE_END
    assert not trust_silence(quiet_since=None, now=100, limit=20)
    assert not trust_silence(quiet_since=90, now=100, limit=20)   # 3 s measured + 10 s = 13 s
    assert trust_silence(quiet_since=83, now=100, limit=20)       # 3 + 17 = 20 s
    assert trust_silence(quiet_since=98, now=100, limit=5)
    assert not should_ask(quiet=True, now=100, next_ask=0, busy_until=0)    # nothing to hear
    assert should_ask(quiet=False, now=100, next_ask=99, busy_until=0)
    assert not should_ask(quiet=False, now=100, next_ask=140, busy_until=0)
    assert not should_ask(quiet=False, now=100, next_ask=0, busy_until=130)  # Shazam asked us to wait
    # sound back after a real silence: asked WAKE_DELAY later, so the clip holds the new song, not the silence
    assert after_silence(next_ask=140, quiet_for=8, now=100) == 100 + WAKE_DELAY
    assert after_silence(next_ask=102, quiet_for=8, now=100) == 102       # already sooner: unchanged
    assert after_silence(next_ask=140, quiet_for=3, now=100) == 140       # a short dip in a song: not a new song
    # a song longer than the length we were told (another version): the length is dropped, back to ASK_UNKNOWN
    told = {"artist": "A", "title": "T", "duration": 200}
    assert trusted_length(told, 150) is told and trusted_length(told, 230)["duration"] is None and told["duration"] == 200
    # who answers: settings["recognition"] = "shazam_audd" (AudD when Shazam is busy), "shazam" or "audd"
    def shazam_busy(clip): raise recognize.ShazamBusy("429")
    def shazam_song(clip): return ("A", "T", 1.0)
    def audd_song(clip): return ("B", "U", 2.0)
    def audd_out(clip): raise recognize.AudDFailed("902 limit reached")
    backup = Backup()
    assert backup.ask("clip", "shazam_audd", True, shazam_song, audd_song) == ("A", "T", 1.0)
    assert backup.ask("clip", "shazam_audd", True, shazam_busy, audd_song) == ("B", "U", 2.0)   # busy: AudD at once
    assert backup.shazam_refused  # the loop still waits for Shazam, so AudD answers once per wait, not every time
    assert backup.ask("clip", "shazam_audd", True, shazam_song, audd_song) and not backup.shazam_refused
    for mode, key in (("shazam", True), ("shazam_audd", False), ("audd", False)):  # no backup: the refusal stands
        try:
            Backup().ask("clip", mode, key, shazam_busy, audd_song)
            raise AssertionError((mode, key))
        except recognize.ShazamBusy:
            pass
    assert Backup().ask("clip", "audd", True, shazam_busy, audd_song) == ("B", "U", 2.0)          # AudD only
    assert Backup().ask("clip", "audd", True, shazam_song, audd_out) == ("A", "T", 1.0)            # AudD out: Shazam
    nothing = Backup()
    assert nothing.ask("clip", "shazam_audd", True, shazam_busy, lambda clip: None) is None        # AudD: no song
    asked = []
    try:  # right after AudD heard no song (a TV, talking), it rests: its free requests are few
        nothing.ask("clip", "shazam_audd", True, shazam_busy, lambda clip: asked.append(1))
    except recognize.ShazamBusy:
        pass
    assert asked == [] and nothing.requests == 1
    # AudD only: resting after "no song" asks Shazam instead (a TV would use up the free requests in half an hour)
    assert nothing.ask("clip", "audd", True, shazam_song, lambda clip: asked.append(1)) == ("A", "T", 1.0) and asked == []
    import httpx
    def audd_offline(clip): raise httpx.ConnectError("no internet")
    def audd_broken(clip): raise KeyError("artist")
    for broken in (audd_offline, audd_broken):  # no internet or a strange reply: like busy, and AudD rests
        b = Backup()
        try:
            b.ask("clip", "shazam_audd", True, shazam_busy, broken)
            raise AssertionError(broken)
        except recognize.ShazamBusy:
            pass
        assert b.rest_until > time.time()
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
