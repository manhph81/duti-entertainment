"""Karaoke score (services/beat/karaoke_score.py) on synthetic voices: notes with vibrato (a sung song) and syllables that glide
(rap). No librosa needed: the pitch tracks are made here."""
import math
import random

from services.beat import karaoke_score as K

HOP = 0.02


def sung(seconds=40, seed=1):
    """A melody: 0.5 s notes with vibrato, short breaths every 4 notes."""
    rnd = random.Random(seed)
    f0, rms = [], []
    while len(f0) * HOP < seconds:
        for _ in range(4):
            base = 196 * 2 ** (rnd.randint(0, 12) / 12)
            for i in range(25):
                f0.append(round(base * 2 ** (40 * math.sin(2 * math.pi * 6 * i * HOP) / 1200), 1))
                rms.append(0.2)
        f0 += [0.0] * 15
        rms += [0.002] * 15
    return {"hop_s": HOP, "f0": f0, "rms": rms}


def rap(seconds=40, seed=2):
    """Syllables of 80–200 ms that glide, few pauses."""
    rnd = random.Random(seed)
    f0, rms = [], []
    while len(f0) * HOP < seconds:
        start = 150 * 2 ** (rnd.uniform(-3, 3) / 12)
        n = rnd.randint(4, 10)
        for i in range(n):
            f0.append(round(start * 2 ** (rnd.uniform(-80, 80) * i / n / 100), 1))
            rms.append(0.2)
        f0 += [0.0] * rnd.choice((1, 2, 12))
        rms += [0.002] * (len(f0) - len(rms))
    return {"hop_s": HOP, "f0": f0, "rms": rms}


def take_of(ref, start_s, seconds, delay_s=0.0, cents=0.0, octave=0, mute=None):
    a, n, d = int(start_s / HOP), int(seconds / HOP), int(delay_s / HOP)
    f = [x * 2 ** (cents / 1200) * 2 ** octave if x else 0.0 for x in ref["f0"][a:a + n]]
    r = list(ref["rms"][a:a + n])
    if mute:                                             # (from, to) in seconds of the take: not sung
        for i in range(int(mute[0] / HOP), min(len(f), int(mute[1] / HOP))):
            f[i], r[i] = 0.0, 0.0005
    return {"hop_s": HOP, "f0": [0.0] * d + f, "rms": [0.0005] * d + r}


def test_perfect_take_with_latency_is_100_and_latency_found():
    ref = sung()
    s = K.score(ref, take_of(ref, 10, 20, delay_s=0.32), 10)
    assert s["pitched"] and s["total"] >= 97 and s["pitch"] >= 97 and s["completeness"] >= 97
    assert -360 <= s["offset_ms"] <= -280                          # the take came 0.32 s late → compensated
    assert 9.5 <= s["from_s"] <= 10.5 and s["worst"] == [] and "đúng tông" in s["comment"]


def test_octave_lower_still_right_semitone_and_half_off_are_not():
    ref = sung()
    assert K.score(ref, take_of(ref, 0, 20, octave=-1), 0)["pitch"] >= 97              # a man singing a woman's song
    off = K.score(ref, take_of(ref, 0, 20, cents=-150), 0)
    assert off["pitch"] <= 40 and off["total"] < 75
    assert any("thấp hơn" in w["text"] for w in off["worst"])
    assert off["chart"]["step_s"] == 0.1 and len(off["chart"]["ref"]) == len(off["chart"]["take"]) > 150
    assert 50 <= K.score(ref, take_of(ref, 0, 20, cents=100), 0)["pitch"] <= 75          # half a tone: partly right


def test_skipped_part_costs_completeness_and_is_named():
    ref = sung()
    s = K.score(ref, take_of(ref, 0, 30, mute=(10, 20)), 0)
    assert 55 <= s["completeness"] <= 75 and s["total"] < 85
    assert any(w["text"] == "chưa hát đoạn này" and 9 <= w["from_s"] <= 12 for w in s["worst"])


def test_rap_setting_scores_rhythm_and_completeness_only():
    ref = rap()
    off = take_of(ref, 5, 20, cents=-300)                           # pitch way off: does not matter for a rap song
    s = K.score(ref, off, 5, pitched=False)
    assert not s["pitched"] and s["pitch"] is None and s["total"] >= 90 and "rap" in s["comment"]
    assert K.score(ref, off, 5)["total"] < s["total"]                 # the default scores the pitch too


def test_silence_and_no_overlap():
    ref = sung()
    quiet = {"hop_s": HOP, "f0": [0.0] * 500, "rms": [0.0005] * 500}
    s = K.score(ref, quiet, 0)
    assert s["total"] == 0 and "micro" in s["comment"]
    late = K.score(ref, take_of(ref, 0, 10), 10_000)
    assert late["total"] == 0 and "không trùng" in late["comment"]


def test_helpers():
    assert K.runs([True, True, False, True, False, False, True], gap=1) == [(0, 4), (6, 7)]
    assert K.dilate([False, False, True, False, False], 1) == [False, True, True, True, False]
    assert abs(K.fold(1150)) == 50 and K.frame_score(40) == 1 and K.frame_score(250) == 0 and 0 < K.frame_score(120) < 1
