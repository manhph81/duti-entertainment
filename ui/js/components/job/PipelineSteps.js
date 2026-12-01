// The 9 pipeline stages (intake → package) as clickable steps, styled like the reference UI (.stage-step.active/passed/
// failed/waiting in css/app.css). `current` = the stage the runner is on (from the job card).

import { html, cls } from '../../util/html.js';
import { STAGES, timeAgo } from '../../util/format.js';
import { EngineBadge } from '../EngineBadge.js';

const STATUS = {
  completed: ['passed', 'circle-check', 'Xong'],
  awaiting_human: ['waiting', 'hand', 'Chờ duyệt'],
  in_progress: ['active', 'loader-circle', 'Đang làm'],
  failed: ['failed', 'circle-x', 'Lỗi'],
  paused: ['failed', 'circle-pause', 'Tạm dừng'],
};

export function stepState(stage, current, runnerBusy) {
  if (STATUS[stage.status]) return STATUS[stage.status];
  if (stage.stage === current) return runnerBusy ? ['active', 'loader-circle', 'Đang làm'] : ['', 'circle-dot', 'Tiếp theo'];
  return ['', 'circle', 'Chưa làm'];
}

// planned = who does creative steps not made yet: the runner's mode (runner jobs) or 'local' (jobs made on this machine).
// local = job made on this machine: its creative steps run with the local model button, whatever the runner's engine.
// selected = the step whose detail is open below (each step is a button: data-action="select-step")
export function PipelineSteps({ stages, current, runnerBusy = false, planned = 'claude', local = false, selected = '' }) {
  return html`
    <ol class="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-9 gap-2">
      ${stages.map((s, i) => {
        const [state, icon, label] = stepState(s, current, runnerBusy);
        const tip = [s.feedback && `Ghi chú: ${s.feedback}`, s.reason && `Lý do: ${s.reason}`, s.updated && `Cập nhật: ${new Date(s.updated).toLocaleString('vi-VN')}`]
          .filter(Boolean).join('\n');
        return html`
          <li title="${tip}" data-action="select-step" data-stage="${s.stage}" role="button" tabindex="0" aria-pressed="${s.stage === selected ? 'true' : 'false'}"
            class="${cls('stage-step rounded-lg px-2 py-2 bg-white dark:bg-gray-900 text-center cursor-pointer hover:border-indigo-400 transition', state,
              s.stage === selected && 'ring-2 ring-indigo-500 ring-offset-1 ring-offset-gray-50 dark:ring-offset-gray-950')}">
            <div class="flex items-center justify-center gap-1 text-[10px] text-gray-500"><span>${i + 1}</span>
              <i data-lucide="${icon}" class="${cls('w-3.5 h-3.5', state === 'passed' && 'text-emerald-500', state === 'waiting' && 'text-amber-500',
                state === 'failed' && 'text-red-500', state === 'active' && 'text-indigo-500 animate-spin')}"></i></div>
            <div class="text-xs font-semibold leading-tight text-gray-800 dark:text-gray-100">${STAGES[s.stage] || s.stage}</div>
            <div class="text-[10px] text-gray-500">${label}${s.by === 'user' ? ' · bạn chạy' : ''}</div>
            <div class="mt-0.5">${EngineBadge(s.stage, s.status ? s.engine : null, local ? { engine: 'local', model: s.planned?.engine === 'local' ? s.planned.model : '' } : (s.planned || planned))}</div>
            ${s.updated ? html`<div class="text-[9px] text-gray-400 truncate">${timeAgo(Date.parse(s.updated) / 1000)}</div>` : ''}
          </li>`;
      })}
    </ol>`;
}
