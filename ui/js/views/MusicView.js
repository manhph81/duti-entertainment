// Thư viện nhạc: the common library (music.library_dir), newest first — the same list LINE shows.
// Everything by button: upload (with source note), listen, edit note, delete (→ .trash), and "Dùng cho job…"
// (suggested cut → adjust start/length → task music_use: cut + refresh the job's contact sheet).

import { html } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { bytes, duration, timeAgo } from '../util/format.js';
import { library, musicFileUrl } from '../api.js';
import { Card, PageHeader } from '../components/common.js';
import { EmptyState, Spinner } from '../components/EmptyState.js';
import { openModal } from '../components/Modal.js';
import { confirmDialog } from '../components/ConfirmDialog.js';
import { runTask } from '../components/TaskLog.js';
import { EquivalentCommand } from '../components/TaskButton.js';

const input = 'px-3 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const btn = 'inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800';
const ACCEPT = '.mp3,.m4a,.wav,.aac,.flac,.ogg,audio/*';

export function TrackList(tracks) {
  return html`
    <ol class="divide-y divide-gray-100 dark:divide-gray-800 -my-2">
      ${tracks.map((t, i) => html`
        <li class="py-3 grid gap-3 lg:grid-cols-[2rem_minmax(0,1fr)_minmax(14rem,20rem)_auto] items-center">
          <span class="font-mono text-xs text-gray-400">${i + 1}</span>
          <div class="min-w-0">
            <div class="font-medium text-gray-900 dark:text-gray-100 truncate" title="${t.name}">${t.name}</div>
            <div class="text-xs text-gray-500">${t.duration_s ? `${duration(t.duration_s)} · ` : ''}${bytes(t.size)} · thêm ${timeAgo(t.mtime)}${i === 0 ? ' · mới nhất (số 1 khi chọn nhạc)' : ''}</div>
            ${t.note ? html`<div class="text-xs text-gray-500 whitespace-pre-line mt-1">${t.note}</div>` : html`<div class="text-xs text-amber-500 mt-1">Chưa ghi nguồn / giấy phép</div>`}
          </div>
          <audio src="${musicFileUrl(t.name)}" controls preload="none" class="w-full h-9"></audio>
          <div class="flex flex-wrap gap-1.5 justify-end">
            <button data-music="use" data-name="${t.name}" class="${btn} !border-indigo-500/50 text-indigo-600 dark:text-indigo-300"><i data-lucide="scissors" class="w-3.5 h-3.5"></i>Dùng cho job…</button>
            <button data-music="note" data-name="${t.name}" class="${btn}"><i data-lucide="pencil" class="w-3.5 h-3.5"></i>Ghi chú</button>
            <button data-music="delete" data-name="${t.name}" class="${btn} text-red-600 dark:text-red-300" title="Chuyển vào thùng rác của thư viện"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>
          </div>
        </li>`)}
    </ol>`;
}

export function UploadForm(maxMb = 50) {
  return html`
    <form data-music-form="upload" class="grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-end">
      <label class="block space-y-1"><span class="text-xs text-gray-500">File nhạc (mp3, m4a, wav, aac, flac, ogg · ≤ ${maxMb} MB)</span>
        <input type="file" name="file" accept="${ACCEPT}" required class="block w-full text-sm file:mr-3 file:px-3 file:py-1.5 file:rounded-lg file:border-0 file:bg-indigo-600 file:text-white"></label>
      <label class="block space-y-1"><span class="text-xs text-gray-500">Nguồn / giấy phép (ghi lại để điền khi đăng)</span>
        <input name="note" maxlength="2000" placeholder="vd: Pixabay — tác giả X — giấy phép Pixabay" class="w-full ${input}"></label>
      <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="upload" class="w-4 h-4"></i>Tải lên</button>
    </form>`;
}

export function UseForm(name, jobs, sg = null) {
  return html`
    <form data-music-form="use" class="space-y-3">
      <input type="hidden" name="name" value="${name}">
      <label class="block space-y-1"><span class="text-xs text-gray-500">Job</span>
        <select name="job" class="w-full ${input}" required>
          <option value="">— chọn job —</option>
          ${jobs.map((j) => html`<option value="${j.id}" ${sg?.job === j.id ? 'selected' : ''}>#${j.id} · ${j.topic}${j.via === 'line' ? ' (LINE)' : ''}</option>`)}
        </select></label>
      <div data-part="suggest" class="text-xs text-gray-500">${sg ? html`Gợi ý: <b>${sg.label}</b> — ${sg.reason} · video cần ~${Math.round(sg.needed_s)}s nhạc, bài dài ${duration(sg.total_s)}` : 'Chọn job để xem đoạn nên cắt.'}</div>
      <div class="grid grid-cols-2 gap-3">
        <label class="block space-y-1"><span class="text-xs text-gray-500">Bắt đầu từ (vd 0:45)</span>
          <input name="start" value="${sg ? duration(sg.from_s) : '0:00'}" class="w-full ${input}"></label>
        <label class="block space-y-1"><span class="text-xs text-gray-500">Độ dài (trống = đúng độ dài video)</span>
          <input name="length" value="${sg ? Math.round(sg.length_s) : ''}" placeholder="giây hoặc 1:05" class="w-full ${input}"></label>
      </div>
      <div class="flex items-center gap-2">
        <audio data-part="preview" src="${musicFileUrl(name)}" preload="none" controls class="flex-1 h-9"></audio>
        <button type="button" data-music="seek" class="${btn}">Nghe từ điểm bắt đầu</button>
      </div>
      <p class="text-[11px] text-gray-500">Cắt nhạc vào job (giữ bài gốc). Job đã có giọng/ảnh thì contact sheet được làm lại → duyệt rồi render lại.</p>
      ${EquivalentCommand(`./scripts/music_cut.sh <job> --src "${name}" --from <bắt đầu> --length <giây>`)}
    </form>`;
}

export function mount(el, ctx) {
  let tracks = null;
  let where = 'library/music';
  const offs = [];

  function render() {
    setHTML(el, html`
      <div class="p-4 lg:p-6 space-y-5">
        ${PageHeader('Thư viện nhạc', `Nhạc nền dùng chung cho mọi job · ${where}`)}
        ${Card('Thêm bài', UploadForm(), { icon: 'upload' })}
        ${Card(tracks ? `${tracks.length} bài` : 'Danh sách', tracks === null ? Spinner()
          : tracks.length ? TrackList(tracks) : EmptyState({ icon: 'music', title: 'Thư viện trống', text: 'Tải bài đầu tiên lên ở trên, hoặc gửi file nhạc qua LINE.' }), { icon: 'music' })}
      </div>`);
  }

  async function load() {
    try {
      const [list, cfg] = await Promise.all([ctx.api.music(), ctx.api.config().catch(() => null)]);
      tracks = list;
      where = cfg?.paths?.music || where;
      render();
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'wifi-off', title: 'Không tải được thư viện nhạc', text: e.message }));
    }
  }

  async function useForJob(name) {
    let jobs = [];
    try { jobs = (await ctx.api.jobs({ size: 200 })).items.filter((j) => !['running', 'cancelled'].includes(j.view)); } catch (e) { ctx.toast(e.message, { type: 'error' }); return; }
    const modal = openModal({
      title: `Dùng “${name}” cho job`,
      size: 'md',
      body: UseForm(name, jobs),
      actions: [
        { label: 'Huỷ', kind: 'ghost', onClick: (close) => close() },
        { label: 'Cắt nhạc vào job', kind: 'primary', onClick: async (close) => {
          const f = new FormData(modal.el.querySelector('form'));
          const params = { job: f.get('job'), name, start: String(f.get('start') || '').trim(), length: String(f.get('length') || '').trim() };
          if (!params.job) { ctx.toast('Chọn job trước.', { type: 'warn' }); return; }
          close();
          await runTask('music_use', params, { api: ctx.api, toast: ctx.toast, onDone: load });
        } },
      ],
    });
    // delegated on the modal: the form is re-rendered with the suggestion, listeners on it would be lost
    modal.el.addEventListener('change', async (e) => {
      if (e.target.name !== 'job' || !e.target.value) return;
      const form = modal.el.querySelector('form');
      const box = form.querySelector('[data-part="suggest"]');
      box.textContent = 'Đang tìm đoạn hay nhất…';
      try {
        const sg = await library.suggestMusic(e.target.value, name);
        setHTML(form.parentElement, UseForm(name, jobs, sg));
      } catch (err) {
        box.textContent = `Không gợi ý được: ${err.message}`;
      }
    });
    modal.el.addEventListener('click', (e) => {
      if (!e.target.closest('[data-music="seek"]')) return;
      const f = modal.el.querySelector('form');
      const audio = f.querySelector('[data-part="preview"]');
      const [m, s] = String(new FormData(f).get('start') || '0').split(':').map(Number);
      audio.currentTime = Number.isFinite(s) ? (m * 60 + s) : (m || 0);
      audio.play();
    });
  }

  async function editNote(name) {
    const t = tracks.find((x) => x.name === name);
    const modal = openModal({
      title: `Ghi chú · ${name}`,
      body: html`<textarea rows="4" maxlength="2000" class="w-full ${input}" placeholder="Nguồn, tác giả, giấy phép…">${t?.note || ''}</textarea>`,
      actions: [
        { label: 'Huỷ', kind: 'ghost', onClick: (close) => close() },
        { label: 'Lưu', kind: 'primary', onClick: async (close) => {
          try { await library.setMusicNote(name, modal.el.querySelector('textarea').value); close(); ctx.toast('Đã lưu ghi chú.', { type: 'success' }); load(); }
          catch (e) { ctx.toast(e.message, { type: 'error' }); }
        } },
      ],
    });
  }

  offs.push(on(el, 'click', '[data-music]', async (e, b) => {
    const name = b.dataset.name;
    if (b.dataset.music === 'use') useForJob(name);
    else if (b.dataset.music === 'note') editNote(name);
    else if (b.dataset.music === 'delete') {
      if (!(await confirmDialog({ title: 'Xoá bài nhạc?', danger: true, confirmLabel: 'Xoá', text: `${name}\nChuyển vào thư mục .trash của thư viện (khôi phục được bằng tay). Job đã cắt bài này không bị ảnh hưởng.` }))) return;
      try { await library.deleteMusic(name); ctx.toast(`Đã xoá ${name}.`, { type: 'success' }); load(); } catch (err) { ctx.toast(err.message, { type: 'error' }); }
    }
  }));
  offs.push(on(el, 'submit', '[data-music-form="upload"]', async (e, form) => {
    e.preventDefault();
    const file = form.file.files[0];
    if (!file) return;
    if (file.size > 50 * 1024 * 1024) { ctx.toast('File lớn hơn 50 MB.', { type: 'warn' }); return; }
    const b = form.querySelector('[type="submit"]');
    b.disabled = true;
    b.lastChild.textContent = 'Đang tải…';
    try {
      const r = await library.uploadMusic(file, form.note.value.trim());
      ctx.toast(r.reply, { type: 'success', ms: 6000 });
      load();
    } catch (err) {
      ctx.toast(err.message, { type: 'error', ms: 8000 });
      b.disabled = false;
      b.lastChild.textContent = 'Tải lên';
    }
  }));

  render();
  load();
  const unregister = ctx.registerRefresh(load);
  return () => { offs.forEach((off) => off()); unregister(); };
}
