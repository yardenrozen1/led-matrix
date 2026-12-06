"""Hears the music's beat from the microphone, for the party effects: loudness, 8 frequency bands and beats,
shared as one snapshot on state.music (replaced whole, so the drawing thread never sees half an update)."""
import array
import math
import statistics
from dataclasses import dataclass

RATE = 16000                  # must match recognize.RATE
BANDS = tuple(60 * 100 ** (i / 7) for i in range(8))  # 60 Hz (kick, bass) ... 6 kHz (cymbals), log spaced
BEAT_GAP = 0.25               # at most 4 detected beats a second
FLASH_GAP = 0.34              # gated beats (flashes, bursts, colour jumps): at most 3 a second, whatever the music
BEAT_RISE = 1.6               # a beat: bass this many times its average of the last second
FLOOR = 300                   # amplitude (of 32768) under which there is no music to follow


@dataclass(frozen=True)
class Music:
    level: float              # 0-1, smoothed loudness
    bands: tuple              # 8 values 0-1, bass first
    beat_at: float            # time.time() of the last beat (0 = none yet)
    flash_at: float           # time.time() of the last gated beat (at most 3 a second)
    bpm: float | None         # tempo from the gaps between beats, None until known
    flashes: int = 0          # how many gated beats so far: effects that step on each beat count with it

    def phase(self, now):
        """0-1 through the current beat: from the tempo when known, else fading over half a second."""
        if not self.beat_at:
            return 1.0
        if self.bpm:
            return ((now - self.beat_at) * self.bpm / 60) % 1
        return min((now - self.beat_at) / 0.5, 1.0)


CALM = Music(0.0, (0.0,) * 8, 0.0, 0.0, None)


def goertzel(values, freq):
    """Amplitude (0-32768) of one frequency in the block."""
    coeff = 2 * math.cos(2 * math.pi * freq / RATE)
    s1 = s2 = 0.0
    for x in values:
        s1, s2 = x + coeff * s1 - s2, s1
    power = s1 * s1 + s2 * s2 - coeff * s1 * s2
    return 2 * math.sqrt(max(power, 0.0)) / len(values)


class Tracker:
    """Fed every microphone block; writes state.music."""

    def __init__(self, state):
        self.state = state
        self.bass_mean = 0.0
        self.peaks = [FLOOR] * 8
        self.peak_level = FLOOR * 3
        self.level = 0.0
        self.beats = []           # times of the last beats, for the tempo
        self.flash_at = 0.0
        self.flashes = 0
        state.music = CALM

    def feed(self, samples, at):
        values = array.array("h", samples)
        if not values:
            return
        amps = [goertzel(values, f) for f in BANDS]
        rms = math.sqrt(sum(v * v for v in values) / len(values))
        self.peak_level = max(rms, self.peak_level * 0.999, FLOOR * 3)  # adapts to how loud the room is
        self.level = max(rms / self.peak_level, self.level * 0.85)          # quick up, smooth down
        self.peaks = [max(a, p * 0.999, FLOOR) for a, p in zip(amps, self.peaks)]
        bands = tuple(min(a / p, 1.0) for a, p in zip(amps, self.peaks))
        bass = amps[0] + amps[1]
        last = self.beats[-1] if self.beats else 0.0
        if bass > FLOOR and bass > BEAT_RISE * self.bass_mean and at - last >= BEAT_GAP - 1e-6:
            self.beats = (self.beats + [at])[-9:]
            if at - self.flash_at >= FLASH_GAP:
                self.flash_at = at
                self.flashes += 1
        self.bass_mean += (bass - self.bass_mean) / 32  # about the last second
        if self.beats and at - self.beats[-1] > 3:  # the music stopped: forget the tempo
            self.beats = []
        gaps = [b - a for a, b in zip(self.beats, self.beats[1:])]
        bpm = 60 / statistics.median(gaps) if len(gaps) >= 3 else None
        self.state.music = Music(self.level, bands, self.beats[-1] if self.beats else self.state.music.beat_at,
                                 self.flash_at, bpm if bpm and 60 <= bpm <= 200 else None, self.flashes)


def self_check():
    import time
    block = RATE // 32

    def tone(freq, amp, n=block):
        return array.array("h", (int(amp * math.sin(2 * math.pi * freq * i / RATE)) for i in range(n))).tobytes()
    silence = bytes(block * 2)

    class Box:
        music = None

    def run(gap_blocks, seconds, start=1000.0):
        box = Box()
        tracker = Tracker(box)
        for i in range(int(seconds * 32)):
            tracker.feed(tone(60, 12000) if i % gap_blocks == 0 else silence, start + i / 32)
        return box, tracker

    # a kick every 0.5 s: a beat each time, 120 bpm
    box, _ = run(16, 3)
    assert box.music.beat_at == 1000 + 80 / 32 and box.music.bpm and abs(box.music.bpm - 120) < 5, box.music
    assert abs(box.music.phase(box.music.beat_at + 0.25) - 0.5) < 0.05
    # a kick every 0.25 s: beats every 0.25 s, but gated beats never closer than FLASH_GAP
    box, tracker = run(8, 3)
    assert box.music.bpm is None  # 240 bpm is outside 60-200: no tempo rather than a wrong one
    flashes = []
    box2 = Box()
    t2 = Tracker(box2)
    for i in range(96):
        t2.feed(tone(60, 12000) if i % 8 == 0 else silence, 2000 + i / 32)
        if not flashes or box2.music.flash_at != flashes[-1]:
            flashes.append(box2.music.flash_at)
    gaps = [b - a for a, b in zip(flashes[1:], flashes[2:])]
    assert gaps and min(gaps) >= FLASH_GAP, gaps
    assert box2.music.flashes == len([f for f in flashes if f])  # counted once per gated beat
    # silence: calm, no new beats
    box, tracker = run(16, 2)
    beat = box.music.beat_at
    for i in range(64):
        tracker.feed(silence, 1010 + i / 32)
    assert box.music.level < 0.05 and box.music.beat_at == beat
    # the bands: bass tone lights band 0 most, a 6 kHz tone band 7
    for freq, band in ((60, 0), (6000, 7)):
        b = Box()
        t = Tracker(b)
        t.feed(tone(freq, 10000), 1.0)
        assert max(range(8), key=lambda k: b.music.bands[k]) == band, (freq, b.music.bands)
    # speed: one second of audio must cost far less than a second (the old laptop also draws 30 frames a second)
    b = Box()
    t = Tracker(b)
    loud = tone(200, 8000)
    began = time.perf_counter()
    for i in range(32):
        t.feed(loud, i / 32)
    spent = time.perf_counter() - began
    assert spent < 0.5, spent
    print(f"  beat: 1 s of audio took {spent * 1000:.0f} ms")
