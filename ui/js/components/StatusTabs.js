// Tabs "Tất cả 182 · Đang chạy 0 · … · Lỗi 7" (reference screenshot). Empty rare tabs (Nháp, Đã huỷ) are hidden.

import { html, cls } from '../util/html.js';
import { VIEWS } from '../util/format.js';

export const TAB_ORDER = ['all', 'running', 'pending', 'review', 'paused', 'done', 'failed', 'draft', 'cancelled'];
const HIDE_WHEN_EMPTY = new Set(['draft', 'cancelled']);

export function StatusTabs({ counts = {}, active = 'all' }) {
  const tabs = TAB_ORDER.filter((t) => !HIDE_WHEN_EMPTY.has(t) || counts[t] || t === active);
  return html`
    <div class="inline-flex flex-wrap gap-1 p-1 rounded-xl bg-gray-100 dark:bg-gray-900 border border-gray-200 dark:border-gray-800">
      ${tabs.map((t) => html`
        <button data-action="tab" data-tab="${t}"
          class="${cls('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm transition',
            t === active ? 'bg-indigo-600 text-white shadow' : 'text-gray-600 dark:text-gray-400 hover:bg-white dark:hover:bg-gray-800 hover:text-gray-900 dark:hover:text-gray-100')}">
          ${VIEWS[t].label}
          <span class="${cls('text-[10px] leading-none px-1.5 py-1 rounded-md',
            t === active ? 'bg-white/20' : 'bg-gray-200 dark:bg-gray-800 text-gray-500 dark:text-gray-400')}">${counts[t] ?? 0}</span>
        </button>`)}
    </div>`;
}
