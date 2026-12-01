// Left navigation (layout from the reference screenshot, styling from local-ai-agent/ui):
// logo · grouped menu with HOT/MỚI badges and the video count · status footer · collapse toggle.

import { html, cls } from '../util/html.js';

const BADGE = {
  HOT: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  'MỚI': 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40',
};

function NavItem(item, { active, collapsed, counts }) {
  const isActive = active === item.id;
  const count = item.id === 'videos' && counts ? counts.all : null;
  return html`
    <a href="#${item.path}" title="${item.label}" data-nav="${item.id}"
       class="${cls('w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition border',
         isActive ? 'bg-indigo-600/20 text-indigo-500 dark:text-indigo-300 border-indigo-500/30'
           : 'border-transparent text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 hover:bg-gray-200/60 dark:hover:bg-gray-800/60',
         collapsed && 'justify-center px-0')}">
      <i data-lucide="${item.icon}" class="w-4 h-4 shrink-0"></i>
      ${collapsed ? '' : html`
        <span class="flex-1 truncate">${item.label}</span>
        ${count !== null ? html`<span class="text-[10px] leading-none px-1.5 py-1 rounded-md bg-gray-200 dark:bg-gray-800 text-gray-600 dark:text-gray-300">${count}</span>` : ''}
        ${item.badge ? html`<span class="${cls('text-[9px] leading-none font-bold px-1.5 py-1 rounded-md border', BADGE[item.badge])}">${item.badge}</span>` : ''}`}
    </a>`;
}

function Dot(ok, label, title) {
  return html`
    <div class="flex items-center justify-between text-xs text-gray-500 dark:text-gray-400" title="${title || ''}">
      <span>${label}</span>
      <span class="${cls('px-2 py-0.5 rounded-full text-[10px] font-semibold',
        ok === null ? 'bg-gray-200 dark:bg-gray-800 text-gray-500' : ok ? 'bg-emerald-500/15 text-emerald-500 dark:text-emerald-300' : 'bg-red-500/15 text-red-500 dark:text-red-300')}">
        ${ok === null ? 'Đang check…' : ok ? 'OK' : 'Tắt'}
      </span>
    </div>`;
}

export function Sidebar({ nav, active, counts, status, statusError, collapsed = false }) {
  const gw = statusError ? false : status ? true : null;
  return html`
    <div class="${cls('h-full flex flex-col justify-between bg-white dark:bg-gray-900 border-r border-gray-200 dark:border-gray-800 transition-all',
      collapsed ? 'w-16' : 'w-64')}">
      <div class="overflow-y-auto">
        <div class="h-14 px-3 border-b border-gray-200 dark:border-gray-800 flex items-center gap-3">
          <div class="w-8 h-8 shrink-0 rounded-lg bg-indigo-600 flex items-center justify-center text-white shadow-lg shadow-indigo-500/30">
            <i data-lucide="film" class="w-5 h-5"></i>
          </div>
          ${collapsed ? '' : html`
            <div class="flex-1 min-w-0">
              <h1 class="font-bold text-sm text-gray-900 dark:text-gray-100 tracking-wide truncate">AI Film Studio</h1>
              <p class="text-xs text-indigo-500 dark:text-indigo-400 font-medium truncate">Shorts tiếng Việt · local</p>
            </div>`}
          <button data-action="toggle-sidebar" title="${collapsed ? 'Mở rộng menu' : 'Thu gọn menu'}"
                  class="p-1.5 rounded-md text-gray-500 hover:text-gray-900 dark:hover:text-gray-100 hover:bg-gray-200/60 dark:hover:bg-gray-800">
            <i data-lucide="${collapsed ? 'panel-left-open' : 'panel-left-close'}" class="w-4 h-4"></i>
          </button>
        </div>
        <nav class="p-3 space-y-4">
          ${nav.map((g) => html`
            <div class="space-y-1">
              ${collapsed ? html`<div class="h-px bg-gray-200 dark:bg-gray-800 mx-2"></div>`
                : html`<div class="px-3 text-[10px] font-semibold uppercase tracking-wider text-gray-400 dark:text-gray-500">${g.group}</div>`}
              ${g.items.map((item) => NavItem(item, { active, collapsed, counts }))}
            </div>`)}
        </nav>
      </div>
      ${collapsed ? '' : html`
        <div class="p-4 border-t border-gray-200 dark:border-gray-800 space-y-2">
          ${Dot(gw, 'Gateway', statusError || '')}
          ${Dot(status ? status.ollama.up : gw === false ? false : null, 'Ollama',
            status && status.ollama.loaded.length ? `Đang nạp: ${status.ollama.loaded.join(', ')}` : '')}
          ${Dot(status ? status.line_configured : gw === false ? false : null, 'LINE', 'Key LINE trong .env')}
          <div class="pt-1 text-[10px] text-gray-400 dark:text-gray-600">Phiên bản UI 0.1 · <a class="hover:underline" href="#/system">hệ thống</a></div>
        </div>`}
    </div>`;
}
