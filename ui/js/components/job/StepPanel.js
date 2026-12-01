// Detail of ONE pipeline step of a job (docs/STEP-EDIT-PLAN.md, E1): what the step is, its state and who made it,
// what it is waiting for (approve / pick an angle / feedback — when it is the current step), its content, and the
// tools that act on it. Editing by hand comes in E3+; for now: view + redo with the model + the step's own tools.

import { AssetProgress } from './AssetStatus.js';
import { html, cls } from '../../util/html.js';
import { STAGES, timeAgo } from '../../util/format.js';
import { EngineBadge } from '../EngineBadge.js';
import { ApprovalBlocks } from './ApprovalPanel.js';
import { stepState } from './PipelineSteps.js';
import { AgentWait, BriefPanel, CaptionPanel, MediaPanel, ProposalPanel, RenderPanel, ResearchPanel, ScenesPanel, ScriptPanel } from './panels.js';
import { AssetsTool, CharacterTool, CreativeTool, RenderTool, RUNNER_NOTE } from './JobTools.js';
import { ScriptEditor } from './ScriptEditor.js';
import { ScenePlanEditor } from './ScenePlanEditor.js';
import { BriefEditor, CaptionEditor, ProposalEditor, ResearchEditor } from './MoreEditors.js';

// steps with a hand editor (E3 script, E4 scenes, E5 brief / research / góc video / caption)
export const EDITORS = { intake: BriefEditor, research: ResearchEditor, proposal: ProposalEditor, script: ScriptEditor,
  scene_plan: ScenePlanEditor, package: CaptionEditor };

export const STEP_ORDER = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'assets', 'edit', 'compose', 'package'];
const PURPOSE = {
  intake: 'Chủ đề, đối tượng, độ dài, mục tiêu của video.',
  research: 'Các fact có nguồn để kịch bản dựa vào.',
  proposal: '3 góc video; bạn chọn 1 để viết kịch bản.',
  script: 'Lời đọc từng đoạn, chữ trên hình, phụ đề.',
  scene_plan: 'Mỗi cảnh: ảnh AI / thẻ chữ, prompt, góc máy, chuyển động.',
  assets: 'Giọng đọc, ảnh AI, nhạc nền — duyệt bằng contact sheet.',
  edit: 'Ghép cảnh theo thời lượng giọng thật, phụ đề, chữ nổi bật.',
  compose: 'Render final.mp4 + QA tự động (độ dài, âm lượng, khung hình).',
  package: 'Caption + hashtag cho từng nền tảng.',
};

export const artifactOf = (d, stage) => ({ intake: d.brief, research: d.research, proposal: d.proposal, script: d.script,
  scene_plan: d.scene_plan, package: d.captions }[stage]);

// which step to show first: the one waiting / running / next; a finished job opens on the video
export function defaultStep(d) {
  const c = d.card;
  if (c.view === 'done') return 'compose';
  if (c.stage && STEP_ORDER.includes(c.stage)) return c.stage;
  return (d.stages || []).find((s) => s.status !== 'completed')?.stage || 'intake';
}

// the old tab ids (links like #/videos/0001?tab=script) → steps
export const TAB_TO_STEP = { overview: 'intake', script: 'script', scenes: 'scene_plan', media: 'assets', captions: 'package' };

function Content(d, stage) {
  switch (stage) {
    case 'intake': return BriefPanel(d);
    case 'research': return ResearchPanel(d);
    case 'proposal': return ProposalPanel(d);
    case 'script': return ScriptPanel(d);
    case 'scene_plan': return ScenesPanel(d);
    case 'assets': return html`${AssetProgress(d.asset_status?.progress)}${MediaPanel(d, { video: false })}`;   // run in progress first
    case 'edit': return d.files?.final || d.render
      ? html`<p class="text-sm text-gray-600 dark:text-gray-400">Đã dựng — xem kết quả ở bước <button data-action="select-step" data-stage="compose" class="text-indigo-500 hover:underline">Render</button>.</p>`
      : html`<p class="text-sm text-gray-500 italic">Chưa dựng. Dựng và Render chạy cùng một lần bấm Render.</p>`;
    case 'compose': return RenderPanel(d);
    case 'package': return CaptionPanel(d);
    default: return '';
  }
}

function Tools(d, stage, { characters = [], engines = null } = {}) {
  if (d.card.via === 'line' && d.agent?.stage === stage) return AgentWait(d);   // this step waits for the agent chat: the prompt
  if (d.card.via === 'line') return RUNNER_NOTE;
  const t = [];
  if (['intake', 'research', 'proposal', 'script', 'scene_plan', 'package'].includes(stage)) t.push(CreativeTool(d, stage, engines));
  if (stage === 'intake' || stage === 'scene_plan') t.push(CharacterTool(d, characters));
  if (stage === 'assets') t.push(AssetsTool(d));
  if (stage === 'edit' || stage === 'compose') t.push(RenderTool(d));
  return t.length ? html`<div class="grid gap-3 lg:grid-cols-2">${t}</div>` : '';
}

// edit = {stage, data}: that step shows its editor (working copy kept by JobDrawer) instead of its content + tools
export function StepPanel(d, stage, { characters = [], engines = null, runnerBusy = false, edit = null } = {}) {
  const s = (d.stages || []).find((x) => x.stage === stage) || { stage };
  const c = d.card;
  const [, icon, label] = stepState(s, c.stage, runnerBusy);
  const local = c.via !== 'line';
  const waiting = c.view === 'review' && c.stage === stage;
  const blocks = waiting ? ApprovalBlocks(d) : [];
  return html`
    <section data-part="step" class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
      <header class="px-4 py-3 border-b border-gray-200 dark:border-gray-800 space-y-1">
        <div class="flex flex-wrap items-center gap-2">
          <h4 class="font-semibold text-gray-900 dark:text-gray-100">${STEP_ORDER.indexOf(stage) + 1}. ${STAGES[stage] || stage}</h4>
          <span class="inline-flex items-center gap-1 text-xs text-gray-500"><i data-lucide="${icon}" class="w-3.5 h-3.5"></i>${label}</span>
          ${EngineBadge(stage, s.status ? s.engine : null, local ? { engine: 'local', model: s.planned?.engine === 'local' ? s.planned.model : '' } : (s.planned || 'claude'), { small: false })}
          ${s.updated ? html`<span class="text-xs text-gray-400">· ${timeAgo(Date.parse(s.updated) / 1000)}</span>` : ''}
          <span class="flex-1"></span>
          ${EDITORS[stage] && !edit && artifactOf(d, stage) && !(runnerBusy && c.stage === stage) ? html`<button data-action="edit-step" data-stage="${stage}" class="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-indigo-500/50 text-indigo-600 dark:text-indigo-300 hover:bg-indigo-500/10"><i data-lucide="pencil" class="w-3.5 h-3.5"></i>Sửa tay</button>` : ''}
          ${s.versions ? html`<button data-action="step-history" data-stage="${stage}" class="inline-flex items-center gap-1 text-xs text-indigo-500 hover:underline"><i data-lucide="history" class="w-3.5 h-3.5"></i>Lịch sử (${s.versions})</button>` : ''}
        </div>
        <p class="text-xs text-gray-500">${PURPOSE[stage] || ''}${s.feedback ? html` · <span class="text-gray-400">Ghi chú: ${s.feedback}</span>` : ''}${s.reason ? html` · <span class="text-red-500">Lý do: ${s.reason}</span>` : ''}</p>
      </header>
      <div class="p-4 space-y-4">
        ${blocks.length ? html`<div class="${cls('rounded-lg border p-3 space-y-3', 'border-amber-500/40 bg-amber-500/5')}">${blocks}</div>` : ''}
        ${edit && edit.stage === stage ? EDITORS[stage](d, edit.data) : html`${Content(d, stage)}${Tools(d, stage, { characters, engines })}`}
      </div>
    </section>`;
}
