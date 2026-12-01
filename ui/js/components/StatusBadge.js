// Coloured status chip for a job view (running, review, done…). Shared by cards, drawer and queue table.

import { html, cls } from '../util/html.js';
import { TONES, VIEWS } from '../util/format.js';

export function StatusBadge(view, { solid = false, extra = '' } = {}) {
  const v = VIEWS[view] || { label: view || '?', tone: 'gray' };
  return html`
    <span class="${cls('inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[11px] font-semibold leading-none',
      solid ? 'bg-gray-900/80 text-white border-white/10 backdrop-blur' : TONES[v.tone], extra)}">
      ${view === 'running' ? html`<span class="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse"></span>` : ''}${v.label}
    </span>`;
}
