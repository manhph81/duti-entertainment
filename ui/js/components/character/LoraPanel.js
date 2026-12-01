// LoRA: prepare (captions + lora/train.json) → check → train (hours; resumes from the newest checkpoint) → export
// (newest checkpoint → <trigger>.safetensors in character.json). Training previews shown when mflux writes them.

import { html } from '../../util/html.js';
import { characterFileUrl } from '../../api.js';
import { KeyValue } from '../common.js';
import { EquivalentCommand, TaskButton } from '../TaskButton.js';
import { VramButton } from '../VramButton.js';
import { Field, LOCK_DATASET, Submit, Tool, dir, input, running } from './style.js';

export const TRAIN_CONFIRM = 'Train chạy hàng chục giờ trên GPU 6 GB. Trong lúc đó các tác vụ GPU khác (ảnh, render, model local) phải chờ. '
  + 'Gateway phải luôn bật — tắt gateway là dừng train (bấm Train lại sẽ chạy tiếp từ checkpoint gần nhất, mỗi 25 bước). '
  + 'Nên bấm Giải phóng VRAM trước.';

export function LoraState(c) {
  const t = c.train || {};
  const pct = t.last_step && t.steps_total ? Math.min(100, Math.round((t.last_step / t.steps_total) * 100)) : 0;
  return html`
    ${KeyValue([
      ['Trigger', c.trigger ? html`<code>${c.trigger}</code>` : 'tạo khi Chuẩn bị'],
      ['Chuẩn bị', t.prepared ? html`<span class="text-emerald-500">✔ lora/train.json</span> · ${t.steps_total || '?'} bước · ${t.res || '?'} px` : html`<span class="text-amber-500">chưa</span>`],
      ['Checkpoint', t.last_step ? html`bước <b>${t.last_step}</b>${t.steps_total ? ` / ${t.steps_total}` : ''}
        <span class="inline-block align-middle w-24 h-1.5 rounded bg-gray-200 dark:bg-gray-800 overflow-hidden ml-1"><span class="block h-full bg-indigo-500" style="width:${pct}%"></span></span>` : 'chưa có'],
      ['LoRA', c.lora ? html`<span class="text-emerald-500">✔ ${c.lora}</span>${c.lora_from ? html` <span class="text-xs text-gray-500">(${c.lora_from})</span>` : ''}`
        : html`<span class="text-amber-500">chưa có</span> <span class="text-xs text-gray-500">— gương mặt chỉ na ná giữa các cảnh</span>`],
    ])}
    ${t.previews?.length ? html`<div class="mt-3"><div class="text-xs text-gray-500 mb-1">Ảnh xem trước khi train (mới nhất)</div>
      <div class="grid grid-cols-2 gap-2 max-w-xs">${t.previews.map((p) => html`<a href="${characterFileUrl(c.id, p)}" target="_blank" rel="noopener">
        <img src="${characterFileUrl(c.id, p)}" alt="${p}" loading="lazy" class="w-full ratio-9-16 object-cover rounded-lg border border-gray-200 dark:border-gray-800"></a>`)}</div></div>` : ''}`;
}

export function LoraTools(c) {
  const t = c.train || {};
  const min = t.min_images || 10;
  const locked = running(c, ...LOCK_DATASET);
  const enough = c.dataset >= min;
  return html`
    <div class="grid gap-3 lg:grid-cols-2">
      ${Tool('1 · Chuẩn bị', 'file-cog', html`
        <form data-task-form="char_prepare" data-keep="prepare" class="space-y-2">
          <input type="hidden" name="character" value="${c.id}">
          <div class="grid grid-cols-2 gap-2">
            ${Field('Tổng số bước', html`<input name="steps" type="number" min="50" max="5000" placeholder="600" class="w-full ${input}">`)}
            ${Field('Độ phân giải', html`<select name="res" class="w-full ${input}"><option value="">384 (GPU 6 GB)</option><option value="256">256</option><option value="512">512 (chậm ~1.8×)</option></select>`)}
          </div>
          ${Submit(t.prepared ? 'Chuẩn bị lại' : 'Chuẩn bị', 'file-cog', { disabled: !enough || locked, title: enough ? '' : `Dataset cần ≥ ${min} ảnh` })}
          <p class="text-[11px] text-gray-500">Nhanh: viết caption còn thiếu + lora/train.json (giữ caption bạn đã sửa).</p>
          ${EquivalentCommand(`./scripts/character_lora.sh ${dir(c)} prepare [--steps 600] [--res 384]`)}
        </form>`)}
      ${Tool('2 · Kiểm tra cấu hình', 'shield-check', html`
        ${TaskButton({ kind: 'char_check', params: { character: c.id }, label: 'Kiểm tra', icon: 'shield-check', disabled: !t.prepared })}
        <p class="text-[11px] text-gray-500">Không train — chỉ xem config đúng trainer Z-Image chưa.</p>
        ${EquivalentCommand(`./scripts/character_lora.sh ${dir(c)} check`)}`)}
      ${Tool('3 · Train', 'dumbbell', html`
        <form data-task-form="char_train" data-task-confirm="${TRAIN_CONFIRM}" class="space-y-2">
          <input type="hidden" name="character" value="${c.id}">
          <label class="inline-flex items-center gap-1.5 text-xs text-gray-500"><input type="checkbox" name="fresh" value="1"> train lại từ đầu (bỏ checkpoint cũ)</label>
          <div class="flex flex-wrap items-center gap-2">${Submit(t.last_step ? 'Train tiếp' : 'Train', 'play', { disabled: !t.prepared || locked, title: t.prepared ? '' : 'Chuẩn bị trước' })}${VramButton({ small: true })}</div>
          <p class="text-[11px] text-gray-500">RẤT LÂU (hàng chục giờ). Checkpoint mỗi 25 bước; dừng/huỷ rồi bấm lại = chạy tiếp.</p>
          ${EquivalentCommand(`./scripts/character_lora.sh ${dir(c)} train [--fresh]`)}
        </form>`)}
      ${Tool('4 · Export → dùng trong cảnh', 'package-check', html`
        <form data-task-form="char_export" class="space-y-2">
          <input type="hidden" name="character" value="${c.id}">
          ${Field('Độ mạnh LoRA', html`<input name="scale" type="number" min="0.1" max="1.5" step="0.05" value="${c.lora_scale ?? 1}" class="w-28 ${input}">`)}
          ${Submit('Export LoRA', 'package-check', { disabled: !t.last_step || running(c, 'char_export'), title: t.last_step ? '' : 'Chưa có checkpoint sau bước 0' })}
          <p class="text-[11px] text-gray-500">Lấy checkpoint mới nhất (export được cả khi đang train). Xong thì tạo ảnh mẫu để thử.</p>
          ${EquivalentCommand(`./scripts/character_lora.sh ${dir(c)} export`)}
        </form>`)}
    </div>`;
}
