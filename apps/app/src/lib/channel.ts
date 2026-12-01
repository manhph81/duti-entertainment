// Kênh as data (ChannelForm.js): the profile form's fields ↔ channel.json. Lists (cụm quen, từ cấm, không khẳng định) are
// one item per line; hashtags are space separated (#khongdau). The API trims + validates (schemas/channel.schema.json).
import type { ChannelDefaults, ChannelProfile, ChannelSummary } from '@/api/types';

export const CHANNEL_STAGE: Record<string, string> = { intake: 'Brief', proposal: 'Góc video', script: 'Kịch bản', scene_plan: 'Cảnh', package: 'Caption' };
export const CHANNEL_ID_RE = /^[a-z0-9][a-z0-9_-]{0,39}$/;

/** a profile that applies to jobs: no error, not a draft */
export const ready = (c: ChannelSummary | null | undefined): c is ChannelSummary => !!c && !c.error && !c.draft;

export interface ChannelForm {
  name: string;
  handle: string;
  audience: string;
  tone: string;
  words_use: string;
  words_never: string;
  never_claim: string;
  cta: string;
  look: string;
  palette: string;
  tts_voice: string;
  hashtags: string;
  notes: string;
  d_audience: string;
  d_duration_s: string;
  d_character: string;
  /** '' | 'ai' | 'library' | 'track:<name>' */
  d_music: string;
  d_auto_approve: boolean;
  /** Dành cho trẻ em (ADR-0053 K5) */
  made_for_kids: boolean;
}

const lines = (list: string[] | undefined) => (list ?? []).join('\n');

export function formOf(c: ChannelSummary): ChannelForm {
  const v = c.voice ?? {};
  const d = c.defaults ?? {};
  return {
    name: c.name ?? '', handle: c.handle ?? '', audience: c.audience ?? '',
    tone: v.tone ?? '', words_use: lines(v.words_use), words_never: lines(v.words_never), never_claim: lines(v.never_claim), cta: v.cta ?? '',
    look: c.visual?.look ?? '', palette: c.visual?.palette ?? '', tts_voice: c.tts_voice ?? '',
    hashtags: (c.hashtags ?? []).join(' '), notes: c.notes ?? '',
    d_audience: d.audience ?? '', d_duration_s: d.duration_s ? String(d.duration_s) : '', d_character: d.character ?? '',
    d_music: d.music_track ? `track:${d.music_track}` : d.music ?? '', d_auto_approve: !!d.auto_approve,
    made_for_kids: !!c.made_for_kids,
  };
}

export function defaultsOf(f: ChannelForm): ChannelDefaults {
  const d: ChannelDefaults = {};
  if (f.d_audience.trim()) d.audience = f.d_audience.trim();
  const n = Number(f.d_duration_s);
  if (Number.isInteger(n) && n >= 15 && n <= 180) d.duration_s = n;
  if (f.d_character) d.character = f.d_character;
  if (f.d_music.startsWith('track:')) { d.music = 'library'; d.music_track = f.d_music.slice(6); }
  else if (f.d_music === 'ai' || f.d_music === 'library') d.music = f.d_music;
  if (f.d_auto_approve) d.auto_approve = true;
  return d;
}

export function profileOf(f: ChannelForm): ChannelProfile {
  const list = (s: string) => s.split('\n').map((x) => x.trim()).filter(Boolean);
  const tags = f.hashtags.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean).map((x) => `#${x.replace(/^#+/, '').toLowerCase()}`);
  return {
    name: f.name, handle: f.handle || '', audience: f.audience,
    voice: { tone: f.tone, words_use: list(f.words_use), words_never: list(f.words_never), never_claim: list(f.never_claim), cta: f.cta || '' },
    visual: { look: f.look || '', palette: f.palette || '' },
    tts_voice: f.tts_voice || null, hashtags: tags, notes: f.notes || '', defaults: defaultsOf(f),
    ...(f.made_for_kids ? { made_for_kids: true } : {}),      // only said when on: other profiles keep their shape
  };
}

/** what the form must have before saving (the HTML form's required / minlength) */
export function checkChannel(f: ChannelForm): string | null {
  if (!f.name.trim()) return 'Nhập tên kênh.';
  if (f.audience.trim().length < 3) return 'Khán giả: ít nhất 3 ký tự.';
  if (f.tone.trim().length < 3) return 'Giọng điệu: ít nhất 3 ký tự.';
  return null;
}

/** "## 2026-12-01 · #0003 · title\n- a\n- b" → {head, items} */
export function learningOf(entry: string): { head: string; items: string[] } {
  const [head = '', ...rest] = entry.split('\n');
  return { head: head.replace(/^##\s*/, ''), items: rest.filter((x) => x.trim()).map((x) => x.replace(/^-\s*/, '')) };
}
