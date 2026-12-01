// The scoring moment of a karaoke take (docs/KARAOKE-PLAN.md): a modal opens as soon as you stop singing, shows the
// scoring steps while the task beat_score runs, then the score counting up to its value out of 100, the three parts
// as bars, and the comment. Polls GET /api/tasks/<id> and the song's takes; a failure shows the reason + the log.

import { html } from '../../util/html.js';
import { setHTML } from '../../util/dom.js';
import { beat } from '../../api.js';
import { openModal } from '../Modal.js';

const POLL_MS = 1500;
const COUNT_MS = 1600;
const STEPS = ['🎧 Đang nghe lại giọng bạn…', '🎼 So cao độ với giọng ca sĩ…', '🥁 So nhịp từng câu…', '🧮 Tính điểm…'];

export function grade(total) {
  if (total >= 90) return { label: 'Xuất sắc! 🎉', color: '#10b981' };
  if (total >= 80) return { label: 'Rất hay 👏', color: '#22c55e' };
  if (total >= 65) return { label: 'Khá tốt 🙂', color: '#f59e0b' };
  if (total >= 50) return { label: 'Cố lên nhé 💪', color: '#f97316' };
  return { label: 'Luyện thêm nhé 🎤', color: '#ef4444' };
}

// value shown while counting up: ease-out, ends exactly on `to`
export function countAt(to, elapsed, ms = COUNT_MS) {
  const x = Math.min(1, Math.max(0, elapsed / ms));
  return Math.round(to * (1 - (1 - x) ** 3));
}

export function Waiting(singer, n, step = 0) {
  return html`
    <div class="py-6 text-center space-y-4" data-part="score-wait">
      <div class="text-sm text-gray-500">🎤 <b class="text-gray-800 dark:text-gray-100">${singer}</b> · lần #${n}</div>
      <div class="mx-auto w-20 h-20 rounded-full border-4 border-indigo-500/30 border-t-indigo-500 animate-spin"></div>
      <div class="text-sm text-gray-600 dark:text-gray-300" data-part="score-step">${STEPS[step % STEPS.length]}</div>
      <p class="text-[11px] text-gray-500">Khoảng 20 giây – 1 phút. Đóng cửa sổ này cũng được: điểm vẫn được chấm và hiện trong danh sách.</p>
    </div>`;
}

function Bar(label, v) {
  return html`<div class="space-y-0.5">
    <div class="flex justify-between text-xs"><span class="text-gray-500">${label}</span><b>${v === null || v === undefined ? '—' : v}</b></div>
    <div class="h-2 rounded bg-gray-200 dark:bg-gray-800 overflow-hidden"><div data-bar="${v ?? 0}" class="h-full bg-indigo-500 transition-[width] duration-1000 ease-out" style="width:0%"></div></div></div>`;
}

export function ScoreView(t) {
  const s = t.score || {};
  const g = grade(s.total || 0);
  return html`
    <div class="py-2 text-center space-y-4" data-part="score-done">
      <div class="text-sm text-gray-500">🎤 <b class="text-gray-800 dark:text-gray-100">${t.singer || 'Khách'}</b> · lần #${t.n}</div>
      <div class="leading-none"><span data-part="score-num" data-to="${s.total || 0}" class="text-7xl font-black tabular-nums" style="color:${g.color}">0</span>
        <span class="text-2xl font-semibold text-gray-400">/100</span></div>
      <div class="text-lg font-semibold" style="color:${g.color}">${g.label}</div>
      <div class="max-w-sm mx-auto text-left space-y-2">
        ${Bar('Cao độ', s.pitched === false ? null : s.pitch)}${Bar('Nhịp', s.rhythm)}${Bar('Đủ bài', s.completeness)}
      </div>
      <p class="text-sm text-gray-600 dark:text-gray-300">${s.comment || ''}</p>
    </div>`;
}

export function Failed(taskId, why = '') {
  return html`<div class="py-6 text-center space-y-3">
    <div class="text-4xl">😕</div><p class="text-sm">Chấm điểm lỗi${why ? `: ${why}` : ''}.</p>
    ${taskId ? html`<button data-task-open="${taskId}" class="px-3 py-1.5 rounded-lg text-sm border border-gray-300 dark:border-gray-700">Xem nhật ký</button>` : ''}</div>`;
}

export function openScoreModal({ ctx, id, n, taskId, singer = 'Khách', onDone = () => {}, onAgain = null }) {
  let alive = true;
  let step = 0;
  let raf = 0;
  const m = openModal({
    title: 'Chấm điểm',
    size: 'md',
    body: html`<div data-part="score-body">${Waiting(singer, n)}</div>`,
    actions: [
      ...(onAgain ? [{ label: 'Hát lại', kind: 'ghost', onClick: (close) => { close(); onAgain(); } }] : []),
      { label: 'Đóng', kind: 'primary', onClick: (close) => close() },
    ],
    onClose: () => { alive = false; clearInterval(poll); clearInterval(steps); cancelAnimationFrame(raf); },
  });
  const body = () => m.el.querySelector('[data-part="score-body"]');
  const steps = setInterval(() => {
    step += 1;
    const el = m.el.querySelector('[data-part="score-step"]');
    if (el) el.textContent = STEPS[step % STEPS.length];
  }, 2200);

  function reveal(t) {
    setHTML(body(), ScoreView(t));
    const num = m.el.querySelector('[data-part="score-num"]');
    const to = Number(num?.dataset.to || 0);
    const t0 = performance.now();
    const tick = (now) => {
      if (!alive || !num) return;
      num.textContent = String(countAt(to, now - t0));
      if (now - t0 < COUNT_MS) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    requestAnimationFrame(() => m.el.querySelectorAll('[data-bar]').forEach((b) => { b.style.width = `${Number(b.dataset.bar) || 0}%`; }));
  }

  const poll = setInterval(async () => {
    try {
      const task = taskId ? (await ctx.api.task(taskId)).task : { state: 'done' };
      if (['queued', 'running'].includes(task.state)) return;
      clearInterval(poll);
      clearInterval(steps);
      onDone();
      if (!alive) return;
      const t = task.state === 'done' ? (await beat.takes(id)).takes.find((x) => x.n === n) : null;
      if (t?.score) reveal(t);
      else setHTML(body(), Failed(taskId, task.state === 'done' ? 'không thấy điểm' : ''));
    } catch { /* keep polling */ }
  }, POLL_MS);
  return m;
}
