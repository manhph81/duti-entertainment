// "Video của tôi": StatusTabs + Toolbar + VideoGrid + Pagination. Filter/page state lives in the URL
// (#/videos?view=done&q=ngủ&page=2&size=50) so it survives reloads and can be shared; #/videos/0003 opens a job.

import { html } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { VIEWS } from '../util/format.js';
import { fileUrl } from '../api.js';
import { setState } from '../store.js';
import { StatusTabs } from '../components/StatusTabs.js';
import { Toolbar } from '../components/Toolbar.js';
import { VideoGrid } from '../components/VideoGrid.js';
import { Pagination, PAGE_SIZES } from '../components/Pagination.js';
import { EmptyState, Spinner } from '../components/EmptyState.js';
import { openJobDrawer } from '../components/job/JobDrawer.js';
import { openPublishDialog } from '../components/publish/PublishDialog.js';
import { openVideoPlayer } from '../components/VideoPlayer.js';
import { confirmDialog } from '../components/ConfirmDialog.js';

const POLL_MS = 10000;                       // only while something on the page is still in progress
const FINISHED = new Set(['done', 'failed', 'cancelled']);

function readQuery(q) {
  const size = PAGE_SIZES.includes(Number(q.size)) ? Number(q.size) : 50;
  return { view: VIEWS[q.view] ? q.view : 'all', q: q.q || '', page: Math.max(1, Number(q.page) || 1), size,
    series: /^S\d{2,3}$/.test(q.series || '') ? q.series : '', channel: /^[a-z0-9][a-z0-9_-]{0,39}$/.test(q.channel || '') ? q.channel : '' };
}

function Layout() {
  return html`
    <div class="p-4 lg:p-6 space-y-5">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div data-part="tabs"></div>
        <div data-part="toolbar"></div>
      </div>
      <div data-part="series"></div>
      <div data-part="grid">${Spinner()}</div>
      <div data-part="pager"></div>
    </div>`;
}

export function mount(el, ctx) {
  const query = readQuery(ctx.query);
  const openId = ctx.params[0] || null;
  let data = null;
  let selecting = false;
  const selected = new Set();
  let peeked = false;
  let timer = null;
  let channels = [];                         // the "Kênh" filter (docs/CHANNEL-PLAN.md P1)

  setHTML(el, Layout());
  const part = (name) => el.querySelector(`[data-part="${name}"]`);
  // URL query for a new filter state ("all" and defaults are left out to keep the hash short)
  const urlOf = (s) => ({ view: s.view === 'all' ? '' : s.view, q: s.q, page: s.page > 1 ? s.page : '', size: s.size === 50 ? '' : s.size, series: s.series, channel: s.channel });
  const go = (patch) => ctx.navigate('/videos', urlOf({ ...query, page: 1, ...patch }));

  function render() {
    setHTML(part('tabs'), StatusTabs({ counts: data?.counts || {}, active: query.view }));
    setHTML(part('toolbar'), Toolbar({ q: query.q, selecting, selectedCount: selected.size, channels, channel: query.channel }));
    setHTML(part('series'), query.channel ? html`<div class="flex items-center gap-3 rounded-lg border border-sky-500/30 bg-sky-500/5 px-3 py-2 text-sm">
      <span>📺 Video của kênh <a href="#/channels/${query.channel}" class="text-indigo-500 hover:underline font-medium">${query.channel}</a></span>
      <a href="#/videos" class="ml-auto text-xs text-gray-500 hover:underline">✕ Bỏ lọc</a></div>` : query.series ? html`<div class="flex items-center gap-3 rounded-lg border border-fuchsia-500/30 bg-fuchsia-500/5 px-3 py-2 text-sm">
      <span>🎞 Đang xem các tập của series <a href="#/series/${query.series}" class="text-indigo-500 hover:underline font-medium">${query.series}</a> (theo thứ tự)</span>
      <a href="#/videos" class="ml-auto text-xs text-gray-500 hover:underline">✕ Bỏ lọc</a></div>` : '');
    if (!data) return;
    if (!data.items.length) {
      setHTML(part('grid'), query.q || query.view !== 'all' || query.series || query.channel
        ? EmptyState({ icon: 'search-x', title: 'Không có video nào khớp', text: query.q ? `Không tìm thấy “${query.q}” trong tab ${VIEWS[query.view].label}.` : `Tab ${VIEWS[query.view].label} đang trống.`, action: { href: '#/videos', label: 'Xem tất cả', icon: 'list' } })
        : EmptyState({ icon: 'clapperboard', title: 'Chưa có video nào', text: 'Tạo video đầu tiên, hoặc nhắn LINE: video <chủ đề>.', action: { href: '#/create', label: 'Tạo video', icon: 'wand-sparkles' } }));
      setHTML(part('pager'), '');
      return;
    }
    setHTML(part('grid'), VideoGrid(data.items, { selecting, selected }));
    setHTML(part('pager'), Pagination(data));
  }

  async function load() {
    try {
      data = await ctx.api.jobs(query);
      setState({ counts: data.counts });
      render();
      schedule();
      if (openId && !peeked) peek(openId);
    } catch (e) {
      setHTML(part('grid'), EmptyState({ icon: 'wifi-off', title: 'Không tải được danh sách video', text: e.message }));
    }
  }

  function schedule() {
    clearTimeout(timer);
    if (data?.items.some((j) => !FINISHED.has(j.view))) timer = setTimeout(load, POLL_MS);
  }

  const findJob = (id) => data?.items.find((j) => j.id === id);

  let drawer = null;
  function peek(id) {
    peeked = true;
    drawer = openJobDrawer({
      id, api: ctx.api, toast: ctx.toast, initialTab: ctx.query.tab, initialStep: ctx.query.step, initialEdit: ctx.query.edit === '1', onChanged: () => load(),
      // back to the list without re-mounting it (keeps scroll + selection)
      onClose: () => { drawer = null; history.replaceState(null, '', `#/videos${location.hash.includes('?') ? `?${location.hash.split('?')[1]}` : ''}`); },
    });
  }

  async function publish(id) {
    try {
      const d = await ctx.api.job(id);
      if (!d.captions) { ctx.toast('Job này chưa có caption (bước Caption).', { type: 'warn' }); return; }
      openPublishDialog({ id, api: ctx.api, toast: ctx.toast, captions: d.captions });
    } catch (e) {
      ctx.toast(e.message, { type: 'error' });
    }
  }

  async function removeJobs(ids) {
    if (!ids.length) return;
    const jobs = ids.map(findJob).filter(Boolean);
    const running = jobs.filter((j) => j.view === 'running');
    if (running.length) { ctx.toast(`#${running.map((j) => j.id).join(', #')} đang chạy — huỷ trước rồi xoá.`, { type: 'warn' }); return; }
    const ok = await confirmDialog({
      title: ids.length === 1 ? `Xoá job #${ids[0]}?` : `Xoá ${ids.length} job?`, danger: true, confirmLabel: 'Xoá',
      text: `${jobs.slice(0, 5).map((j) => `#${j.id} · ${j.topic}`).join('\n')}${jobs.length > 5 ? `\n… và ${jobs.length - 5} job khác` : ''}\n\nThư mục được chuyển vào projects/_trash/ (khôi phục được bằng tay).`,
    });
    if (!ok) return;
    let done = 0;
    for (const id of ids) {
      try { await ctx.api.deleteJob(id); done += 1; selected.delete(id); } catch (e) { ctx.toast(`#${id}: ${e.message}`, { type: 'error', ms: 8000 }); }
    }
    if (done) ctx.toast(`Đã xoá ${done} job (vào projects/_trash/).`, { type: 'success' });
    load();
  }

  function downloadSelected() {
    const jobs = [...selected].map(findJob).filter((j) => j?.has_final);
    if (!jobs.length) { ctx.toast('Các video đã chọn chưa có final.mp4.', { type: 'warn' }); return; }
    jobs.forEach((j, i) => setTimeout(() => {
      const a = document.createElement('a');
      a.href = fileUrl(j.id, 'final.mp4', j.files_v);
      a.download = `video-${j.id}.mp4`;
      a.click();
    }, i * 400));                                           // browsers drop rapid-fire downloads
    ctx.toast(`Đang tải ${jobs.length} video${jobs.length < selected.size ? ` (${selected.size - jobs.length} chưa có video, bỏ qua)` : ''}.`, { type: 'info' });
  }

  const offs = [];
  offs.push(on(el, 'click', '[data-action]', (e, t) => {
    const id = t.dataset.job;
    switch (t.dataset.action) {
      case 'tab': go({ view: t.dataset.tab }); break;
      case 'page': ctx.navigate('/videos', urlOf({ ...query, page: Number(t.dataset.page) })); break;
      case 'toggle-select': selecting = !selecting; selected.clear(); render(); break;
      case 'select': if (selected.has(id)) selected.delete(id); else selected.add(id); render(); break;
      case 'select-all': data?.items.forEach((j) => selected.add(j.id)); render(); break;
      case 'download-selected': downloadSelected(); break;
      case 'play': e.stopPropagation(); { const j = findJob(id); if (j) openVideoPlayer(j); } break;
      case 'open': ctx.navigate(`/videos/${id}`, urlOf(query)); break;
      case 'publish': publish(id); break;
      case 'delete': removeJobs([id]); break;
      case 'delete-selected': removeJobs([...selected]); break;
      default: break;
    }
  }));
  offs.push(on(el, 'submit', '[data-action="filter"]', (e, form) => { e.preventDefault(); go({ q: new FormData(form).get('q').toString().trim() }); }));
  offs.push(on(el, 'change', 'select[data-action="filter-channel"]', (e, sel) => go({ channel: sel.value })));
  ctx.api.channels().then((d) => { channels = (d.channels || []).filter((c) => !c.error); render(); }).catch(() => {});
  offs.push(on(el, 'change', '[data-action="size"]', (e, sel) => go({ size: Number(sel.value) })));

  const unregister = ctx.registerRefresh(() => { load(); drawer?.reload(); });   // ↻ and finished tasks
  load();
  return () => { clearTimeout(timer); unregister(); offs.forEach((off) => off()); drawer?.close({ silent: true }); };
}
