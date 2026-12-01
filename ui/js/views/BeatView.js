// Tách beat (#/beat, docs/BEAT-PLAN.md): a song (file or YouTube link) → its beat without the voice, optionally without
// applause / crowd and noise too. Demucs on this machine (studio/tools/beat.py). Downloading and separating are
// background tasks (beat_fetch / beat_split, live log); this view adds, lists, plays, copies to the library, deletes.
// Karaoke (docs/KARAOKE-PLAN.md): a YouTube song can bring its video → karaoke.mp4 (picture + beat); #/beat/<id>/sing
// = components/beat/Karaoke.js (sing with the mic, score against the original voice).

import { html } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { bytes, duration, timeAgo } from '../util/format.js';
import { beat, beatFileUrl } from '../api.js';
import { Card, PageHeader } from '../components/common.js';
import { EmptyState, Spinner } from '../components/EmptyState.js';
import { openModal } from '../components/Modal.js';
import { confirmDialog } from '../components/ConfirmDialog.js';
import { runTask } from '../components/TaskLog.js';
import { EquivalentCommand, TaskButton } from '../components/TaskButton.js';
import { mountSing, scoreClass } from '../components/beat/Karaoke.js';
import { createHistory } from '../components/beat/History.js';

const input = 'px-3 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const btn = 'inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40';
const primary = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white disabled:opacity-40';
const ACCEPT = '.mp3,.m4a,.wav,.aac,.flac,.ogg,audio/*';
const POLL_MS = 3000;

const isHttp = (u) => /^https?:\/\//i.test(String(u || ''));

// models that take the voice out (GET /api/beat → status.separators = studio/tools/beat.SEPARATORS); this list only
// covers a page opened before the server answered
export const SEPARATORS = [
  { key: 'demucs', label: 'Demucs', note: 'mặc định · nhanh' }, { key: 'demucs_ft', label: 'Demucs FT', note: 'kỹ hơn, chậm ~4 lần' },
  { key: 'mdx', label: 'MDX-Net Inst HQ3', note: 'nhạc đệm dày' }, { key: 'roformer', label: 'BS-RoFormer', note: 'tách mịn, chậm' }];

export function ModelSelect(prefix, seps = SEPARATORS, current = 'demucs') {
  return html`<label class="inline-flex items-center gap-1.5" title="Model bỏ lời — mỗi model cho một bản, giữ lại hết để nghe so sánh và chọn">
    <span>Model</span><select data-opt="${prefix}model" class="px-2 py-1 rounded-lg text-xs bg-white dark:bg-gray-950 border border-gray-300 dark:border-gray-700">
      ${seps.map((m) => html`<option value="${m.key}" title="${m.note}" ${m.key === current ? 'selected' : ''}>${m.label} — ${m.note}${m.downloaded === false ? ' (tải model lần đầu)' : ''}</option>`)}
    </select></label>`;
}

// the options of a separation: model + crowd / denoise, as the song used last time
export function Options(prefix = '', last = null, seps = SEPARATORS) {
  return html`
    <span class="inline-flex flex-wrap items-center gap-3 text-xs text-gray-600 dark:text-gray-300">
      ${ModelSelect(prefix, seps, last?.key || 'demucs')}
      <label class="inline-flex items-center gap-1" title="Cho bản thu live: bỏ tiếng vỗ tay, hò hét. Bài thu phòng thì để tắt (có thể làm nhạc mỏng đi một chút).">
        <input type="checkbox" name="crowd" data-opt="${prefix}crowd" ${last?.crowd ? 'checked' : ''}>Bỏ vỗ tay / đám đông</label>
      <label class="inline-flex items-center gap-1" title="Cho bản thu kém: bớt ù, xì, tiếng nền.">
        <input type="checkbox" name="denoise" data-opt="${prefix}denoise" ${last?.denoise ? 'checked' : ''}>Giảm tạp âm</label>
    </span>`;
}

export function InstallCard(st, installing) {
  if (st.installed) return '';
  return Card('Cài công cụ tách beat (1 lần)', html`
    <div class="space-y-2 text-sm">
      <p class="text-gray-600 dark:text-gray-300">Tách bằng <b>Demucs</b> chạy ngay trên máy này, không gửi nhạc đi đâu. Lần đầu tải khoảng 3 GB
        (thư viện + model), mất vài phút. Cài xong thì tải lại trang này.</p>
      ${installing ? html`<p class="text-amber-600 dark:text-amber-400">⏳ Đang cài…</p>`
        : TaskButton({ kind: 'beat_install', label: 'Cài công cụ tách beat', icon: 'download', style: 'primary',
          confirm: 'Tải khoảng 3 GB (audio-separator, PyTorch, model Demucs, yt-dlp) vào models/ của studio. Vài phút.' })}
      ${EquivalentCommand('./scripts/beat.sh install')}
    </div>`, { icon: 'download' });
}

export function AddForms(st = {}) {
  const seps = st.separators?.length ? st.separators : SEPARATORS;
  return html`
    <div class="space-y-4">
      <form data-beat-form="upload" class="flex flex-wrap items-end gap-3">
        <label class="block space-y-1 flex-1 min-w-[14rem]"><span class="text-xs text-gray-500">File nhạc (mp3, m4a, wav, aac, flac, ogg · ≤ ${st.max_mb || 50} MB · ≤ ${st.max_minutes || 15} phút)</span>
          <input type="file" name="file" accept="${ACCEPT}" required class="block w-full text-sm file:mr-3 file:px-3 file:py-1.5 file:rounded-lg file:border-0 file:bg-indigo-600 file:text-white"></label>
        <button type="submit" class="${primary}"><i data-lucide="upload" class="w-4 h-4"></i>Tải lên</button>
      </form>
      <form data-beat-form="link" class="space-y-2">
        <label class="block space-y-1"><span class="text-xs text-gray-500">Hoặc dán link YouTube (1 video, không phải playlist)</span>
          <input name="link" required maxlength="300" placeholder="https://youtu.be/… hoặc https://www.youtube.com/watch?v=…" class="w-full ${input}"></label>
        <div class="flex flex-wrap items-center gap-2">
          <button type="submit" name="then" value="" class="${btn}"><i data-lucide="download" class="w-3.5 h-3.5"></i>Lấy nhạc</button>
          <button type="submit" name="then" value="split" class="${btn}"><i data-lucide="audio-waveform" class="w-3.5 h-3.5"></i>Lấy nhạc + tách beat</button>
          <button type="submit" name="then" value="karaoke" class="${primary}" title="Tải video gốc, tách beat, ghép video karaoke (hình gốc + beat) để hát và chấm điểm"><i data-lucide="mic-vocal" class="w-4 h-4"></i>Lấy video + tách beat (karaoke)</button>
          ${Options('link-', null, seps)}
        </div>
        <p class="text-[11px] text-gray-500">Chỉ dùng cho video bạn có quyền: video của bạn, Creative Commons, nhạc đã mua giấy phép. Điều khoản YouTube
          không cho tải video của người khác, và beat tách từ bài hát của người khác vẫn thuộc về tác giả (đăng lên dễ bị Content ID chặn).</p>
      </form>
    </div>`;
}

function Player(label, src) {
  return html`<label class="block space-y-0.5"><span class="text-[11px] text-gray-500">${label}</span>
    <audio src="${src}" controls preload="none" class="w-full h-9"></audio></label>`;
}

function Video(label, src) {
  return html`<label class="block space-y-0.5"><span class="text-[11px] text-gray-500">${label}</span>
    <video src="${src}" controls playsinline preload="none" class="w-full max-h-64 rounded-lg bg-black"></video></label>`;
}

export function StateLine(it) {
  if (it.busy) return html`<span class="text-amber-600 dark:text-amber-400">⏳ Đang ${it.has_source ? 'tách beat' : 'lấy nhạc'}… (xem ở Tác vụ nền)</span>`;
  if (!it.has_source) return html`<span class="text-gray-500">Chưa lấy nhạc từ YouTube</span>`;
  if (!it.has_beat) return html`<span class="text-gray-500">Chưa tách</span>`;
  const r = it.result || {};
  const extra = [r.crowd ? 'bỏ vỗ tay' : '', r.denoise ? 'giảm tạp âm' : ''].filter(Boolean).join(' · ');
  return html`<span class="text-emerald-600 dark:text-emerald-400">✓ Đã tách${r.seconds ? ` trong ${Math.round(r.seconds)} giây` : ''}${extra ? ` · ${extra}` : ''}</span>`;
}

// every model this song was separated with: listen to each, pick the one to use (beat, karaoke, scoring follow)
export function Versions(it, seps = SEPARATORS) {
  const vs = it.versions || {};
  const keys = seps.map((m) => m.key).filter((k) => vs[k]);
  if (!keys.length) return '';
  if (keys.length === 1) {
    return html`<p class="text-[11px] text-gray-500">Bản đang dùng: <b>${vs[keys[0]].label}</b>. Muốn so sánh: chọn model khác ở ô <b>Model</b> rồi bấm <b>Tách lại</b> — bản cũ vẫn được giữ.</p>`;
  }
  return html`
    <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-2 space-y-2">
      <div class="text-[11px] font-semibold uppercase tracking-wide text-gray-500">So sánh các bản tách (${keys.length})</div>
      ${keys.map((k) => {
        const x = vs[k];
        const on = it.active_version === k;
        const flags = [x.crowd ? 'bỏ vỗ tay' : '', x.denoise ? 'giảm tạp âm' : ''].filter(Boolean).join(' · ');
        return html`<div class="grid gap-2 md:grid-cols-[11rem_minmax(0,1fr)_minmax(0,1fr)_auto] items-center ${on ? 'bg-emerald-500/5 rounded-md' : ''}">
          <div class="text-sm"><b>${x.label}</b>${on ? html` <span class="text-[11px] text-emerald-600 dark:text-emerald-400">✓ đang dùng</span>` : ''}
            <div class="text-[11px] text-gray-500">${timeAgo(Date.parse(x.at) / 1000) || x.at}${x.seconds ? ` · ${Math.round(x.seconds)} giây` : ''}${flags ? ` · ${flags}` : ''}</div></div>
          ${Player('Beat', beatFileUrl(it.id, 'beat', { version: k, v: x.at }))}
          ${Player('Phần đã bỏ', beatFileUrl(it.id, 'removed', { version: k, v: x.at }))}
          ${on ? html`<span></span>` : html`<button data-beat="use" data-version="${k}" class="${btn}" ${it.busy ? 'disabled' : ''}
            title="Dùng bản này làm beat (video karaoke làm lại, các lần chấm sau so với giọng gốc của bản này)"><i data-lucide="check" class="w-3.5 h-3.5"></i>Dùng bản này</button>`}
        </div>`;
      })}
    </div>`;
}

export function BeatItem(it, seps = SEPARATORS) {
  const v = it.result?.at || '';
  const src = it.source || {};
  const off = it.busy ? 'disabled' : '';
  return html`
    <li class="py-4 space-y-3" data-beat-id="${it.id}">
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div class="min-w-0">
          <div class="font-medium text-gray-900 dark:text-gray-100 break-words">${it.title}</div>
          <div class="text-xs text-gray-500">
            ${src.kind === 'youtube' && isHttp(src.url)
              ? html`<a href="${src.url}" target="_blank" rel="noopener noreferrer" class="underline hover:text-indigo-500">YouTube</a>`
              : html`File ${src.name || ''}`}${src.duration_s ? ` · ${duration(src.duration_s)}` : ''}${it.source_size ? ` · ${bytes(it.source_size)}` : ''}
            · thêm ${timeAgo(Date.parse(it.created_at) / 1000) || it.created_at}</div>
          <div class="text-xs mt-0.5">${StateLine(it)}${it.library ? html` · <span class="text-gray-500">trong thư viện nhạc: ${it.library}</span>` : ''}</div>
        </div>
        <button data-beat="delete" class="${btn} text-red-600 dark:text-red-300" ${off} title="Chuyển vào projects/_trash"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>
      </div>
      ${it.has_source ? html`
        <div class="grid gap-2 md:grid-cols-3">
          ${Player('Bản gốc', beatFileUrl(it.id, 'source'))}
          ${it.has_beat ? Player(`Beat${it.result?.label ? ` (${it.result.label})` : ''}`, beatFileUrl(it.id, 'beat', { v })) : ''}
          ${it.has_beat ? Player('Phần đã bỏ (lời…)', beatFileUrl(it.id, 'removed', { v })) : ''}
        </div>` : ''}
      ${Versions(it, seps)}
      ${it.has_video ? html`
        <div class="grid gap-2 md:grid-cols-2">
          ${Video('Video gốc', beatFileUrl(it.id, 'video'))}
          ${it.has_karaoke ? Video('Video karaoke (hình gốc + beat)', beatFileUrl(it.id, 'karaoke', { v })) : ''}
        </div>` : ''}
      <div class="flex flex-wrap items-center gap-2">
        ${!it.has_source && src.kind === 'youtube'
          ? html`<button data-beat="fetch" class="${btn}" ${off}><i data-lucide="download" class="w-3.5 h-3.5"></i>Lấy nhạc</button>
                 <button data-beat="fetch-split" class="${primary}" ${off}><i data-lucide="audio-waveform" class="w-4 h-4"></i>Lấy nhạc + tách beat</button>`
          : ''}
        ${it.has_beat ? html`<a href="#/beat/${encodeURIComponent(it.id)}/sing" class="${primary} !bg-red-600 hover:!bg-red-500"><i data-lucide="mic" class="w-4 h-4"></i>Hát karaoke</a>
          ${it.takes ? html`<span class="text-xs text-gray-500">${it.takes} lần hát${it.best_score !== null && it.best_score !== undefined ? html` · cao nhất <b class="${scoreClass(it.best_score)}">${it.best_score}</b>` : ''}</span>` : ''}` : ''}
        ${src.kind === 'youtube' && !it.has_video ? html`<button data-beat="${it.has_beat ? 'video' : 'video-split'}" class="${btn}" ${off} title="Tải video gốc để có video karaoke"><i data-lucide="film" class="w-3.5 h-3.5"></i>Lấy video${it.has_beat ? '' : ' + tách beat'}</button>` : ''}
        ${it.has_source ? html`<button data-beat="split" class="${it.has_beat ? btn : primary}" ${off}><i data-lucide="audio-waveform" class="w-4 h-4"></i>${it.has_beat ? 'Tách lại' : 'Tách beat'}</button>` : ''}
        ${it.has_source || src.kind === 'youtube' ? Options(`${it.id}-`, it.result, seps) : ''}
        ${it.has_beat ? html`
          <span class="flex-1"></span>
          <a href="${beatFileUrl(it.id, 'beat', { v, dl: true })}" class="${btn}"><i data-lucide="file-down" class="w-3.5 h-3.5"></i>Tải mp3</a>
          <a href="${beatFileUrl(it.id, 'beat_wav', { v, dl: true })}" class="${btn}"><i data-lucide="file-down" class="w-3.5 h-3.5"></i>wav</a>
          <button data-beat="library" class="${btn} !border-indigo-500/50 text-indigo-600 dark:text-indigo-300" ${off}><i data-lucide="music" class="w-3.5 h-3.5"></i>Đưa vào thư viện nhạc</button>` : ''}
      </div>
    </li>`;
}

export function BeatList(items, seps = SEPARATORS) {
  return items.length
    ? html`<ul class="divide-y divide-gray-100 dark:divide-gray-800 -my-2">${items.map((it) => BeatItem(it, seps))}</ul>`
    : EmptyState({ icon: 'audio-waveform', title: 'Chưa có bài nào', text: 'Tải file nhạc lên hoặc dán link YouTube ở trên.' });
}

// options checked on the page for this song (or the link form)
export function optionsOf(root, prefix) {
  const get = (k) => !!root.querySelector(`[data-opt="${prefix}${k}"]`)?.checked;
  const model = root.querySelector(`[data-opt="${prefix}model"]`)?.value || 'demucs';
  return { model, crowd: get('crowd') ? '1' : '', denoise: get('denoise') ? '1' : '' };
}

export function mount(el, ctx) {
  if (ctx.params?.[1] === 'sing' && ctx.params[0]) return mountSing(el, ctx, ctx.params[0]);
  let data = null;
  let timer = null;
  let alive = true;
  const offs = [];
  const hist = createHistory(el, ctx);

  function render() {
    const st = data?.status || {};
    setHTML(el, html`
      <div class="p-4 lg:p-6 space-y-5">
        ${PageHeader('Tách beat', 'Gửi 1 bài nhạc hoặc link YouTube → lấy beat, bỏ lời (và vỗ tay, tạp âm nếu chọn). Chạy trên máy này bằng Demucs.')}
        ${data ? InstallCard(st, data.installing) : ''}
        ${Card('Thêm bài', AddForms(st), { icon: 'plus' })}
        ${Card(data ? `${data.items.length} bài` : 'Danh sách', data === null ? Spinner() : BeatList(data.items, st.separators?.length ? st.separators : SEPARATORS), { icon: 'audio-waveform' })}
        ${Card('Lịch sử karaoke', html`<div data-part="history"></div>`, { icon: 'history' })}
      </div>`);
    hist.mount(el.querySelector('[data-part="history"]'));
  }

  function schedule() {
    clearTimeout(timer);
    if (alive && data && (data.installing || data.items.some((x) => x.busy))) timer = setTimeout(load, POLL_MS);
  }

  async function load() {
    try {
      data = await beat.list();
      render();
      schedule();
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'wifi-off', title: 'Không tải được tab Tách beat', text: e.message }));
    }
  }

  const task = async (kind, params) => {
    await runTask(kind, params, { api: ctx.api, toast: ctx.toast, onDone: load });
    load();                                            // shows "đang…" at once, then polls until the task ends
  };

  offs.push(on(el, 'click', '[data-beat]', async (e, b) => {
    const id = b.closest('[data-beat-id]')?.dataset.beatId;
    const it = data?.items.find((x) => x.id === id);
    if (!it) return;
    const what = b.dataset.beat;
    const opts = optionsOf(el, `${id}-`);
    if (what === 'split') task('beat_split', { id, ...opts });
    else if (what === 'use') {
      try {
        const r = await beat.useVersion(id, b.dataset.version);
        ctx.toast(`Đang dùng bản ${r.result?.label || b.dataset.version}. Video karaoke đã làm lại.`, { type: 'success' });
        load();
      } catch (err) { ctx.toast(err.message, { type: 'error' }); }
    }
    else if (what === 'fetch') task('beat_fetch', { id });
    else if (what === 'fetch-split') task('beat_fetch', { id, split: '1', ...opts });
    else if (what === 'video') task('beat_fetch', { id, video: '1' });
    else if (what === 'video-split') task('beat_fetch', { id, video: '1', split: '1', ...opts });
    else if (what === 'library') {
      const modal = openModal({
        title: `Đưa beat vào thư viện nhạc · ${it.title}`,
        body: html`<div class="space-y-2 text-sm">
          <p class="text-gray-600 dark:text-gray-300">Chép <code>beat.mp3</code> vào thư viện nhạc, kèm ghi chú nguồn. Không tự ghi giấy phép:
            nếu bài gốc của người khác, lúc đăng video phải điền giấy phép.</p>
          <textarea rows="3" maxlength="1500" class="w-full ${input}" placeholder="Ghi chú thêm (tác giả, giấy phép…)"></textarea></div>`,
        actions: [
          { label: 'Huỷ', kind: 'ghost', onClick: (close) => close() },
          { label: 'Đưa vào thư viện', kind: 'primary', onClick: async (close) => {
            try {
              const r = await beat.toLibrary(id, modal.el.querySelector('textarea').value);
              close();
              ctx.toast(`Đã thêm “${r.name}” vào Thư viện nhạc.`, { type: 'success', ms: 6000 });
              load();
            } catch (err) { ctx.toast(err.message, { type: 'error' }); }
          } },
        ],
      });
    } else if (what === 'delete') {
      if (!(await confirmDialog({ title: 'Xoá bài này?', danger: true, confirmLabel: 'Xoá',
        text: `${it.title}\nChuyển cả bản gốc và beat vào projects/_trash (khôi phục được bằng tay). Bài đã đưa vào thư viện nhạc vẫn còn.` }))) return;
      try { await beat.remove(id); ctx.toast('Đã xoá.', { type: 'success' }); load(); } catch (err) { ctx.toast(err.message, { type: 'error' }); }
    }
  }));

  offs.push(on(el, 'submit', '[data-beat-form="upload"]', async (e, form) => {
    e.preventDefault();
    const file = form.file.files[0];
    if (!file) return;
    if (file.size > (data?.status?.max_mb || 50) * 1024 * 1024) { ctx.toast(`File lớn hơn ${data?.status?.max_mb || 50} MB.`, { type: 'warn' }); return; }
    const b = form.querySelector('[type="submit"]');
    b.disabled = true;
    try {
      const it = await beat.upload(file);
      ctx.toast(`Đã thêm “${it.title}”. Bấm Tách beat.`, { type: 'success', ms: 5000 });
      load();
    } catch (err) {
      ctx.toast(err.message, { type: 'error', ms: 8000 });
      b.disabled = false;
    }
  }));

  offs.push(on(el, 'submit', '[data-beat-form="link"]', async (e, form) => {
    e.preventDefault();
    const then = e.submitter?.value || '';
    try {
      const it = await beat.fromLink(form.link.value.trim());
      if (it.busy) { ctx.toast('Bài này đang được tải / tách.', { type: 'warn' }); load(); return; }
      if (then === 'karaoke' && !it.has_video) task('beat_fetch', { id: it.id, video: '1', split: it.has_beat ? '' : '1', ...optionsOf(el, 'link-') });
      else if (then === 'karaoke' && !it.has_beat) task('beat_split', { id: it.id, ...optionsOf(el, 'link-') });
      else if (then === 'karaoke') { ctx.toast('Bài này đã có video karaoke — bấm Hát karaoke.', { type: 'info' }); load(); }
      else if (then === 'split' && it.has_source) task('beat_split', { id: it.id, ...optionsOf(el, 'link-') });
      else if (then === 'split') task('beat_fetch', { id: it.id, split: '1', ...optionsOf(el, 'link-') });
      else if (!it.has_source) task('beat_fetch', { id: it.id });
      else { ctx.toast('Bài này đã có trong danh sách.', { type: 'info' }); load(); }
    } catch (err) {
      ctx.toast(err.message, { type: 'error', ms: 8000 });
    }
  }));

  render();
  load();
  hist.reload();
  const unregister = ctx.registerRefresh(() => { load(); hist.reload(); });
  return () => { alive = false; clearTimeout(timer); offs.forEach((off) => off()); hist.off(); unregister(); };
}
