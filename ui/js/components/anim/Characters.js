// Làm hoạt hình 2D · Nhân vật (docs/ANIMATION-PLAN.md A6): the puppets (preview sheet, the design sheet next to it, voice,
// approve a draft) and the PROMPT folder's design sheets → draw a puppet: Claude (task anim_character) or the agent in the
// chat (copy the task, paste the answer back: POST /api/anim/sheet/<name>/answer → a draft, cleaned and checked).

import { html } from '../../util/html.js';
import { anim, animPuppetImg, animSheetUrl } from '../../api.js';
import { openModal } from '../Modal.js';
import { VoiceOptions } from '../VoiceSelect.js';
import { EmptyState } from '../EmptyState.js';
import { TaskButton } from '../TaskButton.js';

export const btn = 'inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40';
export const primary = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white disabled:opacity-40';
export const input = 'px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';

function Status(p) {
  return p.status === 'draft'
    ? html`<span class="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-500/15 text-amber-700 dark:text-amber-300">NHÁP</span>`
    : html`<span class="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">ĐÃ DUYỆT</span>`;
}

// inside of the Nghe thử button: ⏸ while this character's voice plays, ▶ "Nghe tiếp" when paused,
// else ▶ for a voice that has a try / 🎙 for one to read first
export function ListenLabel(state, hasSample) {
  if (state === 'playing') return html`<i data-lucide="pause" class="w-3.5 h-3.5"></i>Tạm dừng`;
  if (state === 'paused') return html`<i data-lucide="play" class="w-3.5 h-3.5"></i>Nghe tiếp`;
  return html`<i data-lucide="${hasSample ? 'play' : 'mic'}" class="w-3.5 h-3.5"></i>Nghe thử`;
}

// chosen: the voice picked but not saved yet (the tab refreshes itself while tasks run — it must not undo the pick)
export function PuppetCard(p, voices, samples = {}, chosen, listen) {
  const voice = chosen ?? (p.voice || '');
  if (p.error) return html`<li class="p-3 rounded-xl border border-red-500/40 text-sm"><b>${p.id}</b><div class="text-xs text-red-600">${p.error}</div></li>`;
  return html`
    <li class="p-3 rounded-xl border border-gray-200 dark:border-gray-800 space-y-2" data-puppet="${p.id}">
      <button type="button" data-anim="sheet" class="block w-full rounded-lg overflow-hidden bg-[#fbf6ec]" title="Xem bảng mẫu đầy đủ">
        ${p.preview_v ? html`<img src="${animPuppetImg(p.id, 'preview', p.preview_v)}" alt="${p.name}" loading="lazy" class="w-full aspect-[2.4/1] object-cover object-left-top">`
          : html`<div class="aspect-[2.4/1] grid place-items-center text-xs text-gray-500">chưa có bảng mẫu</div>`}
      </button>
      <div class="flex items-start justify-between gap-2">
        <div class="min-w-0">
          <div class="font-semibold text-gray-900 dark:text-gray-100">${p.name} ${Status(p)}</div>
          <div class="text-xs text-gray-500">${[p.species, p.tagline].filter(Boolean).join(' · ') || p.description || ''}</div>
          ${p.personality?.length ? html`<div class="text-[11px] text-gray-500 mt-0.5">${p.personality.join(' · ')}</div>` : ''}
        </div>
        ${p.compare_v ? html`<button type="button" data-anim="compare" class="${btn}" title="Bảng thiết kế gốc đặt cạnh nhân vật"><i data-lucide="columns-2" class="w-3.5 h-3.5"></i>So với bảng gốc</button>` : ''}
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <select data-voice class="${input} !py-1 text-xs">${VoiceOptions(voices, voice, { blank: '— chọn giọng —' })}</select>
        <button type="button" data-anim="listen" class="${btn}" title="Nghe giọng đang chọn (chưa có bản đọc thử thì đọc thử một câu của ${p.name})">
          ${ListenLabel(listen, !!samples[voice])}</button>
        <button type="button" data-anim="voice" class="${btn} ${chosen !== undefined && chosen !== (p.voice || '') ? '!border-indigo-500 text-indigo-600 dark:text-indigo-300' : ''}"
          title="${chosen !== undefined && chosen !== (p.voice || '') ? 'Giọng mới chưa lưu' : ''}"><i data-lucide="save" class="w-3.5 h-3.5"></i>Lưu giọng</button>
        ${p.status === 'draft' ? html`<button type="button" data-anim="approve" class="${btn} !border-emerald-500/50 text-emerald-700 dark:text-emerald-300"
          title="Chỉ nhân vật đã duyệt mới vào phim"><i data-lucide="check" class="w-3.5 h-3.5"></i>Duyệt</button>` : ''}
      </div>
    </li>`;
}

export function SheetRow(s, engine, note = '') {
  return html`
    <li class="flex items-start gap-3 py-2" data-sheet="${s.name}">
      <img src="${animSheetUrl(s.name)}" alt="" loading="lazy" class="w-14 h-[4.4rem] object-cover rounded bg-gray-100 dark:bg-gray-900 shrink-0">
      <div class="min-w-0 flex-1 space-y-1">
        <div class="text-sm"><b>${s.name}</b>
          <span class="text-xs ${s.puppet ? 'text-emerald-600 dark:text-emerald-400' : 'text-gray-500'}">${s.busy ? '⏳ đang vẽ…' : s.puppet ? `✓ ${s.puppet}` : 'chưa vẽ'}</span></div>
        <input data-note maxlength="300" value="${note}" placeholder="ghi chú sửa (mắt to hơn…)" class="w-full ${input} !py-1 text-xs">
      </div>
      ${engine === 'claude'
        ? TaskButton({ kind: 'anim_character', params: { sheet: s.name, engine: 'claude', ...(s.puppet ? { force: '1' } : {}) },
          label: s.puppet ? 'Vẽ lại' : 'Vẽ', icon: 'pencil', disabled: s.busy, confirm: s.puppet ? 'Vẽ lại nhân vật từ bảng này (bản nháp cũ giữ trong versions/; nhân vật đã duyệt không bị ghi đè).' : '' })
        : html`<button type="button" data-anim="draw" class="${btn}" ${s.busy ? 'disabled' : ''}><i data-lucide="pencil" class="w-3.5 h-3.5"></i>${s.puppet ? 'Vẽ lại' : 'Vẽ'}</button>`}
    </li>`;
}

// drafts: {voice: {puppet: voice}, note: {sheet: text}} typed but not used yet — kept across refreshes;
// listen: {pid, state: playing | paused} — the voice being heard
export function CharactersTab(d, drafts = {}) {
  const approved = d.puppets.filter((p) => p.status !== 'draft').length;
  return html`
    <div class="grid gap-5 xl:grid-cols-[minmax(0,1fr)_26rem]">
      <section class="space-y-2">
        <h2 class="text-sm font-semibold text-gray-700 dark:text-gray-200">${d.puppets.length} nhân vật · ${approved} đã duyệt</h2>
        ${d.puppets.length ? html`<ul class="grid gap-3 md:grid-cols-2">${d.puppets.map((p) => PuppetCard(p, d.voices, d.samples || {}, drafts.voice?.[p.id], drafts.listen?.pid === p.id ? drafts.listen.state : null))}</ul>`
          : EmptyState({ icon: 'drama', title: 'Chưa có nhân vật', text: 'Vẽ từ một bảng thiết kế bên phải.' })}
      </section>
      <section class="space-y-2">
        <h2 class="text-sm font-semibold text-gray-700 dark:text-gray-200">Bảng thiết kế (thư mục PROMPT)</h2>
        <p class="text-[11px] text-gray-500 break-all">${d.prompt_dir || 'Chưa đặt anim.prompt_dir trong config/studio.yaml'}
          · vẽ bằng <b>${d.engine === 'claude' ? 'Claude' : 'agent trong chat'}</b> (model trên máy không xem được ảnh)</p>
        ${d.sheet_error ? html`<p class="text-xs text-red-600">${d.sheet_error}</p>` : ''}
        <ul class="divide-y divide-gray-100 dark:divide-gray-800 max-h-[70vh] overflow-y-auto pr-1">${d.sheets.map((s) => SheetRow(s, d.engine, drafts.note?.[s.name] || ''))}</ul>
      </section>
    </div>`;
}

// big picture: preview.png (every pose / face / mouth) or compare.png (design sheet ↔ puppet)
export function showImage(p, which) {
  openModal({ title: `${p.name} · ${which === 'compare' ? 'so với bảng gốc' : 'bảng mẫu'}`, size: 'xl',
    body: html`<img src="${animPuppetImg(p.id, which, which === 'compare' ? p.compare_v : p.preview_v)}" alt="" class="w-full rounded-lg bg-[#fbf6ec]">`,
    actions: [{ label: 'Đóng', kind: 'ghost', onClick: (close) => close() }] });
}

// Agent chat: the task to copy into the agent's chat, then its answer (2 FILE blocks) pasted back
export async function drawWithAgent(name, note, { toast, onDone }) {
  let prompt;
  try { prompt = (await anim.sheetPrompt(name, note)).prompt; } catch (e) { toast(e.message, { type: 'error' }); return; }
  const modal = openModal({ title: `Vẽ nhân vật từ ${name} (agent trong chat)`, size: 'xl',
    body: html`<div class="space-y-3 text-sm">
      <p class="rounded-lg border border-amber-500/30 bg-amber-500/5 p-2 text-amber-700 dark:text-amber-300">Máy này vẽ nhân vật bằng
        <b>agent trong chat</b> (Claude Code / Codex mở thư mục dự án): model trên máy không xem được ảnh, nên studio không tự vẽ được.</p>
      <ol class="list-decimal pl-5 space-y-1 text-gray-600 dark:text-gray-300">
        <li><b>Chép đề bài</b> rồi dán vào cửa sổ chat của agent — hoặc chỉ cần nhắn agent: <code>vẽ nhân vật từ bảng ${name}</code>.</li>
        <li>Agent tự mở ảnh bảng và trả lời 2 khối <code>&lt;&lt;&lt;FILE puppet.json&gt;&gt;&gt;</code> + <code>&lt;&lt;&lt;FILE art.svg&gt;&gt;&gt;</code>
          (agent chạy được lệnh thì tự nộp, không cần ô dưới).</li>
        <li>Không thì bấm nút <b>Copy</b> của khối code trong câu trả lời (đừng bôi đen: khung chat hiển thị SVG thành hình, chép sẽ mất) → dán vào ô dưới → <b>Nộp</b>. Studio làm sạch SVG, kiểm tra, vẽ bảng mẫu; nhân vật mới là <b>nháp</b> cho tới khi bạn duyệt.</li>
      </ol>
      <textarea readonly rows="6" data-prompt class="w-full ${input} font-mono text-[11px]">${prompt}</textarea>
      <button type="button" data-copy class="${btn}"><i data-lucide="copy" class="w-3.5 h-3.5"></i>Chép đề bài</button>
      <textarea rows="8" data-answer placeholder="Dán câu trả lời của agent…" class="w-full ${input} font-mono text-[11px]"></textarea>
    </div>`,
    actions: [
      { label: 'Đóng', kind: 'ghost', onClick: (close) => close() },
      { label: 'Nộp câu trả lời', kind: 'primary', onClick: async (close) => {
        const text = modal.el.querySelector('[data-answer]').value.trim();
        if (text.length < 20) {                             // nothing pasted yet: say so (the server answers 422)
          toast('Chưa có câu trả lời của agent — dán câu trả lời (puppet.json + art.svg) vào ô dưới rồi bấm Nộp.', { type: 'warn', ms: 8000 });
          return;
        }
        if (!/<svg\b/i.test(text)) {                        // the chat drew the SVG as a picture: copying dropped it
          toast('Câu trả lời không có SVG (art.svg). Khung chat hiển thị SVG thành hình nên bôi đen để chép sẽ mất — bảo agent trả lời trong một khối code (```) rồi bấm nút Copy của khối code.', { type: 'warn', ms: 12000 });
          return;
        }
        try {
          const r = await anim.sheetAnswer(name, text);
          if (r.ok) { close(); toast(`Đã vẽ ${r.id} (nháp) — xem “So với bảng gốc”, chọn giọng rồi Duyệt.`, { type: 'success', ms: 7000 }); }
          else toast(`Chưa đạt: ${(r.errors || []).join('; ').slice(0, 400)}`, { type: 'error', ms: 10000 });
          onDone?.();
        } catch (e) { toast(e.message, { type: 'error', ms: 9000 }); }
      } },
    ] });
  modal.el.querySelector('[data-copy]')?.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(prompt); toast('Đã chép đề bài.', { type: 'success' }); }
    catch { modal.el.querySelector('[data-prompt]').select(); }
  });
}
