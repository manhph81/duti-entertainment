// Đăng bài (docs/PUBLISH-PLAN.md §6): pick platforms + caption + privacy (+ time), read what would be sent, tick the
// checklist, confirm → background task "publish" (gateway/tasks.py). Nothing is posted by this dialog itself: the
// task runs ./scripts/publish.sh, which checks everything again. Pure parts (PublishBody, PostHistory) are unit-tested.

import { html, cls } from '../../util/html.js';
import { on, setHTML } from '../../util/dom.js';
import { openModal } from '../Modal.js';
import { confirmDialog } from '../ConfirmDialog.js';
import { runTask } from '../TaskLog.js';
import { Spinner } from '../EmptyState.js';
import { fileUrl } from '../../api.js';
import { SchedulePicker, combine, fromLocal, parseWhen, relative, toLocal } from './SchedulePicker.js';

export const PLATFORMS = ['youtube', 'facebook', 'tiktok'];
export const LABEL = { youtube: 'YouTube Shorts', facebook: 'Facebook Reels', tiktok: 'TikTok' };
const YT_PRIVACY = { private: 'Riêng tư', unlisted: 'Không công khai', public: 'Công khai' };
const TT_PRIVACY = { PUBLIC_TO_EVERYONE: 'Mọi người', MUTUAL_FOLLOW_FRIENDS: 'Bạn bè', FOLLOWER_OF_CREATOR: 'Người theo dõi', SELF_ONLY: 'Chỉ mình tôi' };
const STATE = {
  uploading: ['Đang tải / bị ngắt', 'bg-amber-500/15 text-amber-700 dark:text-amber-300'],
  processing: ['Đang xử lý', 'bg-sky-500/15 text-sky-700 dark:text-sky-300'],
  scheduled: ['Đã hẹn giờ', 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300'],
  inbox: ['Trong hộp nháp TikTok', 'bg-fuchsia-500/15 text-fuchsia-700 dark:text-fuchsia-300'],
  published: ['Đã đăng', 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'],
  failed: ['Lỗi', 'bg-red-500/15 text-red-700 dark:text-red-300'],
  cancelled: ['Đã huỷ', 'bg-gray-500/15 text-gray-600 dark:text-gray-300'],
};
const INPUT = 'w-full px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800';
const BTN = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40 disabled:cursor-not-allowed';

const Lines = (items, tone) => (items || []).map((t) => html`<p class="${cls('text-xs', tone === 'block' ? 'text-red-600 dark:text-red-400' : 'text-amber-600 dark:text-amber-400')}">${tone === 'block' ? '✘' : '⚠'} ${t}</p>`);
const when = (iso) => (iso ? new Date(iso).toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' }) : '');

// the last posts of this job (publish.json), newest first
export function PostHistory(posts = []) {
  if (!posts.length) return html`<p class="text-xs text-gray-500">Chưa đăng lần nào.</p>`;
  return html`<div class="space-y-2">${[...posts].reverse().map((p) => {
    const [label, tone] = STATE[p.state] || [p.state, ''];
    return html`
      <div class="rounded-lg border border-gray-200 dark:border-gray-800 px-3 py-2 text-xs space-y-1">
        <div class="flex flex-wrap items-center gap-2">
          <b>${LABEL[p.platform] || p.platform}</b><span class="text-gray-500">v${p.release ?? '?'} · ${when(p.at)}${p.publish_at ? ` · hẹn ${when(p.publish_at)}` : ''}</span>
          <span class="${cls('px-1.5 py-0.5 rounded font-semibold', tone)}">${label}</span>
          ${p.url && p.url.startsWith('https://') ? html`<a href="${p.url}" target="_blank" rel="noopener noreferrer" class="text-indigo-500 hover:underline">mở bài</a>` : ''}
          ${p.platform === 'tiktok' && p.text && ['inbox', 'processing'].includes(p.state) ? html`<button data-action="pub-copy" data-text="${p.text}" class="text-indigo-500 hover:underline">sao chép caption</button>` : ''}
          ${p.state === 'scheduled' ? html`
            <span class="text-gray-500">${relative(toLocal(new Date(p.publish_at)))}</span>
            ${p.platform !== 'facebook' ? html`<button data-action="pub-resched" data-id="${p.id}" data-at="${p.publish_at}" class="text-indigo-500 hover:underline">đổi giờ</button>` : ''}
            <button data-action="pub-cancel" data-id="${p.id}" data-p="${p.platform}" class="text-red-500 hover:underline">huỷ hẹn</button>` : ''}
        </div>
        ${p.playlist || p.thumbnail ? html`<p class="text-gray-500">${p.thumbnail ? `hình thu nhỏ: ảnh ${p.thumbnail}${p.thumbnail_set ? ' ✓' : ''}` : ''}${p.thumbnail && p.playlist ? ' · ' : ''}${p.playlist ? `danh sách phát: ${p.playlist.title}${p.playlist.added ? ' ✓' : ''}` : ''}</p>` : ''}
        ${p.error ? html`<p class="text-red-600 dark:text-red-400">${p.error}</p>` : ''}
        ${p.note ? html`<p class="text-amber-600 dark:text-amber-400">${p.note}</p>` : ''}
      </div>`;
  })}</div>`;
}

// every item of the checklist shown in res is ticked (by index; an untouched / reset item is not)
export const checklistDone = (res, ticks = []) => !!res && (res.checklist || []).every((_, i) => !!ticks[i]);

export const POLL_MS = 30000;
// a post the platform still changes by itself (processing → published, a TikTok draft waiting in the inbox)
export const waiting = (history = []) => (history || []).some((p) => ['processing', 'inbox'].includes(p.state));

export function canPost(res, st) {
  if (!res || !st.to.length || (res.blocks || []).length) return false;
  if (st.scheduling && !st.at) return false;                          // "Hẹn giờ" picked but no time yet
  return st.to.every((p) => res.posts?.[p]?.ok);
}

// YouTube only: the thumbnail (a scene picture of the release, default s01 — config publish.youtube.thumbnail) and the
// playlist (one of the channel's, loaded when the dialog opens, or a new one created when posting)
export const NEW_PLAYLIST = '__new';
export function YouTubeExtras(post, res, st) {
  const pics = res.pictures || [];
  const pick = pics.find((x) => x.id === post.thumbnail);
  const e = st.edits.youtube || {};
  const lists = st.playlists;                                          // null = loading · [] = none / not connected
  const plValue = e.playlist_new !== undefined || st.newPlaylist ? NEW_PLAYLIST : (e.playlist_id || '');
  return html`
    <div class="grid gap-2 sm:grid-cols-2">
      <div class="space-y-1">
        <label class="text-[11px] text-gray-500">Hình thu nhỏ</label>
        <div class="flex items-center gap-2">
          ${pick ? html`<img src="${fileUrl(res.job, pick.file)}" alt="${pick.id}" class="h-14 w-8 object-cover rounded border border-gray-200 dark:border-gray-800">` : ''}
          <select data-edit="youtube" data-field="thumbnail" class="${INPUT}">
            ${pics.map((x) => html`<option value="${x.id}" ${post.thumbnail === x.id ? 'selected' : ''}>Ảnh cảnh ${x.id}</option>`)}
            <option value="none" ${post.thumbnail ? '' : 'selected'}>Để YouTube tự chọn khung hình</option>
          </select>
        </div>
      </div>
      <div class="space-y-1">
        <label class="text-[11px] text-gray-500">Danh sách phát${lists === null ? ' — đang tải…' : ''}</label>
        <select data-action="pub-playlist" class="${INPUT}" ${lists === null ? 'disabled' : ''}>
          <option value="">— Không thêm vào danh sách phát —</option>
          ${(lists || []).map((x) => html`<option value="${x.id}" ${plValue === x.id ? 'selected' : ''}>${x.title}${x.count != null ? ` (${x.count})` : ''}</option>`)}
          <option value="${NEW_PLAYLIST}" ${plValue === NEW_PLAYLIST ? 'selected' : ''}>+ Tạo danh sách phát mới…</option>
        </select>
        ${plValue === NEW_PLAYLIST ? html`<input data-edit="youtube" data-field="playlist_new" maxlength="150" value="${e.playlist_new || ''}"
          placeholder="Tên danh sách phát mới" class="${INPUT}">` : ''}
        ${st.playlistsError ? html`<p class="text-[11px] text-amber-600 dark:text-amber-400">${st.playlistsError}</p>` : ''}
      </div>
    </div>`;
}

function PlatformBlock(p, res, st) {
  const acc = res.accounts?.[p] || {};
  const on_ = st.to.includes(p);
  const r = res.posts?.[p];
  const post = r?.post;
  const who = acc.connected ? html`<span class="text-emerald-600 dark:text-emerald-400">✓ ${acc.account?.name || 'đã kết nối'}${acc.channel ? html` <span class="text-gray-500">· tài khoản của kênh ${acc.channel}</span>` : ''}</span>`
    : html`<a href="#/system" class="text-red-500 hover:underline">chưa kết nối — Trạng thái & cấu hình</a>`;
  return html`
    <div class="${cls('rounded-lg border p-3 space-y-2', on_ ? 'border-indigo-500/40 bg-indigo-500/5' : 'border-gray-200 dark:border-gray-800')}">
      <label class="flex items-center gap-2 text-sm font-medium cursor-pointer">
        <input type="checkbox" data-action="pub-toggle" data-p="${p}" ${on_ ? 'checked' : ''}>
        ${LABEL[p]} <span class="text-xs font-normal">${who}</span>
        ${on_ && r ? html`<span class="ml-auto text-xs ${r.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'}">${r.ok ? '✓ đăng được' : '✘ chưa đăng được'}</span>` : ''}
      </label>
      ${on_ && r ? html`
        ${Lines(r.blocks, 'block')}${Lines(r.warnings, 'warn')}
        ${post ? html`
          ${p === 'youtube' ? html`
            <div class="grid gap-2 sm:grid-cols-[1fr_auto]">
              <input name="title-youtube" data-edit="youtube" data-field="title" class="${INPUT}" maxlength="100" value="${post.title}" aria-label="Tiêu đề YouTube">
              <select data-action="pub-privacy" data-p="youtube" class="${INPUT}">
                ${Object.entries(YT_PRIVACY).map(([v, l]) => html`<option value="${v}" ${post.privacy === v ? 'selected' : ''}>${l}</option>`)}
              </select>
            </div>
            ${YouTubeExtras(post, res, st)}` : ''}
          ${p === 'tiktok' && post.mode === 'direct' ? html`
            <select data-action="pub-privacy" data-p="tiktok" class="${INPUT}">
              <option value="">— chọn quyền xem —</option>
              ${Object.entries(TT_PRIVACY).map(([v, l]) => html`<option value="${v}" ${post.privacy === v ? 'selected' : ''}>${l}</option>`)}
            </select>` : ''}
          <textarea data-edit="${p}" data-field="text" rows="${p === 'youtube' ? 4 : 3}" class="${cls(INPUT, 'font-mono text-xs')}"
            aria-label="Nội dung ${LABEL[p]}">${post.text}</textarea>
          <p class="text-[11px] text-gray-500">caption ${post.caption}${post.edited ? ' · đã sửa tay' : ''} · nhãn AI ${post.ai_label ? 'tự bật' : 'bật tay'}${post.publish_at ? ` · hẹn ${when(post.publish_at)}` : ''}</p>
          ${(r.requests || []).length ? html`<details class="text-[11px] text-gray-500"><summary class="cursor-pointer">request sẽ gửi (${r.requests.length})</summary>
            <pre class="mt-1 p-2 rounded bg-gray-100 dark:bg-gray-950 whitespace-pre-wrap break-all">${JSON.stringify(r.requests, null, 2)}</pre></details>` : ''}` : ''}` : ''}
    </div>`;
}

// the checklist still has "tác giả: ______ · giấy phép: ______" for a music file → say where it comes from, once
export function MusicLicenceForm(m) {
  const ai = m.suggest_ai;
  return html`
    <form data-action="lic-save" class="rounded-lg border border-red-500/40 bg-red-500/5 p-3 space-y-2 text-sm">
      <p class="font-semibold">Nguồn nhạc nền — cần ghi trước khi đăng</p>
      <p class="text-xs">Nhạc <b>${m.name || '?'}</b> là file có sẵn: chọn nhạc do AI tạo, hoặc ghi tác giả + giấy phép.
        Lưu một lần cho bài này — các video sau dùng cùng bài sẽ tự điền.</p>
      ${m.hint ? html`<p class="text-xs text-gray-500 whitespace-pre-line">Ghi chú trong thư viện: ${m.hint}</p>` : ''}
      <label class="flex flex-wrap items-center gap-2"><input type="radio" name="kind" value="ai" ${ai ? 'checked' : ''}>Nhạc do AI tạo
        <input name="tool" class="${INPUT} !w-56" value="${ai ? 'ACE-Step 1.5' : ''}" placeholder="công cụ, vd ACE-Step 1.5, Suno"></label>
      <label class="flex flex-wrap items-center gap-2"><input type="radio" name="kind" value="licensed" ${ai ? '' : 'checked'}>Nhạc có giấy phép
        <input name="author" class="${INPUT} !w-44" placeholder="tác giả">
        <input name="licence" class="${INPUT} !w-44" placeholder="giấy phép, vd CC BY 4.0">
        <input name="url" class="${INPUT} !w-56" placeholder="link (tuỳ chọn)"></label>
      <button class="${cls(BTN, 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600')}"><i data-lucide="save" class="w-4 h-4"></i>Lưu nguồn nhạc</button>
    </form>`;
}

// the AI label is not a box to tick before posting: the API sets it (YouTube, TikTok direct), or it is a step ON the post
// (TikTok app) / right AFTER it (Facebook) — said per platform, with the pinned comment, as "sau khi đăng"
const LABEL_HOW = { auto: ['studio tự bật khi đăng', 'text-emerald-600 dark:text-emerald-400'],
  app: ['bạn bật trong app TikTok lúc bấm đăng', 'text-amber-600 dark:text-amber-400'],
  manual: ['bạn bật tay ngay sau khi đăng', 'text-amber-600 dark:text-amber-400'] };
export function AiLabel(res) {
  const lab = res?.ai_label || {};
  const plats = Object.entries(lab.platforms || {});
  if (!plats.length && !(res?.after || []).length) return '';
  return html`
    <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-1.5 text-xs">
      ${plats.length ? html`<p class="font-semibold">Nhãn nội dung AI${lab.made ? html` <span class="font-normal text-gray-500">— do AI tạo: ${lab.made}</span>` : ''}</p>
        ${plats.map(([p, h]) => html`<p>${LABEL[p] || p}: <span class="${(LABEL_HOW[h] || LABEL_HOW.manual)[1]}">${(LABEL_HOW[h] || LABEL_HOW.manual)[0]}</span></p>`)}` : ''}
      ${(res.after || []).length ? html`<p class="font-semibold pt-1">Sau khi đăng (không cần tick trước)</p>
        ${res.after.map((t) => html`<p>• ${t}</p>`)}` : ''}
    </div>`;
}

export function PublishBody(res, st, { busy = false } = {}) {
  if (!res) return Spinner();
  const ticks = res.checklist || [];
  return html`
    <div class="space-y-4">
      <div class="flex flex-wrap items-center gap-3 text-sm">
        <span>Bản phát hành <b>v${res.release ?? '?'}</b></span>
        <label class="flex items-center gap-1.5">Caption
          <select data-action="pub-caption" class="${INPUT} !w-auto">${[1, 2, 3, 4, 5].map((n) => html`<option value="${n}" ${Number(st.caption) === n ? 'selected' : ''}>${n}</option>`)}</select></label>
      </div>
      ${SchedulePicker({ scheduling: st.scheduling, at: st.at })}
      ${Lines(res.blocks, 'block')}${Lines(res.warnings, 'warn')}
      <div class="space-y-2">${PLATFORMS.map((p) => PlatformBlock(p, res, st))}</div>
      ${res.music_licence ? MusicLicenceForm(res.music_licence) : ''}
      ${AiLabel(res)}
      ${ticks.length ? html`
        <div class="rounded-lg border border-amber-500/40 bg-amber-500/5 p-3 space-y-1.5">
          <p class="text-xs font-semibold">Checklist trước khi đăng — làm xong rồi tick từng mục</p>
          ${ticks.map((t, i) => html`<label class="flex gap-2 text-xs cursor-pointer"><input type="checkbox" data-action="pub-tick" data-i="${i}" ${st.ticks[i] ? 'checked' : ''}><span>${t}</span></label>`)}
        </div>` : ''}
      <label class="flex items-center gap-2 text-xs"><input type="checkbox" data-action="pub-again" ${st.again ? 'checked' : ''}>Đăng lại dù bản này đã đăng lên nền tảng đó</label>
      <div class="flex flex-wrap gap-2">
        <button data-action="pub-post" class="${cls(BTN, 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600')}" ${canPost(res, st) && !busy ? '' : 'disabled'}>
          <i data-lucide="${st.at ? 'alarm-clock' : 'send'}" class="w-4 h-4"></i>${st.at ? 'Hẹn đăng' : 'Đăng ngay'} ${st.to.length} nền tảng</button>
        <button data-action="pub-refresh" class="${BTN}" ${busy ? 'disabled' : ''}><i data-lucide="refresh-cw" class="w-4 h-4"></i>Làm mới trạng thái</button>
        <button data-action="pub-copy-all" class="${BTN}"><i data-lucide="copy" class="w-4 h-4"></i>Sao chép caption</button>
      </div>
      <div class="space-y-1"><p class="text-xs font-semibold text-gray-500 uppercase tracking-wide">Đã đăng</p>${PostHistory(res.history)}</div>
    </div>`;
}

export function openPublishDialog({ id, api, toast, captions = '' }) {
  const st = { to: [], caption: null, privacy: {}, edits: {}, at: '', scheduling: false, again: false, ticks: [],
    playlists: null, playlistsError: '', newPlaylist: false };
  let res = null;
  let busy = false;
  let seq = 0;
  let loading = 0;                                                      // checks in flight: res may be stale
  let poll = null;                                                      // status of posts still processing
  const modal = openModal({ title: `Đăng bài #${id}`, size: 'xl', body: html`<div data-part="pub">${Spinner()}</div>`,
    onClose: () => { clearTimeout(poll); offs.forEach((f) => f()); } });
  const box = modal.el.querySelector('[data-part="pub"]');
  const paint = () => { if (box.isConnected) setHTML(box, PublishBody(res, st, { busy })); };
  const body = () => ({ to: st.to, caption: st.caption, privacy: st.privacy, edits: st.edits, at: st.at || null,
    again: st.again, confirmed: checklistDone(res, st.ticks) });

  async function load(first = false) {
    const mine = ++seq;
    if (!first && res && !st.to.length) { res = { ...res, posts: {} }; paint(); return; }   // nothing picked: no request (was a 400)
    loading += 1;
    try {
      const r = await api.postCheck(id, first ? {} : body());
      if (mine !== seq) return;                                         // an older answer arriving late
      if (first) {
        st.to = r.defaults.platforms.slice();
        st.caption = r.defaults.caption;
        res = r;
        if (st.to.length) return load();                                 // again with the defaults picked
      }
      if (!first && res && (res.checklist || []).join('\n') !== (r.checklist || []).join('\n')) st.ticks = [];
      res = r;
      paint();
      if (st.playlists === null && r.accounts?.youtube?.connected) loadPlaylists();
      if (!poll && waiting(r.history)) poll = setTimeout(() => refreshStates(true), 1000);
    } catch (e) { toast?.(e.message, { type: 'error', ms: 8000 }); if (!res) setHTML(box, html`<p class="text-red-500 text-sm">${e.message}</p>`); }
    finally { loading -= 1; }
  }

  async function loadPlaylists() {
    st.playlists = [];                                                  // once per dialog (a failure says why, stays empty)
    try {
      st.playlists = (await api.youtubePlaylists(id)).items || [];   // the YouTube account this job posts with
    } catch (e) { st.playlistsError = e.message; }
    paint();
  }

  // posts the platform still works on: asked again now and every 30 s while the dialog is open (the gateway also asks
  // by itself — gateway/publish_tick.py — so the list is right next time even with the dialog closed)
  async function refreshStates(silent = false) {
    clearTimeout(poll);
    poll = null;
    if (!silent) { busy = true; paint(); }
    try {
      const r = await api.postRefresh(id);
      if (res) res = { ...res, history: r.history };
      if (!silent) (r.problems || []).forEach((m) => toast?.(m, { type: 'warn', ms: 8000 }));
    } catch (e) { if (!silent) toast?.(e.message, { type: 'error' }); }
    if (!silent) busy = false;
    paint();
    if (box.isConnected && waiting(res?.history)) poll = setTimeout(() => refreshStates(true), POLL_MS);
  }

  async function post() {
    // the button follows the LAST answer: a tick / choice changed since then is still being checked → wait for it
    if (loading || !canPost(res, st) || !checklistDone(res, st.ticks)) {
      toast?.('Đang kiểm tra lại lựa chọn / checklist — chờ một chút rồi bấm Đăng.', { type: 'warn' });
      return;
    }
    const lines = st.to.map((p) => `• ${LABEL[p]}${p === 'youtube' ? ` — ${YT_PRIVACY[res.posts.youtube?.post?.privacy] || ''}` : ''}${p === 'tiktok' && res.defaults.tiktok_mode === 'inbox' ? ' — vào hộp nháp, bấm đăng trong app' : ''}`);
    const ok = await confirmDialog({ title: `Đăng #${id}?`, confirmLabel: st.at ? 'Hẹn đăng' : 'Đăng',
      text: `${lines.join('\n')}\n${st.at ? `Hẹn: ${when(st.at)} (${relative(st.at)})` : 'Đăng ngay'}\n\nBài đăng ra ngoài — studio không tự rút lại được.` });
    if (!ok) return;
    busy = true; paint();
    const params = { job: id, ...body(), to: st.to.join(',') };            // confirmed = the ticks, never forced
    const t = await runTask('publish', params, { api, toast, onDone: () => { busy = false; load(); } });
    if (!t) { busy = false; paint(); }
  }

  async function copy(text, msg) {
    try { await navigator.clipboard.writeText(text); toast?.(msg, { type: 'success' }); }
    catch { toast?.('Trình duyệt không cho sao chép — chọn chữ rồi Ctrl+C.', { type: 'warn' }); }
  }

  const offs = [
    on(modal.el, 'change', '[data-action="pub-toggle"]', (e, t) => {
      st.to = PLATFORMS.filter((p) => (p === t.dataset.p ? t.checked : st.to.includes(p)));
      load();
    }),
    on(modal.el, 'change', '[data-action="pub-caption"]', (e, t) => {
      st.caption = Number(t.value);                                     // another caption: hand-edited text goes, the
      const { title, text, ...extras } = st.edits.youtube || {};       // YouTube thumbnail / playlist choice stays
      st.edits = Object.keys(extras).length ? { youtube: extras } : {};
      load();
    }),
    on(modal.el, 'change', '[data-action="pub-privacy"]', (e, t) => { st.privacy = { ...st.privacy, [t.dataset.p]: t.value }; load(); }),
    ...scheduleEvents(modal.el, () => st, (at, scheduling = true) => { st.at = at; st.scheduling = scheduling; load(); }, toast),
    on(modal.el, 'click', '[data-action="pub-cancel"]', async (e, t) => {
      const fb = t.dataset.p === 'facebook';
      if (!(await confirmDialog({ title: 'Huỷ hẹn đăng?', confirmLabel: 'Huỷ hẹn', danger: true,
        text: fb ? 'Facebook: xoá Reel đang hẹn giờ khỏi Page (chưa ai thấy).' : t.dataset.p === 'youtube'
          ? 'YouTube: bỏ giờ hẹn, video ở lại chế độ riêng tư trên kênh.' : 'TikTok: bỏ khỏi hàng chờ, chưa gửi gì.' }))) return;
      try { const r = await api.postCancel(id, t.dataset.id); res = { ...res, history: r.history }; paint(); toast?.(r.post.note || 'Đã huỷ hẹn.', { type: 'success' }); load(); }
      catch (err) { toast?.(err.message, { type: 'error', ms: 8000 }); }
    }),
    on(modal.el, 'click', '[data-action="pub-resched"]', (e, t) => openReschedule({ id, api, toast, postId: t.dataset.id,
      at: toLocal(new Date(t.dataset.at)), onDone: (r) => { res = { ...res, history: r.history }; paint(); load(); } })),
    on(modal.el, 'change', '[data-action="pub-tick"]', (e, t) => { st.ticks[Number(t.dataset.i)] = t.checked; load(); }),
    on(modal.el, 'change', '[data-action="pub-again"]', (e, t) => { st.again = t.checked; load(); }),
    on(modal.el, 'change', '[data-edit]', (e, t) => {
      const p = t.dataset.edit;
      st.edits = { ...st.edits, [p]: { ...(st.edits[p] || {}), [t.dataset.field]: t.value } };
      load();
    }),
    on(modal.el, 'click', '[data-action="pub-post"]', () => post()),
    on(modal.el, 'submit', 'form[data-action="lic-save"]', async (e, form) => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(form).entries());
      try {
        await api.setMusicLicence(id, { kind: f.kind, tool: f.tool || '', author: f.author || '', licence: f.licence || '', url: f.url || '' });
        toast?.('Đã lưu nguồn nhạc — checklist đã cập nhật.', { type: 'success' });
        st.ticks = [];
        load();
      } catch (err) { toast?.(err.message, { type: 'error', ms: 8000 }); }
    }),
    on(modal.el, 'click', '[data-action="pub-refresh"]', () => refreshStates(false)),
    on(modal.el, 'change', '[data-action="pub-playlist"]', (e, t) => {
      const y = { ...(st.edits.youtube || {}) };
      delete y.playlist_id; delete y.playlist_title; delete y.playlist_new;
      st.newPlaylist = t.value === NEW_PLAYLIST;
      if (t.value && t.value !== NEW_PLAYLIST) {
        y.playlist_id = t.value;
        y.playlist_title = (st.playlists || []).find((x) => x.id === t.value)?.title || '';
      }
      st.edits = { ...st.edits, youtube: y };
      if (st.newPlaylist) paint(); else load();                         // a new one: the name comes first
    }),
    on(modal.el, 'click', '[data-action="pub-copy"]', (e, t) => copy(t.dataset.text, 'Đã sao chép caption TikTok — dán trong app.')),
    on(modal.el, 'click', '[data-action="pub-copy-all"]', () => copy(captions, 'Đã sao chép toàn bộ caption.')),
  ];
  load(true);
  return modal;
}

// events of a SchedulePicker inside `root`: set(at, scheduling) applies a change; typed text that cannot be read → toast
export function scheduleEvents(root, get, set, toast) {
  const datePart = () => root.querySelector('[data-action="when-date"]')?.value || '';
  const timePart = () => root.querySelector('[data-action="when-time"]')?.value || '';
  const fromText = (t) => {
    const v = t.value.trim();
    if (!v) { set('', true); return; }
    const at = parseWhen(v);
    if (at) set(at, true);
    else toast?.(`Không đọc được giờ “${v}” — gõ dạng 26/11/2026 19:00, 19h, mai 8h…`, { type: 'warn', ms: 6000 });
  };
  return [
    on(root, 'change', '[data-action="when-mode"]', (e, t) => (t.value === 'now' ? set('', false) : set(get().at, true))),
    on(root, 'change', '[data-action="when-text"]', (e, t) => fromText(t)),
    on(root, 'keydown', '[data-action="when-text"]', (e, t) => { if (e.key === 'Enter') { e.preventDefault(); fromText(t); } }),
    on(root, 'change', '[data-action="when-date"], [data-action="when-time"]', () => set(combine(datePart(), timePart()), true)),
    on(root, 'click', '[data-action="when-preset"]', (e, t) => set(t.dataset.v, true)),
    on(root, 'click', '[data-action="when-pick"]', () => {
      const input = root.querySelector('[data-action="when-date"]');
      try { input?.showPicker?.(); } catch { /* not allowed here: focus instead */ }
      input?.focus();
    }),
  ];
}

// "đổi giờ" of a scheduled post: the same picker in a small dialog → POST …/reschedule
export function openReschedule({ id, api, toast, postId, at, onDone }) {
  const st = { at, scheduling: true };
  const modal = openModal({ title: 'Đổi giờ đăng', size: 'md', body: html`<div data-part="rs"></div>`, onClose: () => offs.forEach((f) => f()),
    actions: [
      { label: 'Thôi', kind: 'ghost', onClick: (close) => close() },
      { label: 'Lưu giờ mới', kind: 'primary', onClick: async (close) => {
        if (!st.at) { toast?.('Chưa chọn giờ.', { type: 'warn' }); return; }
        try { const r = await api.postReschedule(id, postId, st.at); toast?.('Đã đổi giờ hẹn.', { type: 'success' }); close(); onDone?.(r); }
        catch (e) { toast?.(e.message, { type: 'error', ms: 8000 }); }
      } },
    ] });
  const box = modal.el.querySelector('[data-part="rs"]');
  const paint = () => setHTML(box, SchedulePicker({ scheduling: true, at: st.at, radios: false }));
  const offs = scheduleEvents(modal.el, () => st, (v) => { st.at = v; paint(); }, toast);
  paint();
  return modal;
}

export { fromLocal };
