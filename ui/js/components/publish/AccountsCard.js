// Tài khoản đăng bài (Trạng thái & cấu hình): app keys present? which channel / Page / TikTok account is connected?
// Connect = open the platform's login in a new tab; the gateway receives the redirect (studio/publish/connect.py).
// Only names and states come from the API — never a key or a token.
// channel = a channel's own accounts (docs/CHANNEL-PLAN.md P3): a platform it did not connect posts with the studio's.

import { html, cls } from '../../util/html.js';
import { Card } from '../common.js';
import { Spinner } from '../EmptyState.js';

const NOTE = {
  youtube: 'Đăng nhập Google của kênh. Gặp "Google hasn\'t verified this app" → Advanced → Go to AI Film Studio.',
  facebook: 'Đăng nhập Facebook là admin Page, tick đúng Page. Facebook quay về http://localhost:8080 (máy này).',
  tiktok: 'Cần địa chỉ public (Trạng thái → Địa chỉ public): TikTok quay về <địa chỉ>/publish/oauth/tiktok/callback — địa chỉ đổi thì thêm Redirect URI mới ở Login Kit. App sandbox: tài khoản phải nằm trong Target users.',
};
const BTN = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border transition disabled:opacity-40';

export function AccountsCard(data, { waiting = '', channel = '' } = {}) {
  const title = channel ? 'Tài khoản đăng bài của kênh' : 'Tài khoản đăng bài';
  if (!data) return Card(title, Spinner(), { icon: 'share-2' });
  const studio = (p) => data.studio?.[p];
  const fallback = (p) => (studio(p)?.connected ? html`<span class="ml-1 text-gray-500">chưa kết nối riêng — đăng bằng tài khoản chung: ${studio(p).account?.name || 'đã kết nối'}</span>`
    : html`<span class="ml-1 text-amber-600">chưa kết nối (tài khoản chung của studio cũng chưa)</span>`);
  const rows = Object.entries(data.platforms || {}).map(([p, a]) => html`
    <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 flex flex-wrap items-start gap-3">
      <div class="flex-1 min-w-[14rem] space-y-0.5">
        <div class="text-sm font-medium">${a.label}
          ${a.connected ? html`<span class="ml-1 text-emerald-600 dark:text-emerald-400">✓ ${a.account?.name || 'đã kết nối'}</span>`
            : channel ? fallback(p) : html`<span class="ml-1 text-gray-500">chưa kết nối</span>`}</div>
        ${channel && p === 'facebook' ? html`<label class="flex flex-wrap items-center gap-2 text-xs text-gray-600 dark:text-gray-300 pt-1">Page ID của kênh
          <input name="page_id" inputmode="numeric" pattern="\d{5,30}" value="${a.page_id || ''}" placeholder="trống = Page của studio (FACEBOOK_PAGE_ID)"
            class="w-64 px-2 py-1 rounded border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-950"></label>` : ''}
        ${a.app ? '' : html`<p class="text-xs text-red-500">Thiếu ${a.missing.join(', ')} trong .env —
          <a href="#/publish-setup" class="underline">xem hướng dẫn tạo app</a></p>`}
        ${a.last && !a.last.ok ? html`<p class="text-xs text-red-500">Lần kết nối trước: ${a.last.message}</p>` : ''}
        ${p === 'tiktok' && data.tiktok_mode === 'inbox' ? html`<p class="text-xs text-gray-500">Chế độ hộp nháp: video vào TikTok inbox, anh/chị bấm đăng trong app.</p>` : ''}
        <p class="text-[11px] text-gray-500">${NOTE[p] || ''}</p>
        ${waiting === p ? html`<p class="text-xs text-indigo-500">Đang chờ đăng nhập ở tab mới…</p>` : ''}
      </div>
      <div class="flex gap-2">
        <button data-action="acc-connect" data-p="${p}" ${a.app && waiting !== p ? '' : 'disabled'}
          class="${cls(BTN, 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600')}">
          <i data-lucide="link" class="w-4 h-4"></i>${a.connected ? 'Kết nối lại' : 'Kết nối'}</button>
        ${a.connected ? html`<button data-action="acc-disconnect" data-p="${p}" data-label="${a.label}"
          class="${cls(BTN, 'border-red-500/40 text-red-600 dark:text-red-300 hover:bg-red-500/10')}"><i data-lucide="unlink" class="w-4 h-4"></i>Ngắt</button>` : ''}
      </div>
    </div>`);
  return Card(title, html`<div class="space-y-2">${rows}
    <p class="text-xs text-gray-500">${channel ? html`Cùng app của studio, đăng nhập bằng tài khoản / Page của kênh. Token lưu trong <code>.env</code> (…__${channel.toUpperCase().replace(/-/g, '_')}), UI không đọc ra.`
      : html`Mã app + token nằm trong <code>.env</code>, UI không đọc ra. Kênh có tài khoản riêng: mở trang Kênh → Tài khoản đăng bài của kênh.`}</p></div>`,
  { icon: 'share-2', right: html`<a href="#/publish-setup" class="inline-flex items-center gap-1 text-xs text-indigo-500 hover:underline normal-case">
    <i data-lucide="book-open" class="w-3.5 h-3.5"></i>Hướng dẫn tạo app</a>` });
}
