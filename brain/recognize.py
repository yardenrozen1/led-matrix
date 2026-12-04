"""Listens to the microphone and asks Shazam which song is playing.

Run:  .venv\\Scripts\\python recognize.py
  records 6 seconds, prints the song, artist and where in the song we are.
"""
import array
import asyncio
import collections
import io
import time
import wave

import sounddevice
from aiohttp_retry import ExponentialRetry
from shazamio import Shazam
from shazamio.client import HTTPClient

RATE = 16000     # samples per second; plenty for a fingerprint
SECONDS = 12     # how much the microphone test records: the clip length Shazam's own apps send


def record():
    """Records from the default microphone. Returns (wav bytes, when recording started, loudness 0-100)."""
    with sounddevice.RawInputStream(samplerate=RATE, channels=1, dtype="int16") as mic:
        started = time.time()
        samples = bytes(mic.read(RATE * SECONDS)[0])
    return to_wav(samples), started, loudness(samples)


def to_wav(samples):
    """Wraps raw 16-bit mono samples in a WAV file, the format Shazam's fingerprint code reads."""
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples)
    return out.getvalue()


def loudness(samples):
    """0 = silence, 100 = as loud as the microphone goes; shows whether the mic hears anything."""
    values = array.array("h", samples)
    return round(100 * max((abs(v) for v in values), default=0) / 32768)


class ShazamBusy(Exception):
    """Shazam refused the question (too many questions): not the same as "no song"."""


def parse_reply(reply, started):
    """(artist, title, seconds into the song right now), None if Shazam doesn't know it; ShazamBusy if it refused."""
    if "matches" not in reply:
        raise ShazamBusy(str(reply)[:100])
    track, matches = reply.get("track"), reply["matches"]
    if not track or not matches:
        return None
    # offset = where in the song the clip began; add the time that passed since then
    return track["subtitle"], track["title"], matches[0]["offset"] + time.time() - started


async def identify(wav, started):
    """One question to Shazam, no retries: shazamio's own client retries a refusal (429) up to 20 times,
    and those extra questions kept Shazam refusing."""
    async with HTTPClient(retry_options=ExponentialRetry(attempts=1)) as http, Shazam(http_client=http) as shazam:
        reply = await shazam.recognize(wav)
    return parse_reply(reply, started)


CHUNK = RATE // 2  # samples per chunk: half a second


class Microphone:
    """Records all the time and keeps the last `keep` seconds, so a clip can be asked about at any moment
    without waiting for a fresh recording."""

    def __init__(self, keep=15, stream=True):
        self.chunks = collections.deque(maxlen=keep * 2)  # (time.time() when the chunk ended, bytes)
        self.stream = None
        if stream:
            self.start()

    def start(self):
        if self.stream:
            self.stream.close()
        self.stream = sounddevice.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK, callback=self.on_audio)
        self.stream.start()

    def on_audio(self, data, frames, time_info, status):
        self.chunks.append((time.time(), bytes(data)))

    def stalled(self):
        """True if no sound arrived for 3 s (the device failed or was unplugged)."""
        return not self.chunks or time.time() - self.chunks[-1][0] > 3

    def last(self, seconds):
        """(wav, time.time() when the clip began) of the newest `seconds`, or None if not recorded yet."""
        need = int(seconds * 2)
        chunks = list(self.chunks)[-need:]
        if len(chunks) < need:
            return None
        return to_wav(b"".join(c for _, c in chunks)), chunks[-1][0] - seconds

    def levels(self, seconds):
        """Average loudness (0-100) of each half second, oldest first."""
        out = []
        for _, chunk in list(self.chunks)[-int(seconds * 2):]:
            values = array.array("h", chunk)
            out.append((sum(v * v for v in values) / len(values)) ** 0.5 / 327.68 if values else 0.0)
        return out


def self_check():
    wav = to_wav(array.array("h", [0, 16384, -32768]).tobytes())
    with wave.open(io.BytesIO(wav)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (RATE, 1, 3)
    assert loudness(array.array("h", [0, -16384]).tobytes()) == 50
    # Shazam's reply: a song, "no match" (an empty list), or a refusal (no list at all) that must not count as silence
    song = {"track": {"subtitle": "A", "title": "T"}, "matches": [{"offset": 10.0}]}
    artist, title, position = parse_reply(song, time.time() - 5)
    assert (artist, title) == ("A", "T") and abs(position - 15) < 0.5
    assert parse_reply({"matches": [], "tagid": "x", "retryms": 7000}, time.time()) is None
    try:
        parse_reply({"error": "too many requests"}, time.time())
        raise AssertionError("a refusal must raise ShazamBusy")
    except ShazamBusy:
        pass
    # the always-on microphone, fed by hand: half-second chunks, newest last
    mic = Microphone(stream=False)
    assert mic.last(5) is None  # not enough sound yet
    quiet, loud = bytes(RATE), array.array("h", [3277, -3277] * (RATE // 4)).tobytes()  # 0.5 s each
    for i in range(12):
        mic.on_audio(quiet if i < 6 else loud, RATE // 2, None, None)
    wav, started = mic.last(5)
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getnframes() == RATE * 5
    assert abs((time.time() - started) - 5) < 0.6  # the clip began about 5 s ago
    levels = mic.levels(3)
    assert len(levels) == 6 and all(9 < l < 11 for l in levels)  # 10% of full scale
    assert mic.levels(6)[0] == 0


if __name__ == "__main__":
    self_check()
    print(f"recording {SECONDS} seconds...")
    wav, started, level = record()
    print(f"microphone loudness: {level}/100")
    found = asyncio.run(identify(wav, started))
    if found:
        artist, title, position = found
        print(f"found: {title} - {artist}, now at second {position:.1f} of the song")
    else:
        print("not recognized")
