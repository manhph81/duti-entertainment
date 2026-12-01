// Right-side panel for one job (#/videos/<id>[?step=script]) — docs/STEP-EDIT-PLAN.md E1: header (video, caption,
// nhật ký, job actions) · "bước tiếp theo" · TIẾN TRÌNH (9 clickable steps) · detail of the selected step (StepPanel:
// state, approval, content, tools) · engine & model of the job. openJobDrawer() owns fetching/polling.

import { html, cls } from '../../util/html.js';
import { on, setHTML, icons } from '../../util/dom.js';
import { STAGES, costLine, costTitle } from '../../util/format.js';
import { fileUrl } from '../../api.js';
import { getState } from '../../store.js';
import { StatusBadge } from '../StatusBadge.js';
import { Spinner, EmptyState } from '../EmptyState.js';
import { openVideoPlayer } from '../VideoPlayer.js';
import { PipelineSteps } from './PipelineSteps.js';
import { runTask } from '../TaskLog.js';
import { JobActions } from './ApprovalPanel.js';
import { CREATIVE } from './JobTools.js';
import { StepPanel, defaultStep, TAB_TO_STEP, STEP_ORDER } from './StepPanel.js';
import { openPublishDialog } from '../publish/PublishDialog.js';
import { AgentWait, LogPanel } from './panels.js';
import { openModal } from '../Modal.js';
import { ChannelField } from '../channel/ChannelForm.js';
import { ReleaseBar } from './ReleaseBar.js';
import { CheckResult, Totals, editSections, impactLines, readScript, seconds, syllables } from './ScriptEditor.js';
import { artifactOf } from './StepPanel.js';
import { pickImages, syncAssetsForm } from './AssetStatus.js';
import { compact, lineDiff } from '../../util/diff.js';
import { Summary, editScenes, readScenePlan } from './ScenePlanEditor.js';

import { editCaption, editProposal, editResearch, readBrief, readCaption, readProposal, readResearch } from './MoreEditors.js';

// hand editors: form reader + list operations per step
const READ = { intake: readBrief, research: readResearch, proposal: readProposal, script: readScript, scene_plan: readScenePlan, package: readCaption };
const OPS = { intake: (b) => b, research: editResearch, proposal: editProposal, script: editSections, scene_plan: editScenes, package: editCaption };
import { JobEngine } from './JobEngine.js';
import { ensureCatalog, readFallbacks, readPicker } from '../EnginePicker.js';
import { EquivalentCommand, TaskButton } from '../TaskButton.js';
import { confirmDialog } from '../ConfirmDialog.js';

const POLL_MS = 5000;
const FINISHED = new Set(['done', 'failed', 'cancelled']);
const BTN = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm border border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800';

// What went wrong, in words (gateway/api._failure): the failed checks / the runner's message + what to do — not just
// the code ("qa_failed"). Without details: the code in words, and the log.
export function Failure(f, reason = '') {
  if (!f) return html`${reason ? html` (${reason})` : ''} — xem Nhật ký.`;
  return html` — ${f.label}${f.lines.length ? ':' : ' — xem Nhật ký.'}
    ${f.lines.length ? html`<ul class="pt-1 space-y-0.5">${f.lines.map((x) => html`<li>✘ ${x}</li>`)}</ul>` : ''}
    ${f.hints.map((h) => html`<div class="pt-1.5 text-gray-700 dark:text-gray-200">💡 ${h}</div>`)}
    ${Fixes(f.fixes)}`;
}

// the ways out of a failure (studio/fixes.py), the fastest / cheapest that gives a good video first and marked
export function Fixes(fixes = []) {
  if (!fixes.length) return '';
  return html`<div class="pt-2 space-y-1.5">
    <div class="text-xs font-semibold text-gray-700 dark:text-gray-200">Cách sửa</div>
    ${fixes.map((o) => html`
      <div class="${cls('rounded-lg border p-2.5 flex flex-wrap items-center gap-2', o.recommended ? 'border-indigo-500/50 bg-indigo-500/10' : 'border-gray-200 dark:border-gray-800')}">
        <div class="flex-1 min-w-[14rem] space-y-0.5">
          <div class="text-sm font-medium text-gray-900 dark:text-gray-100">${o.recommended ? '⭐ ' : ''}${o.label}
            <span class="${cls('ml-1 text-[11px] px-1.5 py-0.5 rounded', o.cost === '0 token' ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' : 'bg-amber-500/15 text-amber-600 dark:text-amber-400')}">${o.cost}</span>
            <span class="ml-1 text-[11px] text-gray-500">⏱ ${o.time}</span>${o.recommended ? html`<span class="ml-1 text-[11px] text-indigo-600 dark:text-indigo-300">đề xuất · nhanh nhất</span>` : ''}</div>
          <div class="text-xs text-gray-600 dark:text-gray-400">${o.effect}</div>
        </div>
        <button data-action="job-act" data-act="fix" data-fix="${o.id}" data-label="${o.label}"
          class="${cls('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium', o.recommended ? 'bg-indigo-600 hover:bg-indigo-500 text-white' : 'border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800')}">
          <i data-lucide="${o.id === 'accept' ? 'shield-check' : o.id === 'voice_faster' ? 'fast-forward' : 'pen-line'}" class="w-4 h-4"></i>${o.button || 'Làm cách này'}</button>
      </div>`)}
  </div>`;
}

// A queued job: which step runs next and what it waits for (gateway/runner.queue_info) — after picking the music, say,
// the job waits for Tạo asset while the runner finishes another job's step.
export function QueueLine(q, stage) {
  if (!q) return html`Đang chờ tới lượt (bước <b>${stage}</b>).`;
  const next = html`<b>${STAGES[q.next] || q.next || stage}</b>`;
  if (q.agent && !q.next) return html`Đã xong mọi bước — đang hoàn tất và gửi video qua LINE (vài giây).`;
  if (q.agent) return html`Sắp giao bước ${next} cho agent chat (vài giây).`;
  const why = q.blocked === 'task' ? 'một tác vụ trên UI đang làm job này'
    : q.blocked === 'orphan' ? 'còn tiến trình ngoài gateway của job này (Trạng thái → Dừng)'
    : q.blocked === 'gpu' ? 'GPU đang bận (tác vụ / Lab / tiến trình khác)'
    : q.busy ? html`runner đang bận <a href="#/videos/${q.busy.job}" class="underline">#${q.busy.job}</a>${q.busy.stage ? ` · ${STAGES[q.busy.stage] || q.busy.stage}` : ''} (làm 1 việc một lúc)`
    : '';
  const ahead = (q.ahead || []).length ? html` · trước nó còn ${q.ahead.map((j, i) => html`${i ? ', ' : ''}<a href="#/videos/${j}" class="underline">#${j}</a>`)}` : '';
  return html`⏳ Xếp hàng: bước tiếp theo ${next}${why ? html` — chờ vì ${why}` : ' — sắp chạy'}${ahead}. Tới lượt sẽ tự chạy, không cần bấm gì.`;
}

// What the job needs next, in words + a button doing it (the equivalent command folded away underneath).
export function NextStep(d) {
  const c = d.card;
  const id = c.id;
  const stage = STAGES[c.stage] || c.stage;
  const local = c.via !== 'line';
  let tone = 'indigo';
  let text = '';
  let action = '';                                   // a button doing the next step (local jobs)
  let cmd = '';                                      // the same thing as a command, folded away
  if (c.view === 'done' && !d.release?.draft) return '';
  if (d.release?.draft && d.release.all_done) {
    return html`<div class="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm">Bản nháp v${d.release.draft.v} đã làm xong mọi bước — xem lại rồi bấm <b>Duyệt & phát hành</b> ở trên.</div>`;
  }
  if (c.view === 'review') {
    tone = 'amber';
    text = html`Đang chờ <b>bạn duyệt</b> bước <b>${stage}</b> — xem và duyệt ở bước đó bên dưới.`;
    cmd = local ? `./scripts/stage.sh approve ${id}${c.stage === 'proposal' ? ` --angle ${d.proposal?.selected_concept || 'a1'}` : ''}` : `LINE: duyệt #${id}`;
  } else if (c.view === 'failed') {
    tone = 'red';
    text = html`Lỗi ở bước <b>${stage}</b>${Failure(d.failure, d.store?.reason)}`;
    if (local && CREATIVE.includes(c.stage)) {
      action = TaskButton({ kind: 'stage_run', params: { job: id, stage: c.stage }, label: `Chạy lại ${stage}`, icon: 'rotate-ccw', style: 'primary' });
      cmd = `./scripts/stage.sh run ${id} ${c.stage}`;
    } else if (local && c.stage === 'assets') {
      action = TaskButton({ kind: 'assets', params: { job: id }, label: 'Chạy lại: tạo phần còn thiếu', icon: 'rotate-ccw', style: 'primary' });
      cmd = `./scripts/assets.sh ${id}`;
    } else if (local && (c.stage === 'edit' || c.stage === 'compose')) {
      action = TaskButton({ kind: 'render', params: { job: id }, label: 'Render lại', icon: 'rotate-ccw', style: 'primary', disabled: !d.assets });
      cmd = `./scripts/render.sh ${id}`;
    } else if (!local) {
      text = html`${text}${(d.failure?.hints || []).length ? '' : html`<div class="pt-1">Bấm <b>Chạy tiếp</b> ở trên.</div>`}`;
      cmd = `LINE: resume #${id}`;
    }
  } else if (c.view === 'paused') {
    tone = 'amber';
    text = html`Tạm dừng ở bước <b>${stage}</b>${d.failure ? Failure(d.failure, d.store?.reason) : '.'}`;
  } else if (c.view === 'running') {
    text = html`Runner đang làm bước <b>${stage}</b>…`;
  } else if (c.view === 'pending' && d.agent) {
    tone = 'amber';
    text = html`Đang chờ <b>agent chat</b> làm bước <b>${STAGES[d.agent.stage] || d.agent.stage}</b> — chép prompt ở khung trên, dán vào agent chat.`;
  } else if (c.view === 'pending') {
    text = QueueLine(d.queue, stage);
  } else {
    text = html`Bước tiếp theo: <b>${stage}</b>.`;
    if (CREATIVE.includes(c.stage)) {
      action = TaskButton({ kind: 'stage_run', params: { job: id }, label: `Làm ${stage} bằng model local`, icon: 'sparkles', style: 'primary' });
      cmd = `./scripts/stage.sh run ${id}`;
    } else if (c.stage === 'assets') {
      action = TaskButton({ kind: 'assets', params: { job: id }, label: 'Tạo giọng · ảnh · nhạc', icon: 'wand-sparkles', style: 'primary' });
      cmd = `./scripts/assets.sh ${id}`;
    } else if (c.stage === 'edit' || c.stage === 'compose') {
      action = TaskButton({ kind: 'render', params: { job: id }, label: 'Render video', icon: 'film', style: 'primary' });
      cmd = `./scripts/render.sh ${id}`;
    }
  }
  const tones = { indigo: 'border-indigo-500/30 bg-indigo-500/10', amber: 'border-amber-500/40 bg-amber-500/10', red: 'border-red-500/40 bg-red-500/10' };
  return html`
    <div class="${cls('rounded-xl border px-4 py-3 text-sm space-y-2', tones[tone])}">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2"><span class="text-gray-800 dark:text-gray-100">${text}</span>${action}</div>
      ${cmd ? EquivalentCommand(cmd) : ''}
    </div>`;
}

export function DrawerHeader(d) {
  const c = d.card;
  return html`
    <div class="flex items-start gap-3">
      ${c.thumbnail ? html`<img src="${fileUrl(c.id, c.thumbnail, d.files_v)}" alt="" class="w-12 aspect-[9/16] object-cover rounded-md shrink-0">` : ''}
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2 flex-wrap">${StatusBadge(c.view)}<span class="font-mono text-xs text-gray-500">#${c.id}</span>
          <span class="text-xs text-gray-500">${c.via === 'line' ? 'giao qua LINE' : 'làm trên máy (stage.sh / chat)'}</span></div>
        <h3 class="mt-1 font-semibold text-gray-900 dark:text-gray-100 leading-snug">${c.topic}</h3>
        <p class="text-xs text-gray-500">${c.audience}${c.target_s ? ` · ${c.target_s}s` : ''} · ${c.done}/${c.total} bước</p>
        ${costLine(c) ? html`<p class="text-xs text-gray-500" title="${costTitle(c)}">${costLine(c)}</p>` : ''}
        <p class="text-xs text-gray-500">📺 ${c.channel ? html`Kênh <a href="#/channels/${c.channel}" class="text-indigo-500 hover:underline">${c.channel}</a>` : 'Kênh mặc định'}
          <button data-action="job-channel" class="ml-1 text-indigo-500 hover:underline">đổi</button></p>
        ${c.series ? html`<p class="text-xs text-gray-500">🎞 Tập ${c.series.n}/${c.series.total} của series
          <a href="#/series/${c.series.id}" class="text-indigo-500 hover:underline">${c.series.title || c.series.id}</a>
          ${c.series.prev_job ? html` · trước <a href="#/videos/${c.series.prev_job}" class="text-indigo-500 hover:underline">#${c.series.prev_job}</a>` : ''}
          ${c.series.next_job ? html` · sau <a href="#/videos/${c.series.next_job}" class="text-indigo-500 hover:underline">#${c.series.next_job}</a>` : ''}</p>
        ${(c.series.warnings || []).map((w) => html`<p class="text-xs text-amber-600 dark:text-amber-400">⚠ ${w}</p>`)}` : ''}
      </div>
      <button data-action="close-drawer" title="Đóng (Esc)" class="p-1.5 rounded-lg text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 hover:bg-gray-200 dark:hover:bg-gray-800">
        <i data-lucide="x" class="w-5 h-5"></i>
      </button>
    </div>
    <div class="mt-3 flex flex-wrap gap-2">
      ${d.files?.final ? html`
        <button data-action="play-final" class="${BTN} bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600"><i data-lucide="play" class="w-4 h-4"></i>Xem video</button>
        <a href="${fileUrl(c.id, d.files.final, d.files_v)}" download="video-${c.id}.mp4" class="${BTN}"><i data-lucide="download" class="w-4 h-4"></i>Tải</a>` : ''}
      ${d.captions && d.files?.final ? html`<button data-action="open-publish" class="${BTN}"><i data-lucide="send" class="w-4 h-4"></i>Đăng bài</button>` : ''}
      ${d.captions ? html`<button data-action="copy-captions" class="${BTN}"><i data-lucide="copy" class="w-4 h-4"></i>Sao chép caption</button>` : ''}
      ${d.files?.contact_sheet ? html`<a href="${fileUrl(c.id, d.files.contact_sheet, d.files_v)}" target="_blank" rel="noopener" class="${BTN}"><i data-lucide="layout-grid" class="w-4 h-4"></i>Contact sheet</a>` : ''}
      <button data-action="open-log" class="${BTN}"><i data-lucide="scroll" class="w-4 h-4"></i>Nhật ký${d.events?.length ? ` · ${d.events.length}` : ''}</button>
      <button data-action="toggle-auto" class="${cls(BTN, c.auto_approve && 'bg-indigo-500/10 border-indigo-500/40 text-indigo-600 dark:text-indigo-300')}"
        title="${c.auto_approve ? 'Đang tự duyệt: runner tự chọn góc đề xuất, tự qua các bước khi QA đạt. Bấm để tắt (dừng chờ duyệt như thường).' : 'Bật: runner tự chọn góc đề xuất và tự qua các bước khi QA đạt — đang chờ duyệt thì chạy tiếp ngay.'}">
        <i data-lucide="bot" class="w-4 h-4"></i>${c.auto_approve ? 'Tự duyệt: bật' : 'Tự duyệt: tắt'}</button>
    </div>
    <div class="mt-2">${JobActions(d)}</div>
    ${d.release ? html`<div class="mt-2">${ReleaseBar(d)}</div>` : ''}`;
}

// a version vs the current file, line by line (- old, + now)
export function DiffView(ops) {
  const tone = { '-': 'bg-red-500/10 text-red-700 dark:text-red-300', '+': 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300', '=': 'text-gray-500', '…': 'text-gray-400' };
  if (!ops.some((o) => o.t === '-' || o.t === '+')) return html`<p class="text-sm text-gray-500">Giống hệt bản hiện tại.</p>`;
  return html`<pre class="max-h-[60vh] overflow-auto text-[11px] leading-relaxed font-mono rounded-lg border border-gray-200 dark:border-gray-800">${ops.map((o) => html`<div class="${cls('px-2 whitespace-pre-wrap break-words', tone[o.t])}">${o.t === '…' ? '  …' : `${o.t === '=' ? ' ' : o.t} ${o.line}`}</div>`)}</pre>
    <p class="mt-2 text-[11px] text-gray-500"><span class="text-red-600">−</span> phiên bản cũ · <span class="text-emerald-600">+</span> bản hiện tại</p>`;
}

// versions of one step (GET …/steps/<stage>/versions): newest first, each restorable
export function VersionList(stage, list) {
  if (!list.length) return html`<p class="text-sm text-gray-500">Chưa có phiên bản cũ nào.</p>`;
  return html`
    <ul class="divide-y divide-gray-100 dark:divide-gray-800">
      ${list.map((v) => html`
        <li class="py-2.5 flex flex-wrap items-center gap-3">
          <div class="min-w-0 flex-1">
            <div class="text-sm text-gray-800 dark:text-gray-200">${v.note || 'phiên bản'} <span class="text-xs text-gray-500">· ${v.by || '—'}</span></div>
            <div class="text-[11px] text-gray-500">${new Date(v.at).toLocaleString('vi-VN')} · ${(v.files || []).join(', ')}</div>
          </div>
          ${(v.files || []).some((f) => /\.(json|md)$/.test(f)) ? html`<button data-version-view="${v.id}" data-file="${(v.files || []).find((f) => /\.(json|md)$/.test(f))}" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800">
            <i data-lucide="git-compare" class="w-3.5 h-3.5"></i>So sánh</button>` : ''}
          <button data-version="${v.id}" data-stage="${stage}" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800">
            <i data-lucide="rotate-ccw" class="w-3.5 h-3.5"></i>Khôi phục</button>
        </li>`)}
    </ul>`;
}

function Shell() {
  return html`
    <div data-close class="absolute inset-0 bg-black/50"></div>
    <aside class="absolute right-0 top-0 h-full w-full max-w-4xl flex flex-col bg-gray-50 dark:bg-gray-950 border-l border-gray-200 dark:border-gray-800 shadow-2xl">
      <div data-part="head" class="px-5 py-4 border-b border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">${Spinner()}</div>
      <div data-part="body" class="flex-1 overflow-y-auto p-5 space-y-5"></div>
    </aside>`;
}

// a form whose controls differ from how they were rendered (ticks, selects, typed text) — a reload must not wipe it
export function formChanged(form) {
  return [...form.elements].some((el) => {
    if (el.type === 'hidden' || el.disabled) return false;
    if (el.type === 'checkbox' || el.type === 'radio') return el.checked !== el.defaultChecked;
    if (el.tagName === 'SELECT') {                      // no option marked selected = the first one is the default
      const def = [...el.options].findIndex((o) => o.defaultSelected);
      return el.selectedIndex !== (def < 0 ? 0 : def);
    }
    return 'defaultValue' in el && el.value !== el.defaultValue;
  });
}

export function openJobDrawer({ id, api, toast, onClose, onChanged, initialTab = '', initialStep = '', initialEdit = false }) {
  const root = document.createElement('div');
  root.className = 'fixed inset-0 z-30';
  setHTML(root, Shell());
  document.body.appendChild(root);
  const part = (n) => root.querySelector(`[data-part="${n}"]`);
  let detail = null;
  // the step whose detail is open; until the user clicks one it follows the job (waiting / running / next step)
  let step = STEP_ORDER.includes(initialStep) ? initialStep : (TAB_TO_STEP[initialTab] || '');
  let picked = !!step;
  let edit = null;                                    // {stage, data}: the hand editor of a step is open (working copy)
  let timer = null;
  let lastJson = '';
  let hadTasks = false;                                    // a task of this job ran at the last load
  let forceRender = false;                                 // a task form was just sent: show the new state even if it was edited
  let closed = false;
  let characters = [];
  api.characters().then((list) => { characters = list; if (detail && !closed) { lastJson = ''; load(); } }).catch(() => {});
  let engines = null;
  ensureCatalog(api).then((c) => { engines = c; if (detail && !closed) { lastJson = ''; load(); } }).catch(() => {});

  const steps = (busy) => PipelineSteps({ stages: detail.stages, current: detail.card.stage, runnerBusy: busy, selected: step,
    planned: detail.card.via === 'line' ? (getState().status?.creative_mode || 'claude') : 'local', local: detail.card.via !== 'line' });

  function renderAll() {
    setHTML(part('head'), DrawerHeader(detail));
    const busy = getState().status?.runner?.job === id;
    if (!picked) step = defaultStep(detail);
    const engineOpen = part('body').querySelector('[data-part="job-engine"]')?.open;
    setHTML(part('body'), html`
      ${AgentWait(detail)}
      ${NextStep(detail)}
      <section><h4 class="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Tiến trình <span class="normal-case font-normal">— bấm một bước để xem chi tiết</span></h4>
        <div data-part="steps">${steps(busy)}</div></section>
      <div data-part="step-detail">${StepPanel(detail, step, { characters, engines, runnerBusy: busy, edit })}</div>
      <details data-part="job-engine" ${engineOpen ? 'open' : ''} class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
        <summary class="cursor-pointer px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-500">⚙ Engine & model của job</summary>
        <div class="px-4 pb-4">${JobEngine(detail, engines)}</div>
      </details>`);
  }

  function selectStep(st) {
    if (!STEP_ORDER.includes(st) || !detail) return;
    step = st;
    picked = true;
    const busy = getState().status?.runner?.job === id;
    setHTML(part('steps'), steps(busy));
    setHTML(part('step-detail'), StepPanel(detail, step, { characters, engines, runnerBusy: busy, edit }));
    part('step-detail').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  // the API adds "image" to every scene of the plan (for the thumbnails): never part of what is saved
  const strip = (a) => (a && a.scenes ? { ...a, scenes: a.scenes.map(({ image, ...x }) => x) } : a);   // eslint-disable-line no-unused-vars
  const paintStep = () => setHTML(part('step-detail'), StepPanel(detail, step, { characters, engines, runnerBusy: getState().status?.runner?.job === id, edit }));
  const editForm = () => part('step-detail').querySelector('form[data-step-form]');

  function startEdit(stage) {
    if (artifactOf(detail, stage) == null) return;
    if (step !== stage) { step = stage; picked = true; setHTML(part('steps'), steps(getState().status?.runner?.job === id)); }
    edit = { stage, data: strip(structuredClone(artifactOf(detail, stage))) };
    paintStep();
  }

  async function stopEdit(ask = true) {
    if (ask && edit && JSON.stringify(READ[edit.stage](editForm(), edit.data)) !== JSON.stringify(strip(artifactOf(detail, edit.stage)))
        && !(await confirmDialog({ title: 'Bỏ các thay đổi?', text: 'Những gì bạn sửa chưa được lưu.', confirmLabel: 'Bỏ thay đổi', danger: true }))) return;
    edit = null;
    lastJson = '';
    paintStep();
    load();
  }

  async function checkEdit({ save = false } = {}) {
    const form = editForm();
    if (!form.reportValidity()) return;
    edit.data = READ[edit.stage](form, edit.data);
    const box = form.querySelector('[data-part="se-result"]');
    let r;
    try {
      r = await api.saveStep(id, edit.stage, edit.data, true);
    } catch (e) { setHTML(box, html`<p class="text-xs text-red-500">${e.message}</p>`); return; }
    setHTML(box, CheckResult(r));
    if (!save) return;
    const ok = await confirmDialog({ title: `Lưu ${STAGES[edit.stage]}?`, confirmLabel: 'Lưu', text: impactLines(r).join('\n') || 'Lưu thay đổi.' });
    if (!ok) return;
    try {
      const out = await api.saveStep(id, edit.stage, edit.data, false);
      const voices = out.impact?.voice_sections;
      toast(`Đã lưu ${STAGES[edit.stage]}${voices ? ` — giọng đọc cần làm lại ${voices.length} đoạn` : ''}. Bước tiếp theo: ${STAGES[out.impact?.reset?.[0]?.stage] || 'không còn'}.`, { type: 'success', ms: 7000 });
      edit = null;
      lastJson = '';
      await load();
      onChanged?.();
    } catch (e) { toast(e.message, { type: 'error', ms: 9000 }); }
  }

  async function releaseAct(kind) {
    const r = detail.release;
    const ok = await confirmDialog(kind === 'publish'
      ? { title: `Phát hành bản nháp v${r.draft.v}?`, confirmLabel: 'Phát hành', text: `Bản nháp thành bản phát hành v${r.draft.v} (video, caption, mọi bước). v${r.current} vẫn được giữ trong releases/.` }
      : { title: `Huỷ bản nháp v${r.draft.v}?`, confirmLabel: 'Huỷ nháp', danger: true,
          text: `Job trở về đúng bản phát hành v${r.current}. Những gì làm trong nháp được chuyển vào versions/_draft (không xoá).` });
    if (!ok) return;
    try {
      const out = kind === 'publish' ? await api.publishRelease(id) : await api.discardDraft(id);
      toast(kind === 'publish' ? `✅ Đã phát hành v${out.current}.` : `Đã huỷ nháp — job về bản phát hành v${out.current}.`, { type: 'success' });
      lastJson = '';
      await load();
      onChanged?.();
    } catch (e) { toast(e.message, { type: 'error', ms: 8000 }); }
  }

  async function stepHistory(stage) {
    let list = [];
    try { list = await api.stepVersions(id, stage); } catch (e) { toast(e.message, { type: 'error' }); return; }
    const modal = openModal({ title: `Lịch sử · ${STAGES[stage]} · #${id}`, size: 'lg', body: VersionList(stage, list),
      actions: [{ label: 'Đóng', kind: 'ghost', onClick: (close) => close() }] });
    modal.el.addEventListener('click', async (e) => {
      const view = e.target.closest('[data-version-view]');
      if (view) {
        const rel = view.dataset.file;
        try {
          const get = async (path) => { const r = await fetch(fileUrl(id, path), { credentials: 'same-origin' }); return r.ok ? r.text() : ''; };
          const pretty = (t) => { if (!rel.endsWith('.json')) return t; try { return JSON.stringify(JSON.parse(t), null, 2); } catch { return t; } };
          const [oldText, nowText] = await Promise.all([get(`versions/${stage}/${view.dataset.versionView}/${rel}`), get(rel)]);
          openModal({ title: `So sánh · ${STAGES[stage]} · ${view.dataset.versionView}`, size: 'xl', body: DiffView(compact(lineDiff(pretty(oldText), pretty(nowText)))),
            actions: [{ label: 'Đóng', kind: 'ghost', onClick: (c) => c() }] });
        } catch (err) { toast(err.message, { type: 'error' }); }
        return;
      }
      const b = e.target.closest('[data-version]');
      if (!b) return;
      let imp = null;
      try { imp = await api.stepImpact(id, stage); } catch { /* confirm without details */ }
      const later = (imp?.reset || []).map((x) => x.label);
      const ok = await confirmDialog({ title: `Khôi phục ${STAGES[stage]}?`, confirmLabel: 'Khôi phục',
        text: [`Phiên bản ${b.dataset.version} thay cho bản hiện tại (bản hiện tại được giữ trong lịch sử).`,
          later.length ? `Các bước sau sẽ thành "chưa làm": ${later.join(', ')}.` : '',
          imp?.draft ? `Job đã phát hành → mở bản nháp v${imp.draft_v}.` : ''].filter(Boolean).join('\n') });
      if (!ok) return;
      try {
        await api.restoreVersion(id, stage, b.dataset.version);
        modal.close();
        toast(`Đã khôi phục ${STAGES[stage]}.`, { type: 'success' });
        lastJson = '';
        await load();
        onChanged?.();
      } catch (err) { toast(err.message, { type: 'error', ms: 8000 }); }
    });
  }

  function openLog() {
    openModal({ title: `Nhật ký · #${id}`, size: 'lg', body: LogPanel(detail), actions: [{ label: 'Đóng', kind: 'ghost', onClick: (close) => close() }] });
  }

  let musicLib = null;                                    // GET /api/music, once — the music picker (panels.MusicPicker)
  async function load() {
    try {
      const next = await api.job(id);
      if (closed) return;
      if (next.music_pick && musicLib === null) musicLib = await api.music().catch(() => []);
      if (musicLib) next.music_library = musicLib;
      const json = JSON.stringify(next);
      if (json !== lastJson) {
        // don't reset a playing video/audio on the media tab just because a timestamp moved
        const playing = [...root.querySelectorAll('video, audio')].some((m) => !m.paused);
        const typing = !forceRender && (!!edit || [...root.querySelectorAll('textarea')].some((x) => x.value)   // editor / comment
          || [...root.querySelectorAll('input[name="redo"]')].some((x) => x.checked)                           // ticked scenes
          || [...root.querySelectorAll('form[data-assets-form]')].some(formChanged)                            // picks / voice / part
          || [...root.querySelectorAll('form[data-action="save-job-engine"]')].some(formChanged)                // engine / model not saved yet
          || [...root.querySelectorAll('[data-music-picker] input')].some((x) => (x.type === 'radio' ? x.checked !== x.defaultChecked : !!x.value)));   // a track being picked
        detail = next;
        lastJson = json;
        if (initialEdit && step && artifactOf(detail, step) != null) {      // link #/videos/0001?step=script&edit=1
          initialEdit = false;
          edit = { stage: step, data: strip(structuredClone(artifactOf(detail, step))) };
        }
        if (!playing && !typing) {
          forceRender = false;
          const body = part('body');
          const top = body.scrollTop;
          renderAll();
          body.scrollTop = top;
        }
      }
      clearTimeout(timer);
      // keep reloading while the job runs, or while a background task of it (assets / render) runs — a done job
      // whose pictures are being redrawn too; one more load after the task ends shows the new pictures / contact sheet
      const busy = (detail.tasks || []).length > 0;
      if (!FINISHED.has(detail.card.view) || busy || hadTasks) timer = setTimeout(load, busy ? 3000 : POLL_MS);
      hadTasks = busy;
    } catch (e) {
      setHTML(part('head'), html`<div class="flex justify-end"><button data-action="close-drawer" class="p-1.5"><i data-lucide="x" class="w-5 h-5"></i></button></div>`);
      setHTML(part('body'), EmptyState({ icon: 'file-x', title: `Không mở được job #${id}`, text: e.message }));
    }
  }

  let busyAct = false;
  async function runAction(btn) {
    if (busyAct) return;
    const a = btn.dataset.act;
    const body = { action: a };
    if (btn.dataset.angle) body.angle = btn.dataset.angle;
    if (btn.dataset.pick) body.pick = btn.dataset.pick;
    if (a === 'fix') {                                  // a cách sửa of a failed job (studio/fixes.py)
      body.fix = btn.dataset.fix;
      const what = btn.closest('div.rounded-lg')?.querySelector('.text-xs')?.textContent || '';
      const risk = btn.dataset.fix === 'accept';
      if (!(await confirmDialog({ title: risk ? 'Chấp nhận rủi ro về độ dài?' : `${btn.dataset.label}?`,
        text: risk ? `${what} Video giữ nguyên độ dài này khi đăng — bạn tự kiểm tra nền tảng trước khi đăng.` : what,
        confirmLabel: risk ? 'Tôi chấp nhận, dùng bản này' : 'Làm cách này', danger: risk }))) return;
    }
    if (a === 'feedback') {
      body.text = (root.querySelector('textarea[name="feedback"]')?.value || '').trim();
      if (!body.text) { toast('Ghi góp ý trước đã.', { type: 'warn' }); return; }
    }
    if (btn.dataset.pick === 'track') {                // music picker: the track + the cut the person set
      const box = btn.closest('[data-music-picker]');
      body.track = box?.querySelector('input[name="music_track"]:checked')?.value || '';
      const from = box?.querySelector('input[name="music_from"]')?.value.trim();
      const len = box?.querySelector('input[name="music_length"]')?.value.trim().replace(/s$/, '');
      if (from) body.start = from;
      if (len) body.length = len;
      if (a === 'music' && !body.track) { toast('Chọn 1 bài trước đã.', { type: 'warn' }); return; }
    }
    if (a === 'music_switch') {                        // stop the AI music → library track (or the best fit)
      if (!(await confirmDialog({ title: 'Dừng nhạc AI?', text: `Nhạc AI đang tạo sẽ bỏ, dùng ${body.track || 'bài hợp nhất trong thư viện'}. Giọng đọc + ảnh giữ nguyên.`,
        confirmLabel: 'Dừng & đổi nhạc' }))) return;
    }
    if (a === 'music' && body.pick === 'track' && detail?.files?.music
      && !(await confirmDialog({ title: `Đổi nhạc sang ${body.track}?`, text: 'Chỉ làm lại phần nhạc (giọng + ảnh giữ nguyên), rồi dựng + render lại video.', confirmLabel: 'Đổi nhạc' }))) return;
    if (a === 'pause' && detail?.card?.view === 'running' && !(await confirmDialog({ title: `Tạm dừng job #${id}?`,
      text: `Bước ${STAGES[detail.card.stage] || detail.card.stage || ''} đang chạy sẽ bỏ dở (lượt gọi model đang chờ bị bỏ). Runner chuyển sang job khác; bấm Chạy tiếp thì làm lại bước này.`,
      confirmLabel: 'Tạm dừng' }))) return;
    if (a === 'cancel' && !(await confirmDialog({ title: `Huỷ job #${id}?`, text: 'Các bước đã làm sẽ dừng hẳn, không chạy tiếp được.', confirmLabel: 'Huỷ job', danger: true }))) return;
    busyAct = true;
    btn.disabled = true;
    try {
      const r = await api.act(id, body);
      toast(r.reply, { type: 'success', ms: 6000 });
      lastJson = '';                                       // force a re-render with the new state
      await load();
      onChanged?.();
      const q = detail?.queue;                             // e.g. music picked: say what runs next and why it waits
      if (q && !q.agent && (q.busy || q.blocked || (q.ahead || []).length)) {
        toast(`Bước tiếp theo: ${STAGES[q.next] || q.next} — ${q.busy ? `chờ runner xong #${q.busy.job} (${STAGES[q.busy.stage] || q.busy.stage || '…'})` : 'đang xếp hàng'}, tới lượt tự chạy.`, { type: 'info', ms: 8000 });
      }
      // job made on this machine: no runner goes on by itself → "Duyệt → render" starts the render task too
      if (btn.dataset.then === 'render') await runTask('render', { job: id }, { api, toast, onDone: () => { lastJson = ''; load(); onChanged?.(); } });
    } catch (e) {
      toast(e.message, { type: 'error', ms: 8000 });
      btn.disabled = false;
    } finally {
      busyAct = false;
    }
  }

  async function removeJob() {
    const ok = await confirmDialog({ title: `Xoá job #${id}?`, danger: true, confirmLabel: 'Xoá',
      text: `“${detail.card.topic}”\nThư mục job được chuyển vào projects/_trash/ (khôi phục được bằng tay), số job không dùng lại.` });
    if (!ok) return;
    try {
      const r = await api.deleteJob(id);
      toast(`Đã chuyển #${id} vào ${r.trashed}`, { type: 'success' });
      close();
      onChanged?.();
    } catch (e) {
      toast(e.message, { type: 'error', ms: 8000 });
    }
  }

  async function copy(text, okMsg) {
    try { await navigator.clipboard.writeText(text); toast(okMsg, { type: 'success' }); } catch { toast('Trình duyệt chặn clipboard — hãy chọn và sao chép bằng tay.', { type: 'warn' }); }
  }

  // close({silent: true}) = the view is unmounting (route change): don't run onClose, it would rewrite the new hash
  function close({ silent = false } = {}) {
    if (closed) return;
    closed = true;
    clearTimeout(timer);
    document.removeEventListener('keydown', onKey);
    root.remove();
    if (!silent) onClose?.();
  }
  function onKey(e) {                                   // a modal on top closes first; an open editor is never thrown away by Esc
    if (e.key !== 'Escape' || document.querySelector('[role="dialog"]')) return;
    if (edit) { toast('Đang sửa — bấm Lưu hoặc Huỷ sửa trước.', { type: 'warn' }); return; }
    close();
  }

  on(root, 'submit', '[data-action="save-job-engine"]', async (e, form) => {
    e.preventDefault();
    const resume = e.submitter?.value === 'resume';     // paused (hết quota…) / failed: “Lưu & chạy tiếp” in one click
    try {
      await api.setJobEngine(id, { ...readPicker(form, 'je_'), fallback_models: readFallbacks((k) => new FormData(form).get(k), 'je_') });
      toast(`Đã lưu engine & model cho job #${id}.`, { type: 'success' });
      if (resume) {
        const r = await api.act(id, { action: 'resume' });
        toast(r.reply, { type: 'success', ms: 6000 });
        onChanged?.();
      }
      forceRender = true;                               // the saved values are now the defaults of the form
      lastJson = '';
      load();
    } catch (err) { toast(err.message, { type: 'error', ms: 8000 }); }
  });
  on(root, 'change', '[data-music-picker] input[name="music_track"]', async (e, radio) => {   // suggested cut of that track
    const box = radio.closest('[data-music-picker]');
    const hint = box.querySelector('[data-music-hint]');
    if (!radio.value) { hint.textContent = 'tự chọn bài + đoạn khi làm nhạc'; return; }
    hint.textContent = 'đang tìm đoạn hay nhất…';
    try {
      const s = await api.musicSuggest(id, radio.value);
      const mmss = (x) => `${Math.floor(x / 60)}:${String(Math.round(x % 60)).padStart(2, '0')}`;
      box.querySelector('input[name="music_from"]').value = mmss(s.from_s);
      box.querySelector('input[name="music_length"]').value = `${Math.round(s.length_s)}`;
      hint.textContent = `gợi ý ${s.label} — ${s.reason}`;
    } catch (err) { hint.textContent = err.message; }
  });
  on(root, 'change', '[data-action="set-character"]', async (e, sel) => {
    try {
      const r = await api.setCharacter(id, sel.value);
      toast(r.character ? `👤 Job #${id} dùng nhân vật ${r.character.name}.` : `Job #${id} không dùng nhân vật cố định.`, { type: 'success' });
      lastJson = '';
      load();
    } catch (err) {
      toast(err.message, { type: 'error', ms: 8000 });
    }
  });
  // episode of a series: pause / resume the whole series from the job page (the job itself is not stopped)
  async function seriesAct(sid, action) {
    if (action === 'pause' && !(await confirmDialog({ title: `Tạm dừng series ${sid}?`, confirmLabel: 'Tạm dừng',
      text: 'Tập đang làm vẫn chạy xong; tập sau chưa được tạo cho tới khi bấm “Chạy tiếp series”. Muốn dừng hẳn tập này thì dùng “Huỷ job”.' }))) return;
    try {
      const r = await api.seriesAction(sid, { action });
      toast(r.reply, { type: 'success' });
      lastJson = '';
      load();
      onChanged?.();
    } catch (e) { toast(e.message, { type: 'error' }); }
  }
  // Kênh của job (docs/CHANNEL-PLAN.md P1): Brief chưa xong → đổi ngay; đã xong → hỏi rồi làm lại Research → Caption
  async function changeChannel() {
    const data = await api.channels().catch(() => null);
    const send = async (cid, redo) => {
      try {
        const r = await api.setJobChannel(id, cid, redo);
        toast(r.reply, { type: 'success', ms: 6000 });
        lastJson = '';
        load();
        onChanged?.();
      } catch (err) {
        if (!redo && /Xác nhận/.test(err.message)) {
          if (await confirmDialog({ title: 'Đổi kênh và làm lại?', confirmLabel: 'Đổi & làm lại', danger: true, text: err.message })) send(cid, true);
          return;
        }
        toast(err.message, { type: 'error', ms: 8000 });
      }
    };
    const m = openModal({
      title: `Kênh của job #${id}`, size: 'sm',
      body: html`<div class="space-y-2 px-1">${ChannelField(data, detail.card.channel || '', 'Kênh')}
        ${detail.card.series ? html`<p class="text-xs text-gray-500">Tập của series: chọn kênh ở đây chỉ đổi riêng tập này.</p>` : ''}</div>`,
      actions: [{ label: 'Lưu', kind: 'primary', onClick: (close) => {
        const v = m.el.querySelector('select[name="channel"]').value;
        close();
        send(v || null, false);
      } }, { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
    });
  }
  async function toggleAuto() {
    const on = !detail.card.auto_approve;
    if (on && !(await confirmDialog({ title: 'Bật tự duyệt?', confirmLabel: 'Bật',
      text: 'Runner sẽ tự chọn góc video đề xuất, tự qua Kịch bản / Cảnh / Giọng · ảnh · nhạc / Render khi QA đạt và chạy tới khi ra video. Bước đang chờ duyệt (nếu có) chạy tiếp ngay.' }))) return;
    try {
      const r = await api.setJobAuto(id, on);
      toast(r.reply, { type: 'success' });
      lastJson = '';
      load();
      onChanged?.();
    } catch (e) { toast(e.message, { type: 'error' }); }
  }
  on(root, 'click', '[data-close], [data-action]', (e, t) => {
    if (t.hasAttribute('data-close')) { close(); return; }
    switch (t.dataset.action) {
      case 'close-drawer': close(); break;
      case 'job-channel': changeChannel(); break;
      case 'select-step': selectStep(t.dataset.stage); break;
      case 'play-release': openVideoPlayer({ ...detail.card, topic: `${detail.card.topic} · bản phát hành v${detail.release.current}` }, detail.release.video); break;
      case 'release-publish': releaseAct('publish'); break;
      case 'release-discard': releaseAct('discard'); break;
      case 'step-history': stepHistory(t.dataset.stage); break;
      case 'edit-step': startEdit(t.dataset.stage); break;
      case 'open-log': openLog(); break;
      case 'toggle-auto': toggleAuto(); break;
      case 'play-final': openVideoPlayer({ ...detail.card }, detail.files.final); break;
      case 'copy-captions': copy(detail.captions, 'Đã sao chép caption.'); break;
      case 'open-publish': openPublishDialog({ id, api, toast, captions: detail.captions }); break;
      case 'copy-cmd': copy(t.dataset.cmd, 'Đã sao chép lệnh — dán vào terminal.'); break;
      case 'job-act': runAction(t); break;
      case 'job-delete': removeJob(); break;
      case 'series-act': seriesAct(t.dataset.series, t.dataset.sact); break;
      default: break;
    }
  });
  // hand editor (ScriptEditor): buttons, live counts, save
  on(root, 'click', '[data-se]', (e, b) => {
    if (!edit) return;
    const op = b.dataset.se;
    if (op === 'cancel') { stopEdit(); return; }
    if (op === 'check') { checkEdit(); return; }
    edit.data = OPS[edit.stage](READ[edit.stage](editForm(), edit.data), op, Number(b.dataset.i), b.dataset.list);
    paintStep();
  });
  on(root, 'input', '[data-se-narration]', (e, ta) => {
    const rate = detail.speaking_rate || 4.75;
    const box = root.querySelector(`[data-se-count="${ta.dataset.seNarration}"]`);
    if (box) box.textContent = `${syllables(ta.value)} âm tiết ≈ ${seconds(ta.value, rate).toFixed(1)}s`;
    const totals = root.querySelector('[data-se-totals]');
    if (totals) setHTML(totals, Totals(readScript(editForm(), edit?.data), rate, detail.brief?.duration_s));
  });
  on(root, 'submit', 'form[data-step-form]', (e) => { e.preventDefault(); checkEdit({ save: true }); });
  // assets tool: hide the music choice for "Chỉ giọng đọc / Chỉ ảnh", say what the button will do
  on(root, 'change', 'form[data-assets-form]', (e, form) => syncAssetsForm(form, detail?.asset_status));
  on(root, 'submit', 'form[data-task-form]', () => { forceRender = true; });
  on(root, 'click', 'form[data-assets-form] [data-asset-pick]', (e, b) => {
    const form = b.closest('form');
    pickImages(form, b.dataset.assetPick);
    syncAssetsForm(form, detail?.asset_status);
  });
  // scene editor: live share of AI-image scenes, "sẽ vẽ lại" next to a scene whose prompt / type changed
  const scenePaint = () => {
    if (edit?.stage !== 'scene_plan') return;
    const plan = readScenePlan(editForm(), edit.data);
    const box = root.querySelector('[data-sp-summary]');
    if (box) setHTML(box, Summary(plan, detail.ai_image_min, detail.character?.name));
    plan.scenes.forEach((x, i) => {
      const tag = root.querySelector(`[data-sp-redraw="${i}"]`);
      const orig = (detail.scene_plan?.scenes || []).find((o) => o.id === x.id);
      const redraw = x.visual_type === 'ai_image' && (!orig || orig.visual_type !== x.visual_type || (orig.prompt || '').trim() !== (x.prompt || '').trim());
      if (tag) { tag.textContent = redraw ? '↻ sẽ vẽ lại' : x.visual_type === 'ai_image' ? 'giữ ảnh' : ''; tag.className = `text-[10px] text-center ${redraw ? 'text-amber-600 dark:text-amber-400' : 'text-gray-400'}`; }
    });
  };
  on(root, 'change', '[data-sp-type]', scenePaint);
  on(root, 'input', '[data-sp-prompt]', scenePaint);
  on(root, 'keydown', '[data-action="select-step"]', (e, t) => {              // steps are role=button: Enter / Space
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selectStep(t.dataset.stage); }
  });
  document.addEventListener('keydown', onKey);
  icons(root);
  load();
  return { close, reload: load };
}
