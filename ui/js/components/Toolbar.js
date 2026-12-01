// Right side of the Videos header: "Chọn nhiều" toggle + search; in select mode the batch bar instead.

import { html, cls } from '../util/html.js';

// channels: [{id, name}] (GET /api/channels) — a "Kênh" filter when there is at least one
export function Toolbar({ q = '', selecting = false, selectedCount = 0, channels = [], channel = '' }) {
  if (selecting) {
    return html`
      <div class="flex items-center gap-2">
        <span class="text-sm text-gray-600 dark:text-gray-300">Đã chọn <b>${selectedCount}</b></span>
        <button data-action="select-all" class="px-3 py-1.5 rounded-lg text-sm bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700">Chọn cả trang</button>
        <button data-action="download-selected" ${selectedCount ? '' : 'disabled'}
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm bg-indigo-600 hover:bg-indigo-500 text-white disabled:opacity-40">
          <i data-lucide="download" class="w-4 h-4"></i>Tải video
        </button>
        <button data-action="delete-selected" ${selectedCount ? '' : 'disabled'}
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm border border-red-500/40 text-red-600 dark:text-red-300 hover:bg-red-500/10 disabled:opacity-40">
          <i data-lucide="trash-2" class="w-4 h-4"></i>Xoá
        </button>
        <button data-action="toggle-select" class="px-3 py-1.5 rounded-lg text-sm border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800">Xong</button>
      </div>`;
  }
  return html`
    <div class="flex items-center gap-2">
      <button data-action="toggle-select"
        class="${cls('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm border transition',
          'border-indigo-500/40 text-indigo-600 dark:text-indigo-300 hover:bg-indigo-500/10')}">
        <i data-lucide="square-check-big" class="w-4 h-4"></i>Chọn nhiều
      </button>
      ${channels.length ? html`<select data-action="filter-channel" title="Lọc theo kênh"
        class="py-1.5 pl-2 pr-7 rounded-lg text-sm bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800">
        <option value="">📺 Mọi kênh</option>
        ${channels.map((c) => html`<option value="${c.id}" ${c.id === channel ? 'selected' : ''}>${c.name || c.id}</option>`)}</select>` : ''}
      <form data-action="filter" class="relative">
        <i data-lucide="search" class="w-4 h-4 absolute left-3 top-2 text-gray-400"></i>
        <input name="q" value="${q}" placeholder="Tìm video…" autocomplete="off"
          class="w-56 pl-9 pr-3 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500">
      </form>
    </div>`;
}
