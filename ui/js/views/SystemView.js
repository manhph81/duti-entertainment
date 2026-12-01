// Trạng thái & cấu hình: live status (gateway, runner, creative mode, LINE, Ollama, GPU), config/studio.yaml
// (read-only; secrets stay in .env and are never shown) and maintenance buttons (tests, checks, Giải phóng VRAM).

import { html, cls } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { STAGES, quotaText } from '../util/format.js';
import { getState, subscribe } from '../store.js';
import { Card, KeyValue, PageHeader } from '../components/common.js';
import { Spinner } from '../components/EmptyState.js';
import { confirmDialog } from '../components/ConfirmDialog.js';
import { EquivalentCommand, TaskButton } from '../components/TaskButton.js';
import { VramButton } from '../components/VramButton.js';
import { EngineTable } from '../components/EngineBadge.js';
import { setCatalog } from '../components/EnginePicker.js';
import { CreativeEditor, readCreative } from '../components/EngineEditor.js';
import { AccountsCard } from '../components/publish/AccountsCard.js';
import { mountAccounts } from '../components/publish/accountsFlow.js';

const ok = (v, yes = 'OK', no = 'Tắt') => html`<span class="${cls('font-semibold', v ? 'text-emerald-500' : 'text-red-500')}">${v ? yes : no}</span>`;
const MODE = { claude: 'Claude CLI (claude -p)', local: 'Model local (~/local-ai-agent/chat.sh)', chat: 'Chat (chờ agent trong cửa sổ chat)' };

export function StatusCard(s, err) {
  if (err) return Card('Trạng thái', html`<p class="text-red-500">Mất kết nối gateway: ${err}</p>`, { icon: 'activity' });
  if (!s) return Card('Trạng thái', Spinner(), { icon: 'activity' });
  const r = s.runner;
  return Card('Trạng thái', KeyValue([
    ['Gateway', ok(true, 'Đang chạy')],
    ['Runner', r.busy ? html`Đang chạy <a href="#/videos/${r.job}" class="text-indigo-500 hover:underline">#${r.job}</a> · ${STAGES[r.stage] || r.stage}` : `Rảnh · ${r.active} job đang mở`],
    ['Bước sáng tạo', MODE[s.creative_mode] || s.creative_mode],
    ['Cổng duyệt', s.gates.join(', ')],
    ['LINE', ok(s.line_configured, 'Đã cấu hình', 'Chưa có key trong .env')],
    ['Quota hôm nay', `${quotaText(s.quota)} video${s.quota.limit == null ? ' · không giới hạn (STUDIO_MAX_VIDEOS_PER_DAY trống)' : ' (STUDIO_MAX_VIDEOS_PER_DAY)'}`],
    ['Ollama', s.ollama.up ? html`${ok(true, 'Đang chạy')}${s.ollama.loaded.length ? html` · đang nạp <code>${s.ollama.loaded.join(', ')}</code> ${VramButton({ label: 'Dỡ khỏi VRAM', small: true })}` : ' · chưa nạp model (VRAM trống)'}`
      : ok(false, '', 'Không chạy — chỉ cần khi tạo bằng model local (bật: cd ~/local-ai-agent && bash run.sh)')],
    ['GPU', s.gpu ? html`${s.gpu.name} · ${s.gpu.util_pct}% · ${s.gpu.mem_used_mb}/${s.gpu.mem_total_mb} MB
      <div class="mt-1 h-1.5 rounded-full bg-gray-200 dark:bg-gray-800 overflow-hidden"><div class="h-full bg-indigo-500" style="width:${Math.round((s.gpu.mem_used_mb / s.gpu.mem_total_mb) * 100)}%"></div></div>` : 'Không có GPU NVIDIA'],
  ]), { icon: 'activity' });
}

const SERVICE_LABELS = {
  catalog: 'Danh mục',
  notify: 'Thông báo / LINE',
  qa: 'Kiểm tra chất lượng',
  publish: 'Đăng bài',
  creative: 'Sáng tạo',
  beat: 'Tách beat',
  media: 'Media',
};

export function ServiceStatusCard(services, err) {
  if (err) return Card('Dịch vụ RPC', html`<p class="text-red-500">Không đọc được trạng thái service: ${err}</p>`, { icon: 'server' });
  if (!services) return Card('Dịch vụ RPC', Spinner(), { icon: 'server' });
  const entries = Object.entries(services);
  return Card('Dịch vụ RPC', entries.length ? html`
    <div class="space-y-2">
      ${entries.map(([name, service]) => {
        const state = service.state || 'unknown';
        const label = state === 'up' ? 'Đang chạy' : state === 'starting' ? 'Đang khởi động' : state === 'failed' ? 'Lỗi' : state;
        const color = state === 'up' ? 'text-emerald-500' : state === 'starting' ? 'text-amber-500' : 'text-red-500';
        return html`<div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <span class="font-medium">${SERVICE_LABELS[name] || name}</span>
          <span class="${color} font-semibold">${label}</span>
          ${service.pid ? html`<span class="text-xs text-gray-500">pid ${service.pid}</span>` : ''}
          ${service.port ? html`<span class="text-xs text-gray-500">127.0.0.1:${service.port}</span>` : ''}
          ${service.restarts ? html`<span class="text-xs text-amber-600">khởi động lại ${service.restarts} lần</span>` : ''}
        </div>`;
      })}
    </div>`
    : html`<p class="text-sm text-gray-500">Không có service RPC chạy riêng trong gateway này.</p>`, { icon: 'server' });
}

// studio work that this gateway does not own: left by a stopped gateway ("mồ côi") or started by hand in a terminal
export function OrphansCard(items) {
  if (!items || !items.length) return '';
  return Card(`Tiến trình ngoài gateway (${items.length})`, html`
    <div class="space-y-3">
      <p class="text-xs text-gray-500">Đang chạy nhưng gateway này không quản lý: vẫn giữ GPU và ghi vào thư mục job. Runner <b>không</b> chạy lại job đó
        cho tới khi tiến trình dừng (tránh 2 bản ACE-Step / render cùng lúc → hết VRAM).</p>
      ${items.map((o) => html`
        <div class="rounded-lg border ${o.kind === 'orphan' ? 'border-red-500/30 bg-red-500/5' : 'border-amber-500/30 bg-amber-500/5'} p-3 flex flex-wrap items-center gap-3">
          <div class="flex-1 min-w-[14rem] space-y-0.5">
            <div class="text-sm font-medium">${o.kind === 'orphan' ? '👻 Mồ côi' : '⌨️ Chạy tay ngoài gateway'} · ${o.what}
              ${o.job ? html`· <a href="#/videos/${o.job}" class="text-indigo-500 hover:underline">#${o.job}</a>` : ''}</div>
            <div class="text-xs text-gray-500">pid ${o.pid} · chạy ${o.etime}${o.gpu ? ' · dùng GPU' : ''}${(o.children || []).length ? ` · gồm: ${[...new Set(o.children)].join(', ')}` : ''}</div>
          </div>
          <button data-action="stop-orphan" data-pid="${o.pid}" data-what="${o.what}" data-job="${o.job || ''}"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border border-red-500/40 text-red-600 dark:text-red-300 hover:bg-red-500/10">
            <i data-lucide="square" class="w-4 h-4"></i>Dừng</button>
        </div>`)}
    </div>`, { icon: 'ghost' });
}

// VS Code → Ports gives the public address (changes when the forward is re-created): typed here, no restart
// LINE's side (GET webhook/endpoint): the URL LINE calls + the *Use webhook* switch (no API turns it on → console link)
function LineWebhookRows(t, lineConfigured, lw, consoleUrl) {
  if (!lineConfigured) return [];
  const open = html`<a href="${consoleUrl}" target="_blank" rel="noopener noreferrer" class="text-indigo-500 hover:underline">mở LINE Developers</a>`;
  if (!lw) return [['Webhook trên LINE', '…']];
  if (lw.error) return [['Webhook trên LINE', html`<span class="text-amber-600 dark:text-amber-300">Không hỏi được LINE (${lw.error})</span> · ${open}`]];
  return [
    ['Webhook trên LINE', lw.matches ? ok(true, 'Đúng địa chỉ public')
      : html`${ok(false, '', lw.endpoint ? 'Khác địa chỉ public' : 'Chưa đặt')}${lw.endpoint ? html` · <code class="break-all text-xs">${lw.endpoint}</code>` : ''}
        <div class="text-xs text-gray-500">Bấm Lưu bên dưới (để tick) — hoặc ${open} → Webhook URL → Edit → dán → Update.</div>`],
    ['Use webhook', lw.active ? ok(true, 'Bật')
      : html`${ok(false, '', 'Tắt — LINE không gửi tin về máy')}<div class="text-xs text-gray-500">${open} → Webhook settings → bật <b>Use webhook</b> (LINE không cho bật qua API).</div>`],
  ];
}

export function PublicState(t, lineConfigured, lw = null, consoleUrl = 'https://developers.line.biz/console/') {
  if (!t) return Spinner();
  const port = t.port || 8081;
  return KeyValue([
    ['Địa chỉ', t.url ? html`<code class="break-all">${t.url}</code>${t.source && t.source !== 'ui' ? html` <span class="text-xs text-gray-500">(từ .env ${t.source})</span>` : ''}`
      : html`<span class="text-amber-600 dark:text-amber-300">Chưa có — LINE chỉ gửi được, không nhận</span>`],
    ['Kết nối', !t.url ? '—' : t.up ? ok(true, 'Trả lời được qua internet') : ok(false, '', `Không trả lời — cổng ${port} chưa public ở VS Code, hoặc địa chỉ đã đổi`)],
    ['Webhook URL', t.webhook ? html`<code class="break-all">${t.webhook}</code>
      <button data-copy="${t.webhook}" class="ml-1 px-1.5 py-0.5 rounded text-[11px] border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800">Chép</button>` : '—'],
    ['LINE', ok(lineConfigured, 'Đã cấu hình', 'Chưa có key trong .env')],
    ...LineWebhookRows(t, lineConfigured, lw, consoleUrl),
  ]);
}

export function PublicUrlCard(t, lineConfigured, lw = null, consoleUrl = 'https://developers.line.biz/console/') {
  const port = t?.port || 8081;
  return Card('Địa chỉ public (VS Code → Ports)', html`
    <div class="space-y-4">
      <div data-part="public-state">${PublicState(t, lineConfigured, lw, consoleUrl)}</div>
      <form data-action="save-public" class="space-y-2">
        <div class="flex flex-wrap gap-2">
          <input name="url" type="text" autocomplete="off" spellcheck="false" value="${t?.source === 'ui' ? t.url : ''}"
            placeholder="https://xxxxxx-${port}.asse.devtunnels.ms"
            class="flex-1 min-w-[16rem] px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm font-mono">
          <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 text-white hover:bg-indigo-500">
            <i data-lucide="save" class="w-4 h-4"></i>Lưu</button>
        </div>
        <label class="flex items-center gap-2 text-sm"><input type="checkbox" name="line" ${lineConfigured ? 'checked' : 'disabled'}>
          Đặt luôn Webhook URL trên LINE và gọi thử (không phải dán tay ở LINE Developers)</label>
      </form>
      <ol class="text-xs text-gray-500 list-decimal pl-4 space-y-0.5">
        <li><b>WSL2:</b> dùng <b>cửa sổ VS Code thường trên Windows</b> (File → New Window, không kết nối WSL) — cửa sổ <code>WSL: Ubuntu</code> không có mục Port Visibility.</li>
        <li>VS Code → tab <b>Ports</b> → <b>Forward a Port</b> → gõ <code>127.0.0.1:${port}</code> (không chỉ <code>${port}</code>: “localhost” có thể đi IPv6 → lỗi 504; đăng nhập GitHub nếu được hỏi).</li>
        <li>Chuột phải dòng ${port} → <b>Port Visibility → Public</b> (LINE không đăng nhập GitHub được).</li>
        <li>Chuột phải → <b>Copy Local Address</b> / copy cột <i>Forwarded Address</i> → dán vào ô trên → Lưu. Đổi địa chỉ thì dán lại, không cần chạy lại studio.</li>
        <li class="text-red-600 dark:text-red-400">Chỉ public cổng <b>${port}</b> (chỉ có webhook LINE + file video). <b>Không</b> public cổng UI 8080.</li>
      </ol>
      <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-1.5">
        <div class="flex flex-wrap items-center justify-between gap-2"><b class="text-sm">Trên LINE Developers (làm 1 lần)</b>
          <a href="${consoleUrl}" target="_blank" rel="noopener noreferrer"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800">
            <i data-lucide="external-link" class="w-3.5 h-3.5"></i>Mở trang Messaging API</a></div>
        <ol class="text-xs text-gray-500 list-decimal pl-4 space-y-0.5">
          <li>Mục <b>Webhook settings</b> → bật <b>Use webhook</b> (dòng <i>Use webhook</i> ở trên phải là <i>Bật</i>).</li>
          <li><b>Webhook URL</b>: Lưu ở trên đã tự đặt. Muốn làm tay: <b>Edit</b> → dán Webhook URL (nút Chép) → <b>Update</b> → <b>Verify</b> = Success.</li>
          <li>Tuỳ chọn: bật <b>Error statistics aggregation</b> để xem lỗi webhook trong Console.</li>
          <li>Mục <b>Auto-reply messages</b> → Edit: <i>Chat</i>, <i>Greeting</i>, <i>Auto-response</i> = Off, <i>Webhooks</i> = On (không thì OA trả lời chồng lên bot).</li>
          <li>Địa chỉ public đổi về sau: chỉ cần Lưu lại ở trên — Use webhook vẫn giữ.</li>
        </ol>
      </div>
    </div>`, { icon: 'globe' });
}

export function ConfigCard(cfg) {
  if (!cfg) return Card('Cấu hình', Spinner(), { icon: 'file-cog' });
  return Card('config/studio.yaml (chỉ xem)', html`
    <div class="space-y-4">
      ${KeyValue(Object.entries(cfg.paths).map(([k, v]) => [k === 'data' ? 'Thư mục job' : k === 'music' ? 'Thư viện nhạc' : k === 'characters' ? 'Nhân vật' : 'Dự án', html`<code class="text-xs">${v}</code>`]))}
      ${Object.entries(cfg.config).map(([section, values]) => html`
        <details class="rounded-lg border border-gray-200 dark:border-gray-800" ${section === 'limits' ? 'open' : ''}>
          <summary class="cursor-pointer px-3 py-2 text-sm font-medium">${section}</summary>
          <pre class="px-3 pb-3 text-xs font-mono whitespace-pre-wrap break-words text-gray-600 dark:text-gray-400">${JSON.stringify(values, null, 2)}</pre>
        </details>`)}
      <p class="text-xs text-gray-500">Sửa trong <code>config/studio.yaml</code> rồi khởi động lại <code>./run.sh</code>. Key/bí mật nằm trong <code>.env</code>, UI không đọc ra.</p>
    </div>`, { icon: 'file-cog' });
}

export function EnginesCard(cat, eng, mode) {
  return Card('Engine & model cho bước sáng tạo', html`
    ${cat && eng ? CreativeEditor(cat, eng) : Spinner()}
    <details class="mt-4"><summary class="cursor-pointer text-xs text-gray-500">Bước nào dùng AI chat, bước nào chạy trên máy</summary>
      <div class="mt-2">${EngineTable(eng?.default?.engine || mode)}</div></details>`, { icon: 'route' });
}

export function mount(el, ctx) {
  let cfg = null;
  let cat = null;
  let eng = null;
  let acc = null;                                   // the publish accounts card (components/publish/accountsFlow.js)
  let serviceStatus = null;
  let serviceStatusError = null;
  function render() {
    const s = getState();
    setHTML(el, html`
      <div class="p-4 lg:p-6 space-y-5">
        ${PageHeader('Trạng thái & cấu hình', 'Tự làm mới mỗi 5 giây.')}
        <div class="grid gap-5 xl:grid-cols-2">
          <div data-part="status">${StatusCard(s.status, s.statusError)}</div>
          <div data-part="services">${ServiceStatusCard(serviceStatus, serviceStatusError)}</div>
          <div data-part="orphans" class="${(s.status?.orphans || []).length ? 'xl:col-span-2' : 'hidden'}">${OrphansCard(s.status?.orphans)}</div>
          <div data-part="public">${PublicUrlCard(s.status?.tunnel, s.status?.line_configured, s.status?.line_webhook, s.status?.line_console)}</div>
          ${Card('Kiểm tra & bảo trì', html`
            <div class="space-y-4">
              <div class="space-y-1">
                <div class="flex flex-wrap gap-2">
                  ${TaskButton({ kind: 'check', label: 'Chạy test', icon: 'flask-conical', style: 'primary', title: 'pytest + kiểm tra schema' })}
                  ${TaskButton({ kind: 'doctor', label: 'Kiểm tra môi trường', icon: 'stethoscope', title: 'nền tảng, ffmpeg, GPU, đường dẫn' })}
                  ${TaskButton({ kind: 'wsl_check', label: 'Kiểm tra máy (đầy đủ)', icon: 'clipboard-check',
                    confirm: 'Chạy wsl_check.sh: cài/kiểm tra ffmpeg, uv, font và render thử một video ngắn (vài phút, dùng GPU).' })}
                </div>
                <p class="text-xs text-gray-500">Kết quả hiện trong khung log; tác vụ chạy nền, đóng khung vẫn chạy tiếp (xem lại ở pill ⚙ trên cùng hoặc Hàng đợi & lịch sử).</p>
                ${EquivalentCommand('make check · make doctor · ./scripts/wsl_check.sh')}
              </div>
              <div class="space-y-1">
                <div class="flex flex-wrap items-center gap-2">${VramButton()}</div>
                <p class="text-xs text-gray-500">GPU 6 GB không đủ cho model local + ảnh / giọng / train cùng lúc: dỡ model Ollama trước các bước đó. Model tự nạp lại khi cần.</p>
                ${EquivalentCommand('ollama stop <model>')}
              </div>
            </div>`, { icon: 'terminal' })}
        </div>
        <div data-part="accounts">${AccountsCard(null)}</div>
        <div data-part="engines">${EnginesCard(cat, eng, s.status?.creative_mode)}</div>
        ${ConfigCard(cfg)}
      </div>`);
    acc?.paint();                                   // the whole page was redrawn: the accounts card keeps its state
  }
  render();
  let publicShown = !!getState().status;            // the form is drawn once with data (a poll must not wipe what is typed)
  async function pollServices() {
    try {
      serviceStatus = (await ctx.api.serviceStatus()).services;
      serviceStatusError = null;
    } catch (err) { serviceStatusError = err.message; }
    const box = el.querySelector('[data-part="services"]');
    if (box) setHTML(box, ServiceStatusCard(serviceStatus, serviceStatusError));
  }
  pollServices();
  const servicePoll = setInterval(pollServices, 5000);
  ctx.api.config().then((c) => { cfg = c; render(); }).catch((e) => ctx.toast(e.message, { type: 'error' }));
  const unsub = subscribe((s) => {
    const box = el.querySelector('[data-part="status"]');
    if (box) setHTML(box, StatusCard(s.status, s.statusError));
    const ob = el.querySelector('[data-part="orphans"]');
    if (ob) { ob.classList.toggle('hidden', !(s.status?.orphans || []).length); ob.classList.toggle('xl:col-span-2', !!(s.status?.orphans || []).length); setHTML(ob, OrphansCard(s.status?.orphans)); }
    const pb = el.querySelector(publicShown ? '[data-part="public-state"]' : '[data-part="public"]');
    if (pb && s.status) {
      const st = s.status;
      setHTML(pb, publicShown ? PublicState(st.tunnel, st.line_configured, st.line_webhook, st.line_console)
        : PublicUrlCard(st.tunnel, st.line_configured, st.line_webhook, st.line_console));
      publicShown = true;
    }
  });
  const paintEngines = () => { const box = el.querySelector('[data-part="engines"]'); if (box) setHTML(box, EnginesCard(cat, eng, getState().status?.creative_mode)); };
  async function loadEngines(refresh = false) {
    try { eng = await ctx.api.engines(refresh); cat = eng; setCatalog(eng); paintEngines(); }   // one answer = catalog + defaults
    catch (e) { ctx.toast(e.message, { type: 'error' }); }
  }
  loadEngines();
  acc = mountAccounts(el, ctx, { box: '[data-part="accounts"]' });
  const offs = [
    on(el, 'submit', '[data-action="save-creative"]', async (e, form) => {
      e.preventDefault();
      try {
        await ctx.api.setCreative(readCreative(form));
        ctx.toast('Đã lưu engine & model vào config/studio.yaml.', { type: 'success' });
        await loadEngines();
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
    }),
    on(el, 'click', '[data-action="refresh-engines"]', () => loadEngines(true)),
    on(el, 'submit', '[data-action="save-public"]', async (e, form) => {
      e.preventDefault();
      const btn = form.querySelector('button[type="submit"]');
      btn.disabled = true;
      try {
        const r = await ctx.api.setPublicUrl(form.url.value.trim(), !!form.line?.checked);
        const box = el.querySelector('[data-part="public-state"]');
        if (box) setHTML(box, PublicState(r, getState().status?.line_configured, r.line_webhook, getState().status?.line_console));
        if (!r.url) ctx.toast('Đã xoá địa chỉ public.', { type: 'success' });
        else if (r.line && !r.line.ok) ctx.toast(r.line.error, { type: 'error', ms: 12000 });
        else if (r.line && r.line_webhook && !r.line_webhook.active) ctx.toast('Đã đặt Webhook URL, nhưng Use webhook trên LINE đang TẮT → mở LINE Developers và bật lên.', { type: 'warn', ms: 12000 });
        else ctx.toast(r.line ? 'Đã lưu và đặt Webhook URL trên LINE — LINE gọi thử thành công.'
          : `Đã lưu${r.up ? '' : ' (chưa trả lời được qua internet — kiểm tra cổng đã Public chưa)'}.`, { type: r.up || r.line ? 'success' : 'warn', ms: 8000 });
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
      btn.disabled = false;
    }),
    on(el, 'click', '[data-action="stop-orphan"]', async (e, b) => {
      const { pid, what, job } = b.dataset;
      if (!(await confirmDialog({ title: `Dừng ${what}?`, confirmLabel: 'Dừng', danger: true,
        text: `pid ${pid}${job ? ` · job #${job}` : ''}: phần đang làm dở (vd nhạc ACE-Step chưa ghi ra file) sẽ mất. `
          + 'Sau đó bấm Chạy tiếp ở trang video để runner làm lại bước đó.' }))) return;
      b.disabled = true;
      try {
        const r = await ctx.api.stopOrphan(pid);
        ctx.toast(r.reply, { type: 'success', ms: 8000 });
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); b.disabled = false; }
    }),
  ];
  return () => { clearInterval(servicePoll); unsub(); acc.cleanup(); offs.forEach((off) => off()); };
}
