// A button that starts a background task: data-task-kind + data-task-params (JSON) [+ data-task-confirm].
// app.js handles every such button on the page (start → live log modal → refresh the view when done).

import { html, cls } from '../util/html.js';

const KIND = {
  primary: 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600',
  ghost: 'border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-700 dark:text-gray-200',
  ok: 'bg-emerald-600 hover:bg-emerald-500 text-white border-emerald-600',
  warn: 'border-amber-500/40 text-amber-600 dark:text-amber-300 hover:bg-amber-500/10',
};

export function TaskButton({ kind, params = {}, label, icon = 'play', style = 'ghost', confirm = '', title = '', disabled = false }) {
  return html`
    <button type="button" data-task-kind="${kind}" data-task-params="${JSON.stringify(params)}"
      data-task-confirm="${confirm}" title="${title}" ${disabled ? 'disabled' : ''}
      class="${cls('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border transition disabled:opacity-40', KIND[style] || KIND.ghost)}">
      <i data-lucide="${icon}" class="w-4 h-4"></i>${label}
    </button>`;
}

// Same command, for people who prefer a terminal — folded away under the button.
export function EquivalentCommand(cmd) {
  return html`<details class="text-[11px] text-gray-500"><summary class="cursor-pointer select-none">lệnh tương đương</summary>
    <code class="block mt-1 px-2 py-1 rounded bg-gray-100 dark:bg-gray-950 break-all">${cmd}</code></details>`;
}
