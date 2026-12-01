// Series tự đăng (PB8, docs/PUBLISH-PLAN.md §7) — khung "Lịch đăng" on the series page: the settings (only a person
// switches it on, after the consent box), the plan (episode × platform: time · state · link) and pause / resume /
// retry / skip / cancel. Pure parts are unit-tested; the page wires the events (SeriesView).

import { html, cls } from '../../util/html.js';
import { SchedulePicker, toLocal } from '../publish/SchedulePicker.js';

const LABEL = { youtube: 'YouTube', facebook: 'Facebook', tiktok: 'TikTok' };
const STATE = {
  uploading: ['đang tải', 'bg-amber-500/15 text-amber-700 dark:text-amber-300'],
  processing: ['đang xử lý', 'bg-sky-500/15 text-sky-700 dark:text-sky-300'],
  scheduled: ['đã hẹn', 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300'],
  inbox: ['hộp nháp TikTok', 'bg-fuchsia-500/15 text-fuchsia-700 dark:text-fuchsia-300'],
  published: ['đã đăng', 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'],
  failed: ['lỗi', 'bg-red-500/15 text-red-700 dark:text-red-300'],
  cancelled: ['đã huỷ', 'bg-gray-500/15 text-gray-600 dark:text-gray-300'],
};
const INPUT = 'px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800';
const BTN = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40';

export const when = (iso) => (iso ? new Date(iso).toLocaleString('vi-VN', { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');

function Cell(p, post) {
  if (!post) return html`<span class="text-[11px] text-gray-400">—</span>`;
  const [label, tone] = STATE[post.state] || [post.state, ''];
  return html`<span class="inline-flex flex-col gap-0.5">
    <span class="${cls('text-[11px] px-1.5 py-0.5 rounded font-semibold', tone)}" title="${post.error || post.note || ''}">${label}</span>
    ${post.url && post.url.startsWith('https://') ? html`<a href="${post.url}" target="_blank" rel="noopener noreferrer" class="text-[11px] text-indigo-500 hover:underline">mở</a>` : ''}
  </span>`;
}

export function problem(row, platforms) {
  if (!row.fixed) return false;
  return platforms.some((p) => !row.posts?.[p] || ['failed', 'cancelled'].includes(row.posts[p].state));
}

export function ScheduleTable(v) {
  const plats = v.settings.platforms;
  if (!v.rows.length) return html`<p class="text-sm text-gray-500">Chưa có tập nào.</p>`;
  return html`
    <div class="overflow-x-auto"><table class="w-full text-xs">
      <thead><tr class="text-left text-gray-500"><th class="py-1.5 pr-2">Tập</th><th class="pr-2">Giờ đăng</th>
        ${plats.map((p) => html`<th class="pr-2">${LABEL[p]}</th>`)}<th></th></tr></thead>
      <tbody>${v.rows.map((r) => html`
        <tr class="border-t border-gray-200 dark:border-gray-800 align-top">
          <td class="py-2 pr-2"><b>${r.n}</b> ${r.title}${r.job ? html` <a href="#/videos/${r.job}" class="text-indigo-500 hover:underline">#${r.job}</a>` : ''}
            ${r.ready ? '' : html`<div class="text-[11px] text-gray-500">chờ video xong</div>`}</td>
          <td class="py-2 pr-2 whitespace-nowrap">${when(r.at)}${r.fixed ? html` <span class="text-[11px] text-emerald-600 dark:text-emerald-400">✓ đã xếp</span>` : html` <span class="text-[11px] text-gray-500">(dự kiến)</span>`}
            ${r.shifted_from ? html`<div class="text-[11px] text-amber-600 dark:text-amber-400">dời từ ${when(r.shifted_from)}</div>` : ''}</td>
          ${plats.map((p) => html`<td class="py-2 pr-2">${Cell(p, r.posts?.[p])}</td>`)}
          <td class="py-2 whitespace-nowrap">${problem(r, plats) ? html`
            <button data-action="sp-act" data-act="retry" data-n="${r.n}" class="text-indigo-500 hover:underline">thử lại</button>
            · <button data-action="sp-act" data-act="skip" data-n="${r.n}" class="text-red-500 hover:underline">bỏ qua</button>` : ''}</td>
        </tr>`)}</tbody>
    </table></div>`;
}

export function SettingsForm(v, { startLocal = '' } = {}) {
  const s = v.settings;
  const acc = v.accounts || {};
  return html`
    <form data-action="sp-save" class="space-y-3">
      <div class="flex flex-wrap gap-4 text-sm">${['youtube', 'facebook', 'tiktok'].map((p) => html`
        <label class="flex items-center gap-1.5"><input type="checkbox" name="platform" value="${p}" ${s.platforms.includes(p) ? 'checked' : ''}>${LABEL[p]}
          ${acc[p]?.connected ? html`<span class="text-[11px] text-emerald-600 dark:text-emerald-400">✓</span>` : html`<a href="#/system" class="text-[11px] text-red-500 hover:underline">chưa kết nối</a>`}</label>`)}</div>
      <div class="flex flex-wrap items-end gap-3 text-sm">
        <label class="space-y-1"><span class="block text-xs text-gray-500">Cách nhau (giờ)</span>
          <input name="interval_h" type="number" min="0.5" max="48" step="0.5" value="${s.interval_h}" class="${INPUT} w-24"></label>
        <label class="space-y-1"><span class="block text-xs text-gray-500">Bắt đầu lên lịch</span>
          <select name="when" class="${INPUT}">
            <option value="all_done" ${s.when === 'all_done' ? 'selected' : ''}>Khi cả series xong</option>
            <option value="rolling" ${s.when === 'rolling' ? 'selected' : ''}>Xong tập nào lên lịch tập đó</option></select></label>
        <label class="flex items-center gap-1.5 pb-2"><input type="checkbox" name="playlist" ${s.playlist ? 'checked' : ''}>YouTube: 1 danh sách phát cho cả series</label>
      </div>
      <div class="space-y-1"><p class="text-xs text-gray-500">Giờ đăng tập 1 — trống = lúc bắt đầu lên lịch + 30 phút (tròn giờ).
        ${startLocal ? html`<button type="button" data-action="sp-start-clear" class="text-indigo-500 hover:underline">để trống</button>` : ''}</p>
        <div data-part="sp-start">${SchedulePicker({ scheduling: true, at: startLocal, radios: false })}</div></div>
      <label class="flex items-start gap-2 text-xs rounded-lg border border-amber-500/40 bg-amber-500/5 p-2">
        <input type="checkbox" name="confirmed" class="mt-0.5" ${v.on ? 'checked' : ''}>
        <span>Tôi cho phép studio <b>tự đăng mọi tập của series này</b> theo lịch, công khai đúng giờ. Tôi đã đọc checklist trước khi
          đăng (nhãn AI, nguồn nhạc, nguồn nghiên cứu) — tập nào chưa đạt kiểm tra thì studio dừng lại, không đăng.</span></label>
      <div class="flex flex-wrap gap-2">
        <button class="${cls(BTN, 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600')}"><i data-lucide="calendar-check" class="w-4 h-4"></i>${v.on ? 'Lưu' : 'Bật tự đăng'}</button>
        ${v.on ? html`<button type="button" data-action="sp-off" class="${BTN}"><i data-lucide="power" class="w-4 h-4"></i>Tắt tự đăng</button>` : ''}
      </div>
    </form>`;
}

export function PublishSchedule(v, { startLocal = '', showForm = false } = {}) {
  if (!v) return html`<p class="text-sm text-gray-500">Đang tải lịch đăng…</p>`;
  const status = v.on ? (v.paused ? html`<span class="text-xs px-2 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-300">⏸ Tạm dừng</span>`
    : html`<span class="text-xs px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">● Đang tự đăng</span>`)
    : html`<span class="text-xs px-2 py-0.5 rounded bg-gray-500/15 text-gray-600 dark:text-gray-300">Tắt</span>`;
  return html`
    <div class="space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <h3 class="font-semibold text-gray-900 dark:text-gray-100">Lịch đăng</h3>${status}
        ${v.playlist_url ? html`<a href="${v.playlist_url}" target="_blank" rel="noopener noreferrer" class="text-xs text-indigo-500 hover:underline">▶ danh sách phát YouTube</a>` : ''}
        <span class="flex-1"></span>
        <button data-action="sp-form" class="text-xs text-indigo-500 hover:underline">${showForm ? 'ẩn cài đặt' : v.on ? 'cài đặt' : 'bật tự đăng…'}</button>
      </div>
      ${v.paused ? html`<p class="text-xs text-amber-700 dark:text-amber-300">${v.paused}</p>` : ''}
      ${v.wait_quota ? html`<p class="text-xs text-sky-700 dark:text-sky-300">⏳ Tập ${v.wait_quota.n}: hết quota YouTube hôm nay — studio tự đăng tiếp sau 0h giờ Thái Bình Dương (~14–15h VN), các tập sau dời theo.</p>` : ''}
      ${v.wait_limit?.until ? html`<p class="text-xs text-sky-700 dark:text-sky-300">⏳ Tập ${v.wait_limit.n}: kênh YouTube đã chạm giới hạn số video tải lên trong ngày —
        studio tự thử lại lúc ${when(v.wait_limit.until)} (lần ${v.wait_limit.tries}/8), các tập sau dời theo. Xác minh kênh bằng số điện thoại (youtube.com/verify) để được tải nhiều hơn.</p>` : ''}
      ${v.on && v.waiting && !v.paused ? html`<p class="text-xs rounded-lg border border-sky-500/40 bg-sky-500/5 text-sky-700 dark:text-sky-300 px-2.5 py-1.5">
        ⏳ Chưa lên lịch tập nào: đang chờ <b>cả series làm xong</b> (xong ${v.rows.filter((r) => r.ready || r.fixed).length}/${v.rows.length} tập).
        Muốn đăng ngay các tập đã xong → <b>cài đặt</b> → <i>Bắt đầu lên lịch: Xong tập nào lên lịch tập đó</i>.</p>` : ''}
      ${v.on ? html`<p class="text-xs text-gray-500">${v.settings.platforms.map((p) => LABEL[p]).join(' · ')} · cách nhau ${v.settings.interval_h} giờ ·
        ${v.settings.when === 'all_done' ? 'lên lịch khi cả series xong' : 'xong tập nào lên lịch tập đó'}${v.waiting ? ' — đang chờ các tập làm xong' : ''}.
        YouTube / Facebook giữ lịch hộ; TikTok: máy + ./run.sh phải bật lúc đến giờ.</p>` : ''}
      ${showForm || !v.on ? (showForm ? SettingsForm(v, { startLocal }) : html`<p class="text-xs text-gray-500">Bật để studio tự hẹn giờ đăng từng tập (cách nhau vài giờ), YouTube gom vào 1 danh sách phát và điền link phần trước / phần tiếp.</p>`) : ''}
      ${ScheduleTable(v)}
      ${v.on ? html`<div class="flex flex-wrap gap-2">
        ${v.paused ? html`<button data-action="sp-act" data-act="resume" class="${BTN}"><i data-lucide="play" class="w-4 h-4"></i>Tiếp tục</button>`
          : html`<button data-action="sp-act" data-act="pause" class="${BTN}"><i data-lucide="pause" class="w-4 h-4"></i>Dừng tự đăng</button>`}
        <button data-action="sp-act" data-act="cancel" class="${cls(BTN, 'border-red-500/40 text-red-600 dark:text-red-300 hover:bg-red-500/10')}"><i data-lucide="calendar-x" class="w-4 h-4"></i>Huỷ các lịch chưa phát</button>
      </div>` : ''}
    </div>`;
}

export function readSettings(form, startLocal) {
  const f = new FormData(form);
  return {
    platforms: f.getAll('platform'), interval_h: Number(f.get('interval_h') || 3), when: f.get('when') || 'all_done',
    playlist: f.get('playlist') === 'on', confirmed: f.get('confirmed') === 'on', start: startLocal || null,
  };
}

export const startOf = (v) => (v?.settings?.start ? toLocal(new Date(v.settings.start)) : '');
