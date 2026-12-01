// Top bar: page title + breadcrumb, quick search (Ctrl+K), live status pills (runner, creative mode, LINE, quota),
// theme toggle, refresh and the "Tạo video" call to action.

import { html, cls } from '../util/html.js';
import { STAGES, quotaFull, quotaText } from '../util/format.js';

function Pill(icon, text, tone, title = '') {
  const tones = {
    ok: 'border-emerald-500/30 text-emerald-600 dark:text-emerald-300 bg-emerald-500/10',
    busy: 'border-indigo-500/30 text-indigo-600 dark:text-indigo-300 bg-indigo-500/10',
    warn: 'border-amber-500/30 text-amber-600 dark:text-amber-300 bg-amber-500/10',
    off: 'border-red-500/30 text-red-600 dark:text-red-300 bg-red-500/10',
    muted: 'border-gray-300 dark:border-gray-700 text-gray-600 dark:text-gray-300 bg-gray-100 dark:bg-gray-800/60',
  };
  return html`
    <span title="${title}" class="${cls('hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-medium whitespace-nowrap', tones[tone])}">
      <i data-lucide="${icon}" class="w-3.5 h-3.5"></i>${text}
    </span>`;
}

const MODE = { claude: 'Claude', local: 'Model local', chat: 'Chat' };

// Re-rendered alone on every status poll (the rest of the bar keeps the search box focus/value).
// uiLoaded = ui_version of the first status this page saw: the UI files changed since → the tab runs old screens
export function TopbarStatus({ status, statusError, uiLoaded = null }) {
  return statusPills(status, statusError, uiLoaded);
}

function statusPills(status, statusError, uiLoaded = null) {
  if (statusError) return Pill('wifi-off', 'Mất kết nối gateway', 'off', statusError);
  if (!status) return Pill('loader', 'Đang kết nối…', 'muted');
  const r = status.runner;
  const runner = r.busy
    ? Pill('loader-circle', `#${r.job} · ${STAGES[r.stage] || r.stage || 'đang chạy'}`, 'busy', 'Runner đang chạy job này')
    : Pill('coffee', r.active ? `Rảnh · ${r.active} job chờ` : 'Rảnh', 'muted', 'Runner (1 job một lúc)');
  const tk = status.tasks || { running: [], queued: 0 };
  const nTasks = tk.running.length + tk.queued;
  const tasksPill = nTasks ? html`
    <button data-action="open-tasks" title="${tk.running.map((x) => x.title).join(' · ') || 'Tác vụ đang chờ'}"
      class="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-medium whitespace-nowrap border-indigo-500/30 text-indigo-600 dark:text-indigo-300 bg-indigo-500/10 hover:bg-indigo-500/20">
      <i data-lucide="cog" class="w-3.5 h-3.5 animate-spin [animation-duration:3s]"></i>${tk.running.length} tác vụ${tk.queued ? ` · ${tk.queued} chờ` : ''}
    </button>` : '';
  // code changed after ./run.sh → the gateway still runs the old version (new options on the page are ignored)
  const stale = status.code_changed ? Pill('refresh-cw', 'Code mới — chạy lại ./run.sh', 'warn',
    `${status.code_changed.file} đổi lúc ${new Date(status.code_changed.at * 1000).toLocaleTimeString('vi-VN')}, sau khi bật studio: `
    + 'gateway vẫn chạy bản cũ (tuỳ chọn mới trên trang có thể bị bỏ qua). Dừng (Ctrl+C) rồi chạy lại ./run.sh, xong Ctrl+F5.') : '';
  const uiNew = uiLoaded && status.ui_version > uiLoaded ? html`
    <button data-action="reload-ui" title="Giao diện vừa được cập nhật sau khi bạn mở trang — tab này vẫn chạy bản cũ (nút / tuỳ chọn mới chưa hiện). Bấm để tải lại."
      class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-medium whitespace-nowrap border-amber-500/30 text-amber-600 dark:text-amber-300 bg-amber-500/10 hover:bg-amber-500/20">
      <i data-lucide="rotate-cw" class="w-3.5 h-3.5"></i>Giao diện mới — tải lại trang</button>` : '';
  const line = !status.line_configured ? Pill('message-circle', 'LINE: chưa cấu hình', 'warn')
    : status.tunnel && !status.tunnel.up ? Pill('message-circle', 'LINE: chỉ gửi, không nhận', 'warn',
      (status.tunnel.url ? `${status.tunnel.url} không trả lời (cổng public VS Code đã đóng / đổi địa chỉ?)` : 'Chưa có địa chỉ public')
      + ': bot vẫn gửi tin, nhưng bấm nút / trả lời trên LINE KHÔNG tới máy → duyệt ngay trên UI, hoặc mở VS Code → Ports, '
      + `public cổng ${status.tunnel.port || 8081} rồi dán địa chỉ ở Trạng thái → Địa chỉ public.`)
      : Pill('message-circle', 'LINE: bật', 'ok', status.tunnel?.url ? `Nhận tin qua ${status.tunnel.url}` : '');
  // STUDIO_REMOTE_TEST=true (gateway/remote.py): the UI-port tunnel needs no login — whoever has the link controls the studio
  const remoteTest = status.remote_test ? Pill('shield-off', 'Từ xa: KHÔNG cần đăng nhập', 'off',
    'STUDIO_REMOTE_TEST=true trong .env: ai mở được link tunnel cổng 8080 là điều khiển được studio. Chỉ để thử; giữ tunnel 8080 Private. '
    + 'Tắt: xoá dòng đó trong .env rồi chạy lại ./run.sh') : '';
  // assets.sh / render.sh / ACE-Step left running by a stopped gateway (or started by hand): GPU + job folder in use
  const orph = status.orphans || [];
  const orphPill = orph.length ? html`<a href="#/system" title="${orph.map((o) => `${o.what}${o.job ? ` #${o.job}` : ''} · pid ${o.pid}`).join(' · ')} — mở Trạng thái để kiểm tra / dừng"
      class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-medium whitespace-nowrap border-red-500/30 text-red-600 dark:text-red-300 bg-red-500/10 hover:bg-red-500/20">
      <i data-lucide="ghost" class="w-3.5 h-3.5"></i>${orph.length} tiến trình ngoài gateway</a>` : '';
  return html`
    ${remoteTest}${orphPill}
    ${uiNew}
    ${stale}
    ${tasksPill}
    ${runner}
    ${Pill('sparkles', MODE[status.creative_mode] || status.creative_mode, status.creative_mode === 'chat' ? 'warn' : 'ok',
      'Ai làm bước sáng tạo: Claude CLI · model local (chat.sh) · agent trong cửa sổ chat')}
    ${line}
    ${Pill('gauge', `${quotaText(status.quota)} hôm nay`, quotaFull(status.quota) ? 'warn' : 'muted',
      status.quota.limit == null ? 'Số video chạy hôm nay — không giới hạn (STUDIO_MAX_VIDEOS_PER_DAY trống trong .env)'
        : 'Số video chạy hôm nay / giới hạn STUDIO_MAX_VIDEOS_PER_DAY trong .env')}`;
}

export function Topbar({ route, params = [], query = {}, status, statusError, theme, uiLoaded = null }) {
  const title = route ? route.label : '';
  const crumb = route ? [route.group, route.label, ...params.map((p) => `#${p}`)] : [];
  return html`
    <div class="h-14 px-4 lg:px-6 flex items-center gap-4 border-b border-gray-200 dark:border-gray-800 bg-white/70 dark:bg-gray-900/50 backdrop-blur">
      <div class="min-w-0">
        <h2 class="font-semibold text-gray-900 dark:text-gray-100 leading-tight truncate">${title}</h2>
        <p class="text-[11px] text-gray-500 truncate">${crumb.join(' · ')}</p>
      </div>
      <form data-action="search" class="flex-1 max-w-md mx-auto relative">
        <i data-lucide="search" class="w-4 h-4 absolute left-3 top-2.5 text-gray-400"></i>
        <input id="quick-search" name="q" value="${query.q || ''}" autocomplete="off"
               placeholder="Tìm video theo chủ đề hoặc số job…"
               class="w-full pl-9 pr-14 py-1.5 rounded-lg text-sm bg-gray-100 dark:bg-gray-900 border border-gray-200 dark:border-gray-800 text-gray-800 dark:text-gray-200 placeholder:text-gray-400 focus:outline-none focus:border-indigo-500">
        <kbd class="absolute right-2 top-1.5 text-[10px] px-1.5 py-0.5 rounded border border-gray-300 dark:border-gray-700 text-gray-400">Ctrl K</kbd>
      </form>
      <div class="flex items-center gap-2">
        <div id="topbar-status" class="flex items-center gap-2">${statusPills(status, statusError, uiLoaded)}</div>
        <button data-action="refresh" title="Làm mới" class="p-2 rounded-lg bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-gray-600 dark:text-gray-300">
          <i data-lucide="refresh-cw" class="w-4 h-4"></i>
        </button>
        <button data-action="toggle-theme" title="${theme === 'dark' ? 'Chuyển nền sáng' : 'Chuyển nền tối'}"
                class="p-2 rounded-lg bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-gray-600 dark:text-gray-300">
          <i data-lucide="${theme === 'dark' ? 'sun' : 'moon'}" class="w-4 h-4"></i>
        </button>
        <a href="#/create" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-semibold text-white bg-gradient-to-r from-orange-500 to-amber-500 hover:from-orange-600 hover:to-amber-600 shadow-md shadow-orange-500/20">
          <i data-lucide="wand-sparkles" class="w-4 h-4"></i><span class="hidden sm:inline">Tạo video</span>
        </a>
      </div>
    </div>`;
}
