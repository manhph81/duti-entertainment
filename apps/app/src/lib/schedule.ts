// Hẹn giờ đăng (SchedulePicker.js of the old UI, PB7): a time typed ("26/11 19:00", "mai 8h", "tối nay 9h"), picked or
// one click on a preset. Values are local wall-clock "YYYY-MM-DDTHH:mm" (the server reads them in publish.timezone).
// Also the series auto-publish table (PublishSchedule.js, PB8). `now` defaults to the clock: callers in render pass none.
import type { SeriesPublishRow, SeriesPublishView } from '@/api/types';

import type { Tone } from './format';

export const MIN_LEAD_MIN = 15;
const DAYS = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
const pad = (n: number) => String(n).padStart(2, '0');

export function toLocal(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fromLocal(s: string | null | undefined): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(s || '');
  return m ? new Date(+m[1]!, +m[2]! - 1, +m[3]!, +m[4]!, +m[5]!) : null;
}

function valid(y: number, mo: number, d: number, h: number, mi: number): Date | null {
  const t = new Date(y, mo - 1, d, h, mi);
  return t.getFullYear() === y && t.getMonth() === mo - 1 && t.getDate() === d && h < 24 && mi < 60 ? t : null;
}

/**
 * typed text → "YYYY-MM-DDTHH:mm" or null. Day first (Vietnamese): 26/11/2026 19:00 · 26-11 19h30 · 2026-11-26 19:00 ·
 * 19:00 / 19h (today, or tomorrow if already past) · mai 8h · nay 20h · tối nay 9h (→ 21:00) · sáng mai 8:30
 */
export function parseWhen(text: string, now: Date = new Date()): string | null {
  let s = String(text || '').trim().toLowerCase().normalize('NFC').replace(/\s+/g, ' ');
  if (!s) return null;
  if (/^\d{4}-\d{2}-\d{2}t\d{2}:\d{2}/.test(s)) s = s.replace('t', ' ');
  let day: [number, number, number] | null = null;
  let auto = false;
  const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})\s*(.*)$/.exec(s);
  const dmy = /^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?\s*(.*)$/.exec(s);
  let rest = s;
  if (iso) {
    day = [+iso[1]!, +iso[2]!, +iso[3]!];
    rest = iso[4]!;
  } else if (dmy) {
    const y = dmy[3] ? (dmy[3].length === 2 ? 2000 + +dmy[3] : +dmy[3]) : now.getFullYear();
    day = [y, +dmy[2]!, +dmy[1]!];
    rest = dmy[4]!;
  } else {
    const rel = /^(?:(sáng|trưa|chiều|tối|đêm)\s+)?(ngày mai|mai|hôm nay|nay)\b\s*(.*)$/.exec(s)
      || /^(?:(sáng|trưa|chiều|tối|đêm)\s+)()(.*)$/.exec(s);
    const part = rel ? rel[1] : null;
    const which = rel ? rel[2] ?? '' : '';
    rest = rel ? rel[3] ?? '' : s;
    const base = new Date(now.getFullYear(), now.getMonth(), now.getDate() + (which.includes('mai') ? 1 : 0));
    day = [base.getFullYear(), base.getMonth() + 1, base.getDate()];
    rest = `${rest}${part ? ` @${part}` : ''}`;
    if (!which) auto = true;                                       // only a time: today, or tomorrow when past
  }
  const tm = /^(?:lúc\s*)?(\d{1,2})(?:\s*(?::|h|g|giờ)\s*(\d{1,2})?)?\s*(?:phút)?\s*(?:@(sáng|trưa|chiều|tối|đêm))?$/.exec(rest.trim() || '19:00');
  if (!tm) return null;
  let h = +tm[1]!;
  const mi = tm[2] ? +tm[2] : 0;
  const part = tm[3];
  if ((part === 'chiều' || part === 'tối') && h < 12) h += 12;
  if (part === 'đêm' && h >= 6 && h < 12) h += 12;
  let t = valid(day[0], day[1], day[2], h, mi);
  if (!t) return null;
  if (auto && t <= now) t = new Date(t.getTime() + 86400000);
  return toLocal(t);
}

/** "Thứ Năm, 26/11/2026 · 19:00" */
export function fmtWhen(local: string): string {
  const d = fromLocal(local);
  return d ? `${DAYS[d.getDay()]}, ${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} · ${pad(d.getHours())}:${pad(d.getMinutes())}` : '';
}

/** "26/11/2026 19:00" (the text box) */
export function fmtInput(local: string): string {
  const d = fromLocal(local);
  return d ? `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}` : '';
}

/** "còn 2 ngày 3 giờ" · "đã qua" */
export function relative(local: string, now: Date = new Date()): string {
  const d = fromLocal(local);
  if (!d) return '';
  let min = Math.round((d.getTime() - now.getTime()) / 60000);
  if (min <= 0) return 'đã qua';
  const days = Math.floor(min / 1440);
  min -= days * 1440;
  const hours = Math.floor(min / 60);
  min -= hours * 60;
  return `còn ${[days && `${days} ngày`, hours && `${hours} giờ`, (!days && min) && `${min} phút`].filter(Boolean).join(' ') || '1 phút'}`;
}

export function tooSoon(local: string, now: Date = new Date()): boolean {
  const d = fromLocal(local);
  return !!d && d.getTime() - now.getTime() < MIN_LEAD_MIN * 60000;
}

export function presets(now: Date = new Date()): { label: string; value: string }[] {
  const at = (addDays: number, h: number, m = 0) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + addDays, h, m);
  const soon = new Date(Math.ceil((now.getTime() + 3600000) / 300000) * 300000);   // +1 h, on a 5-minute mark
  const out = [{ label: 'Sau 1 giờ', value: toLocal(soon) }];
  for (const [label, d] of [['Tối nay 19:00', at(0, 19)], ['Tối nay 21:00', at(0, 21)], ['Sáng mai 08:00', at(1, 8)],
    ['Trưa mai 12:00', at(1, 12)], ['Tối mai 19:00', at(1, 19)]] as [string, Date][]) {
    if (d.getTime() - now.getTime() >= MIN_LEAD_MIN * 60000) out.push({ label, value: toLocal(d) });
  }
  return out;
}

// ---- series auto-publish (PB8)
export const PLATFORM_LABEL: Record<string, string> = { youtube: 'YouTube', facebook: 'Facebook', tiktok: 'TikTok' };
export const PLATFORMS = ['youtube', 'facebook', 'tiktok'];

export const POST_STATE: Record<string, [string, Tone]> = {
  uploading: ['đang tải', 'amber'],
  processing: ['đang xử lý', 'sky'],
  scheduled: ['đã hẹn', 'indigo'],
  inbox: ['hộp nháp TikTok', 'indigo'],
  published: ['đã đăng', 'emerald'],
  failed: ['lỗi', 'red'],
  cancelled: ['đã huỷ', 'gray'],
};

/** "T5, 26/11 19:00" from an ISO time */
export const when = (iso: string | null | undefined) =>
  (iso ? new Date(iso).toLocaleString('vi-VN', { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');

/** a scheduled episode with a platform missing / failed / cancelled → offer retry / skip */
export function problem(row: SeriesPublishRow, platforms: string[]): boolean {
  if (!row.fixed) return false;
  return platforms.some((p) => !row.posts?.[p] || ['failed', 'cancelled'].includes(row.posts[p]!.state));
}

/** the saved start time → the picker's local value */
export const startOf = (v: SeriesPublishView | null | undefined) => (v?.settings?.start ? toLocal(new Date(v.settings.start)) : '');
