// Hướng dẫn tạo app đăng bài (#/publish-setup): docs/PUBLISH-SETUP.md shown in the UI (one source — the doc), next to
// what THIS machine still lacks (app keys in .env, connected accounts, public address for TikTok) and the values to paste,
// with copy buttons. Only names, states and the public address come from the API — never a key or a token of .env.

import { html, cls } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { headings, renderMarkdown } from '../util/markdown.js';
import { siteFileUrl, siteZipUrl } from '../api.js';
import { Card, PageHeader } from '../components/common.js';
import { Spinner } from '../components/EmptyState.js';

const STEP = { youtube: 'mục 1', facebook: 'mục 2', tiktok: 'mục 3' };
const SITE = 'https://manhph81.github.io/ai-film-studio-site/';

// ../site/x → download from the gateway; ../site/ → the whole folder as a zip; other docs → plain text
export function guideLink(href) {
  if (href === '../site/' || href === '../site') return { href: siteZipUrl, download: true };
  if (href.startsWith('../site/')) return { href: siteFileUrl(href.slice(8)), download: true };
  return null;
}

const Mark = (okay, yes, no) => html`<span class="${okay ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'}">${okay ? '✓' : '✘'} ${okay ? yes : no}</span>`;

export function SetupStatus(g) {
  const rows = Object.entries(g.status || {}).map(([p, a]) => html`
    <div class="py-2 border-b last:border-0 border-gray-200 dark:border-gray-800 space-y-0.5">
      <div class="flex items-center justify-between gap-2"><b class="text-sm">${a.label}</b>
        <button data-action="toc" data-id="${p}" class="text-xs text-indigo-500 hover:underline">${STEP[p]} ↓</button></div>
      <div class="text-xs">${Mark(a.app, 'đủ mã app trong .env', `thiếu ${(a.missing || []).join(', ')}`)}</div>
      <div class="text-xs">${a.connected ? Mark(true, `đã kết nối · ${a.account?.name || ''}`, '')
        : html`<span class="text-gray-500">○ chưa kết nối</span>${a.app ? html` — <a href="#/system" class="text-indigo-500 hover:underline">Kết nối</a>` : ''}`}</div>
      ${p === 'tiktok' ? html`<div class="text-xs">${g.public_url ? Mark(true, 'có địa chỉ public', '')
        : html`${Mark(false, '', 'chưa có địa chỉ public (TikTok cần HTTPS)')} — <a href="#/system" class="text-indigo-500 hover:underline">Trạng thái → Địa chỉ public</a>`}</div>` : ''}
    </div>`);
  const all = Object.values(g.status || {}).every((a) => a.app && a.connected);
  return Card('Máy này', html`
    ${all ? html`<p class="text-sm text-emerald-600 dark:text-emerald-400 mb-2">✓ Đủ cả 3 nền tảng — đăng bài ở nút Đăng của video.</p>` : ''}
    ${rows}
    <button data-action="guide-reload" class="mt-2 text-xs text-indigo-500 hover:underline">↻ kiểm tra lại (sau khi sửa .env thì khởi động lại ./run.sh)</button>`,
  { icon: 'clipboard-check' });
}

function Value(label, value, note = '') {
  return html`
    <div class="space-y-0.5">
      <div class="text-[11px] text-gray-500">${label}</div>
      <div class="flex items-center gap-1.5">
        <code class="flex-1 min-w-0 px-2 py-1 rounded bg-gray-100 dark:bg-gray-950 text-[11px] break-all">${value}</code>
        <button data-action="copy-value" data-text="${value}" class="shrink-0 px-2 py-1 rounded text-[11px] border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800">Chép</button>
      </div>
      ${note ? html`<div class="text-[11px] text-amber-600 dark:text-amber-400">${note}</div>` : ''}
    </div>`;
}

export function SetupValues(g) {
  return Card('Giá trị cần dán', html`
    <div class="space-y-2.5">
      ${Value('Trang chủ (Google Branding · TikTok Website URL)', SITE)}
      ${Value('Chính sách bảo mật', `${SITE}privacy.html`)}
      ${Value('Điều khoản', `${SITE}terms.html`)}
      ${Value('Hướng dẫn xoá dữ liệu (Facebook)', `${SITE}data-deletion.html`)}
      ${Value('Authorized domain (Google)', 'manhph81.github.io')}
      ${Value('Facebook — URI chuyển hướng OAuth hợp lệ', g.redirects?.facebook || '')}
      ${Value('TikTok — Redirect URI (Login Kit)', g.redirects?.tiktok || '', g.public_url
        ? 'Địa chỉ public hiện tại (VS Code → Ports). Địa chỉ đổi → thêm Redirect URI mới ở Login Kit trước khi bấm Kết nối TikTok.'
        : `Chưa có địa chỉ public: VS Code → Ports → cổng ${g.public_port || 8081} → Public, dán ở Trạng thái → Địa chỉ public, rồi quay lại đây chép.`)}
      ${Value('Quyền YouTube (Data access)', 'https://www.googleapis.com/auth/youtube')}
      <div class="flex flex-wrap gap-2 pt-1">
        <a href="${siteZipUrl}" download class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800">
          <i data-lucide="download" class="w-3.5 h-3.5"></i>Tải bộ trang (site.zip)</a>
        ${(g.site_files || []).includes('app-icon-1024.png') ? html`<a href="${siteFileUrl('app-icon-1024.png')}" download
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800">
          <i data-lucide="image" class="w-3.5 h-3.5"></i>Icon 1024×1024</a>` : ''}
      </div>
      <p class="text-[11px] text-gray-500">Mã app / token chỉ dán vào <code>.env</code> trên máy — không dán vào chat, LINE hay ảnh chụp gửi người khác.</p>
    </div>`, { icon: 'clipboard-copy' });
}

export function Toc(md) {
  const items = headings(md);
  return Card('Mục lục', html`<nav class="space-y-0.5">${items.map((h) => html`
    <button data-action="toc" data-id="${h.id}" class="${cls('block w-full text-left text-xs hover:text-indigo-500 truncate', h.level === 3 ? 'pl-3 text-gray-500' : 'font-medium')}" title="${h.text}">${h.text}</button>`)}</nav>`,
  { icon: 'list' });
}

export function GuidePage(g) {
  if (!g) return html`<div class="p-4 lg:p-6">${Spinner()}</div>`;
  return html`
    <div class="p-4 lg:p-6 space-y-5">
      ${PageHeader('Hướng dẫn tạo app đăng bài', 'Làm 1 lần trên trình duyệt (khoảng 45 phút): YouTube · Facebook Page · TikTok. Xong thì Kết nối ở Trạng thái & cấu hình.')}
      <div class="grid gap-5 xl:grid-cols-[20rem_1fr] items-start">
        <aside class="space-y-5 xl:sticky xl:top-4">
          <div data-part="status">${SetupStatus(g)}</div>
          ${SetupValues(g)}
          ${Toc(g.markdown)}
        </aside>
        <article data-part="doc" class="min-w-0 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5 text-sm text-gray-700 dark:text-gray-300">
          ${g.markdown ? renderMarkdown(g.markdown, { link: guideLink }) : html`<p class="text-red-500">Không thấy docs/PUBLISH-SETUP.md</p>`}
        </article>
      </div>
    </div>`;
}

const PLATFORM_HEADING = { youtube: /^md-1-youtube/, facebook: /^md-2-facebook/, tiktok: /^md-3-tiktok/ };

export function mount(el, ctx) {
  let guide = null;
  const paint = () => setHTML(el, GuidePage(guide));
  async function load() {
    try { guide = await ctx.api.publishGuide(); paint(); } catch (e) { ctx.toast(e.message, { type: 'error' }); }
  }
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); ctx.toast('Đã chép.', { type: 'success', ms: 1500 }); }
    catch { ctx.toast('Trình duyệt không cho chép — chọn chữ rồi Ctrl+C.', { type: 'warn' }); }
  }
  paint();
  load();
  const offs = [
    on(el, 'click', '[data-action="copy-code"], [data-action="copy-value"]', (e, b) => copy(b.dataset.text)),
    on(el, 'click', '[data-action="toc"]', (e, b) => {
      const id = b.dataset.id;
      const target = PLATFORM_HEADING[id] ? [...el.querySelectorAll('[data-heading]')].find((h) => PLATFORM_HEADING[id].test(h.id))
        : el.querySelector(`#${CSS.escape(id)}`);
      target?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }),
    on(el, 'click', '[data-action="guide-reload"]', async () => {
      try { const g = await ctx.api.publishGuide(); guide = g; const box = el.querySelector('[data-part="status"]'); if (box) setHTML(box, SetupStatus(g)); }
      catch (e) { ctx.toast(e.message, { type: 'error' }); }
    }),
  ];
  return () => offs.forEach((off) => off());
}
