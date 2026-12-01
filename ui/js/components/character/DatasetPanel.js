// dataset/: the pictures LoRA learns the face from — view with captions, delete off-face ones (→ .trash), upload
// your own, and "Tạo dataset" (task char_dataset: FLUX.2 edit from the ref, 20 varied shots).

import { html } from '../../util/html.js';
import { characterFileUrl } from '../../api.js';
import { EquivalentCommand } from '../TaskButton.js';
import { VramButton } from '../VramButton.js';
import { Field, LOCK_DATASET, Submit, btn, dir, input, running } from './style.js';

export function DatasetGrid(c) {
  const files = c.dataset_files || [];
  if (!files.length) return html`<p class="text-sm text-gray-500">Dataset trống. Bấm <b>Tạo dataset</b> (cần ảnh ref) hoặc tải 15–25 ảnh của nhân vật lên.</p>`;
  const locked = running(c, ...LOCK_DATASET);
  return html`
    <div class="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 2xl:grid-cols-8 gap-2">
      ${files.map((f) => html`
        <figure class="group relative rounded-lg overflow-hidden border border-gray-200 dark:border-gray-800" title="${f.caption}">
          <a href="${characterFileUrl(c.id, `dataset/${f.name}`, f.mtime)}" target="_blank" rel="noopener">
            <img src="${characterFileUrl(c.id, `dataset/${f.name}`, f.mtime)}" alt="${f.name}" loading="lazy" class="w-full ratio-9-16 object-cover"></a>
          <figcaption class="absolute inset-x-0 bottom-0 p-1 bg-gradient-to-t from-black/80 to-transparent flex items-end justify-between gap-1">
            <span class="text-[10px] text-white/90 truncate">${f.name}</span>
            <button data-char-act="delete" data-path="dataset/${f.name}" ${locked ? 'disabled' : ''} title="Lệch mặt? Xoá (→ .trash)"
              class="${btn} !px-1.5 !py-1 bg-black/60 !border-white/20 text-white hover:!bg-red-600"><i data-lucide="trash-2" class="w-3 h-3"></i></button>
          </figcaption>
        </figure>`)}
    </div>`;
}

export function DatasetForm(c) {
  const locked = running(c, ...LOCK_DATASET);
  return html`
    <form data-task-form="char_dataset" data-keep="dataset" class="space-y-2">
      <input type="hidden" name="character" value="${c.id}">
      <div class="grid gap-2 sm:grid-cols-[6rem_minmax(0,1fr)_9rem]">
        ${Field('Số ảnh', html`<input name="n" type="number" min="1" max="20" placeholder="20" class="w-full ${input}">`)}
        ${Field('Chỉ làm lại ảnh số (vd 4,13)', html`<input name="only" placeholder="trống = ảnh còn thiếu" class="w-full ${input}">`)}
        ${Field('Chất lượng', html`<select name="quantize" class="w-full ${input}"><option value="4">4-bit (nhẹ)</option><option value="8">8-bit (giữ mặt tốt hơn)</option></select>`)}
      </div>
      <label class="inline-flex items-center gap-1.5 text-xs text-gray-500"><input type="checkbox" name="force" value="1"> làm lại cả ảnh đã có</label>
      <div class="flex flex-wrap items-center gap-2">${Submit('Tạo dataset', 'images', { disabled: !c.ref || locked, title: c.ref ? '' : 'Cần ảnh ref trước' })}${VramButton({ small: true })}</div>
      <p class="text-[11px] text-gray-500">LÂU: vài phút/ảnh. Ảnh đen tự làm lại. Xong thì xem từng ảnh, xoá ảnh lệch mặt, rồi “Chỉ làm lại ảnh số …”.</p>
      ${EquivalentCommand(`./scripts/character_lora.sh ${dir(c)} dataset [--n 4] [--only 4,13 --force] [--quantize 8]`)}
    </form>`;
}
