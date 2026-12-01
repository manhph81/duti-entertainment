// Formatting helpers shared by screens (Vietnamese labels) — same output as ui/js/util/format.js.
import type { JobDetail, JobView, StatusResponse } from '@/api/types';

/** 75 → "1:15" */
export function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return '';
  const s = Math.round(Number(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function timeAgo(unixSeconds: number | null | undefined, now = Date.now() / 1000): string {
  if (!unixSeconds) return '';
  const d = Math.max(0, now - unixSeconds);
  if (d < 60) return 'vừa xong';
  if (d < 3600) return `${Math.floor(d / 60)} phút trước`;
  if (d < 86400) return `${Math.floor(d / 3600)} giờ trước`;
  if (d < 86400 * 30) return `${Math.floor(d / 86400)} ngày trước`;
  return new Date(unixSeconds * 1000).toLocaleDateString('vi-VN');
}

/** 929 → "15 phút", 4000 → "1 giờ 7 phút", 40 → "40 giây" */
export function span(seconds: number | null | undefined): string {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s < 60) return `${s} giây`;
  const m = Math.round(s / 60);
  return m < 60 ? `${m} phút` : `${Math.floor(m / 60)} giờ${m % 60 ? ` ${m % 60} phút` : ''}`;
}

/** 63103 → "63.1k", 1250000 → "1.25M" */
export function tokens(n: number | null | undefined): string {
  const v = Number(n) || 0;
  return v >= 1e6 ? `${(v / 1e6).toFixed(2)}M` : v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v);
}

type Costed = Pick<JobDetail['card'], 'timing' | 'usage'>;

/** "⏱ 15 phút · chờ 4 phút · 🔤 63.1k token · $0.12" — "chờ" = waited for you / the agent chat / a quota. */
export function costLine(card: Partial<Costed> | null | undefined): string {
  const t = card?.timing;
  const u = card?.usage;
  const parts: string[] = [];
  if (t) parts.push(`⏱ ${span(t.total_s)}${t.done ? '' : ' (đang chạy)'}${t.wait_s >= 60 ? ` · chờ ${span(t.wait_s)}` : ''}`);
  if (u) parts.push(`🔤 ${u.tokens ? `${tokens(u.tokens)} token` : 'chưa rõ token'}${u.cost_usd ? ` · $${u.cost_usd.toFixed(2)}` : ''}`);
  return parts.join(' · ');
}

/** videos today vs the daily limit (null = none): "2/5" · "2" */
export const quotaText = (q: StatusResponse['quota']) => (q ? (q.limit == null ? `${q.today ?? 0}` : `${q.today ?? 0}/${q.limit}`) : '…');
export const quotaFull = (q: StatusResponse['quota']) => !!q && q.limit != null && (q.today ?? 0) >= q.limit;

export type Tone = 'gray' | 'indigo' | 'sky' | 'amber' | 'orange' | 'emerald' | 'red';

/** Tabs of "Video của tôi" (services/bff/api.py TABS) → label + colour. */
export const VIEWS: Record<JobView, { label: string; tone: Tone }> = {
  all: { label: 'Tất cả', tone: 'gray' },
  running: { label: 'Đang chạy', tone: 'indigo' },
  pending: { label: 'Đang chờ', tone: 'sky' },
  review: { label: 'Chờ duyệt', tone: 'amber' },
  paused: { label: 'Tạm dừng', tone: 'orange' },
  done: { label: 'Hoàn tất', tone: 'emerald' },
  failed: { label: 'Lỗi', tone: 'red' },
  draft: { label: 'Nháp', tone: 'gray' },
  cancelled: { label: 'Đã huỷ', tone: 'gray' },
};

export const STAGES: Record<string, string> = {
  intake: 'Brief', research: 'Research', proposal: 'Góc video', script: 'Kịch bản', scene_plan: 'Cảnh',
  assets: 'Giọng · ảnh · nhạc', edit: 'Dựng', compose: 'Render', package: 'Caption',
  animation_plan: 'Phân cảnh', voices: 'Giọng đọc', render: 'Render',
  source: 'Nguồn video', lines: 'Khúc đọc', align: 'Khớp chữ',      // story-dub (ADR-0059)
};

/** pipelines/animation.yaml: `compose` builds the cartoon's page (services/media/puppet), `render` makes the video. */
const ANIM_STAGES: Record<string, string> = { compose: 'Dựng trang', render: 'Render video' };
/** pipelines/story-dub.yaml (ADR-0059) */
const DUB_STAGES: Record<string, string> = { render: 'Render video' };

export const stageLabel = (stage: string | null | undefined, pipeline?: string | null) =>
  (stage ? (pipeline === 'animation' ? ANIM_STAGES[stage] : pipeline === 'story-dub' ? DUB_STAGES[stage] : undefined) ?? STAGES[stage] ?? stage : '');

/** Static class strings per tone (NativeWind sees whole class names only). */
export const TONE_CLASS: Record<Tone, { box: string; text: string }> = {
  gray: { box: 'border-slate-500/30 bg-slate-500/15', text: 'text-slate-600 dark:text-slate-300' },
  indigo: { box: 'border-indigo-500/30 bg-indigo-500/15', text: 'text-indigo-600 dark:text-indigo-300' },
  sky: { box: 'border-sky-500/30 bg-sky-500/15', text: 'text-sky-600 dark:text-sky-300' },
  amber: { box: 'border-amber-500/30 bg-amber-500/15', text: 'text-amber-700 dark:text-amber-300' },
  orange: { box: 'border-orange-500/30 bg-orange-500/15', text: 'text-orange-600 dark:text-orange-300' },
  emerald: { box: 'border-emerald-500/30 bg-emerald-500/15', text: 'text-emerald-700 dark:text-emerald-300' },
  red: { box: 'border-red-500/30 bg-red-500/15', text: 'text-red-600 dark:text-red-300' },
};

/** "3" or "#0003" → "0003"; anything else → null (quick search, queue filter). */
export function jobIdOf(text: string): string | null {
  const id = text.trim().replace(/^#/, '');
  return /^\d{1,4}$/.test(id) ? id.padStart(4, '0') : null;
}

/** Research URLs come from model output: only http(s), never javascript: / data: (AGENTS.md rule 10). */
export const safeUrl = (u: unknown): string => (typeof u === 'string' && /^https?:\/\//i.test(u.trim()) ? u.trim() : '');

/** 1536 → "1.5 KB" (bytes of ui/js/util/format.js) */
export function bytes(n: number | null | undefined): string {
  if (!n && n !== 0) return '';
  const u = ['B', 'KB', 'MB', 'GB'];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i += 1; }
  return `${v.toFixed(i ? 1 : 0)} ${u[i]}`;
}
