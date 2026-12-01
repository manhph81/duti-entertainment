// Karaoke history (tab Tách beat): every take of every song, filtered by the day it was sung (from … to) and by
// singer, with the average score per singer. Data: GET /api/beat-history (studio/tools/beat.history).

import { html } from '../../util/html.js';
import { on, setHTML } from '../../util/dom.js';
import { duration } from '../../util/format.js';
import { beat, beatTakeUrl } from '../../api.js';
import { Spinner } from '../EmptyState.js';

const input = 'px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-300 dark:border-gray-700';
const chip = 'px-2.5 py-1 rounded-full text-xs border';

// local day "YYYY-MM-DD" (not UTC: a take sung at 23:30 belongs to that evening)
export function dayStr(d = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function preset(name, now = new Date()) {
  const back = (days) => { const d = new Date(now); d.setDate(d.getDate() - days); return dayStr(d); };
  if (name === 'today') return { day_from: dayStr(now), day_to: dayStr(now) };
  if (name === '7d') return { day_from: back(6), day_to: dayStr(now) };
  if (name === '30d') return { day_from: back(29), day_to: dayStr(now) };
  return { day_from: '', day_to: '' };
}

const PRESETS = [['today', 'Hôm nay'], ['7d', '7 ngày'], ['30d', '30 ngày'], ['all', 'Tất cả']];

export function whichPreset(f, now = new Date()) {
  return (PRESETS.find(([k]) => { const p = preset(k, now); return p.day_from === (f.day_from || '') && p.day_to === (f.day_to || ''); }) || [''])[0];
}

const when = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso || '') : `${dayStr(d).split('-').reverse().join('/')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

const scoreCls = (v) => (v === null || v === undefined ? 'text-gray-400'
  : v >= 80 ? 'text-emerald-600 dark:text-emerald-400' : v >= 60 ? 'text-amber-600 dark:text-amber-400' : 'text-red-600 dark:text-red-400');

export function Filters(f, names = []) {
  const cur = whichPreset(f);
  return html`
    <div class="flex flex-wrap items-end gap-2">
      <div class="flex gap-1.5">${PRESETS.map(([k, label]) => html`<button data-hist-preset="${k}"
        class="${chip} ${cur === k ? 'bg-indigo-600 text-white border-indigo-600' : 'border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800'}">${label}</button>`)}</div>
      <label class="text-xs text-gray-500 space-y-0.5"><span class="block">Từ ngày</span><input type="date" data-hist="day_from" value="${f.day_from || ''}" class="${input}"></label>
      <label class="text-xs text-gray-500 space-y-0.5"><span class="block">Đến ngày</span><input type="date" data-hist="day_to" value="${f.day_to || ''}" class="${input}"></label>
      <label class="text-xs text-gray-500 space-y-0.5"><span class="block">Người hát</span>
        <select data-hist="singer" class="${input}"><option value="">Tất cả</option>${names.map((n) => html`<option value="${n}" ${f.singer === n ? 'selected' : ''}>${n}</option>`)}</select></label>
    </div>`;
}

export function StatsTable(singers) {
  if (!singers.length) return '';
  return html`
    <div class="overflow-x-auto"><table class="w-full text-sm">
      <thead class="text-xs text-gray-500 text-left"><tr><th class="py-1.5 pr-3">#</th><th class="pr-3">Người hát</th><th class="pr-3 text-right">Số lần</th>
        <th class="pr-3 text-right">Đã chấm</th><th class="pr-3 text-right">Điểm TB</th><th class="pr-3 text-right">Cao nhất</th><th class="text-right">Lần cuối</th></tr></thead>
      <tbody class="divide-y divide-gray-100 dark:divide-gray-800">${singers.map((s, i) => html`
        <tr><td class="py-1.5 pr-3 text-gray-400">${i === 0 && s.avg !== null ? '🏆' : i + 1}</td>
          <td class="pr-3"><button data-hist-singer="${s.singer}" class="font-medium hover:text-indigo-500">${s.singer}</button></td>
          <td class="pr-3 text-right tabular-nums">${s.takes}</td><td class="pr-3 text-right tabular-nums">${s.scored}</td>
          <td class="pr-3 text-right font-semibold tabular-nums ${scoreCls(s.avg)}">${s.avg === null ? '—' : s.avg.toFixed(1)}</td>
          <td class="pr-3 text-right tabular-nums ${scoreCls(s.best)}">${s.best ?? '—'}</td>
          <td class="text-right text-xs text-gray-500">${when(s.last_at)}</td></tr>`)}</tbody></table></div>`;
}

export function HistoryTable(rows) {
  if (!rows.length) return html`<p class="text-sm text-gray-500 py-4 text-center">Không có lần hát nào trong khoảng này.</p>`;
  return html`
    <div class="overflow-x-auto"><table class="w-full text-sm">
      <thead class="text-xs text-gray-500 text-left"><tr><th class="py-1.5 pr-3">Ngày hát</th><th class="pr-3">Người hát</th><th class="pr-3">Bài</th>
        <th class="pr-3 text-right">Điểm</th><th class="pr-3 text-right whitespace-nowrap">Cao độ · Nhịp · Đủ</th><th class="pr-3">Đoạn</th><th>Nghe</th></tr></thead>
      <tbody class="divide-y divide-gray-100 dark:divide-gray-800">${rows.map((r) => html`
        <tr><td class="py-1.5 pr-3 whitespace-nowrap text-xs">${when(r.created_at)}</td><td class="pr-3">${r.singer}</td>
          <td class="pr-3 max-w-[16rem] truncate"><a href="#/beat/${encodeURIComponent(r.id)}/sing" class="hover:text-indigo-500" title="${r.title}">${r.title}</a> <span class="text-xs text-gray-400">#${r.n}</span></td>
          <td class="pr-3 text-right font-bold tabular-nums ${scoreCls(r.total)}">${r.total ?? '—'}</td>
          <td class="pr-3 text-right text-xs tabular-nums text-gray-500">${r.pitch ?? '—'} · ${r.rhythm ?? '—'} · ${r.completeness ?? '—'}</td>
          <td class="pr-3 text-xs text-gray-500 whitespace-nowrap">${duration(r.start_s)} +${duration(r.duration_s)}</td>
          <td><audio src="${beatTakeUrl(r.id, r.n, r.has_mix ? 'mix' : 'take')}" controls preload="none" class="h-8 w-40"></audio></td></tr>`)}</tbody></table></div>`;
}

export function HistoryView(data, f) {
  const scored = data.rows.filter((r) => r.total !== null && r.total !== undefined);
  const avg = scored.length ? (scored.reduce((a, r) => a + r.total, 0) / scored.length).toFixed(1) : '—';
  return html`
    <div class="space-y-4">
      ${Filters(f, data.names)}
      <div class="text-xs text-gray-500">${data.rows.length} lần hát · ${scored.length} đã chấm · điểm TB chung <b>${avg}</b></div>
      ${data.singers.length ? html`<div><h4 class="text-xs font-semibold uppercase tracking-wide text-gray-500 mb-1">Điểm trung bình theo người hát</h4>${StatsTable(data.singers)}</div>` : ''}
      <div><h4 class="text-xs font-semibold uppercase tracking-wide text-gray-500 mb-1">Các lần hát</h4>${HistoryTable(data.rows)}</div>
    </div>`;
}

// state survives the tab re-rendering itself (the song list polls while a task runs)
export function createHistory(root, ctx) {
  let f = { day_from: '', day_to: '', singer: '' };
  let data = null;
  let box = null;
  const draw = () => { if (box) setHTML(box, data ? HistoryView(data, f) : Spinner()); };
  async function reload() {
    try { data = await beat.history(f); } catch (e) { ctx.toast(e.message, { type: 'error' }); }
    draw();
  }
  const offs = [
    on(root, 'click', '[data-hist-preset]', (e, b) => { f = { ...f, ...preset(b.dataset.histPreset) }; reload(); }),
    on(root, 'click', '[data-hist-singer]', (e, b) => { f = { ...f, singer: f.singer === b.dataset.histSinger ? '' : b.dataset.histSinger }; reload(); }),
    on(root, 'change', '[data-hist]', (e, el) => { f = { ...f, [el.dataset.hist]: el.value }; reload(); }),
  ];
  return {
    mount(el) { box = el; draw(); },
    reload,
    off() { offs.forEach((o) => o()); },
  };
}
