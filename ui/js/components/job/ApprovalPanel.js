// What you can DO with a job right now (POST /api/jobs/<id>/action, same commands as LINE):
// pick an angle · approve · ask for changes · redo images / AI music · resume / hand to runner · cancel · delete.
// Buttons carry data-action="job-act" data-act="approve|pick|feedback|music|resume|cancel" (+ data-angle / data-pick);
// feedback text comes from the textarea[name=feedback]. Delete = data-action="job-delete".

import { html, cls } from '../../util/html.js';
import { STAGES } from '../../util/format.js';

const CREATIVE_REDO = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'package'];

const B = {
  primary: 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600',
  ok: 'bg-emerald-600 hover:bg-emerald-500 text-white border-emerald-600',
  ghost: 'border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-700 dark:text-gray-200',
  danger: 'border-red-500/40 text-red-600 dark:text-red-300 hover:bg-red-500/10',
};
const Btn = (kind, label, icon, attrs) => html`
  <button ${attrs} class="${cls('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border transition disabled:opacity-40', B[kind])}">
    ${icon ? html`<i data-lucide="${icon}" class="w-4 h-4"></i>` : ''}${label}
  </button>`;
const act = (a, extra = '') => html`data-action="job-act" data-act="${a}" ${extra}`;

// Job made on this machine: no runner to send feedback to — redo the stage with the local model instead (task stage_run).
export function RedoLocal(id, stage, label, placeholder) {
  return html`
    <form data-task-form="stage_run" class="space-y-2">
      <input type="hidden" name="job" value="${id}"><input type="hidden" name="stage" value="${stage}">
      <textarea name="feedback" rows="2" maxlength="2000" placeholder="${placeholder}"
        class="w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500"></textarea>
      <div class="flex flex-wrap items-center gap-3">
        <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border transition disabled:opacity-40 ${B.ghost}">
          <i data-lucide="rotate-ccw" class="w-4 h-4"></i>${label}</button>
        <label class="inline-flex items-center gap-1.5 text-xs text-gray-500"><input type="checkbox" name="auto" value="1"> tự duyệt nếu QA đạt</label>
      </div>
    </form>`;
}

function Feedback(placeholder, label = 'Gửi góp ý · làm lại') {
  return html`
    <div class="space-y-2">
      <textarea name="feedback" rows="2" maxlength="2000" placeholder="${placeholder}"
        class="w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500"></textarea>
      ${Btn('ghost', label, 'message-square-text', act('feedback'))}
    </div>`;
}

// what the step waiting for you needs (pick an angle, approve, feedback) — shown inside that step
export function ApprovalBlocks(d) {
  const c = d.card;
  const local = c.via !== 'line';
  const stage = STAGES[c.stage] || c.stage;
  const blocks = [];

  if (c.view === 'review' && c.stage === 'proposal' && d.proposal) {
    const rec = d.proposal.selected_concept;
    blocks.push(html`
      <p class="text-sm">Chọn <b>góc video</b> để làm kịch bản:</p>
      <div class="grid sm:grid-cols-3 gap-2">
        ${d.proposal.concept_options.map((o) => html`
          <button ${act('pick', html`data-angle="${o.id}"`)}
            class="${cls('text-left rounded-lg border p-3 space-y-1 hover:border-indigo-500 hover:bg-indigo-500/10 transition', o.id === rec ? 'border-indigo-500/60' : 'border-gray-200 dark:border-gray-800')}">
            <div class="text-xs font-semibold">${o.id} · ${o.title}${o.id === rec ? ' ⭐ đề xuất' : ''}</div>
            <div class="text-xs text-gray-600 dark:text-gray-400">“${o.hook}”</div>
          </button>`)}
      </div>`);
    blocks.push(local ? RedoLocal(c.id, 'proposal', 'Viết lại 3 góc bằng model local', 'Không ưng cả 3 góc? Ghi góp ý (tuỳ chọn), model local viết lại…')
      : Feedback('Không ưng cả 3 góc? Ghi góp ý, agent viết lại proposal…'));
  } else if (c.view === 'review' && c.stage === 'assets') {
    blocks.push(html`
      <p class="text-sm">Xem <b>contact sheet</b> và giọng / nhạc bên dưới rồi duyệt để render video.</p>
      <div class="flex flex-wrap gap-2">
        ${Btn('ok', 'Duyệt → render', 'check', act('approve', local ? html`data-then="render"` : ''))}
        ${local ? '' : Btn('ghost', 'AI tạo lại nhạc', 'music', act('music', html`data-pick="ai"`))}
      </div>
      ${local ? html`<p class="text-xs text-gray-500">Ảnh chưa ưng: bước <b>Cảnh</b> → tick cảnh → <b>Làm lại ảnh đã chọn</b>. Đổi nhạc: công cụ bên dưới hoặc trang Thư viện nhạc.</p>`
        : Feedback('Làm lại ảnh: ghi số cảnh, vd s03,s07 — hoặc góp ý khác', 'Làm lại')}`);
  } else if (c.view === 'review') {
    blocks.push(html`
      <p class="text-sm">Bước <b>${stage}</b> đang chờ bạn duyệt.</p>
      <div class="flex flex-wrap gap-2">${Btn('ok', `Duyệt ${stage}`, 'check', act('approve'))}</div>
      ${!local ? Feedback(`Góp ý cho bước ${stage}…`)
        : CREATIVE_REDO.includes(c.stage) ? RedoLocal(c.id, c.stage, `Làm lại ${stage} bằng model local`, `Không ưng? Ghi góp ý cho bước ${stage} (tuỳ chọn) — vd: hook mạnh hơn, bớt số liệu…`)
        : c.stage === 'compose' ? html`<p class="text-xs text-gray-500">Chưa ưng video: làm lại ảnh ở bước <b>Cảnh</b> hoặc <b>Render lại</b> bên dưới.</p>` : ''}`);
  }

  return blocks;
}

// job-level: resume / hand to the runner / cancel / delete (header of the job panel)
export function JobActions(d) {
  const c = d.card;
  const local = c.via !== 'line';
  const stage = STAGES[c.stage] || c.stage;
  const cancellable = !local && ['running', 'pending', 'review', 'paused'].includes(c.view);
  const pausable = !local && ['running', 'pending', 'review'].includes(c.view);     // the job itself (series: “Tạm dừng series”)
  return html`
    <div class="flex flex-wrap items-center gap-2">
      ${c.view === 'failed' || c.view === 'paused' ? Btn('primary', 'Chạy tiếp', 'play', act('resume')) : ''}
      ${c.view === 'draft' ? html`${Btn('primary', 'Giao cho runner', 'send-to-back', act('resume'))}
        <span class="text-xs text-gray-500">Runner làm tiếp từ bước <b>${stage}</b> — hoặc tự làm từng bước bên dưới.</span>` : ''}
      ${pausable ? Btn('ghost', 'Tạm dừng job', 'pause', act('pause', html`title="Dừng job này ngay (bước đang chạy bỏ dở) — runner làm job khác. Chạy tiếp thì làm lại bước đó."`)) : ''}
      ${c.series && ['running', 'approved'].includes(c.series.state)
        ? Btn('ghost', 'Tạm dừng series', 'pause', html`data-action="series-act" data-sact="pause" data-series="${c.series.id}" title="Chỉ chặn tập sau: tập này vẫn chạy xong (muốn dừng cả tập này: Tạm dừng job)"`) : ''}
      ${c.series && c.series.state === 'paused'
        ? Btn('ghost', 'Chạy tiếp series', 'play', html`data-action="series-act" data-sact="resume" data-series="${c.series.id}"`) : ''}
      ${cancellable ? Btn('danger', 'Huỷ job', 'circle-stop', act('cancel')) : ''}
      ${Btn('danger', 'Xoá', 'trash-2', html`data-action="job-delete" ${c.view === 'running' ? html`disabled title="Đang chạy — huỷ trước"` : ''}`)}
    </div>`;
}

// the old "Hành động" block (approval + job actions in one card)
export function ApprovalPanel(d) {
  return html`
    <section class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 space-y-3">
      <h4 class="text-xs font-semibold uppercase tracking-wide text-gray-500">Hành động</h4>
      ${ApprovalBlocks(d)}
      ${JobActions(d)}
    </section>`;
}
