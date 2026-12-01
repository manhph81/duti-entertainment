// Nhân vật — everything by button. #/characters = list + "Thêm nhân vật"; #/characters/<id> = one character:
// thông tin (character.json + prompt.txt) · ảnh mẫu & ref (upload, đặt ref, xoá, Tạo ảnh mẫu) · dataset (xem, xoá ảnh
// lệch mặt, tải lên, Tạo dataset) · LoRA (Chuẩn bị → Kiểm tra → Train → Export). Long steps are background tasks;
// the page polls every 5 s while one runs for the character and keeps what you typed in the forms.

import { html } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { library } from '../api.js';
import { Card, PageHeader } from '../components/common.js';
import { EmptyState, Spinner } from '../components/EmptyState.js';
import { openModal } from '../components/Modal.js';
import { confirmDialog } from '../components/ConfirmDialog.js';
import { CharacterCard, CharacterSteps, TaskChips } from '../components/character/CharacterCard.js';
import { EditCharacterForm, NewCharacterForm } from '../components/character/CharacterForm.js';
import { voicesOf } from '../components/VoiceSelect.js';
import { PictureGallery, PreviewForm, UploadPictures } from '../components/character/PictureGallery.js';
import { DatasetForm, DatasetGrid } from '../components/character/DatasetPanel.js';
import { LoraState, LoraTools } from '../components/character/LoraPanel.js';

export { CharacterCard };
const POLL_MS = 5000;

export function CharacterDetail(c, voices = []) {
  return html`
    <div class="p-4 lg:p-6 space-y-5">
      ${PageHeader(html`👤 ${c.name || c.id}`, `library/characters/${c.id}${c.trigger ? ` · trigger ${c.trigger}` : ''}`,
        html`<div class="flex items-center gap-3 text-sm"><a href="#/characters" class="text-gray-500 hover:underline">← Tất cả nhân vật</a>
          <a href="#/create" class="text-indigo-600 dark:text-indigo-400 hover:underline">Tạo video với nhân vật →</a></div>`)}
      ${CharacterSteps(c)}
      ${TaskChips(c)}
      ${Card('Ảnh mẫu & ảnh tham chiếu (ref)', html`
        <div class="space-y-4">
          ${PictureGallery(c)}
          <div class="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
              <div class="text-sm font-semibold text-gray-800 dark:text-gray-100">Tạo ảnh mẫu</div>${PreviewForm(c)}</div>
            <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
              <div class="text-sm font-semibold text-gray-800 dark:text-gray-100">Tải ảnh có sẵn</div>
              ${UploadPictures('folder')}
              <p class="text-[11px] text-amber-600 dark:text-amber-400">Chỉ ảnh do AI tạo hoặc ảnh của người đã đồng ý. PNG/JPG/WEBP ≤ 20 MB.</p>
            </div>
          </div>
        </div>`, { icon: 'images' })}
      ${Card(`Dataset · ${c.dataset} ảnh`, html`
        <div class="space-y-4">
          ${DatasetGrid(c)}
          <div class="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
              <div class="text-sm font-semibold text-gray-800 dark:text-gray-100">Tạo dataset từ ảnh ref</div>${DatasetForm(c)}</div>
            <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
              <div class="text-sm font-semibold text-gray-800 dark:text-gray-100">Thêm ảnh của nhân vật vào dataset</div>
              ${UploadPictures('dataset', { multiple: true, label: 'Tải vào dataset' })}
              <p class="text-[11px] text-gray-500">Đa dạng có chủ đích: cận / nửa người / toàn thân, nhiều bối cảnh, ánh sáng, trang phục. Tốt nhất 15–25 ảnh cùng một gương mặt.</p>
            </div>
          </div>
        </div>`, { icon: 'library' })}
      ${Card('LoRA nhân vật (cùng gương mặt ở mọi cảnh)', html`<div class="space-y-4">${LoraState(c)}${LoraTools(c)}</div>`, { icon: 'sparkles' })}
      ${Card('Thông tin', EditCharacterForm(c, voices), { icon: 'pencil' })}
    </div>`;
}

function CharacterList(list) {
  return html`
    <div class="p-4 lg:p-6 space-y-5">
      ${PageHeader('Nhân vật', 'Nhân vật cố định xuất hiện trong mọi cảnh có người. Chi tiết: docs/COMMANDS.md mục 9.',
        html`<button data-char-act="new" class="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="user-plus" class="w-4 h-4"></i>Thêm nhân vật</button>`)}
      ${list.length ? html`<div class="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">${list.map(CharacterCard)}</div>`
        : EmptyState({ icon: 'user-round', title: 'Chưa có nhân vật', text: 'Bấm “Thêm nhân vật” để tạo nhân vật đầu tiên.' })}
    </div>`;
}

export function mount(el, ctx) {
  const cid = ctx.params[0] || '';
  let list = null;
  let voices = [];                                             // TTS voices for the character's own voice
  let timer = null;

  const current = () => (list || []).find((c) => c.id === cid);

  function render() {
    if (!list) { setHTML(el, html`<div class="p-4 lg:p-6">${Spinner()}</div>`); return; }
    const kept = {};                                               // a refresh must not wipe what the user is typing
    el.querySelectorAll('form[data-keep]').forEach((f) => { kept[f.dataset.keep] = [...new FormData(f).entries()]; });
    if (!cid) setHTML(el, CharacterList(list));
    else if (!current()) setHTML(el, EmptyState({ icon: 'user-x', title: `Không có nhân vật ${cid}`, text: 'Quay lại trang Nhân vật.' }));
    else setHTML(el, CharacterDetail(current(), voices));
    for (const [key, entries] of Object.entries(kept)) {
      const f = el.querySelector(`form[data-keep="${key}"]`);
      if (!f) continue;
      for (const [k, v] of entries) {
        const field = f.elements[k];
        if (!field || typeof v !== 'string') continue;
        if (field.type === 'checkbox') field.checked = true; else field.value = v;
      }
    }
  }

  async function load() {
    clearTimeout(timer);
    try {
      const [chars, vs] = await Promise.all([ctx.api.characters(), voices.length ? null : ctx.api.voices().catch(() => null)]);
      list = chars;
      if (vs) voices = voicesOf(vs);
      const typing = el.contains(document.activeElement) && ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName);
      if (!typing) render();
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'wifi-off', title: 'Không tải được nhân vật', text: e.message }));
    }
    if ((list || []).some((c) => c.tasks?.length)) timer = setTimeout(load, POLL_MS);
  }

  async function save(c, body, okText) {
    try {
      const updated = await ctx.api.updateCharacter(c.id, body);
      list = list.map((x) => (x.id === c.id ? { ...updated, tasks: x.tasks } : x));
      render();
      ctx.toast(okText, { type: 'success' });
    } catch (e) { ctx.toast(e.message, { type: 'error', ms: 8000 }); }
  }

  function newCharacter() {
    const modal = openModal({
      title: 'Thêm nhân vật',
      size: 'lg',
      body: NewCharacterForm(),
      actions: [
        { label: 'Huỷ', kind: 'ghost', onClick: (close) => close() },
        { label: 'Tạo', kind: 'primary', onClick: async (close) => {
          const form = modal.el.querySelector('form');
          if (!form.reportValidity()) return;
          const f = Object.fromEntries(new FormData(form));
          try {
            const c = await ctx.api.createCharacter({ ...f, seed: Number(f.seed || 4) });
            close();
            ctx.toast(`Đã tạo ${c.name}. Bước tiếp: Tạo ảnh mẫu → Đặt làm ref.`, { type: 'success', ms: 6000 });
            ctx.navigate(`/characters/${c.id}`);
          } catch (e) { ctx.toast(e.message, { type: 'error', ms: 8000 }); }
        } },
      ],
    });
  }

  const offs = [
    on(el, 'click', '[data-char-act]', async (e, b) => {
      const act = b.dataset.charAct;
      if (act === 'new') { newCharacter(); return; }
      const c = current();
      if (!c) return;
      if (act === 'ref') save(c, { ref: b.dataset.name }, `Ảnh ref: ${b.dataset.name}`);
      else if (act === 'unref') save(c, { ref: '' }, 'Đã bỏ ảnh ref.');
      else if (act === 'delete') {
        const path = b.dataset.path;
        if (!(await confirmDialog({ title: 'Xoá ảnh?', danger: true, confirmLabel: 'Xoá',
          text: `${path}\nChuyển vào library/characters/${c.id}/.trash/ (khôi phục được bằng tay).` }))) return;
        try { await ctx.api.deleteCharacterFile(c.id, path); ctx.toast(`Đã xoá ${path}.`, { type: 'success' }); load(); }
        catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
      }
    }),
    on(el, 'submit', '[data-char-form="edit"]', (e, form) => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(form));
      save(current(), { name: f.name, description: f.description, identity: f.identity, prompt: f.prompt,
        seed: Number(f.seed), strength: Number(f.strength), lora_scale: Number(f.lora_scale), voice: f.voice ?? '' }, 'Đã lưu character.json + prompt.txt.');
    }),
    on(el, 'submit', '[data-char-form="upload"]', async (e, form) => {
      e.preventDefault();
      const files = [...form.file.files];
      if (!files.length) return;
      const big = files.find((f) => f.size > 20 * 1024 * 1024);
      if (big) { ctx.toast(`${big.name} lớn hơn 20 MB.`, { type: 'warn' }); return; }
      const b = form.querySelector('[type="submit"]');
      b.disabled = true;
      let ok = 0;
      for (const file of files) {
        try { await library.uploadCharacterPicture(cid, file, form.dataset.to); ok += 1; }
        catch (err) { ctx.toast(`${file.name}: ${err.message}`, { type: 'error', ms: 8000 }); }
      }
      if (ok) ctx.toast(`Đã tải ${ok} ảnh${form.dataset.to === 'dataset' ? ' vào dataset' : ''}.`, { type: 'success' });
      b.disabled = false;
      form.reset();
      load();
    }),
    // a task just started for this character (app.js runs it): show its chip + lock buttons soon
    on(el, 'submit', 'form[data-task-form]', () => setTimeout(load, 800)),
    on(el, 'click', '[data-task-kind]', () => setTimeout(load, 800)),
  ];

  render();
  load();
  const unregister = ctx.registerRefresh(load);
  return () => { clearTimeout(timer); offs.forEach((off) => off()); unregister(); };
}
