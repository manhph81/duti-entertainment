// showToast('Đã duyệt', {type: 'success'}) — stacked bottom-right, auto-hide. Text is escaped.

import { html } from '../util/html.js';
import { icons } from '../util/dom.js';

const STYLE = {
  info: ['info', 'border-indigo-500/40'],
  success: ['circle-check', 'border-emerald-500/40'],
  warn: ['triangle-alert', 'border-amber-500/40'],
  error: ['circle-x', 'border-red-500/40'],
};

function container() {
  let el = document.getElementById('toasts');
  if (!el) {
    el = document.createElement('div');
    el.id = 'toasts';
    el.className = 'fixed bottom-4 right-4 z-50 flex flex-col gap-2 w-80 max-w-[calc(100vw-2rem)]';
    el.setAttribute('aria-live', 'polite');
    document.body.appendChild(el);
  }
  return el;
}

export function showToast(message, { type = 'info', ms = 4000 } = {}) {
  const [icon, border] = STYLE[type] || STYLE.info;
  const node = document.createElement('div');
  node.className = `flex items-start gap-2 p-3 rounded-lg border ${border} bg-white dark:bg-gray-900 text-sm text-gray-800 dark:text-gray-100 shadow-xl transition-opacity`;
  node.innerHTML = String(html`
    <i data-lucide="${icon}" class="w-4 h-4 mt-0.5 shrink-0"></i>
    <div class="flex-1 whitespace-pre-line">${message}</div>
    <button class="text-gray-400 hover:text-gray-200" aria-label="Đóng"><i data-lucide="x" class="w-4 h-4"></i></button>`);
  const close = () => { node.style.opacity = '0'; setTimeout(() => node.remove(), 200); };
  node.querySelector('button').addEventListener('click', close);
  container().appendChild(node);
  icons(node);
  if (ms) setTimeout(close, ms);
  return close;
}
