import { defaultStep, nextStep, pickStep, queueText, redoConfirm, shortModel, stageEngine, stepState, taskParams } from '../job';

import { job, stages } from './fixtures';

test('stepState: status first, then the current step (running or next), else not done', () => {
  expect(stepState({ stage: 'script', status: 'completed' }, 'scene_plan', false)).toEqual(['passed', 'Xong']);
  expect(stepState({ stage: 'proposal', status: 'awaiting_human' }, 'proposal', false)).toEqual(['waiting', 'Chờ duyệt']);
  expect(stepState({ stage: 'assets', status: null }, 'assets', true)).toEqual(['active', 'Đang làm']);
  expect(stepState({ stage: 'assets', status: null }, 'assets', false)).toEqual(['next', 'Tiếp theo']);
  expect(stepState({ stage: 'package', status: null }, 'assets', false)).toEqual(['todo', 'Chưa làm']);
});

test('defaultStep: done → the video, else the current stage, else the first step not done', () => {
  expect(defaultStep(job({}, { view: 'done', stage: null }))).toBe('compose');
  expect(defaultStep(job({}, { stage: 'script' }))).toBe('script');
  expect(defaultStep(job({ stages: stages(4) }, { stage: null }))).toBe('scene_plan');
});

test('queueText: what the queued job waits for, like QueueLine', () => {
  expect(queueText(null, 'Kịch bản')).toBe('Đang chờ tới lượt (bước Kịch bản).');
  expect(queueText({ agent: true }, 'Caption')).toMatch(/Đã xong mọi bước/);
  expect(queueText({ next: 'assets', busy: { job: '0005', stage: 'compose' }, ahead: ['0004'] }, 'x'))
    .toBe('⏳ Xếp hàng: bước tiếp theo Giọng · ảnh · nhạc — chờ vì runner đang bận #0005 · Render (làm 1 việc một lúc) · trước nó còn #0004. Tới lượt sẽ tự chạy, không cần bấm gì.');
  expect(queueText({ next: 'script', blocked: 'gpu' }, 'x')).toMatch(/chờ vì GPU đang bận/);
  expect(queueText({ next: 'script' }, 'x')).toMatch(/— sắp chạy\./);
});

test('nextStep: review on LINE → approve in the step + the LINE command', () => {
  const n = nextStep(job());
  expect(n).toMatchObject({ tone: 'amber', action: null, cmd: 'LINE: duyệt #0006' });
  expect(n?.text).toBe('Đang chờ bạn duyệt bước Góc video — xem và duyệt ở bước đó bên dưới.');
});

test('nextStep: local job in review of proposal → stage.sh approve with the recommended angle', () => {
  expect(nextStep(job({}, { via: 'local' }))?.cmd).toBe('./scripts/stage.sh approve 0006 --angle a1');
});

test('nextStep: failed local job → the button that redoes the failed step', () => {
  expect(nextStep(job({}, { via: 'local', view: 'failed', stage: 'script' }))?.action)
    .toEqual({ kind: 'stage_run', params: { job: '0006', stage: 'script' }, label: 'Chạy lại Kịch bản' });
  expect(nextStep(job({}, { via: 'local', view: 'failed', stage: 'compose' }))?.action).toMatchObject({ kind: 'render', disabled: true });
  const line = nextStep(job({ store: { state: 'failed', reason: 'qa_failed', updated: 0 } }, { view: 'failed', stage: 'compose' }));
  expect(line?.text).toBe('Lỗi ở bước Render (qa_failed) — xem Nhật ký. Bấm Chạy tiếp ở trên.');
  expect(line?.cmd).toBe('LINE: resume #0006');
});

test('nextStep: draft job on this machine → the button of its next step; done → nothing', () => {
  expect(nextStep(job({}, { via: 'local', view: 'draft', stage: 'assets' }))?.action).toMatchObject({ kind: 'assets', label: 'Tạo giọng · ảnh · nhạc' });
  expect(nextStep(job({}, { view: 'done' }))).toBeNull();
  const draft = job({ release: { current: 1, releases: [{ v: 1, at: '', by: 'human', note: '' }], draft: { v: 2, from: 1 }, all_done: true, left: [] } }, { view: 'done' });
  expect(nextStep(draft)).toMatchObject({ tone: 'emerald', text: 'Bản nháp v2 đã làm xong mọi bước — xem lại rồi bấm Duyệt & phát hành ở trên.' });
});

test('nextStep: a creative step set to Claude goes to the runner, never to the local-model task (ADR-0067)', () => {
  const rows = (engine: string) => stages(8, { planned: { engine, model: '' } });
  const at = (engine: string, view: 'cancelled' | 'draft' | 'failed', via: 'line' | 'local' = 'line') => nextStep(job({ stages: rows(engine) }, { view, via, stage: 'package' }));
  expect(at('claude', 'cancelled')?.action).toEqual({ act: 'reopen', label: 'Mở lại job · chạy bằng Claude' });
  expect(at('claude', 'cancelled')?.text).toMatch(/^Job đã huỷ — còn dở ở bước/);
  expect(at('claude', 'draft', 'local')?.action).toMatchObject({ act: 'resume' });
  expect(at('claude', 'failed', 'local')?.action).toMatchObject({ act: 'resume' });
  expect(at('local', 'cancelled')?.action).toMatchObject({ kind: 'stage_run' });
  expect(at('local', 'draft', 'local')?.action).toMatchObject({ kind: 'stage_run' });
});

test('redoConfirm: later steps done become "chưa làm"; a released job opens a draft', () => {
  const d = job({ stages: stages(6) });
  expect(redoConfirm(d, 'script')).toBe('Làm lại Kịch bản.\nCác bước sau sẽ thành "chưa làm": Cảnh, Giọng · ảnh · nhạc (file cũ được giữ trong lịch sử).');
  expect(redoConfirm(job({ stages: stages(2) }), 'research')).toBe('');
  const rel = job({ stages: stages(2), release: { current: 1, releases: [{ v: 1, at: '', by: 'human', note: '' }], draft: null, all_done: true, left: [] } });
  expect(redoConfirm(rel, 'research')).toMatch(/Job đã phát hành v1 → mở bản nháp v2/);
});

test('stageEngine: done steps say who made them, the others who will', () => {
  expect(stageEngine({ stage: 'assets', status: null }, false, 'claude')).toMatchObject({ key: 'tool', label: 'Máy' });
  expect(stageEngine({ stage: 'script', status: 'completed', engine: { engine: 'local', model: 'qwen3:14b' } }, false, 'claude'))
    .toEqual({ key: 'local', label: 'qwen3:14b', actual: true });
  expect(stageEngine({ stage: 'script', status: null }, false, 'chat')).toEqual({ key: 'chat', label: 'Agent chat', actual: false });
  expect(stageEngine({ stage: 'script', status: null }, true, 'claude')).toMatchObject({ key: 'local', label: 'Model local' });
  expect(shortModel('api:acc:google/gemini-3.5-flash')).toBe('gemini-3.5-flash');
});

test('taskParams: empty values left out, lists joined by ",", true → "1"', () => {
  expect(taskParams({ job: '0006', only: '', music: 'ai', force: true, auto: false, redo: ['s03', 's07'], feedback: '  ' }))
    .toEqual({ job: '0006', music: 'ai', force: '1', redo: 's03,s07' });
});

test('nextStep: a cartoon step left to the native machine (Docker, ADR-0038) → its command + Chạy tiếp, never an approval', () => {
  const brief = { topic: 'Rùa', pipeline: 'animation' };
  const n = nextStep(job({ brief }, { stage: 'render', reason: 'native_step', id: '0008' }));
  expect(n).toMatchObject({ tone: 'amber', action: null, cmd: './scripts/anim.sh job-render 0008' });
  expect(n?.text).toMatch(/^Bước Render video chạy trên máy \(native\).*Chạy tiếp\. Không cần duyệt\.$/);
  expect(nextStep(job({ brief }, { stage: 'voices', reason: 'native_step', id: '0008' }))?.cmd).toBe('./scripts/anim.sh voices 0008');
  expect(nextStep(job({ brief }, { stage: 'render', id: '0008' }))?.text).toMatch(/^Đang chờ bạn duyệt bước Render video/);   // a real approval
});

test('?step= of a cartoon job (animation_plan, voices, render) opens that step; a finished cartoon opens on Render video', () => {
  const steps = ['intake', 'research', 'proposal', 'script', 'animation_plan', 'voices', 'compose', 'render', 'package'];
  const d = job({ stages: steps.map((stage) => ({ stage, status: 'completed' })) }, { view: 'done', stage: null });
  expect(pickStep(d, 'animation_plan')).toBe('animation_plan');
  expect(pickStep(d, 'scene_plan')).toBeNull();                                  // not a step of this job
  expect(pickStep(d, undefined)).toBeNull();
  expect(defaultStep(d)).toBe('render');
  expect(defaultStep(job({}, { view: 'done', stage: null }))).toBe('compose');   // shorts: the video is step Render
  const msg = redoConfirm({ ...d, brief: { topic: 'Rùa', pipeline: 'animation' }, release: null }, 'animation_plan');
  expect(msg).toContain('Làm lại Phân cảnh.');
  expect(msg).toContain('Giọng đọc, Dựng trang, Render video, Caption');
});
