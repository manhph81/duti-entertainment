// Engine + model picker (docs/ENGINE-PLAN.md): [Engine ▾] then either [Claude model ▾] or [Nguồn ▾ → Model ▾] (Ollama of
// this machine / each API account of local-ai-agent). Pure render from the catalog of GET /api/engines; app.js wires
// every [data-engine-picker] (show the right selects, refill models when the source changes).
// Submitted fields: <prefix>engine · <prefix>claude_model · <prefix>model. The source select has no name (UI only).

import { html, cls } from '../util/html.js';

let catalog = null;
export const setCatalog = (c) => { catalog = c; };
export const getCatalog = () => catalog;
export async function ensureCatalog(api, refresh = false) {
  if (!catalog || refresh) catalog = await api.engines(refresh);
  return catalog;
}

const input = 'px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500 max-w-full';
export const ENGINE_LABEL = { claude: 'Claude', local: 'Local-AI', chat: 'Agent chat' };

export function sourceOf(cat, model) {
  const sources = cat?.local?.sources || [];
  if (!model) return sources[0]?.id || 'ollama';
  return (sources.find((s) => s.models.some((m) => m.id === model)) || (model.startsWith('api:') ? { id: model.split(':')[1] } : sources[0]))?.id || 'ollama';
}

// fit of a model for a step (mirror of studio/model_fit.fit): stage '' = "mọi bước" → the hardest need (strong)
const NEED_OF = (cat, stage) => (stage && cat?.stage_need?.[stage]) || 'strong';
export function modelFit(m, need = 'strong') {
  if (m.avoid) return ['avoid', m.avoid];
  if (need === 'strong') return { strong: ['recommended', 'model mạnh: viết dài, giữ đúng JSON'], medium: ['ok', 'nhanh; có thể cần sửa / thử lại nhiều hơn'], small: ['avoid', 'model nhỏ hay sai JSON / QA kịch bản'] }[m.tier] || ['ok', ''];
  return { strong: ['ok', 'chất lượng cao nhưng chậm / tốn hạn mức hơn'], medium: ['recommended', 'nhanh, đủ cho nội dung ngắn'], small: ['ok', 'nhỏ, nhanh — kiểm tra lại kết quả'] }[m.tier] || ['ok', ''];
}
const GROUP = { recommended: '✓ Nên dùng', ok: '◐ Dùng được', avoid: '✗ Không nên' };
const STEP_NAME = { intake: 'Brief', research: 'Research', proposal: 'Góc video', script: 'Kịch bản', scene_plan: 'Cảnh', package: 'Caption' };

export function ModelOptions(cat, sourceId, value, { blank = 'Theo mặc định', stage = '' } = {}) {
  const src = (cat?.local?.sources || []).find((s) => s.id === sourceId);
  const models = src?.models || [];
  const known = !value || models.some((m) => m.id === value);
  const need = NEED_OF(cat, stage);
  const forWhat = stage ? STEP_NAME[stage] || stage : 'mọi bước (theo bước khó nhất: Kịch bản / Cảnh)';
  const groups = { recommended: [], ok: [], avoid: [] };
  models.forEach((m) => { const [g, why] = modelFit(m, need); groups[g].push([m, why]); });
  const opt = ([m, why]) => html`<option value="${m.id}" title="${why}${(m.flags || []).length ? ` · ${m.flags.join(', ')}` : ''}" ${m.id === value ? 'selected' : ''} ${m.blocked ? 'disabled' : ''}>${m.label}${(m.flags || []).includes('thử nghiệm') ? ' (thử nghiệm)' : ''}${(m.flags || []).includes('free') ? ' · free' : ''}${m.note ? ` ${m.note}` : ''}</option>`;
  return html`
    <option value="">${blank}</option>
    ${known ? '' : html`<option value="${value}" selected>${value} (không còn trong danh sách)</option>`}
    ${Object.entries(groups).filter(([, list]) => list.length).map(([g, list]) => html`
      <optgroup label="${GROUP[g]} cho ${forWhat} (${list.length})">${list.map(opt)}</optgroup>`)}`;
}

// the Nguồn list for a step: Ollama first, then sources with the most "nên dùng" models; each says how many models of
// it suit this step (✓ nên dùng · ◐ dùng được); a source with nothing usable for the step is listed last, marked
export function sourceStats(cat, s, stage = '') {
  const need = NEED_OF(cat, stage);
  const n = { recommended: 0, ok: 0, avoid: 0 };
  (s.models || []).forEach((m) => { if (!m.blocked) n[modelFit(m, need)[0]] += 1; });
  return n;
}

export function SourceOptions(cat, selected, stage = '') {
  const rows = (cat?.local?.sources || []).map((s) => ({ s, n: sourceStats(cat, s, stage) }));
  rows.sort((a, b) => (a.s.id === 'ollama' ? -1 : b.s.id === 'ollama' ? 1 : 0)
    || (b.n.recommended - a.n.recommended) || (b.n.ok - a.n.ok) || a.s.label.localeCompare(b.s.label));
  return html`${rows.map(({ s, n }) => html`<option value="${s.id}" ${s.id === selected ? 'selected' : ''}>${s.label} — ${
    n.recommended || n.ok ? `✓${n.recommended} · ◐${n.ok}` : 'không có model hợp bước này'}</option>`)}`;
}

// one line under the picker: is the chosen model a good fit for this step?
export function FitHint(cat, model, stage = '') {
  if (!model) return '';
  const m = (cat?.local?.sources || []).flatMap((s) => s.models).find((x) => x.id === model);
  if (!m) return '';
  const [g, why] = modelFit(m, NEED_OF(cat, stage));
  const tone = { recommended: 'text-emerald-600 dark:text-emerald-400', ok: 'text-gray-500', avoid: 'text-red-600 dark:text-red-400' }[g];
  return html`<span class="${tone}">${GROUP[g]}${stage ? ` cho ${STEP_NAME[stage] || stage}` : ''}: ${why}${(m.flags || []).length ? ` · ${m.flags.join(', ')}` : ''}</span>`;
}

// value = {engine, model, claude_model}; inherit = what an empty choice means (shown in the blank options);
// stage = the step this picker is for ('' = all steps) — groups the models into Nên dùng / Dùng được / Không nên
// blank = text of the empty model option (localOnly pickers: model dự phòng says "— Không —" / "Theo config (…)")
export function EngineFields(cat, { prefix = '', value = {}, inherit = null, localOnly = false, compact = false, stage = '', blank = '' } = {}) {
  const engine = localOnly ? 'local' : (value.engine || '');
  const shown = engine || inherit?.engine || 'claude';
  const src = sourceOf(cat, value.model || '');
  const sources = cat?.local?.sources || [];
  const ext = sources.find((s) => s.id === src)?.external;
  const inheritModel = inherit?.engine === 'local' && inherit?.model ? ` (${inherit.model})` : '';
  const hidden = sources.reduce((a, s) => a + (s.hidden || 0), 0);
  // fixed columns: the selects never resize with the length of the chosen option (engine · source · model)
  const cols = localOnly ? 'sm:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]' : 'sm:grid-cols-[12.5rem_minmax(0,15rem)_minmax(0,1fr)]';
  const sel = cls(input, 'w-full min-w-0 truncate');
  return html`
    <div data-engine-picker data-inherit="${inherit?.engine || 'claude'}" data-stage="${stage}" class="${cls('space-y-1', compact && 'text-xs')}">
      <div class="${cls('grid gap-2 grid-cols-1', cols)}">
        ${localOnly ? '' : html`
          <select name="${prefix}engine" data-ep="engine" class="${sel}">
            <option value="">${inherit ? `Theo mặc định (${ENGINE_LABEL[inherit.engine] || inherit.engine})` : 'Theo máy (run.sh)'}</option>
            ${(cat?.engines || []).map((e) => html`<option value="${e.id}" ${e.id === value.engine ? 'selected' : ''}>${e.label}</option>`)}
          </select>`}
        <select name="${prefix}claude_model" data-ep="claude" class="${cls(sel, shown !== 'claude' && 'hidden')}" title="Model Claude">
          ${(cat?.claude?.models || []).map((m) => html`<option value="${m.id}" ${m.id === (value.claude_model || '') ? 'selected' : ''}>${m.id ? m.label : (inherit ? 'Model Claude: theo mặc định' : m.label)}</option>`)}
        </select>
        <select data-ep="source" class="${cls(sel, shown !== 'local' && 'hidden')}" title="Nguồn model (local-ai-agent) — số model nên dùng / dùng được cho bước này">
          ${SourceOptions(cat, src, stage)}
        </select>
        <select name="${prefix}model" data-ep="model" class="${cls(sel, shown !== 'local' && 'hidden')}" title="Model">
          ${ModelOptions(cat, src, value.model || '', { blank: blank || (localOnly || inherit ? `Theo mặc định${inheritModel}` : 'Tự chọn theo máy'), stage })}
        </select>
      </div>
      <div data-ep="fit" class="${cls('text-[11px]', shown !== 'local' && 'hidden')}">${FitHint(cat, value.model, stage)}</div>
      <span data-ep="note" class="${cls('block text-[11px] text-amber-600 dark:text-amber-400', !(shown === 'local' && ext && value.model) && 'hidden')}">
        Dữ liệu job (chủ đề, research, kịch bản) sẽ gửi tới nhà cung cấp này.</span>
      ${hidden && shown === 'local' ? html`<span class="block text-[10px] text-gray-400">Đã ẩn ${hidden} model không viết được chữ hoặc hết credit (TTS, embedding, ảnh, nhạc, live…).</span>` : ''}
    </div>`;
}

// app.js: keep a picker consistent after a change (which selects show, models of the chosen source, fit, provider note)
export function syncPicker(box, changed) {
  const cat = getCatalog();
  const q = (k) => box.querySelector(`[data-ep="${k}"]`);
  const eng = q('engine');
  const shown = eng ? (eng.value || box.dataset.inherit || 'claude') : 'local';
  q('claude')?.classList.toggle('hidden', shown !== 'claude');
  q('source')?.classList.toggle('hidden', shown !== 'local');
  q('model')?.classList.toggle('hidden', shown !== 'local');
  q('fit')?.classList.toggle('hidden', shown !== 'local');
  if (changed?.dataset.ep === 'source' && q('model')) {
    const blank = q('model').options[0]?.textContent || 'Theo mặc định';
    q('model').innerHTML = String(ModelOptions(cat, changed.value, '', { blank, stage: box.dataset.stage || '' }));
  }
  if (q('fit')) q('fit').innerHTML = String(FitHint(cat, q('model')?.value, box.dataset.stage || ''));
  const src = (cat?.local?.sources || []).find((s) => s.id === q('source')?.value);
  q('note')?.classList.toggle('hidden', !(shown === 'local' && src?.external && q('model')?.value));
}

// Model dự phòng only works for Local-AI (studio/engine.resolve: claude / chat → no fallbacks): the box is shown only
// while some engine of its form / modal ([data-fallback-scope]) is — or inherits — local. app.js calls this on change.
export const usesFallbacks = (engine, inherit) => (engine || inherit || 'claude') === 'local';
export const FallbackBox = (show, inner) => html`<div data-fallback-box ${show ? '' : 'hidden'}>${inner}</div>`;
export function syncFallbacks(scope) {
  if (!scope) return;
  const need = [...scope.querySelectorAll('[data-engine-picker]')].some((box) => {
    const e = box.querySelector('[data-ep="engine"]');                        // model dự phòng pickers have none
    return e && usesFallbacks(e.value, box.dataset.inherit);
  });
  scope.querySelectorAll('[data-fallback-box]').forEach((b) => { b.hidden = !need; });
}

// form → {engine, model, claude_model} for one prefix (empty strings kept: "" = inherit)
export function readPicker(form, prefix = '') {
  const f = new FormData(form);
  const v = (k) => String(f.get(prefix + k) ?? '').trim();
  return { engine: v('engine'), model: v('model'), claude_model: v('claude_model') };
}

// ---- model dự phòng (studio/engine.py FALLBACK_KEY): local-ai models tried in order when the model fails (503 / quá tải,
// rate limit, timeout, hết quota). Submitted as <prefix>fallback_0, <prefix>fallback_1; blank = theo config.
export const FALLBACK_SLOTS = 2;
const usable = (m) => !m.blocked && !m.avoid && m.tier === 'strong';

// what we propose when none is set — for the reason seen on S06 (one Google model overloaded on every Gemini account):
// 1. another strong model of the same account (other model, other capacity), 2. a strong model of ANOTHER provider
export function suggestFallbacks(cat, primary) {
  const sources = (cat?.local?.sources || []).filter((s) => s.external);
  const home = sources.find((s) => s.models.some((m) => m.id === primary));
  const out = [];
  const same = home?.models.find((m) => usable(m) && m.id !== primary);
  if (same) out.push(same.id);
  const other = sources.filter((s) => s.provider !== home?.provider).flatMap((s) => s.models).find(usable);
  if (other) out.push(other.id);
  return out.slice(0, FALLBACK_SLOTS);
}

// one row per slot, the same picker as the model itself (Nguồn ▾ → Model ▾, Nên dùng / Dùng được / Không nên, fit hint,
// provider note; app.js syncPicker refills the models when the source changes). Field: <prefix>fallback_<i>_model.
export function FallbackFields(cat, { prefix = '', value = [], inherit = [], stage = '' } = {}) {
  const none = inherit.length ? `Theo config (${inherit.map((m) => m.split(':').pop()).join(', ')})` : '— Không dùng —';
  return html`<div data-fallbacks class="space-y-2">
    ${Array.from({ length: FALLBACK_SLOTS }, (_, i) => html`
      <div class="space-y-1"><span class="text-xs text-gray-500">Dự phòng ${i + 1}${i ? ' (khi dự phòng 1 cũng lỗi)' : ''}</span>
        ${EngineFields(cat, { prefix: `${prefix}fallback_${i}_`, value: { engine: 'local', model: value[i] || '' }, localOnly: true, compact: true, stage,
          blank: i ? '— Không dùng —' : none })}</div>`)}</div>`;
}

export const readFallbacks = (get, prefix = '') => Array.from({ length: FALLBACK_SLOTS }, (_, i) => get(`${prefix}fallback_${i}_model`))
  .map((v) => String(v || '').trim()).filter((v, i, a) => v && a.indexOf(v) === i);

