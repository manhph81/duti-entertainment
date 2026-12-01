// Empty list / error block: icon, title, text, optional action link.

import { html } from '../util/html.js';

export function EmptyState({ icon = 'inbox', title, text = '', action = null }) {
  return html`
    <div class="py-16 flex flex-col items-center text-center gap-3">
      <div class="w-12 h-12 rounded-xl bg-gray-200/70 dark:bg-gray-800 text-gray-500 dark:text-gray-400 flex items-center justify-center">
        <i data-lucide="${icon}" class="w-6 h-6"></i>
      </div>
      <h3 class="font-semibold text-gray-800 dark:text-gray-100">${title}</h3>
      ${text ? html`<p class="max-w-md text-sm text-gray-500 dark:text-gray-400">${text}</p>` : ''}
      ${action ? html`<a href="${action.href}" class="inline-flex items-center gap-1.5 text-sm text-indigo-600 dark:text-indigo-400 hover:underline">
        <i data-lucide="${action.icon || 'arrow-right'}" class="w-4 h-4"></i>${action.label}</a>` : ''}
    </div>`;
}

export function Spinner(text = 'Đang tải…') {
  return html`
    <div class="py-16 flex items-center justify-center gap-2 text-sm text-gray-500">
      <i data-lucide="loader-circle" class="w-4 h-4 animate-spin"></i>${text}
    </div>`;
}
