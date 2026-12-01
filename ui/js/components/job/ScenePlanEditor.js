// Sửa tay Cảnh (docs/STEP-EDIT-PLAN.md E4): every scene's type, script section, description, generation prompt, camera,
// motion, highlighted words — with the current picture next to its prompt; add · remove · reorder; live share of AI-image
// scenes vs line.scene_ai_image_min and how many scenes show the fixed character. Only scenes whose prompt / type change
// get a new picture (studio/invalidate.image_changes + the image hash in studio/tools/images.py).

import { html, cls } from '../../util/html.js';
import { duration } from '../../util/format.js';
import { fileUrl } from '../../api.js';

export const VISUAL = { ai_image: 'Ảnh AI', text_card: 'Thẻ chữ', stock_image: 'Ảnh stock', stock_video: 'Video stock', ai_video: 'Video AI' };
export const MOTION = { none: 'Đứng yên', zoom_in: 'Zoom vào', zoom_out: 'Zoom ra', pan_left: 'Lia trái', pan_right: 'Lia phải' };
const input = 'w-full px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const btn = 'inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-30';

export const usesCharacter = (prompt, name) => !!name && new RegExp(`(^|[\\s("'])${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')},`).test(prompt || '');

export function Summary(plan, minShare = 0.6, character = '') {
  const scenes = plan.scenes || [];
  const ai = scenes.filter((x) => x.visual_type === 'ai_image').length;
  const need = Math.ceil(scenes.length * minShare);
  const withChar = character ? scenes.filter((x) => x.visual_type === 'ai_image' && usesCharacter(x.prompt, character)).length : 0;
  return html`<span class="${cls('text-xs', ai < need ? 'text-amber-600 dark:text-amber-400' : 'text-gray-500')}">
    ${scenes.length} cảnh · ảnh AI ${ai}/${scenes.length} (cần ≥ ${need})${character ? ` · có ${character}: ${withChar}/${ai}` : ''}</span>`;
}

function Scene(d, x, i, n, sections) {
  const f = (k) => `c.${i}.${k}`;
  const orig = (d.scene_plan?.scenes || []).find((o) => o.id === x.id);
  const img = orig?.image && x.visual_type === 'ai_image' ? orig.image : null;
  const redraw = x.visual_type === 'ai_image' && (!orig || orig.visual_type !== x.visual_type || (orig.prompt || '').trim() !== (x.prompt || '').trim());
  return html`
    <li data-sp-scene="${i}" class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 grid gap-3 sm:grid-cols-[6rem_minmax(0,1fr)]">
      <div class="space-y-1">
        <div class="relative ratio-9-16 rounded-md overflow-hidden bg-gray-100 dark:bg-gray-950">
          ${img ? html`<img src="${fileUrl(d.card.id, img, d.files_v)}" alt="${x.id}" loading="lazy" class="absolute inset-0 w-full h-full object-cover">`
            : html`<div class="absolute inset-0 flex items-center justify-center text-[10px] text-gray-400 text-center p-1">${x.visual_type === 'text_card' ? 'Thẻ chữ' : 'Chưa có ảnh'}</div>`}
        </div>
        <div data-sp-redraw="${i}" class="${cls('text-[10px] text-center', redraw ? 'text-amber-600 dark:text-amber-400' : 'text-gray-400')}">${redraw ? '↻ sẽ vẽ lại' : x.visual_type === 'ai_image' ? 'giữ ảnh' : ''}</div>
      </div>
      <div class="space-y-2 min-w-0">
        <div class="flex flex-wrap items-center gap-2">
          <input name="${f('id')}" value="${x.id}" required pattern="s[0-9]{2,3}" title="s01, s02… (truyện dài: s100…)" class="${cls(input, '!w-20 font-mono')}">
          <select name="${f('visual_type')}" data-sp-type="${i}" class="${cls(input, '!w-32')}">
            ${Object.entries(VISUAL).map(([k, v]) => html`<option value="${k}" ${k === x.visual_type ? 'selected' : ''}>${v}</option>`)}
          </select>
          <select name="${f('section_id')}" class="${cls(input, '!w-32')}" title="Đoạn kịch bản">
            ${sections.map((s) => html`<option value="${s}" ${s === x.section_id ? 'selected' : ''}>đoạn ${s}</option>`)}
          </select>
          <span class="text-[11px] text-gray-500">${duration(x.start_s || 0)}–${duration(x.end_s || 0)}</span>
          <span class="flex-1"></span>
          <button type="button" data-se="up" data-i="${i}" class="${btn}" ${i === 0 ? 'disabled' : ''} title="Lên">↑</button>
          <button type="button" data-se="down" data-i="${i}" class="${btn}" ${i === n - 1 ? 'disabled' : ''} title="Xuống">↓</button>
          <button type="button" data-se="del" data-i="${i}" class="${cls(btn, 'text-red-600 dark:text-red-300')}" ${n === 1 ? 'disabled' : ''} title="Xoá cảnh">✕</button>
        </div>
        <label class="block space-y-1"><span class="text-[11px] text-gray-500">Mô tả (người xem thấy gì)</span>
          <textarea name="${f('description')}" rows="2" required class="${input}">${x.description || ''}</textarea></label>
        <label class="block space-y-1"><span class="text-[11px] text-gray-500">Prompt tạo ảnh (bối cảnh, hành động, góc máy, ánh sáng · nhân vật: bắt đầu bằng tên, vd “An, …”)</span>
          <textarea name="${f('prompt')}" data-sp-prompt="${i}" rows="3" class="${input}">${x.prompt || ''}</textarea></label>
        <div class="grid gap-2 sm:grid-cols-3">
          <label class="block space-y-1"><span class="text-[11px] text-gray-500">Góc máy</span>
            <input name="${f('camera')}" value="${x.camera || ''}" class="${input}"></label>
          <label class="block space-y-1"><span class="text-[11px] text-gray-500">Chuyển động</span>
            <select name="${f('motion')}" class="${input}">${Object.entries(MOTION).map(([k, v]) => html`<option value="${k}" ${k === (x.motion || 'none') ? 'selected' : ''}>${v}</option>`)}</select></label>
          <label class="block space-y-1"><span class="text-[11px] text-gray-500">Chữ nổi bật (phẩy)</span>
            <input name="${f('highlight_words')}" value="${(x.highlight_words || []).join(', ')}" class="${input}"></label>
        </div>
      </div>
      <input type="hidden" name="${f('start_s')}" value="${x.start_s ?? 0}"><input type="hidden" name="${f('end_s')}" value="${x.end_s ?? 1}">
    </li>`;
}

export function ScenePlanEditor(d, plan) {
  const sb = plan.style_bible || {};
  const sections = (d.script?.sections || []).map((s) => s.id);
  const n = (plan.scenes || []).length;
  return html`
    <form data-step-form="scene_plan" class="space-y-3">
      <div class="grid gap-2 sm:grid-cols-[minmax(0,1fr)_14rem]">
        <label class="block space-y-1"><span class="text-[11px] text-gray-500">Style bible — phong cách chung (nối vào mọi prompt)</span>
          <textarea name="look" rows="2" required class="${input}">${sb.look || ''}</textarea></label>
        <label class="block space-y-1"><span class="text-[11px] text-gray-500">Bảng màu</span>
          <input name="palette" value="${sb.palette || ''}" class="${input}"></label>
      </div>
      <ol class="space-y-2">${(plan.scenes || []).map((x, i) => Scene(d, x, i, n, sections))}</ol>
      <div class="flex flex-wrap items-center gap-2">
        <button type="button" data-se="add" class="${btn}">+ Thêm cảnh</button>
        <span data-sp-summary>${Summary(plan, d.ai_image_min, d.character?.name)}</span>
      </div>
      <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-gray-200 dark:border-gray-800">
        <button type="button" data-se="check" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800"><i data-lucide="clipboard-check" class="w-4 h-4"></i>Kiểm tra (ảnh hưởng)</button>
        <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="save" class="w-4 h-4"></i>Lưu cảnh…</button>
        <button type="button" data-se="cancel" class="text-sm text-gray-500 hover:underline">Huỷ sửa</button>
      </div>
      <div data-part="se-result"></div>
    </form>`;
}

// form → scene_plan (timings come back from job fill; the API's extra "image" field is never sent)
export function readScenePlan(form, base = {}) {
  const f = new FormData(form);
  const n = form.querySelectorAll('[data-sp-scene]').length;
  const scenes = [];
  for (let i = 0; i < n; i += 1) {
    const g = (k) => String(f.get(`c.${i}.${k}`) ?? '').trim();
    const sc = { id: g('id'), section_id: g('section_id'), start_s: Number(g('start_s')) || 0, end_s: Number(g('end_s')) || 1,
      visual_type: g('visual_type') || 'ai_image', description: g('description') };
    if (g('prompt')) sc.prompt = g('prompt');
    if (g('camera')) sc.camera = g('camera');
    if (g('motion') && g('motion') !== 'none') sc.motion = g('motion');
    const words = g('highlight_words').split(',').map((x) => x.trim()).filter(Boolean);
    if (words.length) sc.highlight_words = words;
    scenes.push(sc);
  }
  const sb = { ...(base.style_bible || {}), look: String(f.get('look') || '').trim() };
  const pal = String(f.get('palette') || '').trim();
  if (pal) sb.palette = pal; else delete sb.palette;
  return { style_bible: sb, scenes };
}

export function editScenes(plan, op, i) {
  const s = (plan.scenes || []).map(({ image, ...x }) => x);        // eslint-disable-line no-unused-vars
  if (op === 'up' && i > 0) [s[i - 1], s[i]] = [s[i], s[i - 1]];
  else if (op === 'down' && i < s.length - 1) [s[i + 1], s[i]] = [s[i], s[i + 1]];
  else if (op === 'del' && s.length > 1) s.splice(i, 1);
  else if (op === 'add') {
    let k = s.length + 1;
    const id = (v) => `s${String(v).padStart(2, '0')}`;
    while (s.some((x) => x.id === id(k))) k += 1;
    const last = s[s.length - 1] || {};
    s.push({ id: id(k), section_id: last.section_id || '', start_s: 0, end_s: 1, visual_type: 'ai_image', description: '', prompt: '' });
  }
  return { ...plan, scenes: s };
}
