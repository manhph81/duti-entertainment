// Boot: theme, shell (Sidebar + Topbar), router → views, status polling, global shortcuts.

import { api, ensureSession } from './api.js';
import { NAV } from './routes.js';
import { navigate, startRouter } from './router.js';
import { getState, saveTheme, setState, subscribe } from './store.js';
import { on, setHTML } from './util/dom.js';
import { Sidebar } from './components/Sidebar.js';
import { Topbar, TopbarStatus } from './components/Topbar.js';
import { showToast } from './components/Toast.js';
import { openModal } from './components/Modal.js';
import { confirmDialog } from './components/ConfirmDialog.js';
import { openTaskLog, runTask } from './components/TaskLog.js';
import { TaskTable } from './components/TaskTray.js';
import { vramMessage } from './components/VramButton.js';
import { syncFallbacks, syncPicker } from './components/EnginePicker.js';
import { html } from './util/html.js';

const STATUS_EVERY_MS = 5000;
const COUNTS_EVERY_MS = 15000;

const el = {
  sidebar: document.getElementById('sidebar'),
  topbar: document.getElementById('topbar'),
  view: document.getElementById('view'),
};
let current = null;           // {route, params, query}
let collapsed = false;
const refreshers = new Set(); // views register a refresh() for the ↻ button

function applyTheme(theme) {
  document.documentElement.classList.toggle('dark', theme === 'dark');
}

function renderSidebar() {
  const s = getState();
  setHTML(el.sidebar, Sidebar({ nav: NAV, active: current?.route?.id, counts: s.counts, status: s.status, statusError: s.statusError, collapsed }));
}

function renderTopbar() {
  const s = getState();
  setHTML(el.topbar, Topbar({ ...current, status: s.status, statusError: s.statusError, theme: s.theme, uiLoaded }));
}

function renderTopbarStatus() {
  const box = document.getElementById('topbar-status');
  const s = getState();
  if (box) setHTML(box, TopbarStatus({ status: s.status, statusError: s.statusError, uiLoaded }));
}

// ui_version of the UI files when this page loaded (first status): newer later → "Giao diện mới — tải lại trang"
let uiLoaded = null;

async function pollStatus() {
  try {
    const status = await api.status();
    if (uiLoaded === null) uiLoaded = status.ui_version || 0;
    setState({ status, statusError: null });
  } catch (e) {
    setState({ statusError: e.message || 'Không kết nối được gateway' });
  }
}

async function pollCounts() {
  try {
    setState({ counts: (await api.jobs({ size: 1 })).counts });
  } catch { /* status poll already reports the outage */ }
}

export function registerRefresh(fn) {
  refreshers.add(fn);
  return () => refreshers.delete(fn);
}

function wireShell() {
  on(el.sidebar, 'click', '[data-action="toggle-sidebar"]', () => { collapsed = !collapsed; renderSidebar(); });
  on(el.topbar, 'click', '[data-action="toggle-theme"]', () => {
    const theme = getState().theme === 'dark' ? 'light' : 'dark';
    saveTheme(theme);
    setState({ theme });
    applyTheme(theme);
    renderTopbar();
  });
  on(el.topbar, 'click', '[data-action="refresh"]', () => {
    pollStatus();
    pollCounts();
    refreshers.forEach((fn) => fn());
  });
  on(el.topbar, 'submit', '[data-action="search"]', (e, form) => {
    e.preventDefault();
    const q = new FormData(form).get('q').toString().trim();
    const id = q.replace(/^#/, '');
    if (/^\d{1,4}$/.test(id)) navigate(`/videos/${id.padStart(4, '0')}`);   // "3" or "#0003" → job 0003
    else navigate('/videos', { q });
  });
  // background tasks anywhere: <button data-task-kind="render" data-task-params='{"job":"0003"}' [data-task-confirm="…"]>
  const refreshAll = () => { pollStatus(); refreshers.forEach((fn) => fn()); };
  on(document.body, 'click', '[data-task-kind]', async (e, btn) => {
    e.preventDefault();
    let params = {};
    try { params = JSON.parse(btn.dataset.taskParams || '{}'); } catch { /* keep {} */ }
    if (btn.dataset.taskConfirm && !(await confirmDialog({ title: btn.textContent.trim(), text: btn.dataset.taskConfirm, confirmLabel: 'Chạy' }))) return;
    btn.disabled = true;
    const t = await runTask(btn.dataset.taskKind, params, { api, toast: showToast, onDone: refreshAll });
    btn.disabled = false;
    if (t) pollStatus();
  });
  // forms that start a task: <form data-task-form="assets"> — fields → params (repeated names joined by ",")
  on(document.body, 'submit', 'form[data-task-form]', async (e, form) => {
    e.preventDefault();
    const params = {};
    for (const [k, v] of new FormData(form).entries()) {
      const val = String(v).trim();
      if (val === '') continue;
      params[k] = params[k] ? `${params[k]},${val}` : val;
    }
    const need = form.dataset.taskRequire;
    if (need && !params[need]) { showToast(form.dataset.taskRequireMsg || `Chưa chọn ${need}.`, { type: 'warn' }); return; }
    if (form.dataset.taskConfirm && !(await confirmDialog({ title: 'Chạy tác vụ?', text: form.dataset.taskConfirm, confirmLabel: 'Chạy' }))) return;
    const btn = form.querySelector('[type="submit"]');
    if (btn) btn.disabled = true;
    await runTask(form.dataset.taskForm, params, { api, toast: showToast, onDone: refreshAll });
    if (btn) btn.disabled = false;
    pollStatus();
  });
  on(document.body, 'click', '[data-task-open]', (e, btn) => openTaskLog(Number(btn.dataset.taskOpen), { api, toast: showToast, onDone: refreshAll }));
  on(el.topbar, 'click', '[data-action="open-tasks"]', async () => {
    try {
      const r = await api.tasks({ limit: 30 });
      openModal({ title: 'Tác vụ nền', size: 'lg', body: html`<div class="px-4">${TaskTable(r.items)}</div>` });
    } catch (err) { showToast(err.message, { type: 'error' }); }
  });
  // engine/model pickers anywhere (components/EnginePicker.js)
  on(document.body, 'change', '[data-engine-picker] select', (e, sel) => {
    syncPicker(sel.closest('[data-engine-picker]'), sel);
    if (sel.dataset.ep === 'engine') syncFallbacks(sel.closest('[data-fallback-scope]') || sel.closest('form'));   // Agent chat / Claude: no model dự phòng
  });
  // "Giải phóng VRAM" anywhere: <button data-action="free-vram">
  on(document.body, 'click', '[data-action="reload-ui"]', () => window.location.reload());
  on(document.body, 'click', '[data-action="free-vram"]', async (e, btn) => {
    btn.disabled = true;
    try {
      const r = await api.freeVram();
      showToast(vramMessage(r), { type: r.freed?.length ? 'success' : 'info', ms: 6000 });
      pollStatus();
    } catch (err) { showToast(err.message, { type: 'error', ms: 8000 }); }
    btn.disabled = false;
  });
  // copy buttons anywhere (CommandBlock): <button data-copy="text">
  on(document.body, 'click', '[data-copy]', async (e, btn) => {
    try {
      await navigator.clipboard.writeText(btn.dataset.copy);
      showToast('Đã sao chép.', { type: 'success', ms: 2000 });
    } catch {
      showToast('Trình duyệt chặn clipboard — chọn và sao chép bằng tay.', { type: 'warn' });
    }
  });
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      document.getElementById('quick-search')?.focus();
    }
  });
  subscribe(() => { renderSidebar(); renderTopbarStatus(); });
}

async function boot() {
  try { sessionStorage.removeItem('studio_boot_retry'); } catch { /* every module loaded: index.html's retry count starts again */ }
  applyTheme(getState().theme);
  wireShell();
  try {
    await ensureSession();
  } catch (e) {
    showToast(e.message, { type: 'error', ms: 0 });
  }
  startRouter(async (ctx, mod) => {
    current = ctx;
    renderSidebar();
    renderTopbar();
    el.view.scrollTop = 0;
    return mod.mount(el.view, { ...ctx, navigate, api, toast: showToast, registerRefresh });
  });
  pollStatus();
  pollCounts();
  setInterval(pollStatus, STATUS_EVERY_MS);
  setInterval(pollCounts, COUNTS_EVERY_MS);
}

boot();
