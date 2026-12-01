// "Engine & model" on Trạng thái: the default for every creative step + per-step overrides (config/studio.yaml →
// creative, via PUT /api/config/creative), with what each step will really use. Fields come from EnginePicker.

import { html } from '../util/html.js';
import { STAGES } from '../util/format.js';
import { CREATIVE_STAGES, shortModel } from './EngineBadge.js';
import { ENGINE_LABEL, EngineFields, FallbackBox, FallbackFields, readFallbacks, readPicker, suggestFallbacks, usesFallbacks } from './EnginePicker.js';

export function Effective(e) {
  if (!e) return '';
  return html`<span class="text-[11px] text-gray-500">→ <b class="text-gray-700 dark:text-gray-300">${ENGINE_LABEL[e.engine] || e.engine}</b>${e.model ? html` · <span title="${e.model}">${shortModel(e.model)}</span>` : ''}
    <span class="text-gray-400">(theo ${e.source}${e.model_source && e.model_source !== e.source ? ` · model theo ${e.model_source}` : ''})</span></span>`;
}

export function CreativeEditor(cat, eng) {
  const c = eng.default.creative || {};
  const machine = { engine: eng.default.detected, model: eng.default.local_model };
  const dflt = { engine: c.engine || machine.engine, model: c.model || machine.model };
  const g = cat.local;
  return html`
    <form data-action="save-creative" class="space-y-4">
      ${g.gateway ? '' : html`<p class="text-xs text-amber-600 dark:text-amber-400">Gateway local-ai-agent (:8888) không chạy — chỉ thấy model Ollama; model API cần
        <code>cd ${g.agent_dir} && bash scripts/dev_ui.sh</code>.</p>`}
      <div class="space-y-1.5">
        <div class="text-sm font-medium text-gray-800 dark:text-gray-200">Mặc định cho mọi bước</div>
        ${EngineFields(cat, { value: c, inherit: machine })}
        <p class="text-[11px] text-gray-500">Trống = theo máy: run.sh thấy ${ENGINE_LABEL[machine.engine] || machine.engine}${machine.model ? ` · ${machine.model}` : ''}.
          Job có thể chọn riêng (Tạo video / bảng job).</p>
      </div>
      ${FallbackBox(usesFallbacks(c.engine, machine.engine) || Object.values(c.stages || {}).some((x) => usesFallbacks(x?.engine, c.engine || machine.engine)), html`<div class="space-y-1.5">
        <div class="text-sm font-medium text-gray-800 dark:text-gray-200">Model dự phòng</div>
        <p class="text-[11px] text-gray-500">Model Local-AI lỗi 503 / quá tải / hết quota → tự chuyển sang dự phòng 1, rồi 2 (mọi job; series có thể đặt riêng).
          ${(c.fallback_models || []).length ? '' : 'Đề xuất sẵn: 1 model mạnh khác cùng tài khoản + 1 model mạnh ở nhà cung cấp khác — bấm Lưu để dùng.'}</p>
        ${FallbackFields(cat, { value: (c.fallback_models || []).length ? c.fallback_models : suggestFallbacks(cat, c.model || machine.model) })}
      </div>`)}
      <details ${Object.keys(c.stages || {}).length ? 'open' : ''} class="rounded-lg border border-gray-200 dark:border-gray-800">
        <summary class="cursor-pointer px-3 py-2 text-sm font-medium">Riêng từng bước${Object.keys(c.stages || {}).length ? ` · ${Object.keys(c.stages).length} bước đã đặt` : ''}</summary>
        <div class="px-3 pb-3 divide-y divide-gray-100 dark:divide-gray-800">
          ${CREATIVE_STAGES.map((st) => html`
            <div class="py-2 space-y-1">
              <div class="flex flex-wrap items-baseline justify-between gap-2"><span class="text-sm">${STAGES[st]}</span>${Effective(eng.stages[st])}</div>
              ${EngineFields(cat, { prefix: `${st}.`, value: (c.stages || {})[st] || {}, inherit: dflt, compact: true, stage: st })}
            </div>`)}
        </div>
      </details>
      <div class="flex flex-wrap items-center gap-3">
        <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="save" class="w-4 h-4"></i>Lưu vào config</button>
        <button type="button" data-action="refresh-engines" class="text-xs text-indigo-500 hover:underline">Tải lại danh sách model</button>
        <span class="text-[11px] text-gray-500">Áp dụng từ bước sáng tạo kế tiếp — không cần khởi động lại.</span>
      </div>
    </form>`;
}

export function readCreative(form) {
  const body = readPicker(form, '');
  const stages = {};
  for (const st of CREATIVE_STAGES) {
    const v = readPicker(form, `${st}.`);
    const layer = Object.fromEntries(Object.entries(v).filter(([, x]) => x));
    if (layer.engine || layer.model || layer.claude_model) stages[st] = layer;
  }
  const f = new FormData(form);
  return { ...body, stages, fallback_models: readFallbacks((k) => f.get(k)) };
}
