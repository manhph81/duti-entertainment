// Steps 5–8 of a cartoon job (Phân cảnh, Giọng đọc, Dựng trang, Render video) show the episode like the old episode page
// (Episode.js), with a link to "Xem + sửa tập"; Giọng đọc changes a character's voice; a runner job gets the asset tool
// (voice / images / music) at step assets — before only music (2026-12-07).
import { fireEvent, render, screen } from '@testing-library/react-native';

import type { AnimEpisode } from '@/api/types';
import { job } from '@/lib/__tests__/fixtures';
import { stageLabel } from '@/lib/format';

import { PipelineSteps, StepPanel, type JobOps } from '../StepPanel';

const mockPush = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), canGoBack: () => false, setParams: jest.fn() }),
  useLocalSearchParams: () => ({}),
}));
const ep: AnimEpisode = {
  job: '0006', title: 'Rùa', steps: [], actions: [], width: 1080, height: 1920, page: true, page_v: 1, final: true,
  cast: [{ puppet: 'truffle', name: 'Truffle', voice: 'Trúc Ly', poses: ['point'], expressions: ['surprised'] },
    { puppet: 'cloud', name: 'Cô Mây', voice: 'Thùy Dung', poses: ['open'], expressions: ['happy'] }],
  scenes: [{ background: 'park', label: 'Bờ ao · buổi sáng', lines: 1 }, { background: 'park', label: 'Bờ ao · một lúc sau', lines: 1 }],
  lines: [
    { id: 'l01', who: 'truffle', narration: 'Ôi, bạn rùa bị lật ngửa kìa!', subtitle_text: 'x', emotion: 'surprised', pose: 'point', scene: 0, line: 0, voice_ok: true, voice_s: 2.1 },
    { id: 'l02', who: 'cloud', narration: 'Con đừng lo.', subtitle_text: 'x', emotion: 'happy', pose: 'open', scene: 1, line: 0, voice_ok: false },
  ],
};
const mockSetPuppet = jest.fn();
jest.mock('@/queries/anim', () => ({
  useAnimEpisode: () => ({ isPending: false, error: null, data: ep, refetch: jest.fn() }),
  useSetPuppet: () => ({ mutate: mockSetPuppet, isPending: false }),
}));
// the phone's episode preview asks for a WebView ticket (ADR-0045): none here, the stage shows its spinner
// capability of a task (ADR-0011 layer 4): on unless a test turns it off
const mockTaskOff = jest.fn((_kind: string) => '');
jest.mock('@/queries/system', () => ({ ...jest.requireActual('@/queries/system'), useTaskOff: (k: string) => mockTaskOff(k) }));
jest.mock('@/queries/devices', () => ({ useWebSession: () => ({ data: undefined, error: null, refetch: jest.fn() }) }));
// AssetsTool / CreativeTool read server queries of their own: here only whether the step shows them
jest.mock('../JobTools', () => ({ ...jest.requireActual('../JobTools'), AssetsTool: () => {
  const { Text } = jest.requireActual('react-native');
  return <Text testID="assets-tool">AssetsTool</Text>;
}, CreativeTool: ({ stage }: { stage: string }) => {
  const { Text } = jest.requireActual('react-native');
  return <Text testID={`creative-tool-${stage}`}>CreativeTool</Text>;
} }));

const ops = (): JobOps => ({ act: jest.fn(async () => {}), run: jest.fn(async () => null), acting: false, running: false });

test('Phân cảnh: lines by scene, who says them, how they are acted; link to the episode page', async () => {
  await render(<StepPanel d={job()} ops={ops()} stage="animation_plan" runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByTestId('anim-plan')).toBeTruthy();
  expect(screen.getByText('Cảnh 1 · Bờ ao · buổi sáng')).toBeTruthy();
  expect(screen.getByText('mặt ngạc nhiên · tay chỉ')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('open-episode'));
  expect(mockPush).toHaveBeenCalledWith('/anim/job/0006');
});

test('Giọng đọc: each line with its length, a player where the voice is there, the missing ones flagged', async () => {
  await render(<StepPanel d={job()} ops={ops()} stage="voices" runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByText(/tổng 2\.1 s · 1 câu chưa có giọng/)).toBeTruthy();
  expect(screen.getByTestId('voice-l01')).toBeTruthy();
  expect(screen.queryByTestId('voice-l02')).toBeNull();
  expect(screen.getByText(' · chưa có giọng')).toBeTruthy();                   // l02 flagged
});

const anim = (over = {}) => job({ brief: { topic: 'Rùa', pipeline: 'animation' }, voice_options: [{ id: 'Trúc Ly', label: 'Trúc Ly' }, { id: 'Đoan Trang', label: 'Đoan Trang' }], ...over },
  { state: 'done', view: 'done', stage: null });

test('cartoon steps 7 / 8 are named apart: Dựng trang vs Render video, each with its own purpose', async () => {
  expect(stageLabel('compose', 'animation')).toBe('Dựng trang');
  expect(stageLabel('render', 'animation')).toBe('Render video');
  expect(stageLabel('compose')).toBe('Render');                                     // shorts-viral keeps its names
  await render(<StepPanel d={anim()} ops={ops()} stage="compose" runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByTestId('anim-compose')).toBeTruthy();
  expect(screen.getByText(/Dựng trang hoạt hình \(HTML\)/)).toBeTruthy();
  expect(screen.queryByTestId('job-video')).toBeNull();                          // the video is step 8, not here
});

test('the step strip passes the pipeline: a cartoon job shows Dựng trang, not Render twice', async () => {
  const d = anim({ stages: ['intake', 'research', 'proposal', 'script', 'animation_plan', 'voices', 'compose', 'render', 'package'].map((stage) => ({ stage, status: 'completed' })) });
  await render(<PipelineSteps d={d} selected="compose" onSelect={jest.fn()} runnerBusy={false} mode="claude" />);
  expect(screen.getByText('Dựng trang')).toBeTruthy();
  expect(screen.getByText('Render video')).toBeTruthy();
});

test('Giọng đọc: change a character voice, then read the lines again (task anim_voices)', async () => {
  const o = ops();
  await render(<StepPanel d={anim()} ops={o} stage="voices" runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByTestId('anim-voice-tool')).toBeTruthy();
  expect(screen.getByTestId('anim-voice-name-truffle')).toHaveTextContent('Truffle');      // each picker says whose voice it is
  expect(screen.getByTestId('anim-voice-name-cloud')).toHaveTextContent('Cô Mây');
  await fireEvent.press(screen.getByTestId('anim-run-voices'));
  expect(o.run).toHaveBeenCalledWith('anim_voices', { job: '0006' });
});

test('Render video: the video + QA and Render lại (task anim_render)', async () => {
  const o = ops();
  ep.lines[1]!.voice_ok = true;                                                  // every line voiced: render allowed
  await render(<StepPanel d={anim({ files: { final: 'final.mp4' } })} ops={o} stage="render" runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByTestId('job-video')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('anim-run-render'));
  expect(o.run).toHaveBeenCalledWith('anim_render', { job: '0006' });
  ep.lines[1]!.voice_ok = false;
});

test('runner job (LINE) at step assets: voice / images / music tool shows when the runner is not on it', async () => {
  await render(<StepPanel d={job({}, { state: 'done', view: 'done', stage: null })} ops={ops()} stage="assets" runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByTestId('assets-tool')).toBeTruthy();
});

test('runner job being worked on: no asset tool (the gateway refuses UI tasks then)', async () => {
  await render(<StepPanel d={job({}, { state: 'running', stage: 'assets' })} ops={ops()} stage="assets" runnerBusy mode="claude" onSelect={jest.fn()} />);
  expect(screen.queryByTestId('assets-tool')).toBeNull();
  expect(screen.getByText(/Runner đang làm job này/)).toBeTruthy();
});

test.each(['script', 'animation_plan', 'package'])('runner job not being worked on: step %s can be redone with a model (like 0007)', async (stage) => {
  await render(<StepPanel d={anim()} ops={ops()} stage={stage} runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByTestId(`creative-tool-${stage}`)).toBeTruthy();
});

test('runner job being worked on: no redo tool on a creative step', async () => {
  await render(<StepPanel d={job({}, { state: 'running', stage: 'script' })} ops={ops()} stage="script" runnerBusy mode="claude" onSelect={jest.fn()} />);
  expect(screen.queryByTestId('creative-tool-script')).toBeNull();
});

test('runner shorts job done: Render lại at step Render (edit / compose)', async () => {
  const o = ops();
  await render(<StepPanel d={job({ assets: { complete: true } } as never, { state: 'done', view: 'done', stage: null })} ops={o} stage="compose" runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  await fireEvent.press(screen.getByTestId('run-render'));
  expect(o.run).toHaveBeenCalledWith('render', { job: '0006' });
});
