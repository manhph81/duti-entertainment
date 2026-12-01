// Bản phát hành / bản nháp of a job (studio/releases.py, docs/STEP-EDIT-PLAN.md §7.1): which release is live, whether a
// draft is open, and the buttons for it. Also the confirm text shown before a step is redone (what becomes "chưa làm").

import { html } from '../../util/html.js';
import { STAGES } from '../../util/format.js';

export const ORDER = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'assets', 'edit', 'compose', 'package'];
const B = 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium border transition disabled:opacity-40';

export function ReleaseBar(d) {
  const r = d.release;
  if (!r || (!r.current && !r.all_done)) return '';
  if (!r.current) {                                    // finished before releases existed: v1 is made on the first change
    return html`<p class="text-[11px] text-gray-500">Job đã xong — sửa / làm lại một bước sẽ giữ bản này làm <b>bản phát hành v1</b> và mở <b>bản nháp v2</b>.</p>`;
  }
  if (!r.draft) {
    return html`
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <span class="px-2 py-0.5 rounded-md border border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300 font-semibold">Bản phát hành v${r.current}</span>
        <span class="text-gray-500">Sửa / làm lại một bước sẽ mở bản nháp v${Math.max(...r.releases.map((x) => x.v)) + 1}; v${r.current} vẫn giữ nguyên.</span>
      </div>`;
  }
  const left = (r.left || []).map((s) => STAGES[s] || s);
  return html`
    <div class="flex flex-wrap items-center gap-2 text-xs rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2">
      <span class="px-2 py-0.5 rounded-md bg-amber-500 text-gray-900 font-semibold">Bản nháp v${r.draft.v}</span>
      <span class="text-gray-600 dark:text-gray-300">từ v${r.draft.from} · ${left.length ? `còn ${left.length} bước: ${left.join(', ')}` : 'đã làm xong mọi bước'}</span>
      ${r.video ? html`<button data-action="play-release" class="${B} border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800"><i data-lucide="play" class="w-3.5 h-3.5"></i>Xem v${r.current}</button>` : ''}
      <span class="flex-1"></span>
      <button data-action="release-publish" ${left.length ? html`disabled title="Làm xong mọi bước trước"` : ''} class="${B} bg-emerald-600 hover:bg-emerald-500 text-white border-emerald-600"><i data-lucide="badge-check" class="w-3.5 h-3.5"></i>Duyệt & phát hành v${r.draft.v}</button>
      <button data-action="release-discard" class="${B} border-red-500/40 text-red-600 dark:text-red-300 hover:bg-red-500/10"><i data-lucide="undo-2" class="w-3.5 h-3.5"></i>Huỷ nháp</button>
    </div>`;
}

// before "Làm lại <bước>": which later steps (done now) become "chưa làm", and whether a draft opens
export function redoConfirm(d, stage) {
  const later = ORDER.slice(ORDER.indexOf(stage) + 1)
    .filter((st) => (d.stages || []).find((s) => s.stage === st)?.status)
    .map((st) => STAGES[st] || st);
  const r = d.release || {};
  const draft = r.draft ? '' : (r.current ? `Job đã phát hành v${r.current} → mở bản nháp v${Math.max(...r.releases.map((x) => x.v)) + 1}; v${r.current} vẫn xem / tải được.`
    : r.all_done ? 'Job đã xong → bản hiện tại được giữ làm bản phát hành v1, mở bản nháp v2.' : '');
  if (!later.length && !draft) return '';
  return [`Làm lại ${STAGES[stage]}.`, later.length ? `Các bước sau sẽ thành "chưa làm": ${later.join(', ')} (file cũ được giữ trong lịch sử).` : '', draft]
    .filter(Boolean).join('\n');
}
