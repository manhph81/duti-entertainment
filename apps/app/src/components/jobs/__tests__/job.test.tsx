import { fireEvent, render, screen } from '@testing-library/react-native';

import { card, job, stages } from '@/lib/__tests__/fixtures';
import { useFeedback, toast, confirm } from '@/stores/feedback';

import { activeJobs } from '../../../../app/queue';
import { readQuery } from '../../../../app/videos/index';
import { actionConfirm } from '../../../../app/videos/[id]';
import { NextStepBox } from '../JobHeader';
import { MediaPanel, ScenesPanel } from '../JobPanels';
import { ApprovalBlocks, PipelineSteps, StepPanel, type JobOps } from '../StepPanel';
import { cleanLog } from '../TaskLogHost';

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), canGoBack: () => false, setParams: jest.fn() }),
  useLocalSearchParams: () => ({}),
}));

// capability of a task (ADR-0011 layer 4): on unless a test turns it off
const mockTaskOff = jest.fn((_kind: string) => '');
jest.mock('@/queries/system', () => ({ ...jest.requireActual('@/queries/system'), useTaskOff: (k: string) => mockTaskOff(k) }));
jest.mock('@/components/library/VramButton', () => ({ VramButton: () => null }));   // its own query (capabilities)

const ops = (): JobOps & { act: jest.Mock; run: jest.Mock } => ({
  act: jest.fn(async () => {}), run: jest.fn(async () => null), acting: false, running: false,
});

test('proposal waiting on LINE: pick an angle, or send feedback', async () => {
  const o = ops();
  await render(<ApprovalBlocks d={job()} ops={o} />);
  expect(screen.getByText('a1 · Đội dọn rác ⭐ đề xuất')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('pick-a2'));
  await fireEvent.changeText(screen.getByTestId('feedback-text'), 'hook mạnh hơn');
  await fireEvent.press(screen.getByTestId('feedback-send'));
  expect(o.act.mock.calls).toEqual([[{ action: 'pick', angle: 'a2' }], [{ action: 'feedback', text: 'hook mạnh hơn' }]]);
});

test('assets waiting, job made here: "Duyệt → render" approves then renders', async () => {
  const o = ops();
  await render(<ApprovalBlocks d={job({}, { via: 'local', stage: 'assets' })} ops={o} />);
  await fireEvent.press(screen.getByTestId('approve'));
  expect(o.act).toHaveBeenCalledWith({ action: 'approve' }, { then: 'render' });
});

test('local step waiting: redo with the local model is a stage_run task (feedback + tự duyệt)', async () => {
  const o = ops();
  await render(<ApprovalBlocks d={job({}, { via: 'local', stage: 'script' })} ops={o} />);
  await fireEvent.press(screen.getByText('tự duyệt nếu QA đạt'));
  await fireEvent.press(screen.getByTestId('redo-script'));
  expect(o.run).toHaveBeenCalledWith('stage_run', { job: '0006', stage: 'script', auto: '1' }, undefined);
});

test('no local model in this profile (ai.local off): the redo is hidden, the reason shown (ADR-0011 layer 4)', async () => {
  mockTaskOff.mockImplementation((k) => (k === 'stage_run' ? 'Bản hosting không có Ollama / local-ai-agent.' : ''));
  const o = ops();
  await render(<ApprovalBlocks d={job({}, { via: 'local', stage: 'script' })} ops={o} />);
  expect(screen.queryByTestId('redo-script')).toBeNull();
  expect(screen.getByTestId('cap-off')).toBeTruthy();
  expect(screen.getByText(/Bản hosting không có Ollama/)).toBeTruthy();
  mockTaskOff.mockImplementation(() => '');
});

test('a failure: its checks, hints and ways out; a fix goes through the action', async () => {
  const o = ops();
  const d = job({ failure: { label: 'QA video chưa đạt', lines: ['Độ dài 75s > 60s'], hints: ['Rút kịch bản'],
    fixes: [{ id: 'voice_faster', label: 'Đọc nhanh hơn', cost: '0 token', time: '2 phút', effect: 'Giọng nhanh 10%', recommended: true }] } },
  { view: 'failed', stage: 'compose' });
  await render(<NextStepBox d={d} ops={o} />);
  expect(screen.getByText('✘ Độ dài 75s > 60s')).toBeTruthy();
  expect(screen.getByText('💡 Rút kịch bản')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('fix-voice_faster'));
  expect(o.act).toHaveBeenCalledWith({ action: 'fix', fix: 'voice_faster' });
  expect(actionConfirm(d, { action: 'fix', fix: 'voice_faster' })).toEqual({ title: 'Đọc nhanh hơn?', text: 'Giọng nhanh 10%', confirmLabel: 'Làm cách này', danger: false });
});

test('actionConfirm: cancel always asks, pause only while running, approve never', () => {
  expect(actionConfirm(job(), { action: 'cancel' })).toMatchObject({ title: 'Huỷ job #0006?', danger: true });
  expect(actionConfirm(job({}, { view: 'running' }), { action: 'pause' })?.title).toBe('Tạm dừng job #0006?');
  expect(actionConfirm(job(), { action: 'pause' })).toBeNull();
  expect(actionConfirm(job(), { action: 'approve' })).toBeNull();
});

test('steps strip: 9 steps with their state; pressing one selects it', async () => {
  const onSelect = jest.fn();
  await render(<PipelineSteps d={job({ stages: stages(3, { status: null }) }, { stage: 'scene_plan' })} selected="scene_plan" onSelect={onSelect} runnerBusy mode="claude" />);
  expect(screen.getByLabelText('1. Brief: Xong')).toBeTruthy();
  expect(screen.getByLabelText('4. Kịch bản: Chưa làm')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('step-script'));
  expect(onSelect).toHaveBeenCalledWith('script');
});

test('step panel of a runner job: content + the runner note; of a local job: the tools', async () => {
  // the runner works on it: no redo tool, a note (between steps a runner job gets the tools too — anim-steps.test.tsx)
  await render(<StepPanel d={job({}, { state: 'running' })} ops={ops()} stage="research" runnerBusy mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByText('Science 2013', { exact: false })).toBeTruthy();
  expect(screen.getByText(/Runner đang làm job này/)).toBeTruthy();
  await render(<StepPanel d={job({}, { state: 'running' })} ops={ops()} stage="edit" runnerBusy mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByText(/Job do runner điều khiển/)).toBeTruthy();
  const o = ops();
  await render(<StepPanel d={job({ assets: { complete: true } }, { via: 'local', view: 'draft', stage: 'compose' })} ops={o} stage="compose" runnerBusy={false} mode="local" onSelect={jest.fn()} />);
  await fireEvent.press(screen.getByTestId('run-render'));
  expect(o.run).toHaveBeenCalledWith('render', { job: '0006' });
});

test('Giọng · ảnh · nhạc of a job the runner holds (chờ agent chat, job 0053): the voice in use + pause to change it', async () => {
  const voice = { provider: 'vieneu', voice: 'Trúc Ly', source: 'config', character: null, character_voice: null, config_voice: 'Trúc Ly',
    total: 15, ok: ['s01'], missing: [], stale: [], made_with: null };
  const o = ops();
  await render(<StepPanel d={job({ asset_status: { voice } as never }, { state: 'waiting_agent', view: 'pending', stage: 'package' })} ops={o}
    stage="assets" runnerBusy={false} mode="chat" onSelect={jest.fn()} />);
  expect(screen.getByTestId('voice-locked-now')).toBeTruthy();
  expect(screen.getByText('Trúc Ly')).toBeTruthy();
  expect(screen.getByText(/Job đang chờ agent chat/)).toBeTruthy();
  expect(screen.queryByTestId('run-assets')).toBeNull();
  await fireEvent.press(screen.getByTestId('voice-pause'));
  expect(o.act).toHaveBeenCalledWith({ action: 'pause' });
  // paused: the full tool with the voice picker of this job
  await render(<StepPanel d={job({ asset_status: { voice } as never, voice_options: [{ id: 'Hải Đăng', label: 'Hải Đăng' }] }, { state: 'paused', view: 'paused', stage: 'package' })}
    ops={ops()} stage="assets" runnerBusy={false} mode="chat" onSelect={jest.fn()} />);
  expect(screen.getByTestId('assets-voice')).toBeTruthy();
  expect(screen.queryByTestId('voice-pause')).toBeNull();
});

test('Giọng · ảnh · nhạc of a long story (job 0054, 111 sections): contact sheet in a scroll box, voice rows folded', async () => {
  const sections = Array.from({ length: 111 }, (_, i) => ({ section_id: `s${String(i).padStart(2, '0')}`, file: `assets/voice/${i}.wav`, duration_s: 5, estimated_s: 5 }));
  const d = job({ files: { contact_sheet: 'assets/contact_sheet.jpg' }, assets: { complete: true, voice: { provider: 'vieneu', voice: 'Trúc Ly', sections } } as never });
  await render(<MediaPanel d={d} video={false} />);
  expect(screen.getByTestId('contact-sheet-box')).toBeTruthy();
  await fireEvent(screen.getByTestId('contact-sheet'), 'load', { nativeEvent: { source: { width: 1080, height: 9216 } } });
  expect(screen.getByTestId('contact-sheet').props.style).toMatchObject({ aspectRatio: 1080 / 9216 });
  expect(screen.getByText(/Contact sheet dài/)).toBeTruthy();
  expect(screen.getByText('Giọng đọc · vieneu · Trúc Ly · 111 đoạn')).toBeTruthy();
  expect(screen.getByText('s11')).toBeTruthy();
  expect(screen.queryByText('s12')).toBeNull();
  await fireEvent.press(screen.getByTestId('voice-all'));
  expect(screen.getByText('s110')).toBeTruthy();
  expect(screen.getByText('Thu gọn')).toBeTruthy();
});

test('Cảnh of a long story (111 scenes): 12 cards first, "Xem tất cả" opens the rest, ticks kept', async () => {
  const scenes = Array.from({ length: 111 }, (_, i) => ({ id: `s${String(i).padStart(2, '0')}`, start_s: i * 6, end_s: i * 6 + 6,
    visual_type: 'ai_image', description: `cảnh ${i}`, image: null }));
  const redo = jest.fn();
  await render(<ScenesPanel d={job({ scene_plan: { style_bible: {}, scenes } as never })} onRedoImages={redo} />);
  expect(screen.getByText('12 / 111 cảnh đầu (truyện dài)')).toBeTruthy();
  expect(screen.getByText('cảnh 11')).toBeTruthy();
  expect(screen.queryByText('cảnh 12')).toBeNull();
  await fireEvent.press(screen.getByTestId('redo-s03'));
  await fireEvent.press(screen.getByTestId('scenes-all'));
  await fireEvent.press(screen.getByTestId('redo-s110'));
  await fireEvent.press(screen.getByTestId('redo-images'));
  expect(redo).toHaveBeenCalledWith(['s03', 's110']);
});

test('cleanLog: no colour codes, only the last frame of a progress bar', () => {
  expect(cleanLog('\x1b[32mok\x1b[0m\n10%\r50%\r100%\nend')).toBe('ok\n100%\nend');
});

test('feedback store: confirm resolves with the answer; at most 5 toasts', async () => {
  const p = confirm({ title: 'Xoá?' });
  expect(useFeedback.getState().dialog?.title).toBe('Xoá?');
  useFeedback.getState().answer(true);
  await expect(p).resolves.toBe(true);
  for (let i = 0; i < 7; i += 1) toast(`t${i}`);
  expect(useFeedback.getState().toasts.map((t) => t.text)).toEqual(['t2', 't3', 't4', 't5', 't6']);
  expect(useFeedback.getState().toasts[0]?.ms).toBe(4000);
});

test('queue order and the videos filter from the URL', () => {
  const jobs = [card({ id: '1', view: 'pending', created: 1 }), card({ id: '2', view: 'running' }), card({ id: '3', view: 'done' }), card({ id: '4', view: 'review' })];
  expect(activeJobs(jobs).map((j) => j.id)).toEqual(['2', '4', '1']);
  expect(readQuery({ view: 'review', page: '0', size: '7', series: 'S01', channel: 'Bad Id' }))
    .toEqual({ view: 'review', q: '', page: 1, size: 50, series: 'S01', channel: '' });
});
