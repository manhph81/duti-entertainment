// "Tác vụ" list: recent background tasks with state, job, duration and a button to open each live log.
// Used by the Topbar pill (modal) and the Hàng đợi page (inline).

import { html } from '../util/html.js';
import { timeAgo } from '../util/format.js';
import { TaskBadge } from './TaskLog.js';

export function TaskTable(items, { empty = 'Chưa có tác vụ nào.' } = {}) {
  if (!items.length) return html`<p class="text-sm text-gray-500">${empty}</p>`;
  return html`
    <div class="overflow-x-auto -mx-4">
      <table class="w-full text-sm">
        <thead class="text-xs text-gray-500"><tr class="text-left">
          <th class="px-4 py-2 font-medium">#</th><th class="py-2 font-medium">Tác vụ</th><th class="py-2 font-medium">Trạng thái</th>
          <th class="py-2 font-medium">Job</th><th class="py-2 font-medium">Thời gian</th><th class="px-4 py-2"></th>
        </tr></thead>
        <tbody>
          ${items.map((t) => {
            const dur = t.started ? Math.round((t.ended || Date.now() / 1000) - t.started) : null;
            return html`
              <tr class="border-t border-gray-100 dark:border-gray-800">
                <td class="px-4 py-2 font-mono text-xs text-gray-500">${t.id}</td>
                <td class="py-2 pr-3">${t.title}${t.gpu ? html` <span class="text-[10px] px-1 rounded bg-gray-200 dark:bg-gray-800 text-gray-500">GPU</span>` : ''}</td>
                <td class="py-2 pr-3">${TaskBadge(t.state)}</td>
                <td class="py-2 pr-3 text-xs">${t.job_id ? html`<a href="#/videos/${t.job_id}" class="text-indigo-500 hover:underline">#${t.job_id}</a>` : '—'}</td>
                <td class="py-2 pr-3 text-xs text-gray-500 whitespace-nowrap">${timeAgo(t.created)}${dur !== null ? ` · ${Math.floor(dur / 60)}:${String(dur % 60).padStart(2, '0')}` : ''}</td>
                <td class="px-4 py-2 text-right"><button data-task-open="${t.id}" class="text-xs text-indigo-600 dark:text-indigo-400 hover:underline">xem log</button></td>
              </tr>`;
          })}
        </tbody>
      </table>
    </div>`;
}
