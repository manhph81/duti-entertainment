// Thư viện nhạc as data (MusicView.js): which jobs can take a track, the suggested cut, "0:45" → seconds.
import type { JobCard, MusicSuggest } from '@/api/types';

import { duration } from './format';

export const MUSIC_ACCEPT = '.mp3,.m4a,.wav,.aac,.flac,.ogg,audio/*';
export const MUSIC_MAX_MB = 50;

/** a running job is busy, a cancelled one is over: neither takes a new track */
export const cutJobs = (jobs: JobCard[]) => jobs.filter((j) => !['running', 'cancelled'].includes(j.view));

/** "0:45" / "45" / "1:05.5" → seconds; '' or not a time → null (the server checks again: parse_time) */
export function clockSeconds(v: string): number | null {
  const t = v.trim();
  if (!t) return null;
  if (!/^\d+(?::\d{1,2})?(?:\.\d+)?$/.test(t)) return null;
  const [m, s] = t.split(':');
  return s === undefined ? Number(m) : Number(m) * 60 + Number(s);
}

/** the start / length fields filled from a suggestion */
export const suggestFields = (sg: MusicSuggest) => ({ start: duration(sg.from_s), length: String(Math.round(sg.length_s)) });

export const suggestText = (sg: MusicSuggest) =>
  `Gợi ý: ${sg.label} — ${sg.reason} · video cần ~${Math.round(sg.needed_s)}s nhạc, bài dài ${duration(sg.total_s)}`;

/** task music_use params: only what was typed (taskParams drops empty values) */
export const musicUseParams = (job: string, name: string, start: string, length: string) =>
  ({ job, name, start: start.trim(), length: length.trim() });
