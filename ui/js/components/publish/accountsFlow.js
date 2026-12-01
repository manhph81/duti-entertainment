// Connect / disconnect the publish accounts from a page (Trạng thái → the studio's accounts; a channel page → that
// channel's own accounts, docs/CHANNEL-PLAN.md P3). The login opens in a new tab; the gateway receives the redirect,
// this polls GET /api/publish/accounts until the platform's state changes (5 min at most).
// mountAccounts(el, ctx, { box, channel }) → cleanup. box = the [data-part] element the AccountsCard is drawn in.

import { on, setHTML } from '../../util/dom.js';
import { confirmDialog } from '../ConfirmDialog.js';
import { AccountsCard } from './AccountsCard.js';

export function mountAccounts(el, ctx, { box, channel = '' }) {
  let accounts = null;
  let waiting = '';
  let timer = null;
  const target = () => el.querySelector(box);
  const paint = () => { const b = target(); if (b) setHTML(b, AccountsCard(accounts, { waiting, channel })); };

  async function load() {
    try { accounts = await ctx.api.publishAccounts(channel || undefined); paint(); } catch (e) { ctx.toast(e.message, { type: 'error' }); }
  }

  function waitFor(p, before) {
    clearTimeout(timer);
    const end = Date.now() + 5 * 60 * 1000;
    const tick = async () => {
      try {
        const now = await ctx.api.publishAccounts(channel || undefined);
        const a = now.platforms[p];
        const b = before.platforms[p];
        const changed = JSON.stringify(a.last) !== JSON.stringify(b.last) || a.connected !== b.connected
          || JSON.stringify(a.account) !== JSON.stringify(b.account);
        accounts = now;
        if (changed) {
          waiting = '';
          paint();
          if (a.last && !a.last.ok) ctx.toast(`${a.label}: ${a.last.message}`, { type: 'error', ms: 10000 });
          else ctx.toast(`✓ Đã kết nối ${a.label}${a.account?.name ? `: ${a.account.name}` : ''}`, { type: 'success' });
          return;
        }
      } catch { /* gateway busy: try again */ }
      if (Date.now() < end && el.isConnected) timer = setTimeout(tick, 2000);
      else { waiting = ''; paint(); }
    };
    timer = setTimeout(tick, 2000);
  }

  const inMe = (b) => target()?.contains(b);
  const offs = [
    on(el, 'click', '[data-action="acc-connect"]', async (e, b) => {
      if (!inMe(b)) return;
      const p = b.dataset.p;
      const page = p === 'facebook' && channel ? (target().querySelector('input[name="page_id"]')?.value || '').trim() : '';
      if (page && !/^\d{5,30}$/.test(page)) { ctx.toast('Page ID là dãy số (Facebook → Page → Giới thiệu → Page ID).', { type: 'warn' }); return; }
      const tab = window.open('about:blank', '_blank');               // opened on the click itself: no popup blocker
      try {
        const before = accounts || (await ctx.api.publishAccounts(channel || undefined));
        const { url } = await ctx.api.publishConnect(p, { channel: channel || null, page_id: page || null });
        if (tab) { tab.opener = null; tab.location.href = url; } else window.location.assign(url);
        waiting = p;
        paint();
        waitFor(p, before);
      } catch (err) { if (tab) tab.close(); ctx.toast(err.message, { type: 'error', ms: 10000 }); }
    }),
    on(el, 'click', '[data-action="acc-disconnect"]', async (e, b) => {
      if (!inMe(b)) return;
      const whose = channel ? ` của kênh ${channel}` : '';
      if (!(await confirmDialog({ title: `Ngắt ${b.dataset.label}${whose}?`, confirmLabel: 'Ngắt', danger: true,
        text: `Xoá token khỏi .env (và gỡ quyền ở nền tảng nếu được). Bài đã đăng vẫn giữ nguyên.${channel ? ' Video của kênh sẽ đăng bằng tài khoản chung của studio.' : ' Muốn đăng lại thì Kết nối lại.'}` }))) return;
      try {
        const r = await ctx.api.publishDisconnect(b.dataset.p, channel || undefined);
        ctx.toast(r.revoked ? 'Đã ngắt và gỡ quyền.' : 'Đã xoá token. Gỡ quyền app ở trang cài đặt của nền tảng nếu muốn (site/data-deletion.html).', { type: 'success', ms: 8000 });
        load();
      } catch (err) { ctx.toast(err.message, { type: 'error' }); }
    }),
  ];
  load();
  return { paint, load, cleanup: () => { clearTimeout(timer); offs.forEach((off) => off()); } };
}
