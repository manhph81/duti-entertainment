// Pictures in the character folder: pick the ref, delete (→ .trash), upload, and "Tạo ảnh mẫu" (task char_preview).

import { html, cls } from '../../util/html.js';
import { characterFileUrl } from '../../api.js';
import { EquivalentCommand } from '../TaskButton.js';
import { VramButton } from '../VramButton.js';
import { Field, Submit, btn, dir, input } from './style.js';

export function PictureGallery(c) {
  if (!c.images?.length) return html`<p class="text-sm text-gray-500">Chưa có ảnh. Tạo ảnh mẫu bên dưới hoặc tải ảnh lên.</p>`;
  return html`
    <div class="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 2xl:grid-cols-8 gap-3">
      ${c.images.map((p) => html`
        <figure class="${cls('rounded-lg border overflow-hidden bg-gray-50 dark:bg-gray-950', p.name === c.ref ? 'border-indigo-500 ring-1 ring-indigo-500' : 'border-gray-200 dark:border-gray-800')}">
          <a href="${characterFileUrl(c.id, p.name, p.mtime)}" target="_blank" rel="noopener" class="relative block">
            <img src="${characterFileUrl(c.id, p.name, p.mtime)}" alt="${p.name}" loading="lazy" class="w-full ratio-9-16 object-cover">
            ${p.name === c.ref ? html`<span class="absolute top-1 left-1 text-[10px] px-1.5 py-0.5 rounded bg-indigo-600 text-white">ref</span>` : ''}
          </a>
          <figcaption class="p-1.5 space-y-1">
            <div class="text-[11px] text-gray-500 truncate" title="${p.name}">${p.name}</div>
            <div class="flex gap-1">
              ${p.name === c.ref
                ? html`<button data-char-act="unref" class="${btn} flex-1 justify-center">Bỏ ref</button>`
                : html`<button data-char-act="ref" data-name="${p.name}" class="${btn} flex-1 justify-center !border-indigo-500/50 text-indigo-600 dark:text-indigo-300">Đặt làm ref</button>
                  <button data-char-act="delete" data-path="${p.name}" class="${btn} text-red-600 dark:text-red-300" title="Chuyển vào .trash"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>`}
            </div>
          </figcaption>
        </figure>`)}
    </div>`;
}

export function UploadPictures(to, { multiple = false, label = 'Tải ảnh lên' } = {}) {
  return html`
    <form data-char-form="upload" data-to="${to}" class="flex flex-wrap items-center gap-2">
      <input type="file" name="file" accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp" ${multiple ? 'multiple' : ''} required
        class="text-sm max-w-full file:mr-3 file:px-3 file:py-1.5 file:rounded-lg file:border-0 file:bg-gray-200 dark:file:bg-gray-800 file:text-gray-800 dark:file:text-gray-100">
      ${Submit(label, 'upload', { style: 'ghost' })}
    </form>`;
}

export function PreviewForm(c) {
  return html`
    <form data-task-form="char_preview" data-keep="preview" class="space-y-2">
      <input type="hidden" name="character" value="${c.id}">
      <div class="grid gap-2 sm:grid-cols-[7rem_minmax(0,1fr)_7rem]">
        ${Field('Seed', html`<input name="seed" type="number" min="0" value="${c.seed ?? 7}" class="w-full ${input}">`)}
        ${Field('Ảnh tham chiếu (giữ mặt / bố cục)', html`<select name="ref" class="w-full ${input}">
          <option value="">— Không (chỉ theo prompt) —</option>
          ${(c.images || []).map((p) => html`<option value="${p.name}">${p.name}${p.name === c.ref ? ' (ref)' : ''}</option>`)}
        </select>`)}
        ${Field('Bám ảnh', html`<input name="strength" type="number" min="0.1" max="0.9" step="0.05" value="0.5" class="w-full ${input}">`)}
      </div>
      <div class="flex flex-wrap items-center gap-2">${Submit('Tạo ảnh mẫu', 'image-plus')}${VramButton({ small: true })}</div>
      <p class="text-[11px] text-gray-500">Vài phút/ảnh (lần đầu tải model). Seed khác → gương mặt khác. Bám ảnh 0.3 đổi nhiều · 0.5 cân bằng · 0.7 gần như giữ nguyên. Ra <code>sample-seed&lt;seed&gt;….png</code>, ưng thì <b>Đặt làm ref</b>.</p>
      ${EquivalentCommand(`./scripts/character_preview.sh ${dir(c)} <seed> [--ref <ảnh> --strength 0.5]`)}
    </form>`;
}
