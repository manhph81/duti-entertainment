// Tách beat + karaoke, the logic of the screens (BeatView.js, beat/History.js, ScoreModal.js, Karaoke.js, Lyrics.js).
import type { BeatItem, BeatSeparator, LyricLine } from '@/api/types';

import { duration } from './format';

// ---------------------------------------------------------------- the song list

export const BEAT_ACCEPT = '.mp3,.m4a,.wav,.aac,.flac,.ogg,audio/*';
export const TAKE_ACCEPT = 'audio/*,.webm,.ogg,.m4a,.mp4,.mp3,.wav';

/** models that take the voice out (GET /api/beat → status.separators); this list only covers the first paint */
export const SEPARATORS: BeatSeparator[] = [
  { key: 'demucs', label: 'Demucs', note: 'mặc định · nhanh' }, { key: 'demucs_ft', label: 'Demucs FT', note: 'kỹ hơn, chậm ~4 lần' },
  { key: 'mdx', label: 'MDX-Net Inst HQ3', note: 'nhạc đệm dày' }, { key: 'roformer', label: 'BS-RoFormer', note: 'tách mịn, chậm' }];

export const separatorsOf = (s?: BeatSeparator[] | null) => (s?.length ? s : SEPARATORS);

export const modelOptions = (seps: BeatSeparator[]) =>
  seps.map((m) => ({ value: m.key, label: `${m.label} — ${m.note}${m.downloaded === false ? ' (tải model lần đầu)' : ''}` }));

/** options of a separation (model + crowd / denoise), as the task wants them */
export interface SplitOpts { model: string; crowd: boolean; denoise: boolean }

export const optsOf = (it?: BeatItem | null): SplitOpts =>
  ({ model: it?.result?.key || 'demucs', crowd: !!it?.result?.crowd, denoise: !!it?.result?.denoise });

export const optParams = (o: SplitOpts) => ({ model: o.model, crowd: o.crowd ? '1' : '', denoise: o.denoise ? '1' : '' });

const flags = (r?: { crowd?: boolean; denoise?: boolean } | null) =>
  [r?.crowd ? 'bỏ vỗ tay' : '', r?.denoise ? 'giảm tạp âm' : ''].filter(Boolean).join(' · ');

/** the state line of a song: [text, tone] */
export function stateLine(it: BeatItem): [string, 'busy' | 'muted' | 'ok'] {
  if (it.busy) return [`⏳ Đang ${it.has_source ? 'tách beat' : 'lấy nhạc'}… (xem ở Tác vụ nền)`, 'busy'];
  if (!it.has_source) return ['Chưa lấy nhạc từ YouTube', 'muted'];
  if (!it.has_beat) return ['Chưa tách', 'muted'];
  const r = it.result ?? {};
  const extra = flags(r);
  return [`✓ Đã tách${r.seconds ? ` trong ${Math.round(r.seconds)} giây` : ''}${extra ? ` · ${extra}` : ''}`, 'ok'];
}

/** keys of the versions of a song, in the separators' order */
export const versionKeys = (it: BeatItem, seps: BeatSeparator[]) => seps.map((m) => m.key).filter((k) => it.versions?.[k]);

export const versionFlags = flags;

/** which task "Thêm bài → link" starts, from the song the API returned: [kind, params] or a message */
export type LinkThen = '' | 'split' | 'karaoke';
export function linkAction(it: BeatItem, then: LinkThen, o: SplitOpts): { task: [string, Record<string, string>] } | { info: string; warn?: boolean } {
  const p = optParams(o);
  if (it.busy) return { info: 'Bài này đang được tải / tách.', warn: true };
  if (then === 'karaoke' && !it.has_video) return { task: ['beat_fetch', { id: it.id, video: '1', split: it.has_beat ? '' : '1', ...p }] };
  if (then === 'karaoke' && !it.has_beat) return { task: ['beat_split', { id: it.id, ...p }] };
  if (then === 'karaoke') return { info: 'Bài này đã có video karaoke — bấm Hát karaoke.' };
  if (then === 'split' && it.has_source) return { task: ['beat_split', { id: it.id, ...p }] };
  if (then === 'split') return { task: ['beat_fetch', { id: it.id, split: '1', ...p }] };
  if (!it.has_source) return { task: ['beat_fetch', { id: it.id }] };
  return { info: 'Bài này đã có trong danh sách.' };
}

export const isHttp = (u?: string | null) => /^https?:\/\//i.test(String(u ?? ''));

// ---------------------------------------------------------------- scores

export type ScoreTone = 'none' | 'good' | 'mid' | 'bad';
export const scoreTone = (v: number | null | undefined): ScoreTone =>
  (v === null || v === undefined ? 'none' : v >= 80 ? 'good' : v >= 60 ? 'mid' : 'bad');

export function grade(total: number): { label: string; color: string } {
  if (total >= 90) return { label: 'Xuất sắc! 🎉', color: '#10b981' };
  if (total >= 80) return { label: 'Rất hay 👏', color: '#22c55e' };
  if (total >= 65) return { label: 'Khá tốt 🙂', color: '#f59e0b' };
  if (total >= 50) return { label: 'Cố lên nhé 💪', color: '#f97316' };
  return { label: 'Luyện thêm nhé 🎤', color: '#ef4444' };
}

export const COUNT_MS = 1600;
export const SCORE_STEPS = ['🎧 Đang nghe lại giọng bạn…', '🎼 So cao độ với giọng ca sĩ…', '🥁 So nhịp từng câu…', '🧮 Tính điểm…'];

/** value shown while counting up: ease-out, ends exactly on `to` */
export function countAt(to: number, elapsed: number, ms = COUNT_MS): number {
  const x = Math.min(1, Math.max(0, elapsed / ms));
  return Math.round(to * (1 - (1 - x) ** 3));
}

/** SVG paths of the two pitch lines (MIDI notes, null = silence → the line breaks) */
export function chartPaths(chart: { ref: (number | null)[]; take: (number | null)[] } | null | undefined, w = 1000, h = 160) {
  const all = [...(chart?.ref ?? []), ...(chart?.take ?? [])].filter((v): v is number => v !== null && v !== undefined);
  if (!chart || !all.length) return null;
  const lo = Math.floor(Math.min(...all)) - 2;
  const hi = Math.ceil(Math.max(...all)) + 2;
  const n = Math.max(chart.ref.length, chart.take.length);
  const x = (i: number) => (n > 1 ? (i * w) / (n - 1) : 0).toFixed(1);
  const y = (v: number) => (h - ((v - lo) / (hi - lo)) * h).toFixed(1);
  const path = (pts: (number | null)[]) => {
    let d = '';
    let pen = false;
    pts.forEach((v, i) => {
      if (v === null || v === undefined) { pen = false; return; }
      d += `${pen ? 'L' : 'M'}${x(i)} ${y(v)}`;
      pen = true;
    });
    return d;
  };
  return { ref: path(chart.ref), take: path(chart.take), lo, hi };
}

/** second of the mix (your voice + beat, lined up) where a moment of the song is */
export function mixTime(t: { start_s: number; score?: { offset_ms?: number | null } | null }, songS: number): number {
  const t0 = t.start_s + (t.score?.offset_ms ?? 0) / 1000;
  return Math.max(0, songS - Math.max(0, t0));
}

export function extOf(mime: string | null | undefined): string {
  const m = String(mime ?? '');
  return m.includes('mp4') ? 'mp4' : m.includes('ogg') ? 'ogg' : 'webm';
}

// ---------------------------------------------------------------- history

/** local day "YYYY-MM-DD" (not UTC: a take sung at 23:30 belongs to that evening) */
export function dayStr(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export const PRESETS: [string, string][] = [['today', 'Hôm nay'], ['7d', '7 ngày'], ['30d', '30 ngày'], ['all', 'Tất cả']];

export function preset(name: string, now: Date): { day_from: string; day_to: string } {
  const back = (days: number) => { const d = new Date(now); d.setDate(d.getDate() - days); return dayStr(d); };
  if (name === 'today') return { day_from: dayStr(now), day_to: dayStr(now) };
  if (name === '7d') return { day_from: back(6), day_to: dayStr(now) };
  if (name === '30d') return { day_from: back(29), day_to: dayStr(now) };
  return { day_from: '', day_to: '' };
}

export function whichPreset(f: { day_from: string; day_to: string }, now: Date): string {
  return (PRESETS.find(([k]) => { const p = preset(k, now); return p.day_from === (f.day_from || '') && p.day_to === (f.day_to || ''); }) ?? [''])[0];
}

/** "dd/mm/yyyy HH:MM" of an ISO time, in local time */
export function when(iso: string | null | undefined): string {
  const d = new Date(String(iso ?? ''));
  return Number.isNaN(d.getTime()) ? String(iso ?? '')
    : `${dayStr(d).split('-').reverse().join('/')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export const historyAvg = (rows: { total: number | null }[]) => {
  const s = rows.filter((r) => r.total !== null && r.total !== undefined);
  return { scored: s.length, avg: s.length ? (s.reduce((a, r) => a + (r.total ?? 0), 0) / s.length).toFixed(1) : '—' };
};

// ---------------------------------------------------------------- lyrics

const HOLD_S = 0.6;            // a line stays a little after its last word
const LEAD_S = 3;              // the next line shows this long before it starts

/** which line is sung at time t (-1: none) and which comes next (-1: none) */
export function lyricAt(lines: LyricLine[], t: number): { cur: number; next: number } {
  let cur = -1;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i]!.start <= t) cur = i; else break;
  }
  if (cur >= 0 && t > lines[cur]!.end + HOLD_S) cur = -1;      // finished: the next one shows as "coming"
  let next = -1;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i]!.start > t) { next = i; break; }
  }
  return { cur, next: next >= 0 && (cur >= 0 || lines[next]!.start - t <= LEAD_S) ? next : -1 };
}

/** how much of a word is sung at time t (0…1) */
export function wordFill(w: { start: number; end: number }, t: number): number {
  if (t >= w.end) return 1;
  if (t <= w.start) return 0;
  return (t - w.start) / Math.max(0.01, w.end - w.start);
}

export const lineWords = (line: LyricLine) => (line.words?.length ? line.words : [{ w: line.text, start: line.start, end: line.end }]);

export const SOURCE_LABEL: Record<string, string> = { youtube: 'phụ đề YouTube', youtube_align: 'canh theo phụ đề YouTube', youtube_auto: 'phụ đề tự động YouTube', manual: 'sửa tay' };

export function lyricsState(ly: { lines: LyricLine[]; note?: string; source?: string } | null | undefined, youtube: boolean, making: boolean): string {
  if (making) return '⏳ Đang lấy lời…';
  if (ly) return `📝 Lời: ${ly.lines.length} câu · ${ly.note || SOURCE_LABEL[ly.source ?? ''] || ''}`;
  return youtube ? '📝 Chưa có lời — bấm Lấy lời từ YouTube, hoặc dán lời' : '📝 Chưa có lời — dán lời (LRC) hoặc canh lời bằng tay';
}

/** text of the editor → lines to sync by hand (timestamps / blank lines / labels dropped) */
export function plainLines(text: string | null | undefined): string[] {
  return String(text ?? '').split('\n')
    .map((s) => s.replace(/^\s*(\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\])+/, '').replace(/<[^>]*>/g, '').trim())
    .filter((s) => s && !/^\[[^\]]*\]$/.test(s) && !/^\(?(chorus|verse|rap|hook|bridge|intro|outro|điệp khúc|đk)\b[^:]*\)?:?$/i.test(s));
}

/** LRC (≥ 2 timed lines) or plain text */
export const isLrc = (v: string) => /\[\d{1,3}:\d{2}/.test(v) && v.split('\n').filter((l) => /^\s*\[\d{1,3}:\d{2}/.test(l)).length >= 2;

const fmt = (t: number) => `${String(Math.floor(t / 60)).padStart(2, '0')}:${(t % 60).toFixed(2).padStart(5, '0')}`;
export const lrcTime = fmt;
export const toLrc = (rows: { t: number | null; text: string }[]) =>
  rows.filter((r) => r.t !== null && r.t !== undefined).map((r) => `[${fmt(r.t!)}]${r.text}`).join('\n');

export const offsetText = (o: number) => `${o > 0 ? '+' : ''}${Number(o).toFixed(1)}s`;

export const takeLine = (t: { created_at: string; start_s: number; duration_s: number }, ago: string) =>
  `${ago || t.created_at} · từ ${duration(t.start_s)} · dài ${duration(t.duration_s)}`;
