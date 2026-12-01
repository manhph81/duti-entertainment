// Tab bar + the active artifact panel of a job: Tổng quan · Kịch bản · Cảnh · Giọng/ảnh/nhạc · Caption · Nhật ký.

import { html, cls } from '../../util/html.js';
import { CaptionPanel, LogPanel, MediaPanel, OverviewPanel, ScenesPanel, ScriptPanel } from './panels.js';

export const ARTIFACT_TABS = [
  { id: 'overview', label: 'Tổng quan', icon: 'info', panel: OverviewPanel, has: (d) => !!d.brief },
  { id: 'script', label: 'Kịch bản', icon: 'scroll-text', panel: ScriptPanel, has: (d) => !!d.script },
  { id: 'scenes', label: 'Cảnh', icon: 'images', panel: ScenesPanel, has: (d) => !!d.scene_plan, count: (d) => d.scene_plan?.scenes.length },
  { id: 'media', label: 'Giọng · ảnh · nhạc', icon: 'clapperboard', panel: MediaPanel, has: (d) => !!(d.assets || d.files?.final) },
  { id: 'captions', label: 'Caption', icon: 'send', panel: CaptionPanel, has: (d) => !!d.captions },
  { id: 'log', label: 'Nhật ký', icon: 'scroll', panel: LogPanel, has: () => true, count: (d) => d.events?.length || null },
];

export function ArtifactTabs(detail, active = 'overview') {
  const tab = ARTIFACT_TABS.find((t) => t.id === active) || ARTIFACT_TABS[0];
  return html`
    <div class="space-y-4">
      <div class="flex gap-1 overflow-x-auto border-b border-gray-200 dark:border-gray-800">
        ${ARTIFACT_TABS.map((t) => {
          const n = t.count?.(detail);
          return html`
            <button data-action="artifact-tab" data-tab="${t.id}"
              class="${cls('shrink-0 inline-flex items-center gap-1.5 px-3 py-2 text-sm border-b-2 -mb-px transition',
                t.id === tab.id ? 'border-indigo-500 text-indigo-600 dark:text-indigo-300' : 'border-transparent text-gray-500 hover:text-gray-900 dark:hover:text-gray-100',
                !t.has(detail) && 'opacity-50')}">
              <i data-lucide="${t.icon}" class="w-4 h-4"></i>${t.label}${n ? html`<span class="text-[10px] text-gray-400">${n}</span>` : ''}
            </button>`;
        })}
      </div>
      <div data-part="panel">${tab.panel(detail)}</div>
    </div>`;
}
