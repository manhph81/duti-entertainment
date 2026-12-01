// openModal({title, body, actions, size}) → {close, el}. body is an html`` result; actions:
// [{label, kind: 'primary'|'danger'|'ghost', onClick(close)}]. Esc / backdrop click / ✕ close it.

import { html, cls } from '../util/html.js';
import { icons } from '../util/dom.js';

const KIND = {
  primary: 'bg-indigo-600 hover:bg-indigo-500 text-white',
  danger: 'bg-red-600 hover:bg-red-500 text-white',
  ghost: 'bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-200',
};
const SIZE = { sm: 'max-w-sm', md: 'max-w-lg', lg: 'max-w-3xl', xl: 'max-w-5xl' };

export function openModal({ title, body, actions = [], size = 'md', onClose } = {}) {
  const root = document.createElement('div');
  root.className = 'fixed inset-0 z-40 flex items-center justify-center p-4';
  root.innerHTML = String(html`
    <div data-close class="absolute inset-0 bg-black/60"></div>
    <div role="dialog" aria-modal="true" aria-label="${title || ''}"
         class="${cls('relative w-full max-h-[90vh] flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-2xl', SIZE[size] || SIZE.md)}">
      <div class="flex items-center justify-between px-5 py-3 border-b border-gray-200 dark:border-gray-800">
        <h3 class="font-semibold text-gray-900 dark:text-gray-100">${title || ''}</h3>
        <button data-close class="p-1 rounded text-gray-400 hover:text-gray-900 dark:hover:text-gray-100" aria-label="Đóng"><i data-lucide="x" class="w-4 h-4"></i></button>
      </div>
      <div class="px-5 py-4 overflow-y-auto text-sm text-gray-700 dark:text-gray-300">${body || ''}</div>
      ${actions.length ? html`
        <div class="flex justify-end gap-2 px-5 py-3 border-t border-gray-200 dark:border-gray-800">
          ${actions.map((a, i) => html`<button data-act="${i}" class="${cls('px-3 py-1.5 rounded-lg text-sm font-medium disabled:opacity-40 disabled:cursor-not-allowed', KIND[a.kind || 'ghost'])}">${a.label}</button>`)}
        </div>` : ''}
    </div>`);

  function close() {
    document.removeEventListener('keydown', onKey);
    root.remove();
    if (onClose) onClose();
  }
  function onKey(e) { if (e.key === 'Escape') close(); }

  root.addEventListener('click', (e) => {
    if (e.target.closest('[data-close]')) close();
    const act = e.target.closest('[data-act]');
    if (act) actions[Number(act.dataset.act)].onClick?.(close);
  });
  document.addEventListener('keydown', onKey);
  document.body.appendChild(root);
  icons(root);
  root.querySelector('[data-act], [data-close]:not(div)')?.focus();
  return { close, el: root };
}
