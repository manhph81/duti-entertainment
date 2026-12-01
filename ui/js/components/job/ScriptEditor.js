// Sửa kịch bản bằng tay (docs/STEP-EDIT-PLAN.md E3): every section's narration / subtitle / on-screen text / sources,
// add · remove · reorder sections, live syllable count → seconds, "Kiểm tra" = dry run (QA + what becomes "chưa làm").
// Pure render + readScript(form); JobDrawer keeps the working copy and wires the buttons (data-se="…").

import { html, cls } from '../../util/html.js';
import { duration, STAGES } from '../../util/format.js';

export const KINDS = { hook: 'Hook', curiosity: 'Gợi tò mò', value: 'Nội dung', open_loop: 'Mở vòng', cta: 'Kêu gọi' };
const input = 'w-full px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const btn = 'inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-30';

// same rule as studio/script_timing.count_syllables: words of letters / digits, [tags] ignored
export const syllables = (t) => ((t || '').replace(/\[[^\]]*\]/g, ' ').match(/[0-9A-Za-zÀ-ỹĐđ]+/gu) || []).length;
export const seconds = (t, rate) => syllables(t) / (rate || 4.75);

function Section(x, i, n, rate) {
  const f = (k) => `s.${i}.${k}`;
  return html`
    <li data-se-section="${i}" class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
      <div class="flex flex-wrap items-center gap-2">
        <span class="font-mono text-xs text-gray-400 w-6">${i + 1}</span>
        <input name="${f('id')}" value="${x.id || ''}" required pattern="[a-z0-9_\\-]+" title="chữ thường, số, _ -" class="${cls(input, '!w-28 font-mono')}">
        <select name="${f('kind')}" class="${cls(input, '!w-36')}">
          ${Object.entries(KINDS).map(([k, v]) => html`<option value="${k}" ${k === x.kind ? 'selected' : ''}>${v}</option>`)}
        </select>
        <label class="inline-flex items-center gap-1 text-xs text-gray-500"><input type="checkbox" name="${f('curiosity_beat')}" value="1" ${x.curiosity_beat ? 'checked' : ''}> ⚡ nhịp tò mò</label>
        <span class="flex-1"></span>
        <span data-se-count="${i}" class="text-[11px] text-gray-500">${syllables(x.narration)} âm tiết ≈ ${seconds(x.narration, rate).toFixed(1)}s</span>
        <button type="button" data-se="up" data-i="${i}" class="${btn}" ${i === 0 ? 'disabled' : ''} title="Lên">↑</button>
        <button type="button" data-se="down" data-i="${i}" class="${btn}" ${i === n - 1 ? 'disabled' : ''} title="Xuống">↓</button>
        <button type="button" data-se="del" data-i="${i}" class="${cls(btn, 'text-red-600 dark:text-red-300')}" ${n === 1 ? 'disabled' : ''} title="Xoá đoạn">✕</button>
      </div>
      <label class="block space-y-1"><span class="text-[11px] text-gray-500">Lời đọc (giọng đọc đúng chữ này)</span>
        <textarea name="${f('narration')}" data-se-narration="${i}" rows="2" required class="${input}">${x.narration || ''}</textarea></label>
      <div class="grid gap-2 sm:grid-cols-2">
        <label class="block space-y-1"><span class="text-[11px] text-gray-500">Phụ đề (trống = như lời đọc; viết số bằng chữ số)</span>
          <textarea name="${f('subtitle_text')}" rows="2" class="${input}">${x.subtitle_text && x.subtitle_text !== x.narration ? x.subtitle_text : ''}</textarea></label>
        <div class="space-y-2">
          <label class="block space-y-1"><span class="text-[11px] text-gray-500">Chữ trên hình</span>
            <input name="${f('on_screen_text')}" value="${x.on_screen_text || ''}" class="${input}"></label>
          <label class="block space-y-1"><span class="text-[11px] text-gray-500">Nguồn (id fact, cách nhau dấu phẩy)</span>
            <input name="${f('sources')}" value="${(x.sources || []).join(', ')}" list="se-facts" placeholder="vd f01, f03" class="${input}"></label>
        </div>
      </div>
      <input type="hidden" name="${f('start_s')}" value="${x.start_s ?? 0}"><input type="hidden" name="${f('end_s')}" value="${x.end_s ?? 1}">
    </li>`;
}

export function Totals(script, rate, target) {
  const sec = (script.sections || []).reduce((a, x) => a + seconds(x.narration, rate), 0);
  const off = target ? sec - target : 0;
  return html`<span class="${cls('text-xs', target && Math.abs(off) > target * 0.15 ? 'text-amber-600 dark:text-amber-400' : 'text-gray-500')}">
    Tổng ≈ <b>${duration(sec)}</b> đọc${target ? ` / mục tiêu ${duration(target)} (${off >= 0 ? '+' : ''}${Math.round(off)}s)` : ''} · ${(script.sections || []).length} đoạn</span>`;
}

export function ScriptEditor(d, script) {
  const rate = d.speaking_rate || 4.75;
  const target = d.brief?.duration_s;
  const facts = (d.research?.facts || []).map((f) => f.id);
  const n = (script.sections || []).length;
  return html`
    <form data-step-form="script" class="space-y-3">
      <div class="grid gap-2 sm:grid-cols-2">
        <label class="block space-y-1"><span class="text-[11px] text-gray-500">Tiêu đề</span>
          <input name="title" required value="${script.title || ''}" class="${input}"></label>
        <label class="block space-y-1"><span class="text-[11px] text-gray-500">Chỉ dẫn giọng đọc</span>
          <input name="voice_direction" value="${script.voice_direction || ''}" class="${input}"></label>
      </div>
      <datalist id="se-facts">${facts.map((id) => html`<option value="${id}">`)}</datalist>
      <ol class="space-y-2">${(script.sections || []).map((x, i) => Section(x, i, n, rate))}</ol>
      <div class="flex flex-wrap items-center gap-2">
        <button type="button" data-se="add" class="${btn}">+ Thêm đoạn</button>
        <span data-se-totals>${Totals(script, rate, target)}</span>
      </div>
      <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-gray-200 dark:border-gray-800">
        <button type="button" data-se="check" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800"><i data-lucide="clipboard-check" class="w-4 h-4"></i>Kiểm tra (QA + ảnh hưởng)</button>
        <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="save" class="w-4 h-4"></i>Lưu kịch bản…</button>
        <button type="button" data-se="cancel" class="text-sm text-gray-500 hover:underline">Huỷ sửa</button>
      </div>
      <div data-part="se-result"></div>
    </form>`;
}

// form → script object (timings come back from job fill on the server)
export function readScript(form, base = {}) {
  const f = new FormData(form);
  const n = form.querySelectorAll('[data-se-section]').length;
  const sections = [];
  for (let i = 0; i < n; i += 1) {
    const g = (k) => String(f.get(`s.${i}.${k}`) ?? '').trim();
    const sec = { id: g('id'), kind: g('kind') || 'value', start_s: Number(g('start_s')) || 0, end_s: Number(g('end_s')) || 1, narration: g('narration') };
    if (g('on_screen_text')) sec.on_screen_text = g('on_screen_text');
    if (g('subtitle_text')) sec.subtitle_text = g('subtitle_text');
    if (f.get(`s.${i}.curiosity_beat`)) sec.curiosity_beat = true;
    const src = g('sources').split(',').map((x) => x.trim()).filter(Boolean);
    if (src.length) sec.sources = src;
    sections.push(sec);
  }
  const out = { ...base, title: String(f.get('title') || '').trim(), sections };
  const vd = String(f.get('voice_direction') || '').trim();
  if (vd) out.voice_direction = vd; else delete out.voice_direction;
  return out;
}

// add / remove / move a section of the working copy
export function editSections(script, op, i) {
  const s = [...(script.sections || [])];
  if (op === 'up' && i > 0) [s[i - 1], s[i]] = [s[i], s[i - 1]];
  else if (op === 'down' && i < s.length - 1) [s[i + 1], s[i]] = [s[i], s[i + 1]];
  else if (op === 'del' && s.length > 1) s.splice(i, 1);
  else if (op === 'add') {
    let k = s.length + 1;
    while (s.some((x) => x.id === `v${k}`)) k += 1;
    s.splice(s.length && s[s.length - 1].kind === 'cta' ? s.length - 1 : s.length, 0, { id: `v${k}`, kind: 'value', start_s: 0, end_s: 1, narration: '' });
  }
  return { ...script, sections: s };
}

// dry-run answer (PUT …?dry_run) → what saving does, in words (confirm box + result area)
export function impactLines(r) {
  const imp = r.impact || {};
  const lines = [];
  if (imp.draft) lines.push(`Job đã phát hành → mở bản nháp v${imp.draft_v} (bản phát hành v${imp.release} giữ nguyên).`);
  if ((imp.reset || []).length) lines.push(`Sẽ thành "chưa làm": ${imp.reset.map((x) => x.label).join(', ')}.`);
  if (imp.voice_sections) lines.push(imp.voice_sections.length ? `Giọng đọc làm lại ${imp.voice_sections.length} đoạn: ${imp.voice_sections.join(', ')} (đoạn khác giữ).` : 'Không đổi lời đọc → giọng đọc giữ nguyên.');
  else if (imp.image_scenes) lines.push(imp.image_scenes.length ? `Ảnh vẽ lại ${imp.image_scenes.length} cảnh: ${imp.image_scenes.join(', ')} (~5 phút/ảnh; cảnh khác giữ ảnh).` : 'Không đổi prompt / loại cảnh → ảnh giữ nguyên.');
  else if ((imp.media || []).some((m) => m.startsWith('assets/'))) lines.push(`Làm lại: ${imp.media.filter((m) => m.startsWith('assets/')).join(', ')}.`);
  if (imp.change === 'text') lines.push(`Cùng các đoạn như cũ → ${STAGES.scene_plan} + ảnh giữ nguyên.`);
  if (imp.change === 'motion') lines.push('Chỉ đổi mô tả / góc máy / chuyển động / chữ nổi bật → giọng · ảnh · nhạc giữ nguyên, chỉ dựng + render lại.');
  if ((imp.media || []).includes('final.mp4')) lines.push('Video cũ (final.mp4) chuyển vào lịch sử; render lại sau khi làm xong giọng.');
  if (r.qa) lines.push(`QA kịch bản: ${r.qa.score ?? '?'}/100 ${r.qa.passed ? '✔ đạt' : `✘ chưa đạt (cần ≥ ${r.qa.min_score ?? 85})`}${(r.qa.issues || []).length ? ` — ${r.qa.issues.slice(0, 3).join(' · ')}` : ''}`);
  return lines;
}

export function CheckResult(r) {
  return html`
    <div class="${cls('rounded-lg border p-3 text-xs space-y-1', r.qa && !r.qa.passed ? 'border-amber-500/40 bg-amber-500/5' : 'border-emerald-500/40 bg-emerald-500/5')}">
      ${impactLines(r).map((l) => html`<p>${l}</p>`)}
      ${(r.qa?.issues || []).length > 3 ? html`<details><summary class="cursor-pointer text-gray-500">Tất cả lỗi QA (${r.qa.issues.length})</summary><ul class="list-disc pl-4">${r.qa.issues.map((i) => html`<li>${i}</li>`)}</ul></details>` : ''}
    </div>`;
}
