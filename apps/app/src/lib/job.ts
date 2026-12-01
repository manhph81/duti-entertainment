// What a job page says and offers (JobDrawer.js, StepPanel.js, PipelineSteps.js, ReleaseBar.js of the old UI) as pure
// functions: the components only draw what these return, the tests check the words.
import type { JobDetail, QueueInfo, ReleaseInfo, StageRow } from '@/api/types';

import { stageLabel } from './format';

export const STEP_ORDER = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'assets', 'edit', 'compose', 'package'];
export const CREATIVE = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'package', 'animation_plan'];
const FINISHED = new Set(['done', 'failed', 'cancelled']);

export const PURPOSE: Record<string, string> = {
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

/** pipelines/animation.yaml: what each step of a cartoon job does (compose ≠ render: page first, then the video) */
const ANIM_PURPOSE: Record<string, string> = {
  animation_plan: 'Mỗi câu thoại: ai nói, ở cảnh nào, phông nào, mặt / tay / hành động.',
  voices: 'Giọng từng nhân vật đọc từng câu (VieNeu) — đổi giọng nhân vật rồi đọc lại.',
  compose: 'Dựng trang hoạt hình (HTML) từ nhân vật rối + phông + giọng — xem thử được, chưa phải video.',
  render: 'Quay trang đã dựng thành final.mp4 + nhạc nền, QA tự động (độ dài, âm lượng, khung hình).',
};

/** pipelines/story-dub.yaml (ADR-0059): a written story read word for word over a YouTube video without its voice */
const DUB_PURPOSE: Record<string, string> = {
  source: 'Tải video nền + tách lời gốc (Tách beat) — nghe tiếng đã tách và phần đã bỏ rồi duyệt; còn lời thì tách lại bằng model khác.',
  lines: 'Truyện chia thành khúc đọc (≤ 45 âm tiết): chữ hiện trên phụ đề giữ nguyên, chữ đọc viết số bằng chữ — sửa chữ đọc rồi duyệt.',
  voices: 'Giọng AI đọc từng khúc (VieNeu, giọng của job).',
  align: 'Thời điểm từng âm tiết (Whisper) cho phụ đề karaoke.',
  render: 'Lặp / cắt video theo độ dài lời, khung, phụ đề karaoke, trộn tiếng nền → final.mp4 + QA. Duyệt bản cuối.',
  package: 'Caption + hashtag, ghi nguồn video gốc và nhãn giọng AI.',
};

export const purposeOf = (stage: string, pipeline?: string | null) =>
  (pipeline === 'animation' ? ANIM_PURPOSE[stage] : pipeline === 'story-dub' ? DUB_PURPOSE[stage] : undefined) ?? PURPOSE[stage] ?? '';

/** the old tab ids (links like #/videos/0001?tab=script) → steps */
export const TAB_TO_STEP: Record<string, string> = { overview: 'intake', script: 'script', scenes: 'scene_plan', media: 'assets', captions: 'package' };

export const isFinished = (view: string) => FINISHED.has(view);
export const isLocal = (d: Pick<JobDetail, 'card'>) => d.card.via !== 'line';
/** the runner works on (or is about to start / waits for the agent on) a job: a UI task on its folder is refused (409) */
export const runnerOwns = (state: string | null | undefined) => ['running', 'queued', 'waiting_agent'].includes(state ?? '');

export type StepTone = 'passed' | 'waiting' | 'active' | 'failed' | 'next' | 'todo';

const STATUS: Record<string, [StepTone, string]> = {
  completed: ['passed', 'Xong'],
  awaiting_human: ['waiting', 'Chờ duyệt'],
  in_progress: ['active', 'Đang làm'],
  failed: ['failed', 'Lỗi'],
  paused: ['failed', 'Tạm dừng'],
};

/** state of one step in the strip: tone + words */
export function stepState(s: Pick<StageRow, 'stage' | 'status'>, current: string | null, runnerBusy: boolean): [StepTone, string] {
  const known = s.status ? STATUS[s.status] : undefined;
  if (known) return known;
  if (s.stage === current) return runnerBusy ? ['active', 'Đang làm'] : ['next', 'Tiếp theo'];
  return ['todo', 'Chưa làm'];
}

/** the steps of this job, in order: its pipeline's (a cartoon has animation_plan / voices / render), else the 9 of shorts */
export const stepsOf = (d: Pick<JobDetail, 'stages'>): string[] => (d.stages?.length ? d.stages.map((s) => s.stage) : STEP_ORDER);

/** ?step= of the URL when it is a step of this job (a cartoon's animation_plan too), else null */
export const pickStep = (d: Pick<JobDetail, 'stages'>, step: string | null | undefined): string | null =>
  step && stepsOf(d).includes(step) ? step : null;

/** which step to show first: the one waiting / running / next; a finished job opens on the video */
export function defaultStep(d: Pick<JobDetail, 'card' | 'stages'>): string {
  const c = d.card;
  const steps = stepsOf(d);
  if (c.view === 'done') return steps.includes('render') ? 'render' : 'compose';   // cartoon: the video is step Render video
  if (c.stage && steps.includes(c.stage)) return c.stage;
  return (d.stages ?? []).find((s) => s.status !== 'completed')?.stage ?? 'intake';
}

/** the artifact a step makes (null = not made yet) */
export function artifactOf(d: JobDetail, stage: string): unknown {
  const m: Record<string, unknown> = { intake: d.brief, research: d.research, proposal: d.proposal, script: d.script,
    scene_plan: d.scene_plan, package: d.captions };
  return m[stage] ?? null;
}

export type EngineKey = 'claude' | 'local' | 'chat' | 'human' | 'tool';
export const ENGINE_LABEL: Record<EngineKey, string> = { claude: 'Claude', local: 'Model local', chat: 'Agent chat', human: 'Bạn sửa', tool: 'Máy' };

/** api:<account>:google/gemini-3.5-flash → gemini-3.5-flash; Ollama "qwen3:14b" stays */
export const shortModel = (m: string | null | undefined) => (m && m.startsWith('api:') ? m.split(':').slice(2).join(':').split('/').pop() ?? '' : m ?? '');

/**
 * Who did / will do a step (EngineBadge.stageEngine): creative steps done → what really made them; not done → the
 * runner's mode (runner jobs) or the local model (jobs made on this machine). Other steps: the machine (no chat model).
 */
export function stageEngine(s: StageRow, local: boolean, mode: string): { key: EngineKey; label: string; actual: boolean } {
  const label = (key: EngineKey, model?: string) => ({ key, label: key !== 'tool' && model ? shortModel(model) : ENGINE_LABEL[key] });
  if (!CREATIVE.includes(s.stage)) return { ...label('tool'), actual: false };
  const made = s.status ? s.engine : null;
  if (made?.engine && made.engine in ENGINE_LABEL) return { ...label(made.engine as EngineKey, made.model), actual: true };
  if (local) {
    const p = typeof s.planned === 'object' && s.planned?.engine === 'local' ? s.planned.model : '';
    return { ...label('local', p), actual: false };
  }
  const p = typeof s.planned === 'object' && s.planned ? s.planned : { engine: (s.planned as string | null) || mode, model: '' };
  const key = (p.engine in ENGINE_LABEL ? p.engine : 'claude') as EngineKey;
  return { ...label(key, p.model), actual: false };
}

/** Why a queued job waits (QueueLine): which step runs next and what blocks it. */
export function queueText(q: QueueInfo | null | undefined, stage: string): string {
  if (!q) return `Đang chờ tới lượt (bước ${stage}).`;
  const next = stageLabel(q.next) || stage;
  if (q.agent && !q.next) return 'Đã xong mọi bước — đang hoàn tất và gửi video qua LINE (vài giây).';
  if (q.agent) return `Sắp giao bước ${next} cho agent chat (vài giây).`;
  const why = q.blocked === 'task' ? 'một tác vụ trên UI đang làm job này'
    : q.blocked === 'orphan' ? 'còn tiến trình ngoài gateway của job này (Trạng thái → Dừng)'
    : q.blocked === 'gpu' ? 'GPU đang bận (tác vụ / Lab / tiến trình khác)'
    : q.busy ? `runner đang bận #${q.busy.job}${q.busy.stage ? ` · ${stageLabel(q.busy.stage)}` : ''} (làm 1 việc một lúc)`
    : '';
  const ahead = (q.ahead ?? []).length ? ` · trước nó còn ${q.ahead!.map((j) => `#${j}`).join(', ')}` : '';
  return `⏳ Xếp hàng: bước tiếp theo ${next}${why ? ` — chờ vì ${why}` : ' — sắp chạy'}${ahead}. Tới lượt sẽ tự chạy, không cần bấm gì.`;
}

export interface TaskAction {
  kind: 'stage_run' | 'assets' | 'render';
  params: Record<string, string>;
  label: string;
  disabled?: boolean;
}

/** a button that hands the job to the runner (which uses the engine picked for the job) instead of starting a task */
export interface RunnerAction {
  act: 'resume' | 'reopen';
  label: string;
}

export interface NextStepInfo {
  tone: 'indigo' | 'amber' | 'red' | 'emerald';
  text: string;
  /** show the failure block (label, failed checks, hints, fixes) under the text */
  failure: boolean;
  action: TaskAction | RunnerAction | null;
  /** the same thing as a command, for a terminal */
  cmd: string;
}

/** A cartoon step the runner leaves to the native machine (Docker stack, ADR-0038 — runner `_wait_native`). */
export const NATIVE_STEP: Record<string, string> = { voices: 'voices', render: 'job-render' };

export const nativeStepCmd = (d: JobDetail): string | null =>
  d.card.reason === 'native_step' && d.card.stage && NATIVE_STEP[d.card.stage]
    ? `./scripts/anim.sh ${NATIVE_STEP[d.card.stage]} ${d.card.id}` : null;

/** engine picked for a step (engine_plan of the job > config), as the API resolved it */
export const plannedEngine = (d: Pick<JobDetail, 'stages'>, stage: string | null | undefined): string => {
  const p = (d.stages ?? []).find((s) => s.stage === stage)?.planned;
  return (typeof p === 'object' ? p?.engine : p) ?? '';
};

/** `stage.sh` (task stage_run) only knows local models: said next to its buttons when the job is set to Claude (ADR-0067) */
export const LOCAL_ONLY_NOTE = 'Job đang đặt Claude, nhưng nút này luôn dùng model local. Muốn dùng Claude: giao cho runner (Chạy tiếp / Mở lại job).';

/** What the job needs next, in words + the button doing it (NextStep of JobDrawer.js). null = nothing to say. */
export function nextStep(d: JobDetail): NextStepInfo | null {
  const c = d.card;
  const id = c.id;
  const stage = stageLabel(c.stage, d.brief?.pipeline);
  const local = isLocal(d);
  const out: NextStepInfo = { tone: 'indigo', text: '', failure: false, action: null, cmd: '' };
  if (c.view === 'done' && !d.release?.draft) return null;
  const native = nativeStepCmd(d);
  if (native) {
    return { ...out, tone: 'amber', cmd: native,
      text: `Bước ${stage} chạy trên máy (native) — chạy lệnh bên dưới trong terminal của máy, xong bấm Chạy tiếp. Không cần duyệt.` };
  }
  if (d.release?.draft && d.release.all_done) {
    return { ...out, tone: 'emerald', text: `Bản nháp v${d.release.draft.v} đã làm xong mọi bước — xem lại rồi bấm Duyệt & phát hành ở trên.` };
  }
  if (c.view === 'review') {
    out.tone = 'amber';
    out.text = `Đang chờ bạn duyệt bước ${stage} — xem và duyệt ở bước đó bên dưới.`;
    out.cmd = local ? `./scripts/stage.sh approve ${id}${c.stage === 'proposal' ? ` --angle ${d.proposal?.selected_concept || 'a1'}` : ''}` : `LINE: duyệt #${id}`;
  } else if (c.view === 'failed') {
    out.tone = 'red';
    out.failure = true;
    out.text = `Lỗi ở bước ${stage}${d.failure ? '' : `${d.store?.reason ? ` (${d.store.reason})` : ''} — xem Nhật ký.`}`;
    if (local && c.stage && CREATIVE.includes(c.stage) && plannedEngine(d, c.stage) === 'claude') {
      out.action = { act: 'resume', label: `Chạy lại ${stage} bằng Claude` };
    } else if (local && c.stage && CREATIVE.includes(c.stage)) {
      out.action = { kind: 'stage_run', params: { job: id, stage: c.stage }, label: `Chạy lại ${stage}` };
      out.cmd = `./scripts/stage.sh run ${id} ${c.stage}`;
    } else if (local && c.stage === 'assets') {
      out.action = { kind: 'assets', params: { job: id }, label: 'Chạy lại: tạo phần còn thiếu' };
      out.cmd = `./scripts/assets.sh ${id}`;
    } else if (local && (c.stage === 'edit' || c.stage === 'compose')) {
      out.action = { kind: 'render', params: { job: id }, label: 'Render lại', disabled: !d.assets };
      out.cmd = `./scripts/render.sh ${id}`;
    } else if (!local) {
      if (!(d.failure?.hints ?? []).length) out.text += ' Bấm Chạy tiếp ở trên.';
      out.cmd = `LINE: resume #${id}`;
    }
  } else if (c.view === 'paused') {
    out.tone = 'amber';
    out.failure = !!d.failure;
    out.text = `Tạm dừng ở bước ${stage}${d.failure ? '' : '.'}`;
  } else if (c.view === 'running') {
    out.text = `Runner đang làm bước ${stage}…`;
  } else if (c.view === 'pending' && d.agent) {
    out.tone = 'amber';
    out.text = `Đang chờ agent chat làm bước ${stageLabel(d.agent.stage)} — chép prompt ở khung trên, dán vào agent chat.`;
  } else if (c.view === 'pending') {
    out.text = queueText(d.queue, stage);
  } else {
    const cancelled = c.view === 'cancelled';
    out.text = cancelled ? `Job đã huỷ — còn dở ở bước ${stage}.` : `Bước tiếp theo: ${stage}.`;
    if (c.stage && CREATIVE.includes(c.stage) && plannedEngine(d, c.stage) === 'claude') {
      out.text += ' Runner làm bước này bằng Claude, rồi làm tiếp các bước sau.';
      out.action = cancelled ? { act: 'reopen', label: 'Mở lại job · chạy bằng Claude' } : { act: 'resume', label: `Làm ${stage} bằng Claude` };
    } else if (c.stage && CREATIVE.includes(c.stage)) {
      out.action = { kind: 'stage_run', params: { job: id }, label: `Làm ${stage} bằng model local` };
      out.cmd = `./scripts/stage.sh run ${id}`;
    } else if (c.stage === 'assets') {
      out.action = { kind: 'assets', params: { job: id }, label: 'Tạo giọng · ảnh · nhạc' };
      out.cmd = `./scripts/assets.sh ${id}`;
    } else if (c.stage === 'edit' || c.stage === 'compose') {
      out.action = { kind: 'render', params: { job: id }, label: 'Render video' };
      out.cmd = `./scripts/render.sh ${id}`;
    }
  }
  return out;
}

/** the number the next draft gets */
export const nextDraft = (r: Pick<ReleaseInfo, 'releases'>) => Math.max(0, ...r.releases.map((x) => x.v)) + 1;

/** before "Làm lại <bước>": which later steps (done now) become "chưa làm", and whether a draft opens ('' = nothing to say) */
export function redoConfirm(d: Pick<JobDetail, 'stages' | 'release'> & { brief?: JobDetail['brief'] }, stage: string): string {
  const steps = stepsOf(d);
  const later = steps.slice(steps.indexOf(stage) + 1)
    .filter((st) => (d.stages ?? []).find((s) => s.stage === st)?.status)
    .map((st) => stageLabel(st, d.brief?.pipeline));
  const r = d.release;
  const draft = !r || r.draft ? '' : r.current ? `Job đã phát hành v${r.current} → mở bản nháp v${nextDraft(r)}; v${r.current} vẫn xem / tải được.`
    : r.all_done ? 'Job đã xong → bản hiện tại được giữ làm bản phát hành v1, mở bản nháp v2.' : '';
  if (!later.length && !draft) return '';
  return [`Làm lại ${stageLabel(stage, d.brief?.pipeline)}.`, later.length ? `Các bước sau sẽ thành "chưa làm": ${later.join(', ')} (file cũ được giữ trong lịch sử).` : '', draft]
    .filter(Boolean).join('\n');
}

/** the params of a task form: empty values left out (repeated names were joined by "," in the old UI) */
export function taskParams(values: Record<string, string | boolean | string[] | null | undefined>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(values)) {
    const s = Array.isArray(v) ? v.filter(Boolean).join(',') : v === true ? '1' : typeof v === 'string' ? v.trim() : '';
    if (s) out[k] = s;
  }
  return out;
}
