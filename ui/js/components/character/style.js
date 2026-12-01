// Shared bits of the character page components (inputs, buttons, a titled tool box, lock state).

import { html, cls } from '../../util/html.js';

export const input = 'px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
export const btn = 'inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40';

export const Field = (label, control, hint = '') => html`
  <label class="block space-y-1"><span class="text-xs text-gray-500">${label}</span>${control}
    ${hint ? html`<span class="block text-[11px] text-gray-500">${hint}</span>` : ''}</label>`;

export const Submit = (label, icon, { style = 'primary', disabled = false, title = '' } = {}) => html`
  <button type="submit" ${disabled ? 'disabled' : ''} title="${title}" class="${cls('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border transition disabled:opacity-40',
    style === 'primary' ? 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600' : 'border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800')}">
    <i data-lucide="${icon}" class="w-4 h-4"></i>${label}</button>`;

export const Tool = (title, icon, body) => html`
  <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
    <div class="flex items-center gap-2 text-sm font-semibold text-gray-800 dark:text-gray-100"><i data-lucide="${icon}" class="w-4 h-4 text-gray-400"></i>${title}</div>
    ${body}
  </div>`;

// kinds running/queued for this character (GET /api/characters → tasks)
export const running = (c, ...kinds) => (c.tasks || []).some((t) => kinds.includes(t.kind));
export const LOCK_DATASET = ['char_dataset', 'char_prepare', 'char_train', 'char_export'];
export const dir = (c) => `library/characters/${c.id}`;
