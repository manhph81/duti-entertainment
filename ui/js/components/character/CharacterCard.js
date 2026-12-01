// Character list card + the 4-step LoRA path (ref → dataset → train → LoRA) + "đang chạy" chips.

import { html, cls } from '../../util/html.js';
import { characterFileUrl } from '../../api.js';
import { TaskBadge } from '../TaskLog.js';

export function steps(c) {
  const t = c.train || {};
  const min = t.min_images || 10;
  return [
    { label: 'Ảnh ref', done: !!c.ref, hint: c.ref || 'chọn 1 ảnh mẫu đã ưng' },
    { label: 'Dataset', done: c.dataset >= min, hint: `${c.dataset} ảnh${c.dataset < min ? ` (cần ≥ ${min})` : ''}` },
    { label: 'Train', done: !!t.last_step, hint: t.last_step ? `bước ${t.last_step}${t.steps_total ? `/${t.steps_total}` : ''}` : (t.prepared ? 'đã chuẩn bị' : 'chưa') },
    { label: 'LoRA', done: !!c.lora, hint: c.lora ? 'đang dùng trong cảnh' : 'chưa export' },
  ];
}

export function CharacterSteps(c) {
  return html`
    <ol class="grid grid-cols-4 gap-1.5">
      ${steps(c).map((s, i) => html`
        <li class="${cls('rounded-lg border px-2 py-1.5 min-w-0', s.done ? 'border-emerald-500/40 bg-emerald-500/5' : 'border-gray-200 dark:border-gray-800')}">
          <div class="${cls('text-[11px] font-semibold', s.done ? 'text-emerald-500' : 'text-gray-500')}">${s.done ? '✔' : i + 1} ${s.label}</div>
          <div class="text-[11px] text-gray-500 truncate" title="${s.hint}">${s.hint}</div>
        </li>`)}
    </ol>`;
}

export function TaskChips(c) {
  if (!c.tasks?.length) return '';
  return html`<div class="flex flex-wrap gap-1.5">${c.tasks.map((t) => html`
    <button data-task-open="${t.id}" class="inline-flex items-center gap-1.5 text-xs text-gray-600 dark:text-gray-300 hover:underline">${TaskBadge(t.state)}${t.title}</button>`)}</div>`;
}

export function CharacterCard(c) {
  const cover = c.ref || c.images?.[0]?.name;
  const v = c.images?.find((x) => x.name === cover)?.mtime;
  return html`
    <a href="#/characters/${c.id}" class="block rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 hover:border-indigo-500/60 transition overflow-hidden">
      <div class="flex gap-3 p-3">
        <div class="w-20 shrink-0 rounded-lg overflow-hidden bg-gray-100 dark:bg-gray-800">
          ${cover ? html`<img src="${characterFileUrl(c.id, cover, v)}" alt="${c.name}" loading="lazy" class="w-full ratio-9-16 object-cover">`
            : html`<div class="ratio-9-16 grid place-items-center text-gray-400"><i data-lucide="user-round" class="w-6 h-6"></i></div>`}
        </div>
        <div class="min-w-0 flex-1 space-y-2">
          <div><div class="font-semibold text-gray-900 dark:text-gray-100">👤 ${c.name || c.id}</div>
            <div class="font-mono text-[11px] text-gray-400 truncate">library/characters/${c.id}${c.trigger ? ` · ${c.trigger}` : ''}</div></div>
          <p class="text-xs text-gray-500 line-clamp-2">${c.description}</p>
          ${CharacterSteps(c)}
          ${TaskChips(c)}
        </div>
      </div>
    </a>`;
}
