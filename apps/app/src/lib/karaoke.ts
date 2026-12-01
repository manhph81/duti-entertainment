// Karaoke sound (Karaoke.js): the live monitor's settings and the maths of the mic (auto level, gate, howl, speaker
// delay). Pure functions — the Web Audio graph that uses them is lib/karaokeAudio.web.ts.
//
// Live monitor: hear yourself in the headphones while singing (mic → voice gain → headphones, + a karaoke echo). Only
// what you HEAR — the recording sent for scoring stays the dry mic. out = "headphones" (monitor works) or "speakers"
// (no monitor: a mic hearing its own speaker howls; the browser's echo cancelling takes the music out of the take).
// Auto level: a quiet mic is raised towards TARGET, never so much that the room noise passes NOISE_CEIL; a gate closes
// the monitor while you do not sing.

export interface Mix {
  monitor: boolean;
  auto: boolean;
  voice: number;
  echo: number;
  music: number;
  out: 'headphones' | 'speakers';
  speakerDelay: number;
}

export const MIX_DEFAULT: Mix = { monitor: true, auto: true, voice: 1.2, echo: 0.15, music: 1, out: 'headphones', speakerDelay: 0 };
export const TARGET_RMS = 0.1;                         // ≈ −20 dBFS
export const MAX_BOOST = 6;                            // +15.6 dB
export const NOISE_CEIL = 0.01;                        // room noise after the boost: at most −40 dBFS
const MIN_VOICE = 0.003;
export const GATE_CLOSED = 0.05;                       // −26 dB while you do not sing
export const ECHO_S = 0.12;
export const ECHO_FEEDBACK = 0.35;

export const dbfs = (x: number) => (x > 0 ? 20 * Math.log10(x) : -Infinity);

const pct = (values: number[], q: number) => {
  const v = [...values].sort((x, y) => x - y);
  return v.length ? v[Math.min(v.length - 1, Math.floor(v.length * q))]! : 0;
};

/** room noise: the quiet 10 % point of the recent loudness readings (between phrases you breathe: that is the room) */
export const noiseFloor = (values: number[]) => (values.length ? pct(values, 0.1) : 0);

/** your voice level: the loud 80 % point of what is clearly above the room noise (null: not singing) */
export function levelOf(values: number[], floor = 0): number | null {
  const v = values.filter((x) => x > Math.max(MIN_VOICE, 3 * floor));
  return v.length ? pct(v, 0.8) : null;
}

/** automatic boost: towards TARGET, never lowers, at most MAX_BOOST, and the room noise stays under NOISE_CEIL */
export function autoGain(level: number | null, floor = 0): number {
  if (!level) return 1;
  const byNoise = floor > 0 ? NOISE_CEIL / floor : MAX_BOOST;
  return Math.max(1, Math.min(MAX_BOOST, TARGET_RMS / level, byNoise));
}

/** the gate: open while the mic is clearly above the room noise */
export const gateOpen = (rms: number, floor: number) => rms > Math.max(MIN_VOICE, 2.5 * floor);

/** feedback ("rú"): one pure tone far above the rest of the spectrum, same frequency, for ~0.8 s. A sung note has
 * harmonics and moves (peak ≈ 30–40 dB over the mean); a howl is ≥ 45 dB over it and steady. */
export function createHowlDetector({ peakDb = -35, overDb = 45, holdMs = 800 } = {}) {
  let bin = -1;
  let since = 0;
  return (spectrum: ArrayLike<number>, now: number): boolean => {
    let max = -Infinity;
    let at = -1;
    let sum = 0;
    for (let i = 2; i < spectrum.length; i += 1) {
      const v = spectrum[i]!;
      sum += v;
      if (v > max) { max = v; at = i; }
    }
    const mean = sum / Math.max(1, spectrum.length - 2);
    if (max > peakDb && max - mean > overDb && (bin < 0 || Math.abs(at - bin) <= 1)) {
      if (bin < 0) { bin = at; since = now; }
      return now - since >= holdMs;
    }
    bin = -1;
    return false;
  };
}

export function micText(level: number | null, boost: number, floor = 0): string {
  if (!level) return floor > NOISE_CEIL / 2 ? `micro: phòng ồn (${Math.round(dbfs(floor))} dB) — tự cân giọng giữ mức thấp` : 'micro: chưa nghe thấy giọng';
  const db = Math.round(dbfs(level));
  const up = Math.round(dbfs(boost));
  return level * MAX_BOOST < TARGET_RMS * 0.4
    ? `⚠ micro nhỏ (${db} dB) — tăng Mức micro trong Windows (Cài đặt → Âm thanh → Micro) hoặc để micro gần miệng`
    : `micro ${db} dB${up > 0 ? ` · tự tăng +${up} dB` : ''}`;
}

export function cleanMix(m: Partial<Record<keyof Mix, unknown>> = {}): Mix {
  const num = (v: unknown, lo: number, hi: number, d: number) => (Number.isFinite(Number(v)) && v !== null && v !== '' ? Math.min(hi, Math.max(lo, Number(v))) : d);
  return {
    monitor: m.monitor === undefined ? MIX_DEFAULT.monitor : !!m.monitor, auto: m.auto === undefined ? MIX_DEFAULT.auto : !!m.auto,
    out: m.out === 'speakers' ? 'speakers' : 'headphones', voice: num(m.voice, 0, 3, MIX_DEFAULT.voice),
    echo: num(m.echo, 0, 0.6, MIX_DEFAULT.echo), music: num(m.music, 0, 1, MIX_DEFAULT.music),
    speakerDelay: num(m.speakerDelay, 0, 0.8, MIX_DEFAULT.speakerDelay),
  };
}

/** gains of the monitor graph for these settings — never your voice on the speakers: it howls */
export function monitorGains(m: Partial<Mix>): { dry: number; wet: number } {
  const c = cleanMix(m);
  const on = c.monitor && c.out === 'headphones';
  return { dry: on ? c.voice : 0, wet: on ? c.voice * c.echo : 0 };
}

export function latencyText(ms: number, out: Mix['out'] = 'headphones'): string {
  if (!Number.isFinite(ms) || ms <= 0) return '';
  if (out === 'speakers') return `loa trễ ~${Math.round(ms)} ms (trình duyệt báo; loa Bluetooth thường trễ hơn — bấm Đo độ trễ loa)`;
  return ms > 80 ? `⚠ nghe lại trễ ~${Math.round(ms)} ms — tai nghe Bluetooth trễ nhiều, nên dùng tai nghe có dây`
    : `nghe lại trễ ~${Math.round(ms)} ms`;
}

/** what the lyrics must wait on speakers: the measured round trip minus what the browser already knows minus the
 * mic's own ~20 ms */
export const extraDelay = (measuredS: number, reportedS: number) => Math.max(0, Math.min(0.8, measuredS - reportedS - 0.02));

/** beeps → when the mic hears each (s, AudioContext time) → the median delay, or null (not heard: headphones / muted) */
export function beepDelays(scheduled: number[], heardAt: (number | null)[]): number | null {
  const d = scheduled.map((t, i) => (heardAt[i] === null || heardAt[i] === undefined ? null : heardAt[i]! - t))
    .filter((x): x is number => x !== null && x >= 0 && x < 1.5);
  if (d.length < 2) return null;
  d.sort((a, b) => a - b);
  return d[Math.floor(d.length / 2)]!;
}

/** the level meter: what you hear (raw level × boost) on a dB scale, −60 dB → 0 %, 0 dB → 100 % */
export const meterPct = (rms: number, boost: number) => Math.max(0, Math.min(100, ((dbfs(rms * boost) + 60) / 60) * 100));
