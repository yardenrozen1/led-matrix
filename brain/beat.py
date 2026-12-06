"""Hears the music's beat from the microphone, for the party effects: loudness, 8 frequency bands and beats,
shared as one snapshot on state.music (replaced whole, so the drawing thread never sees half an update).

How the beat is found (measured on a real song through a laptop microphone, 2026-12-06): the microphone barely
hears bass, so the beat comes from sudden rises in overall loudness (onsets). The tempo is the repetition of those
onsets over the last 8 s (autocorrelation, scored with its multiples, 90-180 bpm); beats then follow a steady grid
that each strong onset near it nudges, and every 2 s the grid is checked against where the onsets really are, so it
cannot stay on the half-beat (the first version locked there and flashed between the hits)."""
import array
import collections
import math
import statistics
from dataclasses import dataclass

RATE = 16000                  # must match recognize.RATE
HOP = 250                     # samples per onset step (15.6 ms): two per microphone block
DT = HOP / RATE
BANDS = tuple(60 * 100 ** (i / 7) for i in range(8))  # 60 Hz (bass) ... 6 kHz (cymbals), log spaced, for the visuals
FLASH_GAP = 0.34              # gated beats (flashes, bursts, colour jumps): at most 3 a second, whatever the music
FLOOR = 300                   # loudness (of 32768) under which there is no music to follow
WINDOW = int(8 / DT)          # onsets kept for the tempo
EVERY = int(2 / DT)           # tempo and grid check this often
LEAD = 0.04                   # a beat is announced this early: the frame still has to be drawn and sent


@dataclass(frozen=True)
class Music:
    level: float              # 0-1, smoothed loudness
    bands: tuple              # 8 values 0-1, bass first
    beat_at: float            # time.time() of the last beat (0 = none yet)
    flash_at: float           # time.time() of the last gated beat (at most 3 a second)
    bpm: float | None         # tempo while the beat is followed, None otherwise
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


def tempo(onsets, current=None):
    """bpm (90-180) of a run of onset strengths: autocorrelation, each lag scored with its multiples
    (the true beat repeats at 2, 3, 4 beats; half or double tempo does not fit as well), parabolic peak.
    The current tempo is kept unless a rival scores clearly (25 %) better: a 4-against-3 rival came close for a few
    seconds in a real song and the flashes jumped to the wrong speed."""
    lo, hi = int(60 / 180 / DT), int(60 / 90 / DT) + 1
    mean = sum(onsets) / len(onsets)
    o = [v - mean for v in onsets]
    n = len(o)
    ac = {lag: sum(o[i] * o[i + lag] for i in range(n - lag)) / (n - lag) for lag in range(lo - 1, min(4 * hi + 2, n - 1))}
    get = lambda lag: ac.get(lag, 0.0)
    comb = lambda lag: get(lag) + 0.5 * get(2 * lag) + 0.33 * get(3 * lag) + 0.25 * get(4 * lag)
    best = max(range(lo, hi), key=comb)
    if current:
        held = max((round(60 / current / DT) + d for d in (-1, 0, 1)), key=comb)  # the current tempo, refined
        if lo <= held < hi and comb(held) >= 0.75 * comb(best):
            best = held
    a, b, c = get(best - 1), get(best), get(best + 1)
    shift = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0.0
    return 60 / ((best + max(-0.5, min(0.5, shift))) * DT)


def strongest_place(onsets, period_hops):
    """Where in the beat (in hops after the first onset) the onsets are strongest: a smoothed 16-step histogram."""
    hist = [0.0] * 16
    for i, v in enumerate(onsets):
        hist[int((i % period_hops) / period_hops * 16) % 16] += v
    smooth = [hist[k - 1] + 2 * hist[k] + hist[(k + 1) % 16] for k in range(16)]
    return smooth.index(max(smooth)) / 16 * period_hops


class Tracker:
    """Fed every microphone block; writes state.music."""

    def __init__(self, state):
        self.state = state
        self.peaks = [FLOOR] * 8
        self.peak_level = FLOOR * 3
        self.level = 0.0
        self.bands = (0.0,) * 8
        self.env = 0.0
        self.onsets = collections.deque(maxlen=WINDOW)
        self.hops = 0
        self.quiet_hops = 0
        self.estimates = []
        self.period = None        # seconds a beat, while following
        self.next_beat = None     # time of the next beat on the grid
        self.beat_at = 0.0
        self.flash_at = 0.0
        self.flashes = 0
        state.music = CALM

    def _unlock(self):
        self.period = self.next_beat = None
        self.estimates = []

    def _hop(self, values, t):
        rms = math.sqrt(sum(v * v for v in values) / len(values))
        env = math.log1p(rms)
        onset = max(0.0, env - self.env)
        self.env = env
        self.onsets.append(onset)
        self.hops += 1
        self.quiet_hops = self.quiet_hops + 1 if rms < FLOOR else 0
        if self.quiet_hops * DT > 1.5:  # the music stopped: stop following
            self._unlock()
            return
        if self.hops % EVERY == 0 and len(self.onsets) >= int(4 / DT):
            run = list(self.onsets)
            self.estimates = (self.estimates + [tempo(run, 60 / self.period if self.period else None)])[-3:]
            period = 60 / statistics.median(self.estimates)
            if self.period is None or abs(period - self.period) / self.period > 0.04:  # a real change, not jitter
                self.period = period
            if self.next_beat is None:
                self.next_beat = t - (len(run) - 1) * DT + strongest_place(run, self.period / DT) * DT
                while self.next_beat < t:
                    self.next_beat += self.period
            else:  # on the half-beat? the window's strongest place in the beat says where the beat really is
                place = t - (len(run) - 1) * DT + strongest_place(run, self.period / DT) * DT
                if 0.3 < ((place - self.next_beat) / self.period) % 1 < 0.7:
                    self.next_beat += self.period / 2
        if self.next_beat is None:
            return
        recent = list(self.onsets)[-EVERY:]
        if onset > statistics.mean(recent) + 2 * statistics.pstdev(recent):  # a strong hit near the grid nudges it
            nearest = min((self.next_beat - self.period, self.next_beat), key=lambda b: abs(t - b))
            error = t - nearest
            if abs(error) < 0.25 * self.period:
                self.next_beat += 0.3 * error
                self.period += 0.05 * error
        while t >= self.next_beat - LEAD:  # the grid's beat has come
            self.beat_at = self.next_beat
            self.next_beat += self.period
            if self.beat_at - self.flash_at >= FLASH_GAP:
                self.flash_at = self.beat_at
                self.flashes += 1

    def feed(self, samples, at):
        values = array.array("h", samples)
        if not values:
            return
        for start in range(0, len(values), HOP):
            part = values[start:start + HOP]
            if len(part) == HOP:
                self._hop(part, at - (len(values) - start - HOP) / RATE)
        amps = [goertzel(values, f) for f in BANDS]
        rms = math.sqrt(sum(v * v for v in values) / len(values))
        self.peak_level = max(rms, self.peak_level * 0.999, FLOOR * 3)  # adapts to how loud the room is
        self.level = max(rms / self.peak_level, self.level * 0.85)          # quick up, smooth down
        self.peaks = [max(a, p * 0.999, FLOOR) for a, p in zip(amps, self.peaks)]
        self.bands = tuple(max(min(a / p, 1.0), old * 0.8) for a, p, old in zip(amps, self.peaks, self.bands))  # up at once, down smoothly
        bands = self.bands
        bpm = 60 / self.period if self.period else None
        self.state.music = Music(self.level, bands, self.beat_at, self.flash_at, bpm, self.flashes)


def self_check():
    import random
    import time
    block = RATE // 32
    noise = random.Random(1)

    class Box:
        music = None

    def song(bpm, seconds, offbeat=0.0, first=0.1, quiet_after=None):
        """Blocks of a synthetic song: a loud hit on each beat (and a softer one on each half-beat), soft hiss between."""
        period, total = 60 / bpm, int(seconds * RATE)
        out = array.array("h", [0] * total)
        for i in range(total):
            out[i] = noise.randint(-150, 150)
        k = 0
        while first + k * period / 2 < seconds - 0.05:
            start, amp = int((first + k * period / 2) * RATE), 12000 if k % 2 == 0 else int(12000 * offbeat)
            for i in range(start, min(start + 480, total)):
                out[i] = max(-32767, min(32767, out[i] + int(noise.uniform(-amp, amp) * (1 - (i - start) / 480))))
            k += 1
        if quiet_after is not None:
            for i in range(int(quiet_after * RATE), total):
                out[i] = 0
        return [out[i:i + block].tobytes() for i in range(0, total - block + 1, block)]

    def run(blocks, start=1000.0):
        box = Box()
        tracker = Tracker(box)
        beats, flashes = [], []
        for i, b in enumerate(blocks):
            tracker.feed(b, start + (i + 1) * block / RATE)
            if box.music.beat_at and (not beats or box.music.beat_at != beats[-1]):
                beats.append(box.music.beat_at)
            if box.music.flash_at and (not flashes or box.music.flash_at != flashes[-1]):
                flashes.append(box.music.flash_at)
        return box, beats, flashes

    # 120 bpm with softer hits on the half-beats (what fooled the first version): the beats land on the loud hits
    box, beats, flashes = run(song(120, 16, offbeat=0.6))
    assert box.music.bpm and abs(box.music.bpm - 120) < 3, box.music.bpm
    late = [b - 1000 for b in beats if b > 1010]
    assert late, beats
    off = [((b - 0.1) / 0.5 + 0.5) % 1 - 0.5 for b in late]  # fraction of a beat from the loud hits
    assert all(abs(x) < 0.12 for x in off), off
    # equal hits every 0.25 s (240 a minute): followed at a tempo in 90-180, and flashes never closer than FLASH_GAP
    box, beats, flashes = run(song(240, 12))
    assert box.music.bpm and 90 <= box.music.bpm <= 180, box.music.bpm
    gaps = [b - a for a, b in zip(flashes, flashes[1:])]
    assert gaps and min(gaps) >= FLASH_GAP - 1e-9, gaps
    # a held tempo is kept against a slightly better rival (a real song flipped from 137 to 182 for 6 s), but a
    # clearly different tempo (a new song) still takes over
    pulse = lambda bpm: [1.0 if (i * DT) % (60 / bpm) < DT else 0.0 for i in range(int(8 / DT))]
    mixed = [a + 0.9 * b for a, b in zip(pulse(137), pulse(182))]
    assert abs(tempo(mixed, current=137) - 137) < 3
    assert abs(tempo(pulse(100), current=137) - 100) < 3
    # the music stops: no more beats, no tempo, calm
    box, beats, flashes = run(song(120, 16, quiet_after=10))
    assert box.music.bpm is None and box.music.level < 0.05 and max(beats) < 1012, (box.music.bpm, max(beats))
    # the bands: a bass tone lights band 0 most, a 6 kHz tone band 7
    for freq, band in ((60, 0), (6000, 7)):
        b = Box()
        t = Tracker(b)
        t.feed(array.array("h", (int(10000 * math.sin(2 * math.pi * freq * i / RATE)) for i in range(block))).tobytes(), 1.0)
        assert max(range(8), key=lambda k: b.music.bands[k]) == band, (freq, b.music.bands)
    # bands rise at once and fall smoothly (they jumped every block, and the spectrum looked restless)
    b = Box()
    t = Tracker(b)
    t.feed(array.array("h", (int(10000 * math.sin(2 * math.pi * 60 * i / RATE)) for i in range(block))).tobytes(), 1.0)
    first = b.music.bands[0]
    t.feed(bytes(block * 2), 1.03)
    assert 0.6 * first < b.music.bands[0] < first, (first, b.music.bands[0])
    # speed: one second of audio, including a tempo update, must cost far less than a second
    blocks = song(128, 10)
    b = Box()
    t = Tracker(b)
    began = time.perf_counter()
    for i, blk in enumerate(blocks):
        t.feed(blk, 1000 + i / 32)
    spent = (time.perf_counter() - began) / 10
    assert spent < 0.3, spent
    print(f"  beat: 1 s of audio took {spent * 1000:.0f} ms")
