"""Karaoke score (docs/KARAOKE-PLAN.md K4): your take against the original voice, pure Python (no numpy: runs in the
project venv and in `make check` everywhere). The pitch tracks come from services/beat/karaoke_pitch.py (librosa, in
the separator venv):

  track = {"hop_s": 0.02, "f0": [Hz or 0 per frame], "rms": [loudness per frame]}

  score(ref, take, start_s) → {total, pitch | None, rhythm, completeness, pitched, offset_ms, …, worst, chart}

ref = the whole song's original voice (removed.mp3 of the separation), take = you, from second `start_s` of the song.

  pitch         where both sing: cents off the original, an octave up / down counts as right; ≤ 50 = full, ≥ 200 = 0
  rhythm        each phrase of the original (weighed by its length): did you start and stop it within ± 0.3 s;
                singing where the original is silent costs
  completeness  share of the time the original sings that you sing too (± 0.3 s) — by time: rap has few pauses
  total         60 % pitch × completeness + 25 % rhythm + 15 % completeness — pitched=False (a rap / spoken song, set
                per song on the sing page): 60 % rhythm + 40 % completeness. Not guessed: measured on two real songs,
                an autotuned rap ("Ngã 3 Nghị Lực") holds MORE steady notes than a sung pop song ("Mưa Đá 2.0")
  offset        mic / speaker latency, found by matching the loudness curves (± 1 s) and compensated first
"""

from __future__ import annotations

import math

TOL_S = 0.3              # timing tolerance
MAX_LAG_S = 1.0          # latency search range
GAP_S = 0.2              # silence shorter than this does not end a phrase
MIN_PHRASE_S = 0.3
GOOD_CENTS, BAD_CENTS = 50, 200
CHART_STEP_S = 0.1
WINDOW_S = 5.0


def _pct(values: list[float], q: float) -> float:
    v = sorted(values)
    if not v:
        return 0.0
    k = min(len(v) - 1, max(0, int(round(q * (len(v) - 1)))))
    return v[k]


def active(rms: list[float], floor: float = 1e-4) -> list[bool]:
    """Frames where the voice is on: above 12 % of the loud level, and well above the quiet level (mic noise)."""
    thr = max(_pct(rms, 0.95) * 0.12, _pct(rms, 0.10) * 2.5, floor)
    return [r > thr for r in rms]


def runs(mask: list[bool], gap: int = 0, min_len: int = 1) -> list[tuple[int, int]]:
    """[start, end) of the True runs, gaps ≤ `gap` frames merged, runs < `min_len` dropped."""
    out: list[list[int]] = []
    i, n = 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            if out and i - out[-1][1] <= gap:
                out[-1][1] = j
            else:
                out.append([i, j])
            i = j
        else:
            i += 1
    return [(a, b) for a, b in out if b - a >= min_len]


def dilate(mask: list[bool], k: int) -> list[bool]:
    n = len(mask)
    out = [False] * n
    for a, b in runs(mask):
        for i in range(max(0, a - k), min(n, b + k)):
            out[i] = True
    return out


def cents(f: float, ref: float) -> float:
    return 1200.0 * math.log2(f / ref)


def fold(c: float) -> float:
    """−600…600: an octave up / down is the same note."""
    return ((c + 600.0) % 1200.0) - 600.0


def frame_score(off: float) -> float:
    a = abs(off)
    return 1.0 if a <= GOOD_CENTS else 0.0 if a >= BAD_CENTS else (BAD_CENTS - a) / (BAD_CENTS - GOOD_CENTS)


def best_lag(ref_rms: list[float], take_rms: list[float], s0: int, max_lag: int) -> int:
    """Lag L (frames) so that take frame i ↔ ref frame s0 + i + L matches best (normalised loudness, correlation)."""
    def norm(v: list[float]) -> list[float]:
        if not v:
            return v
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / len(v)) or 1.0
        return [(x - m) / sd for x in v]
    t = norm(take_rms)
    best, best_l = -math.inf, 0
    for lag in range(-max_lag, max_lag + 1):
        lo, hi = max(0, -(s0 + lag)), min(len(t), len(ref_rms) - (s0 + lag))
        if hi - lo < 10:
            continue
        seg = norm(ref_rms[s0 + lag + lo: s0 + lag + hi])
        c = sum(a * b for a, b in zip(t[lo:hi], seg)) / (hi - lo)
        if c > best + 1e-9 or (abs(c - best) <= 1e-9 and abs(lag) < abs(best_l)):
            best, best_l = c, lag
    return best_l


def _midi(f: float) -> float:
    return round(69 + 12 * math.log2(f / 440.0), 2)


def score(ref: dict, take: dict, start_s: float = 0.0, pitched: bool = True) -> dict:
    hop = float(ref.get("hop_s") or 0.02)
    rf, rr = list(ref["f0"]), list(ref["rms"])
    tf, tr = list(take["f0"]), list(take["rms"])
    s0 = int(round(start_s / hop))
    t_act = active(tr)
    if sum(t_act) * hop < 1.0:
        return _empty("Không nghe thấy giọng hát — kiểm tra micro (và đeo tai nghe)", start_s, len(tf) * hop)
    lag = best_lag(rr, tr, s0, int(round(MAX_LAG_S / hop)))
    # take frame i ↔ ref frame j = s0 + lag + i, only where both exist
    lo, hi = max(0, -(s0 + lag)), min(len(tf), len(rf) - (s0 + lag))
    if hi - lo < int(2 / hop):
        return _empty("Bản thu không trùng đoạn nào của bài", start_s, len(tf) * hop)
    j0 = s0 + lag + lo
    n = hi - lo
    R_f = rf[j0:j0 + n]
    T_f, T_act = tf[lo:hi], t_act[lo:hi]
    # the original's voice activity measured on the same part of the song as the take (a threshold from the whole
    # song is lower: phrases looked longer than the same voice in the take — rhythm 76 for a perfect copy)
    R_act = active(rr[j0:j0 + n])
    R_voiced = [a and f > 0 for a, f in zip(R_act, R_f)]
    T_voiced = [a and f > 0 for a, f in zip(T_act, T_f)]
    tol, gap = int(round(TOL_S / hop)), int(round(GAP_S / hop))

    # pitch
    offs = [fold(cents(T_f[i], R_f[i])) for i in range(n) if R_voiced[i] and T_voiced[i]]
    pitch = 100 * sum(map(frame_score, offs)) / len(offs) if offs else 0.0
    on_key = 100 * sum(abs(o) <= 100 for o in offs) / len(offs) if offs else 0.0

    # phrases of the original
    phrases = runs(R_act, gap=gap, min_len=int(round(MIN_PHRASE_S / hop)))
    t_runs = runs(T_act, gap=gap, min_len=2)
    t_dil = dilate(T_act, tol)
    r_dil = dilate(R_act, tol)
    T_r = tr[lo:hi]
    loud = sorted(x for x, on in zip(T_r, T_act) if on)
    t_med = loud[len(loud) // 2] if loud else 0.0

    def dips(k: int) -> list[int]:
        """Your voice drops clearly (< 45 % of your usual level) within ± tol of frame k: a phrase edge, even where a
        fixed threshold kept two phrases as one (a short breath, a reverb tail)."""
        return [i for i in range(max(0, k - tol), min(n, k + tol + 1)) if T_r[i] < 0.45 * t_med] if t_med else []

    timing, sung, late = [], 0, []
    for a, b in phrases:
        edge = a <= tol or b >= n - tol                  # cut by the start / end of the take: its timing says nothing
        cover = sum(t_dil[a:b]) / (b - a)
        if cover < 0.5:
            timing.append((0.0, b - a))
            continue
        sung += 1
        if edge:
            continue
        starts = [ta for ta, _ in t_runs if abs(ta - a) <= tol] or dips(a)
        ends = [tb for _, tb in t_runs if abs(tb - b) <= tol] or dips(b)
        timing.append((((1.0 if starts else 0.0) + (1.0 if ends else 0.0)) / 2, b - a))   # weighed by length
        near = [ta for ta, tb in t_runs if tb > a - tol and ta < b]
        if near:
            late.append((a, (near[0] - a) * hop))
    extra = sum(1 for i in range(n) if T_act[i] and not r_dil[i]) / max(1, sum(T_act))
    # no phrase with both ends inside the take (one long rap line): how well the singing overlaps instead
    on_time = (sum(v * w for v, w in timing) / sum(w for _, w in timing) if timing
               else sum(1 for i in range(n) if R_act[i] and t_dil[i]) / max(1, sum(R_act)))
    rhythm = 100 * (0.8 * on_time + 0.2 * (1 - extra))
    # completeness by time, not by phrase: rap has few pauses, one "phrase" can be 30 s long
    r_on = sum(R_act)
    completeness = 100 * sum(1 for i in range(n) if R_act[i] and t_dil[i]) / r_on if r_on else 0.0
    missed = runs([R_act[i] and not t_dil[i] for i in range(n)], gap=int(round(0.5 / hop)), min_len=int(round(2 / hop)))
    # pitch counts where you sang: skipping a third of the song must not keep a perfect pitch part
    total = (0.6 * pitch * completeness / 100 + 0.25 * rhythm + 0.15 * completeness if pitched
             else 0.6 * rhythm + 0.4 * completeness)

    from_s = j0 * hop
    worst = _worst(R_f, T_f, R_voiced, T_voiced, missed, late, hop, from_s, pitched)
    comment = (f"Hát đúng tông {on_key:.0f}% thời gian · hát {sung}/{len(phrases)} câu" if pitched
               else f"Không chấm cao độ (bài rap / nói): chấm nhịp và đủ câu · {sung}/{len(phrases)} câu")
    return {"total": round(total), "pitch": round(pitch) if pitched else None, "rhythm": round(rhythm),
            "completeness": round(completeness), "pitched": pitched, "on_key_pct": round(on_key) if pitched else None,
            "offset_ms": int(round(lag * hop * 1000)), "from_s": round(from_s, 2), "to_s": round((j0 + n) * hop, 2),
            "phrases": len(phrases), "sung": sung, "comment": comment, "worst": worst,
            "chart": _chart(R_f, T_f, R_voiced, T_voiced, hop, from_s)}


def _empty(why: str, start_s: float, dur_s: float) -> dict:
    return {"total": 0, "pitch": None, "rhythm": 0, "completeness": 0, "pitched": False, "on_key_pct": None, "offset_ms": 0,
            "from_s": round(start_s, 2), "to_s": round(start_s + dur_s, 2), "phrases": 0, "sung": 0, "comment": why,
            "worst": [], "chart": {"step_s": CHART_STEP_S, "from_s": round(start_s, 2), "ref": [], "take": []}}


def _tones(c: float) -> str:
    t = abs(c) / 200.0
    return f"~{t:.1f} cung".replace(".0 cung", " cung").replace(".", ",") if t >= 0.75 else "~nửa cung"


def _worst(R_f, T_f, R_v, T_v, missed, late, hop, from_s, pitched) -> list[dict]:
    out: list[tuple[float, dict]] = []
    for a, b in missed:
        out.append((1.0, {"from_s": round(from_s + a * hop, 1), "to_s": round(from_s + b * hop, 1), "text": "chưa hát đoạn này"}))
    if pitched:
        w, step = int(round(WINDOW_S / hop)), int(round(WINDOW_S / 2 / hop))
        for a in range(0, max(1, len(R_f) - w + 1), step):
            offs = [fold(cents(T_f[i], R_f[i])) for i in range(a, min(len(R_f), a + w)) if R_v[i] and T_v[i]]
            if len(offs) * hop < 1.0:
                continue
            bad = 1 - sum(map(frame_score, offs)) / len(offs)
            med = sorted(offs)[len(offs) // 2]
            if bad >= 0.4 and abs(med) >= 75:
                txt = f"{'thấp' if med < 0 else 'cao'} hơn {_tones(med)}"
                out.append((bad, {"from_s": round(from_s + a * hop, 1), "to_s": round(from_s + (a + w) * hop, 1), "text": txt}))
    for a, d in late:
        if abs(d) >= 0.25:
            out.append((min(0.9, abs(d)), {"from_s": round(from_s + a * hop, 1), "to_s": round(from_s + a * hop + 3, 1),
                                            "text": f"vào {'trễ' if d > 0 else 'sớm'} {abs(d):.1f} giây".replace(".", ",")}))
    out.sort(key=lambda x: -x[0])
    keep: list[dict] = []
    for _, seg in out:                                   # no two overlapping segments
        if all(seg["to_s"] <= k["from_s"] or seg["from_s"] >= k["to_s"] for k in keep):
            keep.append(seg)
        if len(keep) == 3:
            break
    return sorted(keep, key=lambda s: s["from_s"])


def _chart(R_f, T_f, R_v, T_v, hop, from_s) -> dict:
    """Pitch of both, every CHART_STEP_S, as MIDI notes (None = not singing); yours moved by octaves next to the original
    so that a man singing a woman's song still draws on top of it."""
    k = max(1, int(round(CHART_STEP_S / hop)))
    ref, take = [], []
    for a in range(0, len(R_f), k):
        rs = [R_f[i] for i in range(a, min(len(R_f), a + k)) if R_v[i]]
        ts = [T_f[i] for i in range(a, min(len(T_f), a + k)) if T_v[i]]
        r = _midi(sorted(rs)[len(rs) // 2]) if rs else None
        t = _midi(sorted(ts)[len(ts) // 2]) if ts else None
        if t is not None and r is not None:
            t = round(t + 12 * round((r - t) / 12), 2)
        ref.append(r)
        take.append(t)
    return {"step_s": round(k * hop, 3), "from_s": round(from_s, 2), "ref": ref, "take": take}
