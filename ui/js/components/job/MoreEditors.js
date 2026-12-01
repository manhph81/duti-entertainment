// Sửa tay Brief · Research · Góc video · Caption (docs/STEP-EDIT-PLAN.md E5). Same contract as ScriptEditor:
// Editor(d, data) renders a form[data-step-form=<stage>]; read<…>(form, base) → the artifact; edit<…>(data, op, i, list)
// adds / removes / moves an item of a list (data-se="add|del|up|down" data-list="facts|avoid|concepts").

import { html, cls } from '../../util/html.js';
import { safeUrl } from './panels.js';

const input = 'w-full px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const btn = 'inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-30';
const L = (label, control, hint = '') => html`<label class="block space-y-1"><span class="text-[11px] text-gray-500">${label}</span>${control}${hint ? html`<span class="block text-[10px] text-gray-400">${hint}</span>` : ''}</label>`;
const lines = (v) => String(v || '').split('\n').map((x) => x.trim()).filter(Boolean);
const commas = (v) => String(v || '').split(',').map((x) => x.trim()).filter(Boolean);

function Footer(label) {
  return html`
    <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-gray-200 dark:border-gray-800">
      <button type="button" data-se="check" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800"><i data-lucide="clipboard-check" class="w-4 h-4"></i>Kiểm tra (ảnh hưởng)</button>
      <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="save" class="w-4 h-4"></i>${label}</button>
      <button type="button" data-se="cancel" class="text-sm text-gray-500 hover:underline">Huỷ sửa</button>
    </div>
    <div data-part="se-result"></div>`;
}

const Moves = (list, i, n) => html`
  <button type="button" data-se="up" data-list="${list}" data-i="${i}" class="${btn}" ${i === 0 ? 'disabled' : ''} title="Lên">↑</button>
  <button type="button" data-se="down" data-list="${list}" data-i="${i}" class="${btn}" ${i === n - 1 ? 'disabled' : ''} title="Xuống">↓</button>
  <button type="button" data-se="del" data-list="${list}" data-i="${i}" class="${cls(btn, 'text-red-600 dark:text-red-300')}" title="Xoá">✕</button>`;

// shared list operation on data[key] (blank = new item)
export function editList(data, op, i, key, blank) {
  const a = [...(data[key] || [])];
  if (op === 'up' && i > 0) [a[i - 1], a[i]] = [a[i], a[i - 1]];
  else if (op === 'down' && i < a.length - 1) [a[i + 1], a[i]] = [a[i], a[i + 1]];
  else if (op === 'del') a.splice(i, 1);
  else if (op === 'add') a.push(blank(a));
  return { ...data, [key]: a };
}

// ---------------------------------------------------------------- Brief
export const PLATFORMS = { tiktok: 'TikTok', reels: 'Facebook / Instagram Reels', shorts: 'YouTube Shorts' };

export function BriefEditor(d, b) {
  return html`
    <form data-step-form="intake" class="space-y-3">
      ${L('Chủ đề', html`<input name="topic" required minlength="3" value="${b.topic || ''}" class="${input}">`)}
      <div class="grid gap-2 sm:grid-cols-[minmax(0,1fr)_8rem]">
        ${L('Đối tượng', html`<input name="audience" required minlength="3" value="${b.audience || ''}" class="${input}">`)}
        ${L('Độ dài (giây)', html`<input name="duration_s" type="number" min="15" max="180" required value="${b.duration_s || 60}" class="${input}">`)}
      </div>
      <fieldset class="space-y-1"><legend class="text-[11px] text-gray-500">Nền tảng</legend>
        <div class="flex flex-wrap gap-3">${Object.entries(PLATFORMS).map(([k, v]) => html`
          <label class="inline-flex items-center gap-1.5 text-sm"><input type="checkbox" name="platforms" value="${k}" ${(b.platforms || []).includes(k) ? 'checked' : ''}> ${v}</label>`)}</div>
      </fieldset>
      ${L('Mục tiêu (người xem làm / cảm thấy gì ở cuối)', html`<input name="goal" required value="${b.goal || ''}" class="${input}">`)}
      ${L('Giọng điệu', html`<input name="tone" value="${b.tone || ''}" class="${input}">`)}
      ${L('Ràng buộc (mỗi dòng 1 ý)', html`<textarea name="constraints" rows="3" class="${input}">${(b.constraints || []).join('\n')}</textarea>`)}
      ${L('Link tham khảo (mỗi dòng 1 link http(s))', html`<textarea name="reference_urls" rows="2" class="${input}">${(b.reference_urls || []).join('\n')}</textarea>`)}
      <p class="text-[11px] text-amber-600 dark:text-amber-400">Đổi brief = mọi bước sau làm lại (Research → Caption).</p>
      ${Footer('Lưu brief…')}
    </form>`;
}

export function readBrief(form, base = {}) {
  const f = new FormData(form);
  const s = (k) => String(f.get(k) || '').trim();
  const out = { ...base, topic: s('topic'), audience: s('audience'), duration_s: Math.round(Number(s('duration_s')) || 60),
    platforms: f.getAll('platforms').map(String), goal: s('goal') };
  for (const [k, v] of [['tone', s('tone')]]) { if (v) out[k] = v; else delete out[k]; }
  const cons = lines(f.get('constraints'));
  if (cons.length) out.constraints = cons; else delete out.constraints;
  const urls = lines(f.get('reference_urls')).filter((u) => safeUrl(u));
  if (urls.length) out.reference_urls = urls; else delete out.reference_urls;
  return out;
}

// ---------------------------------------------------------------- Research: facts + things to avoid (angles kept)
export const EVIDENCE = { guideline: 'Khuyến nghị (WHO…)', review: 'Tổng quan', rct: 'Thử nghiệm RCT', lab_experiment: 'Thí nghiệm', cohort: 'Nghiên cứu theo dõi', animal: 'Trên động vật' };
export const FIT = ['hook', 'curiosity', 'value', 'open_loop', 'cta'];

export function usedFacts(d) {
  const ids = new Set();
  (d.script?.sections || []).forEach((s) => (s.sources || []).forEach((x) => ids.add(x)));
  return ids;
}

export function ResearchEditor(d, r) {
  const used = usedFacts(d);
  const facts = r.facts || [];
  return html`
    <form data-step-form="research" class="space-y-3">
      <div class="text-xs text-gray-500">${facts.length} fact (cần ≥ 3) · ${(r.angles || []).length} góc giữ nguyên · mọi số liệu trên video phải lấy từ đây.</div>
      <ol class="space-y-2">${facts.map((x, i) => html`
        <li data-rs-fact="${i}" class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
          <div class="flex flex-wrap items-center gap-2">
            <input name="f.${i}.id" value="${x.id}" required pattern="f[0-9]{2}" class="${cls(input, '!w-20 font-mono')}">
            <select name="f.${i}.evidence" class="${cls(input, '!w-44')}">${Object.entries(EVIDENCE).map(([k, v]) => html`<option value="${k}" ${k === x.evidence ? 'selected' : ''}>${v}</option>`)}</select>
            ${used.has(x.id) ? html`<span class="text-[11px] text-amber-600 dark:text-amber-400">kịch bản đang dùng</span>` : ''}
            <span class="flex-1"></span>${Moves('facts', i, facts.length)}
          </div>
          ${L('Nội dung nói trên video', html`<textarea name="f.${i}.claim_vi" rows="2" required class="${input}">${x.claim_vi || ''}</textarea>`)}
          <div class="grid gap-2 sm:grid-cols-2">
            ${L('Chi tiết', html`<textarea name="f.${i}.detail" rows="2" class="${input}">${x.detail || ''}</textarea>`)}
            ${L('Không được nói quá (caveat)', html`<textarea name="f.${i}.caveats" rows="2" required class="${input}">${x.caveats || ''}</textarea>`)}
          </div>
          <div class="grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_7rem]">
            ${L('Nguồn (trích dẫn)', html`<input name="f.${i}.citation" value="${x.source?.citation || ''}" required class="${input}">`)}
            ${L('Link nguồn', html`<input name="f.${i}.url" type="url" pattern="https?://.+" value="${safeUrl(x.source?.url)}" required class="${input}">`)}
            ${L('Cỡ mẫu', html`<input name="f.${i}.sample_size" type="number" min="1" value="${x.sample_size || ''}" class="${input}">`)}
          </div>
          <div class="grid gap-2 sm:grid-cols-2">
            ${L('Con số (phẩy)', html`<input name="f.${i}.numbers" value="${(x.numbers || []).join(', ')}" class="${input}">`)}
            <div class="flex flex-wrap items-end gap-2 text-xs text-gray-500">Hợp đoạn: ${FIT.map((k) => html`<label class="inline-flex items-center gap-1"><input type="checkbox" name="f.${i}.fit" value="${k}" ${(x.fit || []).includes(k) ? 'checked' : ''}>${k}</label>`)}</div>
          </div>
          <input type="hidden" name="f.${i}.extra" value="${JSON.stringify(x.source?.extra_urls || [])}">
        </li>`)}</ol>
      <button type="button" data-se="add" data-list="facts" class="${btn}">+ Thêm fact</button>
      <div class="space-y-2">
        <div class="text-sm font-medium text-gray-800 dark:text-gray-200">Không được nói</div>
        <ol class="space-y-1.5">${(r.avoid || []).map((x, i) => html`
          <li data-rs-avoid="${i}" class="grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-start">
            <input name="a.${i}.claim" value="${x.claim || ''}" required placeholder="Câu sai / dễ hiểu nhầm" class="${input}">
            <input name="a.${i}.reason" value="${x.reason || ''}" required placeholder="Vì sao" class="${input}">
            <div class="flex gap-1">${Moves('avoid', i, (r.avoid || []).length)}</div>
          </li>`)}</ol>
        <button type="button" data-se="add" data-list="avoid" class="${btn}">+ Thêm điều cần tránh</button>
      </div>
      <p class="text-[11px] text-amber-600 dark:text-amber-400">Đổi research = Góc video → Caption làm lại.</p>
      ${Footer('Lưu research…')}
    </form>`;
}

export function readResearch(form, base = {}) {
  const f = new FormData(form);
  const facts = [...form.querySelectorAll('[data-rs-fact]')].map((_, i) => {
    const g = (k) => String(f.get(`f.${i}.${k}`) ?? '').trim();
    const x = { id: g('id'), claim_vi: g('claim_vi'), evidence: g('evidence'), caveats: g('caveats'), source: { citation: g('citation'), url: g('url') } };
    let extra = [];
    try { extra = JSON.parse(g('extra') || '[]'); } catch { extra = []; }
    if (extra.length) x.source.extra_urls = extra;
    if (g('detail')) x.detail = g('detail');
    if (commas(g('numbers')).length) x.numbers = commas(g('numbers'));
    if (Number(g('sample_size')) >= 1) x.sample_size = Math.round(Number(g('sample_size')));
    const fit = f.getAll(`f.${i}.fit`).map(String);
    if (fit.length) x.fit = fit;
    return x;
  });
  const avoid = [...form.querySelectorAll('[data-rs-avoid]')].map((_, i) => ({ claim: String(f.get(`a.${i}.claim`) || '').trim(), reason: String(f.get(`a.${i}.reason`) || '').trim() }));
  return { ...base, facts, avoid };
}

export function editResearch(r, op, i, list = 'facts') {
  if (list === 'avoid') return editList(r, op, i, 'avoid', () => ({ claim: '', reason: '' }));
  return editList(r, op, i, 'facts', (a) => {
    let k = a.length + 1;
    const id = (v) => `f${String(v).padStart(2, '0')}`;
    while (a.some((x) => x.id === id(k))) k += 1;
    return { id: id(k), claim_vi: '', evidence: 'review', caveats: '', source: { citation: '', url: '' } };
  });
}

// ---------------------------------------------------------------- Góc video (proposal)
export const PLAN_FIELDS = { voice: 'Giọng đọc', visuals: 'Hình ảnh', music: 'Nhạc', subtitles: 'Phụ đề', compose: 'Dựng' };

export function ProposalEditor(d, p) {
  const opts = p.concept_options || [];
  return html`
    <form data-step-form="proposal" class="space-y-3">
      <ol class="space-y-2">${opts.map((o, i) => html`
        <li data-pp-concept="${i}" class="${cls('rounded-lg border p-3 space-y-2', o.id === p.selected_concept ? 'border-indigo-500' : 'border-gray-200 dark:border-gray-800')}">
          <div class="flex flex-wrap items-center gap-2">
            <label class="inline-flex items-center gap-1.5 text-sm font-medium"><input type="radio" name="selected" value="${o.id}" ${o.id === p.selected_concept ? 'checked' : ''}> Dùng góc này</label>
            <input name="c.${i}.id" value="${o.id}" required class="${cls(input, '!w-16 font-mono')}">
            <input name="c.${i}.title" value="${o.title || ''}" required placeholder="Tên góc" class="${cls(input, '!w-48')}">
            <span class="flex-1"></span>${Moves('concepts', i, opts.length)}
          </div>
          ${L('Hook (câu mở đầu)', html`<textarea name="c.${i}.hook" rows="2" required class="${input}">${o.hook || ''}</textarea>`)}
          ${L('Fact dùng (phẩy)', html`<input name="c.${i}.fact_ids" value="${(o.fact_ids || []).join(', ')}" class="${input}">`)}
        </li>`)}</ol>
      <button type="button" data-se="add" data-list="concepts" class="${btn}">+ Thêm góc</button>
      <div class="grid gap-2 sm:grid-cols-2">${Object.entries(PLAN_FIELDS).map(([k, v]) => L(`Kế hoạch · ${v}`, html`<input name="plan.${k}" required value="${(p.production_plan || {})[k] || ''}" class="${input}">`))}</div>
      <p class="text-[11px] text-amber-600 dark:text-amber-400">Đổi góc / hook = Kịch bản → Caption làm lại.</p>
      ${Footer('Lưu góc video…')}
    </form>`;
}

export function readProposal(form, base = {}) {
  const f = new FormData(form);
  const concept_options = [...form.querySelectorAll('[data-pp-concept]')].map((_, i) => {
    const o = { id: String(f.get(`c.${i}.id`) || '').trim(), title: String(f.get(`c.${i}.title`) || '').trim(), hook: String(f.get(`c.${i}.hook`) || '').trim() };
    const ids = commas(f.get(`c.${i}.fact_ids`));
    if (ids.length) o.fact_ids = ids;
    return o;
  });
  const plan = { ...(base.production_plan || {}) };
  Object.keys(PLAN_FIELDS).forEach((k) => { plan[k] = String(f.get(`plan.${k}`) || '').trim(); });
  const sel = String(f.get('selected') || base.selected_concept || concept_options[0]?.id || '');
  return { ...base, concept_options, selected_concept: sel, production_plan: plan };
}

export function editProposal(p, op, i) {
  return editList(p, op, i, 'concept_options', (a) => {
    let k = a.length;
    while (a.some((x) => x.id === `a${k}`)) k += 1;
    return { id: `a${k}`, title: '', hook: '' };
  });
}

// ---------------------------------------------------------------- Caption (markdown)
export function CaptionEditor(d, text) {
  const tags = (String(text).match(/#[^\s#]+/g) || []).length;
  return html`
    <form data-step-form="package" class="space-y-3">
      ${L(`Caption (Markdown) · ${String(text).length} ký tự · ${tags} hashtag`, html`<textarea name="captions" rows="18" required class="${cls(input, 'font-mono text-xs')}">${text}</textarea>`,
        'TikTok ≤ 2200 ký tự · Reels ≤ 2200 · Shorts: tiêu đề ≤ 100. Giữ checklist "nhãn nội dung AI" + nguồn nhạc trước khi đăng.')}
      ${Footer('Lưu caption…')}
    </form>`;
}

export const readCaption = (form) => String(new FormData(form).get('captions') || '');
export const editCaption = (t) => t;
