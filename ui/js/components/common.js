// Small shared building blocks for the overview pages (Dashboard, Queue, Characters, Music, Voices, System).
// Copy buttons use data-copy="<text>" — app.js handles them once for the whole page.

import { html, cls } from '../util/html.js';
import { STAGES, timeAgo } from '../util/format.js';
import { StatusBadge } from './StatusBadge.js';

export function PageHeader(title, subtitle = '', right = '') {
  return html`
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">${title}</h2>
        ${subtitle ? html`<p class="text-sm text-gray-500">${subtitle}</p>` : ''}
      </div>
      ${right}
    </div>`;
}

export function Card(title, body, { icon = '', right = '', extra = '' } = {}) {
  return html`
    <section class="${cls('rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900', extra)}">
      ${title ? html`
        <div class="flex items-center justify-between gap-2 px-4 py-2.5 border-b border-gray-200 dark:border-gray-800">
          <h3 class="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
            ${icon ? html`<i data-lucide="${icon}" class="w-4 h-4"></i>` : ''}${title}</h3>
          ${right}
        </div>` : ''}
      <div class="p-4 text-sm text-gray-700 dark:text-gray-300">${body}</div>
    </section>`;
}

const TONE = {
  indigo: 'text-indigo-500 bg-indigo-500/10', emerald: 'text-emerald-500 bg-emerald-500/10', amber: 'text-amber-500 bg-amber-500/10',
  red: 'text-red-500 bg-red-500/10', gray: 'text-gray-500 bg-gray-500/10', sky: 'text-sky-500 bg-sky-500/10',
};

export function StatCard({ icon, label, value, hint = '', tone = 'indigo', href = '' }) {
  const body = html`
    <div class="flex items-start gap-3">
      <div class="${cls('w-10 h-10 rounded-lg flex items-center justify-center shrink-0', TONE[tone] || TONE.indigo)}"><i data-lucide="${icon}" class="w-5 h-5"></i></div>
      <div class="min-w-0">
        <div class="text-xs text-gray-500">${label}</div>
        <div class="text-2xl font-semibold text-gray-900 dark:text-gray-100 leading-tight">${value}</div>
        ${hint ? html`<div class="text-xs text-gray-500 truncate" title="${hint}">${hint}</div>` : ''}
      </div>
    </div>`;
  const box = 'block rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4';
  return href ? html`<a href="${href}" class="${box} hover:border-indigo-500/50 transition">${body}</a>` : html`<div class="${box}">${body}</div>`;
}

export function KeyValue(rows) {
  return html`
    <dl class="grid grid-cols-[minmax(7rem,12rem)_1fr] gap-x-4 gap-y-2">
      ${rows.filter((r) => r && r[1] !== undefined && r[1] !== null && r[1] !== '').map(([k, v]) => html`
        <dt class="text-gray-500">${k}</dt><dd class="min-w-0 break-words text-gray-800 dark:text-gray-200">${v}</dd>`)}
    </dl>`;
}

export function CommandBlock(cmd, note = '') {
  return html`
    <div class="space-y-1">
      ${note ? html`<div class="text-xs text-gray-500">${note}</div>` : ''}
      <div class="flex items-center gap-2 rounded-lg bg-gray-100 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 px-3 py-2">
        <code class="flex-1 min-w-0 text-xs font-mono text-gray-800 dark:text-gray-200 break-all">${cmd}</code>
        <button data-copy="${cmd}" title="Sao chép" class="p-1 rounded text-gray-400 hover:text-gray-900 dark:hover:text-gray-100"><i data-lucide="copy" class="w-3.5 h-3.5"></i></button>
      </div>
    </div>`;
}

export function JobTable(jobs, { empty = 'Không có job nào.' } = {}) {
  if (!jobs.length) return html`<p class="text-sm text-gray-500">${empty}</p>`;
  return html`
    <div class="overflow-x-auto -mx-4">
      <table class="w-full text-sm">
        <thead class="text-xs text-gray-500"><tr class="text-left">
          <th class="px-4 py-2 font-medium">Job</th><th class="py-2 font-medium">Chủ đề</th><th class="py-2 font-medium">Trạng thái</th>
          <th class="py-2 font-medium">Bước</th><th class="py-2 font-medium">Tiến độ</th><th class="px-4 py-2 font-medium text-right">Cập nhật</th>
        </tr></thead>
        <tbody>
          ${jobs.map((j) => html`
            <tr class="border-t border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/40">
              <td class="px-4 py-2 font-mono text-xs"><a href="#/videos/${j.id}" class="text-indigo-600 dark:text-indigo-400 hover:underline">#${j.id}</a></td>
              <td class="py-2 pr-3 max-w-xs truncate" title="${j.topic}">${j.topic}</td>
              <td class="py-2 pr-3">${StatusBadge(j.view)}</td>
              <td class="py-2 pr-3 text-xs text-gray-500">${j.stage ? STAGES[j.stage] || j.stage : '—'}${j.who ? html` · ${j.who}` : ''}</td>
              <td class="py-2 pr-3 text-xs">${j.done}/${j.total}</td>
              <td class="px-4 py-2 text-xs text-gray-500 text-right whitespace-nowrap">${timeAgo(j.updated)}</td>
            </tr>`)}
        </tbody>
      </table>
    </div>`;
}

const EVENT_ICON = { created: 'plus', push: 'send', deleted: 'trash-2', runner_error: 'triangle-alert', ignored_user: 'user-x' };

export function EventList(events, { empty = 'Chưa có sự kiện.' } = {}) {
  if (!events.length) return html`<p class="text-sm text-gray-500">${empty}</p>`;
  return html`
    <ul class="divide-y divide-gray-100 dark:divide-gray-800 -my-2">
      ${events.map((e) => {
        const icon = EVENT_ICON[e.kind] || (e.kind.startsWith('state:') ? 'arrow-right-left' : 'dot');
        return html`
          <li class="py-2 flex items-start gap-3 text-xs">
            <i data-lucide="${icon}" class="w-3.5 h-3.5 mt-0.5 text-gray-400 shrink-0"></i>
            <span class="w-28 shrink-0 text-gray-400" title="${new Date(e.ts * 1000).toLocaleString('vi-VN')}">${timeAgo(e.ts)}</span>
            ${e.job_id ? html`<a href="#/videos/${e.job_id}" class="font-mono text-indigo-600 dark:text-indigo-400 hover:underline shrink-0">#${e.job_id}</a>` : html`<span class="font-mono text-gray-400 shrink-0">—</span>`}
            <span class="font-semibold text-gray-700 dark:text-gray-200 shrink-0">${e.kind}</span>
            <span class="min-w-0 break-words text-gray-500">${e.detail || ''}</span>
          </li>`;
      })}
    </ul>`;
}
