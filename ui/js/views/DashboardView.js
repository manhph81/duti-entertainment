// Bảng điều khiển: stat cards (today, running, waiting for you, done, errors, GPU) + jobs waiting for you +
// recent jobs + recent events. Status comes from the store (polled by app.js), jobs/events every 10 s.

import { html } from '../util/html.js';
import { setHTML } from '../util/dom.js';
import { STAGES, quotaText } from '../util/format.js';
import { getState, subscribe } from '../store.js';
import { Card, EventList, JobTable, PageHeader, StatCard } from '../components/common.js';
import { Spinner } from '../components/EmptyState.js';

const REFRESH_MS = 10000;

export function Stats(status, counts) {
  const c = counts || {};
  const r = status?.runner;
  const gpu = status?.gpu;
  return html`
    <div class="grid gap-3 grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
      ${StatCard({ icon: 'calendar-check', label: 'Hôm nay', value: status ? quotaText(status.quota) : '…', hint: status?.quota?.limit == null ? 'video chạy hôm nay (gồm job chờ chạy) · không giới hạn' : 'video chạy hôm nay (gồm job chờ chạy) / giới hạn', tone: 'indigo', href: '#/create' })}
      ${StatCard({ icon: 'loader-circle', label: 'Đang chạy', value: c.running ?? '…', hint: r?.busy ? `#${r.job} · ${STAGES[r.stage] || r.stage || ''}` : 'Runner rảnh', tone: 'sky', href: '#/videos?view=running' })}
      ${StatCard({ icon: 'hand', label: 'Chờ bạn duyệt', value: c.review ?? '…', hint: 'chọn góc, duyệt ảnh…', tone: 'amber', href: '#/videos?view=review' })}
      ${StatCard({ icon: 'circle-check', label: 'Hoàn tất', value: c.done ?? '…', hint: `trên ${c.all ?? '…'} video`, tone: 'emerald', href: '#/videos?view=done' })}
      ${StatCard({ icon: 'circle-x', label: 'Lỗi · tạm dừng', value: c.failed === undefined ? '…' : (c.failed || 0) + (c.paused || 0), hint: 'cần chạy tiếp', tone: 'red', href: '#/videos?view=failed' })}
      ${StatCard({ icon: 'cpu', label: 'GPU', value: gpu ? `${gpu.util_pct}%` : '—', hint: gpu ? `${gpu.mem_used_mb}/${gpu.mem_total_mb} MB · ${gpu.name}` : 'không có NVIDIA', tone: 'gray', href: '#/system' })}
    </div>`;
}

export function mount(el, ctx) {
  let review = null;
  let recent = null;
  let events = null;
  let timer = null;

  function render() {
    const s = getState();
    setHTML(el, html`
      <div class="p-4 lg:p-6 space-y-5">
        ${PageHeader('Bảng điều khiển', 'Toàn cảnh studio: video hôm nay, việc đang chờ bạn và runner.')}
        <div data-part="stats">${Stats(s.status, s.counts)}</div>
        <div class="grid gap-5 xl:grid-cols-2">
          ${Card('Chờ bạn duyệt', review ? JobTable(review, { empty: 'Không có gì chờ duyệt 🎉' }) : Spinner(), { icon: 'hand', right: html`<a href="#/videos?view=review" class="text-xs text-indigo-500 hover:underline">xem tất cả</a>` })}
          ${Card('Video gần đây', recent ? JobTable(recent, { empty: 'Chưa có video — bấm Tạo video.' }) : Spinner(), { icon: 'clapperboard', right: html`<a href="#/videos" class="text-xs text-indigo-500 hover:underline">Video của tôi</a>` })}
        </div>
        ${Card('Sự kiện gần đây', events ? EventList(events) : Spinner(), { icon: 'scroll', right: html`<a href="#/queue" class="text-xs text-indigo-500 hover:underline">Hàng đợi & lịch sử</a>` })}
      </div>`);
  }

  async function load() {
    try {
      const [rv, all, ev] = await Promise.all([ctx.api.jobs({ view: 'review', size: 8 }), ctx.api.jobs({ size: 8 }), ctx.api.events({ limit: 15 })]);
      review = rv.items;
      recent = all.items;
      events = ev;
      render();
    } catch (e) {
      ctx.toast(e.message, { type: 'error' });
    }
    clearTimeout(timer);
    timer = setTimeout(load, REFRESH_MS);
  }

  render();
  load();
  const unsub = subscribe((s) => { const box = el.querySelector('[data-part="stats"]'); if (box) setHTML(box, Stats(s.status, s.counts)); });
  const unregister = ctx.registerRefresh(load);
  return () => { clearTimeout(timer); unsub(); unregister(); };
}
