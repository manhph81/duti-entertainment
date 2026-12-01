// Formatting helpers shared by components (Vietnamese labels).

export function duration(seconds) {
  if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return '';
  const s = Math.round(Number(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function timeAgo(unixSeconds, now = Date.now() / 1000) {
  if (!unixSeconds) return '';
  const d = Math.max(0, now - unixSeconds);
  if (d < 60) return 'vừa xong';
  if (d < 3600) return `${Math.floor(d / 60)} phút trước`;
  if (d < 86400) return `${Math.floor(d / 3600)} giờ trước`;
  if (d < 86400 * 30) return `${Math.floor(d / 86400)} ngày trước`;
  return new Date(unixSeconds * 1000).toLocaleDateString('vi-VN');
}

// 929 → "15 phút", 4000 → "1 giờ 7 phút", 40 → "40 giây"
export function span(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s < 60) return `${s} giây`;
  const m = Math.round(s / 60);
  return m < 60 ? `${m} phút` : `${Math.floor(m / 60)} giờ${m % 60 ? ` ${m % 60} phút` : ''}`;
}

// 63103 → "63.1k", 1250000 → "1.25M"
export function tokens(n) {
  const v = Number(n) || 0;
  return v >= 1e6 ? `${(v / 1e6).toFixed(2)}M` : v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v);
}

// card / drawer: "⏱ 15 phút · chờ 4 phút · 🔤 63.1k token · $0.12" (studio/usage.py, store events). "chờ" = waited for
// you (duyệt), the agent chat or a quota — not machine time.
export function costLine(card) {
  const t = card?.timing;
  const u = card?.usage;
  const parts = [];
  if (t) parts.push(`⏱ ${span(t.total_s)}${t.done ? '' : ' (đang chạy)'}${t.wait_s >= 60 ? ` · chờ ${span(t.wait_s)}` : ''}`);
  if (u) parts.push(`🔤 ${u.tokens ? `${tokens(u.tokens)} token` : 'chưa rõ token'}${u.cost_usd ? ` · $${u.cost_usd.toFixed(2)}` : ''}`);
  return parts.join(' · ');
}

export function costTitle(card) {
  const t = card?.timing;
  const u = card?.usage;
  return [t ? `Từ lúc tạo tới ${t.done ? 'lúc xong' : 'giờ'}: ${span(t.total_s)} — máy làm ${span(t.work_s)}, chờ (duyệt / quota / agent) ${span(t.wait_s)}` : '',
    u ? `${u.calls} lần gọi model · ${tokens(u.input_tokens)} vào + ${tokens(u.output_tokens)} ra${u.no_count ? ` · ${u.no_count} lần không rõ token` : ''}` : '',
    u ? Object.entries(u.by_stage || {}).map(([k, v]) => `${STAGES[k] || k}: ${v.calls} lần, ${tokens(v.tokens)}`).join(' · ') : '',
    u?.models?.length ? `Model: ${u.models.map((m) => m.split(':').slice(2).join(':') || m).join(', ')}` : ''].filter(Boolean).join('\n');
}

// videos today vs STUDIO_MAX_VIDEOS_PER_DAY (limit null = no limit): "2/5" · "2"; full = a new job waits until tomorrow
export const quotaText = (q) => (q ? (q.limit == null ? `${q.today}` : `${q.today}/${q.limit}`) : '…');
export const quotaFull = (q) => !!q && q.limit != null && q.today >= q.limit;

export function bytes(n) {
  if (!n && n !== 0) return '';
  const u = ['B', 'KB', 'MB', 'GB'];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i += 1; }
  return `${v.toFixed(i ? 1 : 0)} ${u[i]}`;
}

// UI tabs (gateway/api.py TABS) → label + colour classes, used by StatusTabs / StatusBadge / Topbar.
export const VIEWS = {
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

export const STAGES = {
  intake: 'Brief', research: 'Research', proposal: 'Góc video', script: 'Kịch bản', scene_plan: 'Cảnh',
  assets: 'Giọng · ảnh · nhạc', edit: 'Dựng', compose: 'Render', package: 'Caption',
};

// Static class strings so Tailwind CDN can see them (no dynamic `bg-${tone}-500`).
export const TONES = {
  gray: 'bg-gray-500/15 text-gray-300 border-gray-500/30',
  indigo: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  sky: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  orange: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  emerald: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  red: 'bg-red-500/15 text-red-300 border-red-500/30',
};
