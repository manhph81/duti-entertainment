// Tự đăng chọn lúc tạo video (ADR-0036): the form part → PublishAutoBody of POST /api/jobs, and the job page's state.
import type { AutoPublishView, PublishAutoBody } from '@/api/types';

export const AUTO_PLATFORMS = [
  { id: 'youtube', label: 'YouTube Shorts' },
  { id: 'facebook', label: 'Facebook Reels' },
  { id: 'tiktok', label: 'TikTok' },
] as const;

export const YT_PRIVACY = [
  { value: '', label: 'Theo mặc định của studio' },
  { value: 'public', label: 'Công khai' },
  { value: 'unlisted', label: 'Không công khai (có link)' },
  { value: 'private', label: 'Riêng tư' },
];

export interface AutoPublishDraft { on: boolean; platforms: string[]; youtube: string; scheduling: boolean; at: string }

export const AUTO_OFF: AutoPublishDraft = { on: false, platforms: ['youtube', 'facebook', 'tiktok'], youtube: '', scheduling: false, at: '' };

/** '' = fine */
export function autoPublishError(d: AutoPublishDraft): string {
  if (!d.on) return '';
  if (!d.platforms.length) return 'Tự đăng: chọn ít nhất một nền tảng.';
  if (d.scheduling && !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(d.at)) return 'Tự đăng: chọn giờ hẹn.';
  return '';
}

export function autoPublishBody(d: AutoPublishDraft): PublishAutoBody | null {
  if (!d.on) return null;
  const body: PublishAutoBody = { platforms: AUTO_PLATFORMS.map((p) => p.id).filter((p) => d.platforms.includes(p)) };
  if (d.youtube && body.platforms.includes('youtube')) body.privacy = { youtube: d.youtube };
  if (d.scheduling && d.at) body.at = d.at;
  return body;
}

export const togglePlatform = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);


const NAME: Record<string, string> = { youtube: 'YouTube', facebook: 'Facebook', tiktok: 'TikTok' };
export const platformNames = (ps: string[] | undefined) => (ps ?? []).map((p) => NAME[p] ?? p).join(' · ');

/** the line on the job page + whether "Duyệt & đăng" is offered */
export function autoPublishLine(v: AutoPublishView | undefined): { text: string; approve: boolean; tone: 'info' | 'warn' | 'ok' } | null {
  if (!v || !v.enabled) return null;
  const to = platformNames(v.platforms);
  const when = v.at ? ` · hẹn ${v.at.replace('T', ' ')}` : '';
  switch (v.state) {
    case 'started': return { text: `Đã giao đăng lên ${to}${when} — xem tiến trình trong Đăng bài.`, approve: false, tone: 'ok' };
    case 'blocked': return { text: `Tự đăng dừng: ${v.note || 'kiểm tra trước khi đăng chưa đạt'} — mở Đăng bài để xử lý.`, approve: false, tone: 'warn' };
    default:
      if (v.approved_by === 'human' || v.final_by_human) return { text: `Đã duyệt — studio đang đăng lên ${to}${when} (≤ 30 giây).`, approve: false, tone: 'ok' };
      if (v.done) return { text: `Video xong. Xem video rồi bấm “Duyệt & đăng” để đăng lên ${to}${when}.`, approve: true, tone: 'info' };
      return { text: `Tự đăng lên ${to}${when} — khi video xong, bạn xem rồi bấm “Duyệt & đăng”.`, approve: false, tone: 'info' };
  }
}

// ---- series: the PB8 settings (PUT /api/series/{sid}/publish) chosen in the create form, sent right after the series is made
export interface SeriesAutoDraft {
  on: boolean; platforms: string[]; interval_h: string; when: 'all_done' | 'rolling'; playlist: boolean; start: string; confirmed: boolean;
}

export const SERIES_AUTO_OFF: SeriesAutoDraft = {
  on: false, platforms: ['youtube', 'facebook', 'tiktok'], interval_h: '3', when: 'all_done', playlist: true, start: '', confirmed: false,
};

/** '' = fine */
export function seriesAutoError(d: SeriesAutoDraft): string {
  if (!d.on) return '';
  if (!d.platforms.length) return 'Tự đăng các tập: chọn ít nhất một nền tảng.';
  const h = Number(d.interval_h);
  if (!Number.isFinite(h) || h < 0.5 || h > 48) return 'Tự đăng các tập: cách nhau 0.5–48 giờ.';
  if (!d.confirmed) return 'Tự đăng các tập: tick ô cho phép tự đăng (đã đọc checklist).';
  return '';
}

export function seriesAutoBody(d: SeriesAutoDraft) {
  return { auto: true, platforms: AUTO_PLATFORMS.map((p) => p.id).filter((p) => d.platforms.includes(p)), interval_h: Number(d.interval_h),
    when: d.when, playlist: d.playlist, confirmed: true, start: d.start || null };
}
