// Hàng đợi & lịch sử: active jobs in runner order (running → waiting → queued) + every job, and the runner's
// event log (filter by job). Refreshes every 5 s while something is active.

import { html, cls } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { Card, EventList, JobTable, PageHeader } from '../components/common.js';
import { Spinner } from '../components/EmptyState.js';
import { TaskTable } from '../components/TaskTray.js';

const ACTIVE_ORDER = ['running', 'review', 'pending', 'paused'];
const POLL_MS = 5000;

export function mount(el, ctx) {
  let jobs = null;
  let events = null;
  let tasks = null;
  let filter = ctx.query.job || '';
  let timer = null;

  function render() {
    const active = (jobs || []).filter((j) => ACTIVE_ORDER.includes(j.view))
      .sort((a, b) => ACTIVE_ORDER.indexOf(a.view) - ACTIVE_ORDER.indexOf(b.view) || a.created - b.created);
    setHTML(el, html`
      <div class="p-4 lg:p-6 space-y-5">
        ${PageHeader('Hàng đợi & lịch sử', 'Runner làm 1 job một lúc, theo thứ tự tạo. Job chờ duyệt đứng yên tới khi bạn duyệt.')}
        ${Card(`Đang xử lý${jobs ? ` · ${active.length}` : ''}`, jobs ? JobTable(active, { empty: 'Không có job nào đang chạy hay chờ.' }) : Spinner(), { icon: 'list-ordered' })}
        ${Card('Tác vụ nền', tasks ? TaskTable(tasks) : Spinner(), { icon: 'cog' })}
        ${Card(`Tất cả job${jobs ? ` · ${jobs.length}` : ''}`, jobs ? JobTable(jobs) : Spinner(), { icon: 'archive' })}
        ${Card('Nhật ký runner', html`
          <form data-action="filter-events" class="mb-3 flex items-center gap-2">
            <input name="job" value="${filter}" placeholder="Lọc theo số job, vd 0003" maxlength="4"
              class="w-48 px-3 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500">
            <button class="px-3 py-1.5 rounded-lg text-sm border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800">Lọc</button>
            ${filter ? html`<button type="button" data-action="clear-filter" class="${cls('text-xs text-indigo-500 hover:underline')}">bỏ lọc</button>` : ''}
          </form>
          ${events ? EventList(events, { empty: filter ? `Không có sự kiện cho #${filter}.` : 'Chưa có sự kiện.' }) : Spinner()}`, { icon: 'scroll' })}
      </div>`);
  }

  async function load() {
    try {
      const [list, ev, tk] = await Promise.all([ctx.api.jobs({ size: 200 }), ctx.api.events({ limit: 200, job: filter }),
        ctx.api.tasks({ limit: 20 }).catch(() => ({ items: [] }))]);
      jobs = list.items;
      events = ev;
      tasks = tk.items;
      const focused = document.activeElement?.name === 'job';
      if (!focused) render();
    } catch (e) {
      ctx.toast(e.message, { type: 'error' });
    }
    clearTimeout(timer);
    if ((jobs || []).some((j) => ACTIVE_ORDER.includes(j.view)) || (tasks || []).some((x) => ['queued', 'running'].includes(x.state))) {
      timer = setTimeout(load, POLL_MS);
    }
  }

  const offs = [
    on(el, 'submit', '[data-action="filter-events"]', (e, form) => {
      e.preventDefault();
      const v = new FormData(form).get('job').toString().trim().replace(/^#/, '');
      filter = /^\d{1,4}$/.test(v) ? v.padStart(4, '0') : '';
      events = null;
      render();
      load();
    }),
    on(el, 'click', '[data-action="clear-filter"]', () => { filter = ''; events = null; render(); load(); }),
  ];
  render();
  load();
  const unregister = ctx.registerRefresh(load);
  return () => { clearTimeout(timer); unregister(); offs.forEach((off) => off()); };
}
