// Live log of one background task (modal): state badge, auto-scrolling output, Huỷ. Polls /api/tasks/<id>
// once a second while it runs; calls onDone(task) once when it finishes — also after the window is closed (checks every 3 s).

import { html, cls } from '../util/html.js';
import { setHTML } from '../util/dom.js';
import { openModal } from './Modal.js';

export const TASK_STATE = {
  queued: ['Đang chờ', 'bg-sky-500/15 text-sky-500 border-sky-500/30'],
  running: ['Đang chạy', 'bg-indigo-500/15 text-indigo-500 border-indigo-500/30'],
  done: ['Xong', 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30'],
  failed: ['Lỗi', 'bg-red-500/15 text-red-500 border-red-500/30'],
  cancelled: ['Đã huỷ', 'bg-gray-500/15 text-gray-400 border-gray-500/30'],
  interrupted: ['Bị ngắt', 'bg-amber-500/15 text-amber-500 border-amber-500/30'],
};
const FINISHED = new Set(['done', 'failed', 'cancelled', 'interrupted']);
const ANSI = /\x1b\[[0-9;?]*[A-Za-z]/g;   // eslint-disable-line no-control-regex

// Terminal output → readable text: drop colour codes, keep only the last frame of "\r" progress bars.
export function cleanLog(text) {
  return text.replace(ANSI, '').split('\n').map((line) => line.split('\r').filter(Boolean).pop() ?? '').join('\n');
}

export function TaskBadge(state) {
  const [label, tone] = TASK_STATE[state] || [state, TASK_STATE.cancelled[1]];
  return html`<span class="${cls('inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[11px] font-semibold', tone)}">
    ${state === 'running' ? html`<i data-lucide="loader-circle" class="w-3 h-3 animate-spin"></i>` : ''}${label}</span>`;
}

// a queued task: what it waits for — the GPU's holder named by the gateway (t.waiting), else just its turn
export function QueuedNote(t) {
  if (!t.gpu) return html`<span>đang chờ tới lượt…</span>`;
  const w = t.waiting;
  if (!w) return html`<span>chờ GPU rảnh…</span>`;
  return html`<span class="text-amber-600 dark:text-amber-400">chờ GPU: ${w.text}${w.job
    ? html` · <a href="#/videos/${w.job}" class="text-indigo-500 hover:underline">mở job #${w.job}</a>` : ''}</span>`;
}

function Head(t) {
  const dur = t.started ? Math.round(((t.ended || Date.now() / 1000) - t.started)) : 0;
  return html`
    <div class="flex flex-wrap items-center gap-2 text-xs text-gray-500">
      ${TaskBadge(t.state)}<span class="font-mono">#${t.id}</span>
      ${t.job_id ? html`<a href="#/videos/${t.job_id}" class="text-indigo-500 hover:underline">job #${t.job_id}</a>` : ''}
      ${t.gpu ? html`<span class="px-1.5 py-0.5 rounded bg-gray-200 dark:bg-gray-800">GPU</span>` : ''}
      ${dur ? html`<span>${Math.floor(dur / 60)}:${String(dur % 60).padStart(2, '0')}</span>` : ''}
      ${t.state === 'queued' ? QueuedNote(t) : ''}
      ${t.rc !== null && t.rc !== undefined ? html`<span>exit ${t.rc}</span>` : ''}
      ${t.note ? html`<span>· ${t.note}</span>` : ''}
    </div>
    ${FINISHED.has(t.state) ? Outcome(t, dur) : ''}`;
}

// What happened, in words, once it is over: nothing is left to cancel, closing the window changes nothing.
export function Outcome(t, dur = 0) {
  const took = dur ? ` sau ${dur < 60 ? `${dur}s` : `${Math.floor(dur / 60)} phút ${dur % 60}s`}` : '';
  const [tone, text] = {
    done: ['border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300', `✔ Đã xong${took} (exit 0) — không còn gì chạy, đóng cửa sổ thoải mái.`],
    failed: ['border-red-500/40 bg-red-500/10 text-red-600 dark:text-red-300', `✘ Lỗi${took} (exit ${t.rc}) — xem dòng cuối của log bên dưới.`],
    cancelled: ['border-gray-500/40 bg-gray-500/10 text-gray-600 dark:text-gray-300', '■ Đã huỷ — tiến trình đã dừng.'],
    interrupted: ['border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-300', '■ Bị ngắt (gateway tắt / khởi động lại) — bấm lại nút để chạy lại.'],
  }[t.state];
  return html`<div class="${cls('mt-2 rounded-lg border px-3 py-2 text-xs font-medium', tone)}">${text}</div>`;
}

const WATCH_MS = 3000;                                    // closed window: check the task every 3 s

export function openTaskLog(taskId, { api, toast, onDone } = {}) {
  let raw = '';
  let since = 0;
  let timer = null;
  let doneCalled = false;
  let task = null;
  const modal = openModal({
    title: 'Tác vụ',
    size: 'lg',
    body: html`
      <div class="space-y-3">
        <div data-part="head"></div>
        <pre data-part="log" class="h-[55vh] overflow-auto p-3 rounded-lg bg-gray-950 text-gray-200 text-xs font-mono whitespace-pre-wrap break-words">Đang tải…</pre>
      </div>`,
    actions: [
      { label: 'Huỷ tác vụ', kind: 'danger', onClick: async () => {
        try { task = await api.cancelTask(taskId); toast?.('Đã huỷ tác vụ.', { type: 'info' }); poll(); } catch (e) { toast?.(e.message, { type: 'error' }); }
      } },
      { label: 'Đóng cửa sổ (tác vụ vẫn chạy nền)', kind: 'ghost', onClick: (close) => close() },
    ],
    onClose: () => { clearTimeout(timer); if (!doneCalled) watch(); },   // closed while running: keep watching quietly
  });
  const part = (n) => modal.el.querySelector(`[data-part="${n}"]`);

  // once, when the task ends — also after the window was closed (the job drawer / lists reload: new pictures,
  // contact sheet, video show without F5)
  function finish(t) {
    if (doneCalled) return;
    doneCalled = true;
    if (t.state === 'done') toast?.(`✔ ${t.title} — xong`, { type: 'success' });
    else if (t.state === 'failed') toast?.(`✘ ${t.title} — lỗi (exit ${t.rc}), xem log`, { type: 'error', ms: 8000 });
    onDone?.(t);
  }
  async function watch() {
    try {
      const r = await api.task(taskId, since);
      since = r.next;
      if (FINISHED.has(r.task.state)) { finish(r.task); return; }
    } catch { /* gateway restarting: try again */ }
    timer = setTimeout(watch, WATCH_MS);
  }

  async function poll() {
    clearTimeout(timer);
    try {
      const r = await api.task(taskId, since);
      task = r.task;
      raw += r.log;
      since = r.next;
      if (!modal.el.isConnected) return;
      modal.el.querySelector('h3').textContent = task.title;
      setHTML(part('head'), Head(task));
      const pre = part('log');
      const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 40;
      pre.textContent = cleanLog(raw) || '(chưa có output)';
      if (atBottom) pre.scrollTop = pre.scrollHeight;
      const over = FINISHED.has(task.state);
      const cancelBtn = modal.el.querySelector('[data-act="0"]');
      if (cancelBtn) cancelBtn.hidden = over;                     // finished: nothing to cancel → no dead button
      const closeBtn = modal.el.querySelector('[data-act="1"]');
      if (closeBtn) closeBtn.textContent = over ? 'Đóng' : 'Đóng cửa sổ (tác vụ vẫn chạy nền)';
      if (FINISHED.has(task.state)) {
        finish(task);
        return;
      }
    } catch (e) {
      if (!modal.el.isConnected) return;
      part('log').textContent = `Không đọc được tác vụ: ${e.message}`;
    }
    timer = setTimeout(poll, 1000);
  }
  poll();
  return modal;
}

// Start a task and show its log. Returns the task (or null when the server refused it).
export async function runTask(kind, params, { api, toast, onDone } = {}) {
  try {
    const t = await api.startTask(kind, params);
    openTaskLog(t.id, { api, toast, onDone });
    return t;
  } catch (e) {
    toast?.(e.message, { type: 'error', ms: 8000 });
    return null;
  }
}
