// Engine & model of ONE job (projects/<job>/engine_plan.json, PUT /api/jobs/<id>/engine): empty = the default of
// Trạng thái. Shows what each creative step will use (resolved by the server: run > job > config > machine).

import { html } from '../../util/html.js';
import { STAGES } from '../../util/format.js';
import { EngineFields, FallbackBox, FallbackFields, suggestFallbacks, usesFallbacks } from '../EnginePicker.js';
import { Effective } from '../EngineEditor.js';

export function JobEngine(d, cat) {
  if (!cat) return html`<p class="text-xs text-gray-500">Đang tải danh sách model…</p>`;
  const plan = d.engine_plan || {};
  const pending = (d.stages || []).filter((s) => s.planned && s.status !== 'completed');
  const stopped = ['paused', 'failed'].includes(d.card?.view);          // hết quota / lỗi: change the model, run on
  const quota = ['model_quota', 'quota', 'model_auth'].includes(d.card?.reason) || /quota/i.test(d.card?.reason || '');
  const cfgFb = cat.default?.creative?.fallback_models || [];
  const fb = (plan.fallback_models || []).length ? plan.fallback_models : cfgFb.length ? [] : suggestFallbacks(cat, plan.model || cat.default?.creative?.model);
  return html`
    <form data-action="save-job-engine" class="space-y-2">
      ${stopped && quota ? html`<p class="text-xs text-amber-600 dark:text-amber-400">Job dừng vì model hết quota / bị từ chối — chọn model khác (hoặc thêm model dự phòng) rồi bấm <b>Lưu & chạy tiếp</b>.</p>` : ''}
      ${EngineFields(cat, { prefix: 'je_', value: plan, inherit: { engine: cat.default?.engine, model: cat.default?.creative?.model || cat.default?.local_model } })}
      ${FallbackBox(usesFallbacks(plan.engine, cat.default?.engine), html`<div class="space-y-1"><span class="text-xs font-medium text-gray-700 dark:text-gray-300">Model dự phòng</span>
        <span class="block text-[11px] text-gray-500">Model chính lỗi 503 / quá tải / hết quota → tự chuyển (chỉ Local-AI).</span>
        ${FallbackFields(cat, { prefix: 'je_', value: fb, inherit: cfgFb })}</div>`)}
      <div class="flex flex-wrap items-center gap-3">
        ${stopped ? html`<button type="submit" value="resume" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="play" class="w-4 h-4"></i>Lưu & chạy tiếp</button>` : ''}
        <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800"><i data-lucide="save" class="w-4 h-4"></i>Lưu cho job</button>
        ${plan.stages ? html`<span class="text-[11px] text-gray-500">Job có đặt riêng ${Object.keys(plan.stages).length} bước (qua API).</span>` : ''}
      </div>
      ${pending.length ? html`<ul class="text-[11px] text-gray-500 space-y-0.5">${pending.map((s) => html`<li>${STAGES[s.stage]}: ${Effective(s.planned)}</li>`)}</ul>`
        : html`<p class="text-[11px] text-gray-500">Các bước sáng tạo đã xong; đổi ở đây áp dụng khi làm lại một bước.</p>`}
    </form>`;
}
