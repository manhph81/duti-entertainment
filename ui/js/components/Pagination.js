// "1–50 / 164 · 50/trang · « ‹ Trang 1/4 › »" (reference screenshot).

import { html, cls } from '../util/html.js';

export const PAGE_SIZES = [25, 50, 100];

function Btn(icon, page, disabled, title) {
  return html`
    <button data-action="page" data-page="${page}" ${disabled ? 'disabled' : ''} title="${title}"
      class="${cls('p-1.5 rounded-md text-gray-500 hover:bg-gray-200 dark:hover:bg-gray-800 hover:text-gray-900 dark:hover:text-gray-100',
        'disabled:opacity-30 disabled:hover:bg-transparent disabled:cursor-not-allowed')}">
      <i data-lucide="${icon}" class="w-4 h-4"></i>
    </button>`;
}

export function Pagination({ page = 1, pages = 1, size = 50, total = 0 }) {
  const from = total ? (page - 1) * size + 1 : 0;
  const to = Math.min(total, page * size);
  return html`
    <div class="flex flex-wrap items-center justify-between gap-3 text-sm text-gray-500 dark:text-gray-400">
      <span>${from}–${to} / ${total}</span>
      <div class="flex items-center gap-2">
        <select data-action="size" class="px-2 py-1 rounded-md bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 text-sm">
          ${PAGE_SIZES.map((s) => html`<option value="${s}" ${s === size ? 'selected' : ''}>${s} / trang</option>`)}
        </select>
        ${Btn('chevrons-left', 1, page <= 1, 'Trang đầu')}
        ${Btn('chevron-left', page - 1, page <= 1, 'Trang trước')}
        <span class="px-2 text-gray-700 dark:text-gray-200">Trang ${page}/${pages}</span>
        ${Btn('chevron-right', page + 1, page >= pages, 'Trang sau')}
        ${Btn('chevrons-right', pages, page >= pages, 'Trang cuối')}
      </div>
    </div>`;
}
