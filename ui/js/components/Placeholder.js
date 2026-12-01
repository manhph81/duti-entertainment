// Shown by views that are not built yet: which UI-PLAN step builds them, and where to go meanwhile.

import { html } from '../util/html.js';

export function Placeholder({ route, note = '' }) {
  return html`
    <div class="h-full flex items-center justify-center p-6">
      <div class="max-w-md text-center space-y-3">
        <div class="mx-auto w-12 h-12 rounded-xl bg-indigo-500/10 text-indigo-500 dark:text-indigo-400 flex items-center justify-center">
          <i data-lucide="${route.icon}" class="w-6 h-6"></i>
        </div>
        <h3 class="text-lg font-semibold text-gray-900 dark:text-gray-100">${route.label}</h3>
        <p class="text-sm text-gray-500 dark:text-gray-400">
          Trang này được làm ở <b>bước ${route.step}</b> trong <code class="text-xs">docs/UI-PLAN.md</code>.${note ? html`<br>${note}` : ''}
        </p>
        <a href="#/videos" class="inline-flex items-center gap-1.5 text-sm text-indigo-600 dark:text-indigo-400 hover:underline">
          <i data-lucide="clapperboard" class="w-4 h-4"></i>Về Video của tôi
        </a>
      </div>
    </div>`;
}
